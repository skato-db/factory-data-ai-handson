-- 02章 1. Bronze：届いたファイルのうち、まだ取り込んでいないものだけを、すべて文字列のまま追記する。
-- パラメーター：:catalog・:schema（自分のカタログとスキーマ）、:data_format（CSV か PARQUET）
USE CATALOG IDENTIFIER(:catalog);
USE SCHEMA IDENTIFIER(:schema);

-- 表がなければ作る（2回目からは何もしない）。列はすべて文字列。_file_path と _ingested_at は、どのファイルからいつ取り込んだか
CREATE TABLE IF NOT EXISTS bronze_inspection_header (
  unit_serial STRING, inspection_type STRING, inspection_process_code STRING, tester_id STRING, plant_code STRING,
  line_code STRING, product_code STRING, bearing_lot STRING, tested_at STRING, total_judge STRING,
  retest_count STRING, updated_at STRING, day STRING, _file_path STRING, _ingested_at TIMESTAMP
) COMMENT '検査のヘッダーを届いたまま（すべて文字列）追記した表。1行＝1台×1検査工程（再検査の結果を入れた行は翌日にもう一度届く）';

CREATE TABLE IF NOT EXISTS bronze_inspection_item (
  unit_serial STRING, inspection_type STRING, inspection_process_code STRING, item_code STRING, tested_at STRING,
  first_value STRING, first_judge STRING, retest_value STRING, retest_judge STRING, updated_at STRING,
  day STRING, _file_path STRING, _ingested_at TIMESTAMP
) COMMENT '検査の明細を届いたまま（すべて文字列）追記した表。1行＝1台×1検査工程×1項目';

-- COPY INTO は、前に取り込んだファイルを覚えていて、新しいファイルだけを読む（何度流しても同じファイルを二度入れない）。
-- 読む場所とファイルの形式を、パラメーターから組み立てるので、EXECUTE IMMEDIATE で実行する
EXECUTE IMMEDIATE
  'COPY INTO bronze_inspection_header FROM (
     SELECT unit_serial, inspection_type, inspection_process_code, tester_id, plant_code, line_code, product_code,
            bearing_lot, tested_at, total_judge, retest_count, updated_at,
            regexp_extract(_metadata.file_path, \'day=([0-9-]+)\', 1) AS day,
            _metadata.file_path AS _file_path, current_timestamp() AS _ingested_at
     FROM \'/Volumes/' || :catalog || '/' || :schema || '/landing/inspection_header/\')
   FILEFORMAT = ' || :data_format || '
   FORMAT_OPTIONS (\'header\' = \'true\', \'inferSchema\' = \'false\')';

EXECUTE IMMEDIATE
  'COPY INTO bronze_inspection_item FROM (
     SELECT unit_serial, inspection_type, inspection_process_code, item_code, tested_at, first_value, first_judge,
            retest_value, retest_judge, updated_at,
            regexp_extract(_metadata.file_path, \'day=([0-9-]+)\', 1) AS day,
            _metadata.file_path AS _file_path, current_timestamp() AS _ingested_at
     FROM \'/Volumes/' || :catalog || '/' || :schema || '/landing/inspection_item/\')
   FILEFORMAT = ' || :data_format || '
   FORMAT_OPTIONS (\'header\' = \'true\', \'inferSchema\' = \'false\')';
