-- 雛形：05章のノートブックが、__ の値（自分のカタログ・スキーマ・表の名前の頭、日）を入れたものを 05_queries/mine/ に作ります。開くのは mine/ のファイルです。
-- 05章：ライン L02 の、ある日の、テスタごとの NG 率（メトリクスビュー）
SELECT tester_id, item_name, MEASURE(inspections) AS inspections, round(MEASURE(ng_rate) * 100, 2) AS ng_pct
FROM __CATALOG__.__SCHEMA__.__PREFIX__mv_inspection
WHERE inspection_type = 'eol' AND line_code = 'L02' AND day = DATE'__DAY__'
GROUP BY ALL
ORDER BY ng_pct DESC
