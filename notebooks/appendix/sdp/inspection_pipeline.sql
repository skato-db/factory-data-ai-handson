-- 付録 A4：02章（Bronze → Silver → Gold）を、Lakeflow Spark Declarative Pipelines（SDP）のパイプラインにしたもの。
-- このファイルは、付録 A4 のノートブックが作るパイプラインのソースです。
-- ${landing} と ${data_format} は、パイプラインの設定（configuration）で渡す値です。
-- 表は、パイプラインの既定のスキーマ（<自分のスキーマ>_sdp）に作られます。

-- 1. Bronze：届いたファイルを、新しいファイルの分だけ、すべて文字列のまま追記する（裏で Auto Loader が動く）
CREATE OR REFRESH STREAMING TABLE bronze_inspection_result (
  -- データ品質の約束（expectation）：検査の日時がない行は、取り込むが件数を記録する（WARN）
  CONSTRAINT tested_at_present EXPECT (tested_at IS NOT NULL AND tested_at <> 'NULL')
)
COMMENT '検査結果のヘッダーを届いたまま追記した表'
AS SELECT *, _metadata.file_path AS _file_path, current_timestamp() AS _ingested_at
FROM STREAM read_files('${landing}/inspection_result/', format => '${data_format}', header => true, inferColumnTypes => false);

CREATE OR REFRESH STREAMING TABLE bronze_inspection_measure (
  -- 測定値が数値でない行（N/A など）を数える。行は落とさない（Silver で NULL にし、元の文字列を残す）
  CONSTRAINT value_is_numeric EXPECT (value = 'NULL' OR try_cast(value AS DOUBLE) IS NOT NULL)
)
COMMENT '検査結果の明細を届いたまま追記した表'
AS SELECT *, _metadata.file_path AS _file_path, current_timestamp() AS _ingested_at
FROM STREAM read_files('${landing}/inspection_measure/', format => '${data_format}', header => true, inferColumnTypes => false);

-- 2. Silver：型を付ける一時的なビュー（パイプラインの中だけで使う）と、AUTO CDC の流れ
CREATE TEMPORARY VIEW result_typed AS SELECT
  unit_serial, proc, station_code, tester_id, CAST(attempt_no AS INT) AS attempt_no,
  plant_code, line_code, model, nullif(bearing_lot, 'NULL') AS bearing_lot,
  try_cast(nullif(tested_at, 'NULL') AS TIMESTAMP) AS tested_at,
  try_cast(nullif(total_judge, 'NULL') AS INT) AS total_judge,
  try_cast(nullif(updated_at, 'NULL') AS TIMESTAMP) AS updated_at,
  CAST(day AS DATE) AS file_day
FROM STREAM(bronze_inspection_result);

CREATE TEMPORARY VIEW measure_typed AS SELECT
  unit_serial, proc, station_code, item_code, CAST(attempt_no AS INT) AS attempt_no,
  try_cast(nullif(tested_at, 'NULL') AS TIMESTAMP) AS tested_at,
  try_cast(nullif(value, 'NULL') AS DOUBLE) AS value,
  CASE WHEN try_cast(nullif(value, 'NULL') AS DOUBLE) IS NULL THEN nullif(value, 'NULL') END AS value_raw,
  try_cast(nullif(judge, 'NULL') AS INT) AS judge,
  try_cast(nullif(retest_value, 'NULL') AS DOUBLE) AS retest_value,
  try_cast(nullif(retest_judge, 'NULL') AS INT) AS retest_judge,
  try_cast(nullif(updated_at, 'NULL') AS TIMESTAMP) AS updated_at,
  CAST(day AS DATE) AS file_day
FROM STREAM(bronze_inspection_measure);

CREATE OR REFRESH STREAMING TABLE silver_inspection_result
COMMENT '検査結果のヘッダー（1行＝1台×1ステーション×1回次）';

CREATE FLOW silver_inspection_result_cdc AS AUTO CDC INTO silver_inspection_result
FROM STREAM(result_typed)
KEYS (unit_serial, proc, station_code, attempt_no)
SEQUENCE BY updated_at
STORED AS SCD TYPE 1;

CREATE OR REFRESH STREAMING TABLE silver_inspection_measure
COMMENT '検査結果の明細（1行＝1台×1ステーション×1回次×1項目）。翌日に届いた再検査の版で上書きしたもの';

CREATE FLOW silver_inspection_measure_cdc AS AUTO CDC INTO silver_inspection_measure
FROM STREAM(measure_typed)
KEYS (unit_serial, proc, station_code, attempt_no, item_code)
SEQUENCE BY updated_at
STORED AS SCD TYPE 1;

-- 3. 検査項目マスタ：全件が入った1ファイルを、マテリアライズドビューで読む
CREATE OR REFRESH MATERIALIZED VIEW item_master
COMMENT '検査項目マスタ（項目名・単位・規格の上下限）'
AS SELECT line_code, proc, station_code, item_code, item_name, nullif(unit, 'NULL') AS unit,
          try_cast(lower_limit AS DOUBLE) AS lower_limit, try_cast(upper_limit AS DOUBLE) AS upper_limit
FROM read_files('${landing}/item_master/', format => '${data_format}', header => true, inferColumnTypes => false);

-- 4. Gold：製造番号×検査項目×検査日時の1表
CREATE OR REFRESH MATERIALIZED VIEW gold_inspection_item (
  -- 検査項目マスタにない項目は、件数を記録する（WARN）
  CONSTRAINT item_in_master EXPECT (item_name IS NOT NULL)
)
COMMENT '全工程の検査（1行＝製造番号×検査項目×検査日時）'
AS
WITH last_attempt AS (
  SELECT unit_serial, proc, station_code, max(attempt_no) AS last_no FROM silver_inspection_result GROUP BY ALL
)
SELECT
  m.unit_serial, m.proc, m.station_code, r.tester_id, r.plant_code, r.line_code, r.model, r.bearing_lot,
  m.item_code, i.item_name, i.unit, m.tested_at, m.attempt_no, m.attempt_no = l.last_no AS is_final,
  m.value AS first_value, m.value_raw AS first_value_raw, m.judge AS first_judge,
  m.retest_value, m.retest_judge, i.lower_limit, i.upper_limit, r.total_judge, m.file_day
FROM silver_inspection_measure m
JOIN silver_inspection_result r USING (unit_serial, proc, station_code, attempt_no)
JOIN last_attempt l USING (unit_serial, proc, station_code)
LEFT JOIN item_master i ON i.line_code = r.line_code AND i.proc = m.proc AND i.station_code = m.station_code AND i.item_code = m.item_code;

-- 5. Gold：日×ライン×工程の直行率
CREATE OR REFRESH MATERIALIZED VIEW gold_line_daily_yield
COMMENT '日×ライン×工程の直行率（回次 1 の総合判定が OK の台の割合）'
AS SELECT day, line_code, proc, count(*) AS units, avg(1 - ng) AS fpy
FROM (
  SELECT unit_serial, line_code, proc, date(min(tested_at)) AS day, max(total_judge) AS ng
  FROM silver_inspection_result WHERE attempt_no = 1 GROUP BY unit_serial, line_code, proc
)
GROUP BY day, line_code, proc;
