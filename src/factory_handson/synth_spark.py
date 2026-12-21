"""合成データを Spark で並列に作り、ボリュームに CSV か Parquet で書く（TB 級まで）。

行を作るのは synth.chunk()（手元の generate() と同じ関数）。区切り（1日×1ライン×units_per_chunk 台）を
Spark のタスクに分け、mapInPandas で作って、表ごと・届く日ごとのフォルダ（<表>/day=<YYYY-MM-DD>/）に書く。
"""

from __future__ import annotations

import json

import cloudpickle

from factory_handson import synth

# ワーカーにこのパッケージを入れなくても動くように、関数を中身ごと送る
cloudpickle.register_pickle_by_value(synth)

SCHEMAS = {
    "header": ", ".join(f"{c} string" for c in synth.HEADER_COLS + ["day"]),
    "item": ", ".join(f"{c} string" for c in synth.ITEM_COLS + ["day"]),
}


def _typed(df, fmt: str):
    """Parquet のときは、synth.typed_for_parquet と同じ型を付ける（CSV はすべて文字列のまま）。"""
    if fmt == "csv":
        return df
    from pyspark.sql import functions as F

    spark_type = {"timestamp": "timestamp", "double": "double", "int": "int"}
    nulled = df.select(
        [F.when(F.col(c) == synth.NULL, None).otherwise(F.col(c)).alias(c) for c in df.columns]
    )
    return nulled.select(
        [
            F.expr(f"try_cast(`{c}` AS {spark_type[synth.PARQUET_TYPES[c]]})").alias(c)
            if c in synth.PARQUET_TYPES
            else F.col(c)
            for c in nulled.columns
        ]
    )


def _writer(df, fmt: str):
    w = _typed(df, fmt).write.mode("overwrite").partitionBy("day").format(fmt)
    return w.option("header", True) if fmt == "csv" else w


def write_spark(spark, cfg: synth.Config, landing: str, future: str, fmt: str = "csv") -> dict:
    """landing（最初の日数分と2つのマスタ）と future（翌日以降）に書き、行数の見積もりを返す。

    landing・future はボリュームのパス（例 /Volumes/<カタログ>/<スキーマ>/landing）。
    同じ設定からは同じ値になるが、ファイルの名前は書くたびに変わる。取り込んだあとに書き直すと、
    Auto Loader は新しいファイルとして読むので、呼ぶ側（00_setup）で書いたかどうかを確かめる。
    """
    assert fmt in synth.FORMATS, fmt
    it = synth.items(cfg)
    for name, frame in (("item_master", synth.master_frame(cfg)), ("product_master", synth.product_frame())):
        _typed(spark.createDataFrame(frame.astype(str)), fmt).coalesce(1).write.mode("overwrite").format(
            fmt
        ).option("header", True).save(f"{landing}/{name}")
    for root, lo, hi in ((landing, 0, cfg.days), (future, cfg.days, cfg.days + cfg.future_days)):
        keys = synth.chunk_keys(cfg, lo, hi)
        if not keys:
            continue
        spec = spark.createDataFrame(keys, "di int, li int, shard int").repartition(len(keys))
        for table, name in synth.TABLES.items():

            def gen(batches, table=table, lo=lo, hi=hi):
                for b in batches:
                    for di, li, s in b.itertuples(index=False):
                        yield synth.rows_for(cfg, table, (int(di), int(li), int(s)), lo, hi, it).astype(str)

            _writer(spec.mapInPandas(gen, SCHEMAS[table]), fmt).save(f"{root}/{name}")
    return {"config": synth.config_dict(cfg), "format": fmt, "estimate": synth.estimate(cfg)}


def manifest_json(cfg: synth.Config, fmt: str) -> str:
    return json.dumps({"config": synth.config_dict(cfg), "format": fmt}, ensure_ascii=False, sort_keys=True)
