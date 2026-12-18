-- 02章のパイプライン：毎日届く検査結果のファイルを、Bronze → Silver → Gold にする。
-- 02章のノートブックが、このファイルをソースにした Lakeflow Spark Declarative Pipelines のパイプラインを作って動かす。
-- ${landing} と ${data_format} は、パイプラインの設定（configuration）で渡す値（自分の landing ボリュームのパスと、ファイルの形式）。
-- 表は、パイプラインの既定のカタログ・スキーマ（自分のスキーマ）に作られる。

-- ---------------------------------------------------------------- 1. Bronze：届いたまま、すべて文字列で追記する
-- STREAM read_files は Auto Loader で、新しく届いたファイルだけを読む。フォルダ名の day=YYYY-MM-DD は列 day になる。

CREATE OR REFRESH STREAMING TABLE bronze_inspection_header (
  -- データ品質の約束（expectation）：検査の日時がない行は、取り込むが件数を記録する
  CONSTRAINT tested_at_present EXPECT (tested_at IS NOT NULL AND tested_at <> 'NULL')
)
COMMENT '検査のヘッダーを届いたまま（すべて文字列）追記した表。1行＝1台×1検査工程（再検査の結果を入れた行は翌日にもう一度届く）'
AS SELECT *, _metadata.file_path AS _file_path, current_timestamp() AS _ingested_at
FROM STREAM read_files('${landing}/inspection_header/', format => '${data_format}', header => true, inferColumnTypes => false);

CREATE OR REFRESH STREAMING TABLE bronze_inspection_item (
  -- 測定値が数値でない行（N/A など）を数える。行は落とさない（Silver で NULL にし、元の文字列を残す）
  CONSTRAINT first_value_is_numeric EXPECT (first_value = 'NULL' OR try_cast(first_value AS DOUBLE) IS NOT NULL)
)
COMMENT '検査の明細を届いたまま（すべて文字列）追記した表。1行＝1台×1検査工程×1項目'
AS SELECT *, _metadata.file_path AS _file_path, current_timestamp() AS _ingested_at
FROM STREAM read_files('${landing}/inspection_item/', format => '${data_format}', header => true, inferColumnTypes => false);

-- ---------------------------------------------------------------- 2. Silver：型を付け、キーごとに一番新しい行を残す
-- 型を付けるビューは TEMPORARY（このパイプラインの中だけで使い、カタログには出さない）。

CREATE TEMPORARY VIEW header_typed AS SELECT
  unit_serial, inspection_type, inspection_process_code, tester_id, plant_code, line_code, product_code,
  nullif(bearing_lot, 'NULL')                        AS bearing_lot,
  try_cast(nullif(tested_at, 'NULL') AS TIMESTAMP)   AS tested_at,
  try_cast(nullif(total_judge, 'NULL') AS INT)       AS total_judge,
  try_cast(nullif(retest_count, 'NULL') AS INT)      AS retest_count,
  try_cast(nullif(updated_at, 'NULL') AS TIMESTAMP)  AS updated_at,
  CAST(day AS DATE)                                  AS file_day       -- 届いた日（フォルダの日付）
FROM STREAM(bronze_inspection_header);

CREATE TEMPORARY VIEW item_typed AS SELECT
  unit_serial, inspection_type, inspection_process_code, item_code,
  try_cast(nullif(tested_at, 'NULL') AS TIMESTAMP)   AS tested_at,
  try_cast(nullif(first_value, 'NULL') AS DOUBLE)    AS first_value,
  CASE WHEN try_cast(nullif(first_value, 'NULL') AS DOUBLE) IS NULL THEN nullif(first_value, 'NULL') END AS first_value_raw,  -- 数値でない値の元の文字列
  try_cast(nullif(first_judge, 'NULL') AS INT)       AS first_judge,
  try_cast(nullif(retest_value, 'NULL') AS DOUBLE)   AS retest_value,
  try_cast(nullif(retest_judge, 'NULL') AS INT)      AS retest_judge,
  try_cast(nullif(updated_at, 'NULL') AS TIMESTAMP)  AS updated_at,
  CAST(day AS DATE)                                  AS file_day
FROM STREAM(bronze_inspection_item);

CREATE OR REFRESH STREAMING TABLE silver_inspection_header
COMMENT '検査のヘッダー（1行＝1台×1検査工程）。型を付け、キーごとに updated_at が一番新しい行（再検査の結果を入れた行）を残したもの';

CREATE FLOW silver_inspection_header_cdc AS AUTO CDC INTO silver_inspection_header
FROM STREAM(header_typed)
KEYS (unit_serial, inspection_type, inspection_process_code)
SEQUENCE BY updated_at
STORED AS SCD TYPE 1;

CREATE OR REFRESH STREAMING TABLE silver_inspection_item
COMMENT '検査の明細（1行＝1台×1検査工程×1項目。初回と最後の再検査の値・判定）。型を付け、キーごとに updated_at が一番新しい行を残したもの';

CREATE FLOW silver_inspection_item_cdc AS AUTO CDC INTO silver_inspection_item
FROM STREAM(item_typed)
KEYS (unit_serial, inspection_type, inspection_process_code, item_code)
SEQUENCE BY updated_at
STORED AS SCD TYPE 1;

-- マスタ2本：全件が入った1ファイルが置き直されるので、マテリアライズドビューで読む
CREATE OR REFRESH MATERIALIZED VIEW item_master
COMMENT '検査項目マスタ（1行＝ライン×検査の種類×検査工程×項目）。項目名・単位・規格の上下限'
AS SELECT line_code, inspection_type, inspection_process_code, item_code, item_name, nullif(unit, 'NULL') AS unit,
          try_cast(lower_limit AS DOUBLE) AS lower_limit, try_cast(upper_limit AS DOUBLE) AS upper_limit
FROM read_files('${landing}/item_master/', format => '${data_format}', header => true, inferColumnTypes => false);

CREATE OR REFRESH MATERIALIZED VIEW product_master
COMMENT '品目マスタ（1行＝1品目）。品目名・機種・仕向け・プロジェクト・カテゴリ'
AS SELECT product_code, product_name, model, destination, project, category
FROM read_files('${landing}/product_master/', format => '${data_format}', header => true, inferColumnTypes => false);

-- ---------------------------------------------------------------- 3. Gold：製造番号×検査項目×検査日時の1表

CREATE OR REFRESH MATERIALIZED VIEW gold_inspection_item (
  -- 検査項目マスタにない項目は、件数を記録する
  CONSTRAINT item_in_master EXPECT (item_name IS NOT NULL)
)
COMMENT '全検査（1行＝製造番号×検査項目×検査日時）。ヘッダー・明細・検査項目マスタ・品目マスタをつないだもの。直行率・NG 率・Cpk は、この表の上のメトリクスビュー2つで定義する'
AS SELECT
  i.unit_serial, i.inspection_type, i.inspection_process_code, h.tester_id, h.plant_code, h.line_code,
  h.product_code, p.model, p.destination, p.project, p.category, h.bearing_lot,
  i.item_code, m.item_name, m.unit, i.tested_at,
  i.first_value, i.first_judge,          -- 初回の値と判定（1＝NG）
  i.retest_value, i.retest_judge,        -- 最後の再検査の値と判定（初回が OK の項目は NULL）
  h.retest_count, h.total_judge,         -- ヘッダーの再検査の回数と総合判定
  m.lower_limit, m.upper_limit
FROM silver_inspection_item i
JOIN silver_inspection_header h USING (unit_serial, inspection_type, inspection_process_code)
LEFT JOIN item_master m
  ON m.line_code = h.line_code AND m.inspection_type = i.inspection_type
 AND m.inspection_process_code = i.inspection_process_code AND m.item_code = i.item_code
LEFT JOIN product_master p USING (product_code);

-- 05章の Lakehouse//RT で、製造番号から1台の全工程の結果を引く表。引く列（unit_serial）の順に並べてある
CREATE OR REFRESH MATERIALIZED VIEW rt_unit_inspection
CLUSTER BY (unit_serial)
COMMENT '05章：製造番号で1台の全工程の結果を引くための表（gold_inspection_item の照会に使う列だけ。unit_serial で liquid clustering）'
AS SELECT unit_serial, inspection_type, inspection_process_code, tester_id, line_code, product_code, model, destination,
          item_code, item_name, unit, tested_at, first_value, first_judge, retest_value, retest_judge,
          retest_count, total_judge, lower_limit, upper_limit
FROM gold_inspection_item;
