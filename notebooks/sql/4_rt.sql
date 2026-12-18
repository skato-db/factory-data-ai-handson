-- 02章 4. 05章の Lakehouse//RT で、製造番号から1台の全工程の結果を引く表。引く列（unit_serial）の順に並べる。
-- パラメーター：:catalog・:schema
USE CATALOG IDENTIFIER(:catalog);
USE SCHEMA IDENTIFIER(:schema);

CREATE OR REPLACE TABLE rt_unit_inspection
CLUSTER BY (unit_serial)
COMMENT '05章：製造番号で1台の全工程の結果を引くための表（gold_inspection_item の照会に使う列だけ。unit_serial で liquid clustering）'
AS SELECT unit_serial, inspection_type, inspection_process_code, tester_id, line_code, product_code, model, destination,
          item_code, item_name, unit, tested_at, first_value, first_judge, retest_value, retest_judge,
          retest_count, total_judge, lower_limit, upper_limit
FROM gold_inspection_item;
