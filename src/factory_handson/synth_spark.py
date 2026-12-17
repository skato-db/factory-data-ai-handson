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

RESULT_SCHEMA = ", ".join(f"{c} string" for c in synth.RESULT_COLS + ["day"])
MEASURE_SCHEMA = ", ".join(f"{c} string" for c in synth.MEASURE_COLS + ["day"])


def _writer(df, fmt: str):
    w = df.write.mode("overwrite").partitionBy("day").format(fmt)
    return w.option("header", True) if fmt == "csv" else w


def write_spark(spark, cfg: synth.Config, landing: str, future: str, fmt: str = "csv") -> dict:
    """landing（最初の日数分とマスタ）と future（翌日以降）に書き、行数の見積もりを返す。

    landing・future はボリュームのパス（例 /Volumes/<カタログ>/<スキーマ>/landing）。
    同じ設定からは同じ値になるが、ファイルの名前は書くたびに変わる。取り込んだあとに書き直すと、
    Auto Loader は新しいファイルとして読むので、呼ぶ側（00_setup）で書いたかどうかを確かめる。
    """
    assert fmt in synth.FORMATS, fmt
    it = synth.items(cfg)
    spark.createDataFrame(synth.master_frame(cfg).astype(str)).coalesce(1).write.mode("overwrite").format(
        fmt
    ).option("header", True).save(f"{landing}/item_master")
    for root, lo, hi in ((landing, 0, cfg.days), (future, cfg.days, cfg.days + cfg.future_days)):
        keys = synth.chunk_keys(cfg, lo, hi)
        if not keys:
            continue
        spec = spark.createDataFrame(keys, "di int, li int, shard int").repartition(len(keys))
        for table, name, schema in (
            ("result", "inspection_result", RESULT_SCHEMA),
            ("measure", "inspection_measure", MEASURE_SCHEMA),
        ):

            def gen(batches, table=table, lo=lo, hi=hi):
                for b in batches:
                    for di, li, s in b.itertuples(index=False):
                        yield synth.rows_for(cfg, table, (int(di), int(li), int(s)), lo, hi, it).astype(str)

            _writer(spec.mapInPandas(gen, schema), fmt).save(f"{root}/{name}")
    return {"config": synth.config_dict(cfg), "format": fmt, "estimate": synth.estimate(cfg)}


def manifest_json(cfg: synth.Config, fmt: str) -> str:
    return json.dumps({"config": synth.config_dict(cfg), "format": fmt}, ensure_ascii=False, sort_keys=True)
