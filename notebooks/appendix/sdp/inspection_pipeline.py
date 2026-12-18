"""付録 A4：02章（本編は SQL の COPY INTO と MERGE）と同じ表を、Lakeflow Spark Declarative Pipelines の Python で作るパイプライン。

付録 A4 のノートブックが、このファイルをソースにしたパイプラインを作って動かす。
パイプラインの設定（configuration）の landing（自分の landing ボリュームのパス）と data_format（csv か parquet）を読む。
表は、パイプラインの既定のスキーマ（<自分のスキーマ>_sdp）に作られる。
"""

from pyspark import pipelines as dp
from pyspark.sql import functions as F

LANDING = spark.conf.get("landing")  # noqa: F821  spark はパイプラインが用意する
FORMAT = spark.conf.get("data_format", "csv")  # noqa: F821


def _read_new_files(folder: str):
    """Auto Loader（cloudFiles）で、新しく届いたファイルだけを、すべて文字列のまま読む。"""
    return (
        spark.readStream.format("cloudFiles")  # noqa: F821
        .option("cloudFiles.format", FORMAT)
        .option("cloudFiles.inferColumnTypes", "false")
        .option("header", "true")
        .load(f"{LANDING}/{folder}/")
        .withColumn("_file_path", F.col("_metadata.file_path"))
        .withColumn("_ingested_at", F.current_timestamp())
    )


def _null(c: str):
    """文字列の NULL を、本当の NULL にする。"""
    return F.expr(f"nullif({c}, 'NULL')")


# ---------------------------------------------------------------- 1. Bronze（ストリーミングテーブル）


@dp.table(comment="検査のヘッダーを届いたまま（すべて文字列）追記した表")
@dp.expect("tested_at_present", "tested_at IS NOT NULL AND tested_at <> 'NULL'")  # 期待値：合わない行の数を記録する
def bronze_inspection_header():
    return _read_new_files("inspection_header")


@dp.table(comment="検査の明細を届いたまま（すべて文字列）追記した表")
@dp.expect("first_value_is_numeric", "first_value = 'NULL' OR try_cast(first_value AS DOUBLE) IS NOT NULL")
def bronze_inspection_item():
    return _read_new_files("inspection_item")


# ---------------------------------------------------------------- 2. Silver（型を付ける一時的なビュー → AUTO CDC）


@dp.temporary_view()  # パイプラインの中だけで使い、カタログには出さない
def header_typed():
    return spark.readStream.table("bronze_inspection_header").select(  # noqa: F821
        "unit_serial",
        "inspection_type",
        "inspection_process_code",
        "tester_id",
        "plant_code",
        "line_code",
        "product_code",
        _null("bearing_lot").alias("bearing_lot"),
        F.expr("try_cast(nullif(tested_at, 'NULL') AS TIMESTAMP)").alias("tested_at"),
        F.expr("try_cast(nullif(total_judge, 'NULL') AS INT)").alias("total_judge"),
        F.expr("try_cast(nullif(retest_count, 'NULL') AS INT)").alias("retest_count"),
        F.expr("try_cast(nullif(updated_at, 'NULL') AS TIMESTAMP)").alias("updated_at"),
        F.col("day").cast("date").alias("file_day"),
    )


@dp.temporary_view()
def item_typed():
    v = F.expr("try_cast(nullif(first_value, 'NULL') AS DOUBLE)")
    return spark.readStream.table("bronze_inspection_item").select(  # noqa: F821
        "unit_serial",
        "inspection_type",
        "inspection_process_code",
        "item_code",
        F.expr("try_cast(nullif(tested_at, 'NULL') AS TIMESTAMP)").alias("tested_at"),
        v.alias("first_value"),
        F.when(v.isNull(), _null("first_value")).alias("first_value_raw"),  # 数値でない値の元の文字列
        F.expr("try_cast(nullif(first_judge, 'NULL') AS INT)").alias("first_judge"),
        F.expr("try_cast(nullif(retest_value, 'NULL') AS DOUBLE)").alias("retest_value"),
        F.expr("try_cast(nullif(retest_judge, 'NULL') AS INT)").alias("retest_judge"),
        F.expr("try_cast(nullif(updated_at, 'NULL') AS TIMESTAMP)").alias("updated_at"),
        F.col("day").cast("date").alias("file_day"),
    )


# キーごとに updated_at が一番新しい行を残す（本編の MERGE にあたる）。順番や再実行はパイプラインが受け持つ
dp.create_streaming_table("silver_inspection_header", comment="検査のヘッダー（1行＝1台×1検査工程）")
dp.create_auto_cdc_flow(
    target="silver_inspection_header",
    source="header_typed",
    keys=["unit_serial", "inspection_type", "inspection_process_code"],
    sequence_by=F.col("updated_at"),
    stored_as_scd_type=1,
)

dp.create_streaming_table("silver_inspection_item", comment="検査の明細（1行＝1台×1検査工程×1項目）")
dp.create_auto_cdc_flow(
    target="silver_inspection_item",
    source="item_typed",
    keys=["unit_serial", "inspection_type", "inspection_process_code", "item_code"],
    sequence_by=F.col("updated_at"),
    stored_as_scd_type=1,
)


def _read_master(folder: str):
    return spark.read.format(FORMAT).option("header", "true").load(f"{LANDING}/{folder}/")  # noqa: F821


@dp.materialized_view(comment="検査項目マスタ（項目名・単位・規格の上下限）")
def item_master():
    return _read_master("item_master").select(
        "line_code",
        "inspection_type",
        "inspection_process_code",
        "item_code",
        "item_name",
        _null("unit").alias("unit"),
        F.col("lower_limit").cast("double").alias("lower_limit"),
        F.col("upper_limit").cast("double").alias("upper_limit"),
    )


@dp.materialized_view(comment="品目マスタ（品目名・機種・仕向け・プロジェクト・カテゴリ）")
def product_master():
    return _read_master("product_master").select(
        "product_code", "product_name", "model", "destination", "project", "category"
    )


# ---------------------------------------------------------------- 3. Gold と RT 専用の表（マテリアライズドビュー）


@dp.materialized_view(comment="全検査（1行＝製造番号×検査項目×検査日時）")
@dp.expect("item_in_master", "item_name IS NOT NULL")
def gold_inspection_item():
    i = spark.read.table("silver_inspection_item")  # noqa: F821
    h = spark.read.table("silver_inspection_header").select(  # noqa: F821
        "unit_serial",
        "inspection_type",
        "inspection_process_code",
        "tester_id",
        "plant_code",
        "line_code",
        "product_code",
        "bearing_lot",
        "retest_count",
        "total_judge",
    )
    m = spark.read.table("item_master")  # noqa: F821
    p = spark.read.table("product_master").select(  # noqa: F821
        "product_code", "model", "destination", "project", "category"
    )
    return (
        i.join(h, ["unit_serial", "inspection_type", "inspection_process_code"])
        .join(m, ["line_code", "inspection_type", "inspection_process_code", "item_code"], "left")
        .join(p, ["product_code"], "left")
        .select(
            "unit_serial",
            "inspection_type",
            "inspection_process_code",
            "tester_id",
            "plant_code",
            "line_code",
            "product_code",
            "model",
            "destination",
            "project",
            "category",
            "bearing_lot",
            "item_code",
            "item_name",
            "unit",
            "tested_at",
            "first_value",
            "first_judge",
            "retest_value",
            "retest_judge",
            "retest_count",
            "total_judge",
            "lower_limit",
            "upper_limit",
        )
    )


@dp.materialized_view(comment="05章：製造番号で1台の全工程の結果を引くための表", cluster_by=["unit_serial"])
def rt_unit_inspection():
    return spark.read.table("gold_inspection_item").drop("plant_code", "project", "category", "bearing_lot")  # noqa: F821
