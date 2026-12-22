-- 雛形：05章のノートブックが、__ の値（自分のカタログ・スキーマ・表の名前の頭、製造番号）を入れたものを 05_queries/mine/ に作ります。開くのは mine/ のファイルです。
-- 05章：製造番号で、1台の全工程の検査結果を引く
SELECT inspection_type, inspection_process_code, tester_id, item_name, first_value, first_judge
FROM __CATALOG__.__SCHEMA__.__PREFIX__gold_inspection_item
WHERE unit_serial = '__SERIAL__'
ORDER BY tested_at, item_code
