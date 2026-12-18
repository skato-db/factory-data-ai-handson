-- 02章 3. Gold：製造番号×検査項目×検査日時の1表。Silver とマスタ2本から、毎回作り直す。
-- パラメーター：:catalog・:schema
USE CATALOG IDENTIFIER(:catalog);
USE SCHEMA IDENTIFIER(:schema);

CREATE OR REPLACE TABLE gold_inspection_item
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
