-- 付録 A4：02章の表（Bronze → Silver → Gold）を、1つの Lakeflow Spark Declarative Pipelines（SDP）のパイプラインにしたもの。
-- このファイルは、付録 A4 のノートブックが作るパイプラインのソースです。
-- ${landing} と ${data_format} は、パイプラインの設定（configuration）で渡す値です（自分の landing ボリュームのパスと、ファイルの形式）。
-- 表は、パイプラインの既定のスキーマ（<自分のスキーマ>_sdp）に作られます。02章との違いは、パスの渡し方と、Gold の期待値だけです。

-- 1. Bronze：届いたファイルの分だけを足していく
CREATE OR REFRESH STREAMING TABLE bronze_inspection_header
COMMENT '検査のヘッダー。届いたファイルの行を、そのまま足していく表'
AS SELECT * FROM STREAM read_files('${landing}/inspection_header/',
  format => '${data_format}', header => true, nullValue => 'NULL',
  schemaHints => 'tested_at TIMESTAMP, updated_at TIMESTAMP');

CREATE OR REFRESH STREAMING TABLE bronze_inspection_item (
  CONSTRAINT value_is_number EXPECT (_rescued_data IS NULL)   -- 数値でない測定値の件数を記録する（行は残す）
)
COMMENT '検査の明細。届いたファイルの行を、そのまま足していく表'
AS SELECT * FROM STREAM read_files('${landing}/inspection_item/',
  format => '${data_format}', header => true, nullValue => 'NULL',
  schemaHints => 'tested_at TIMESTAMP, first_value DOUBLE, retest_value DOUBLE, updated_at TIMESTAMP');

-- 2. Silver：同じ検査の行は、updated_at が新しい行だけを残す（AUTO CDC）
CREATE OR REFRESH STREAMING TABLE silver_inspection_header
COMMENT '検査のヘッダー（1行＝1台×1検査工程）'
FLOW AUTO CDC FROM STREAM bronze_inspection_header
KEYS (unit_serial, inspection_type, inspection_process_code)
SEQUENCE BY updated_at
COLUMNS * EXCEPT (_rescued_data)
STORED AS SCD TYPE 1;

CREATE OR REFRESH STREAMING TABLE silver_inspection_item
COMMENT '検査の明細（1行＝1台×1検査工程×1項目）'
FLOW AUTO CDC FROM STREAM bronze_inspection_item
KEYS (unit_serial, inspection_type, inspection_process_code, item_code)
SEQUENCE BY updated_at
COLUMNS * EXCEPT (_rescued_data)
STORED AS SCD TYPE 1;

-- 3. マスタ2本と Gold（マテリアライズドビュー）
CREATE OR REFRESH MATERIALIZED VIEW item_master COMMENT '検査項目マスタ'
AS SELECT * EXCEPT (_rescued_data) FROM read_files('${landing}/item_master/',
  format => '${data_format}', header => true, nullValue => 'NULL');

CREATE OR REFRESH MATERIALIZED VIEW product_master COMMENT '品目マスタ'
AS SELECT * EXCEPT (_rescued_data) FROM read_files('${landing}/product_master/',
  format => '${data_format}', header => true);

CREATE OR REFRESH MATERIALIZED VIEW gold_inspection_item (
  CONSTRAINT item_in_master EXPECT (item_name IS NOT NULL)    -- 検査項目マスタにない項目の件数を記録する
)
CLUSTER BY (unit_serial)
COMMENT '1行＝1台×1検査工程×1項目'
AS SELECT i.*, h.tester_id, h.plant_code, h.line_code, h.product_code, h.bearing_lot, h.retest_count, h.total_judge,
          m.item_name, m.unit, m.lower_limit, m.upper_limit, p.model, p.destination
FROM silver_inspection_item i
JOIN silver_inspection_header h USING (unit_serial, inspection_type, inspection_process_code)
LEFT JOIN item_master m USING (line_code, inspection_type, inspection_process_code, item_code)
LEFT JOIN product_master p USING (product_code);
