-- 02章 2. Silver：Bronze に新しく入った行に型を付け、キーごとに updated_at が一番新しい行を残す（MERGE）。マスタ2本も作る。
-- パラメーター：:catalog・:schema・:data_format
USE CATALOG IDENTIFIER(:catalog);
USE SCHEMA IDENTIFIER(:schema);

CREATE TABLE IF NOT EXISTS silver_inspection_header (
  unit_serial STRING, inspection_type STRING, inspection_process_code STRING, tester_id STRING, plant_code STRING,
  line_code STRING, product_code STRING, bearing_lot STRING, tested_at TIMESTAMP, total_judge INT, retest_count INT,
  updated_at TIMESTAMP, file_day DATE, _ingested_at TIMESTAMP
) COMMENT '検査のヘッダー（1行＝1台×1検査工程）。型を付け、キーごとに updated_at が一番新しい行（再検査の結果を入れた行）を残したもの';

CREATE TABLE IF NOT EXISTS silver_inspection_item (
  unit_serial STRING, inspection_type STRING, inspection_process_code STRING, item_code STRING, tested_at TIMESTAMP,
  first_value DOUBLE, first_value_raw STRING, first_judge INT, retest_value DOUBLE, retest_judge INT,
  updated_at TIMESTAMP, file_day DATE, _ingested_at TIMESTAMP
) COMMENT '検査の明細（1行＝1台×1検査工程×1項目。初回と最後の再検査の値・判定）。型を付け、キーごとに updated_at が一番新しい行を残したもの';

-- どこまで処理したか：Silver に入っている行の _ingested_at（Bronze に取り込んだ日時）の最大より新しい Bronze の行だけを読む。
-- 同じキーの行が何本も届いたら（再検査の結果を入れた行が翌日に届く）、updated_at が一番新しい1本にしてから MERGE する。
-- 型は、その場で付ける（nullif で文字列の NULL を本当の NULL に、try_cast で数値でない値を NULL に）。
MERGE INTO silver_inspection_header AS t
USING (
  SELECT
    unit_serial, inspection_type, inspection_process_code, tester_id, plant_code, line_code, product_code,
    nullif(bearing_lot, 'NULL')                        AS bearing_lot,
    try_cast(nullif(tested_at, 'NULL') AS TIMESTAMP)   AS tested_at,
    try_cast(nullif(total_judge, 'NULL') AS INT)       AS total_judge,
    try_cast(nullif(retest_count, 'NULL') AS INT)      AS retest_count,
    try_cast(nullif(updated_at, 'NULL') AS TIMESTAMP)  AS updated_at,
    CAST(day AS DATE)                                  AS file_day,
    _ingested_at
  FROM bronze_inspection_header
  WHERE _ingested_at > (SELECT coalesce(max(_ingested_at), TIMESTAMP'1970-01-01') FROM silver_inspection_header)
  QUALIFY row_number() OVER (PARTITION BY unit_serial, inspection_type, inspection_process_code
                             ORDER BY try_cast(nullif(updated_at, 'NULL') AS TIMESTAMP) DESC) = 1
) AS s
ON  t.unit_serial = s.unit_serial AND t.inspection_type = s.inspection_type
AND t.inspection_process_code = s.inspection_process_code
WHEN MATCHED AND s.updated_at > t.updated_at THEN UPDATE SET *   -- updated_at が新しいときだけ上書きする
WHEN NOT MATCHED THEN INSERT *;

MERGE INTO silver_inspection_item AS t
USING (
  SELECT
    unit_serial, inspection_type, inspection_process_code, item_code,
    try_cast(nullif(tested_at, 'NULL') AS TIMESTAMP)   AS tested_at,
    try_cast(nullif(first_value, 'NULL') AS DOUBLE)    AS first_value,
    CASE WHEN try_cast(nullif(first_value, 'NULL') AS DOUBLE) IS NULL THEN nullif(first_value, 'NULL') END AS first_value_raw,
    try_cast(nullif(first_judge, 'NULL') AS INT)       AS first_judge,
    try_cast(nullif(retest_value, 'NULL') AS DOUBLE)   AS retest_value,
    try_cast(nullif(retest_judge, 'NULL') AS INT)      AS retest_judge,
    try_cast(nullif(updated_at, 'NULL') AS TIMESTAMP)  AS updated_at,
    CAST(day AS DATE)                                  AS file_day,
    _ingested_at
  FROM bronze_inspection_item
  WHERE _ingested_at > (SELECT coalesce(max(_ingested_at), TIMESTAMP'1970-01-01') FROM silver_inspection_item)
  QUALIFY row_number() OVER (PARTITION BY unit_serial, inspection_type, inspection_process_code, item_code
                             ORDER BY try_cast(nullif(updated_at, 'NULL') AS TIMESTAMP) DESC) = 1
) AS s
ON  t.unit_serial = s.unit_serial AND t.inspection_type = s.inspection_type
AND t.inspection_process_code = s.inspection_process_code AND t.item_code = s.item_code
WHEN MATCHED AND s.updated_at > t.updated_at THEN UPDATE SET *
WHEN NOT MATCHED THEN INSERT *;

-- マスタ2本：全件が入った1ファイルが置き直されるので、毎回作り直す
CREATE OR REPLACE TABLE item_master
COMMENT '検査項目マスタ（1行＝ライン×検査の種類×検査工程×項目）。項目名・単位・規格の上下限'
AS SELECT line_code, inspection_type, inspection_process_code, item_code, item_name, nullif(unit, 'NULL') AS unit,
          try_cast(lower_limit AS DOUBLE) AS lower_limit, try_cast(upper_limit AS DOUBLE) AS upper_limit
FROM read_files('/Volumes/' || :catalog || '/' || :schema || '/landing/item_master/',
                format => lower(:data_format), header => true, inferColumnTypes => false);

CREATE OR REPLACE TABLE product_master
COMMENT '品目マスタ（1行＝1品目）。品目名・機種・仕向け・プロジェクト・カテゴリ'
AS SELECT product_code, product_name, model, destination, project, category
FROM read_files('/Volumes/' || :catalog || '/' || :schema || '/landing/product_master/',
                format => lower(:data_format), header => true, inferColumnTypes => false);
