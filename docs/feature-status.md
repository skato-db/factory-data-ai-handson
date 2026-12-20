# 使う機能の状態（GA / Preview / Beta）

2026-12-17 に（メトリクスビューの行は 2026-12-18 に）、公式ドキュメント（docs.databricks.com、AWS）の各ページの冒頭の表記で確かめた。
ページの冒頭に Preview・Beta の表記がないものを GA とした。各章を作るとき、ハンズオンの前に、もう一度確かめる。

| 機能 | 状態 | 使う章 | 根拠 |
|---|---|---|---|
| Auto Loader（`cloudFiles`） | GA | 02 | https://docs.databricks.com/aws/en/ingestion/cloud-object-storage/auto-loader/ |
| `read_files` | GA | 02 | https://docs.databricks.com/aws/en/sql/language-manual/functions/read_files |
| ストリーミングテーブル・マテリアライズドビュー | GA | 02・05 | https://docs.databricks.com/aws/en/ldp/concepts/streaming-tables |
| `try_cast` | GA | 02 | https://docs.databricks.com/aws/en/sql/language-manual/functions/try_cast |
| `COPY INTO` | GA | 02・04 | https://docs.databricks.com/aws/en/ingestion/cloud-object-storage/copy-into/ |
| `MERGE INTO` | GA | 02・04 | https://docs.databricks.com/aws/en/sql/language-manual/delta-merge-into |
| `AUTO CDC`（Python の `create_auto_cdc_flow`） | GA | 付録 A4 | https://docs.databricks.com/aws/en/ldp/cdc |
| `ai_parse_document` | GA | 03・付録 A5 | https://docs.databricks.com/aws/en/sql/language-manual/functions/ai_parse_document |
| `ai_query` | GA | 03 | https://docs.databricks.com/aws/en/sql/language-manual/functions/ai_query |
| `ai_extract` | GA | 03 | https://docs.databricks.com/aws/en/sql/language-manual/functions/ai_extract |
| Lakeflow Jobs のスケジュール | GA | 04 | https://docs.databricks.com/aws/en/jobs/scheduled |
| Lakeflow Jobs のファイル到着のトリガー | GA | 04（紹介） | https://docs.databricks.com/aws/en/jobs/file-arrival-triggers |
| **Lakehouse//RT（Lakehouse Real-Time）** | **Public Preview**。ワークスペースの **プレビュー** の **Lakehouse RT** で有効にする。東京（`ap-northeast-1`）で使える。読み取り（`SELECT`）だけ | 05 | https://docs.databricks.com/aws/en/compute/sql-warehouse/real-time |
| Lakehouse//RT のリージョン | 東京は対応（表の「Lakehouse Real-Time (Public Preview)」の列） | 05 | https://docs.databricks.com/aws/en/resources/feature-region-support |
| Lakehouse//RT でアプリ・エージェントから引く | Public Preview | 05 | https://docs.databricks.com/aws/en/compute/sql-warehouse/real-time-applications |
| Lakehouse//RT で AI/BI ダッシュボード | Public Preview | 05（任意）・06 | https://docs.databricks.com/aws/en/compute/sql-warehouse/real-time-dashboards |
| Lakehouse//RT で Lakebase の表を読む | Beta | （参考） | https://docs.databricks.com/aws/en/oltp/projects/query-lakehouse-rt |
| Lakehouse//RT で UC の Python UDF | Beta（一部のリージョン） | （使わない） | https://docs.databricks.com/aws/en/compute/sql-warehouse/real-time-python-udfs |
| Statement Execution API | GA（v2 は Lakehouse//RT 向け。状態は05章を作るときに確かめる） | 05 | https://docs.databricks.com/aws/en/dev-tools/sql-execution-tutorial |
| liquid clustering | GA | 02（`rt_unit_inspection`）・05 | https://docs.databricks.com/aws/en/tables/clustering |
| 自動の liquid clustering（`CLUSTER BY AUTO`） | GA | 05（紹介） | https://docs.databricks.com/aws/en/tables/automatic-liquid-clustering |
| 予測的最適化（predictive optimization） | GA | 05（紹介） | https://docs.databricks.com/aws/en/optimizations/predictive-optimization |
| `OPTIMIZE ... EXTENDED`（キーを選ぶ） | Beta | （使わない） | https://docs.databricks.com/aws/en/tables/operations/optimize-extended |
| メトリクスビュー（YAML の定義、`MEASURE()` での照会） | GA（2026-12-18 に確認。ページの冒頭に Preview・Beta の表記なし） | 02・05・06・07 | https://docs.databricks.com/aws/en/uc-semantics/metric-views/ |
| メトリクスビューの照会のときの結合 | Beta（使わない） | — | https://docs.databricks.com/aws/en/uc-semantics/metric-views/user-joins |
| メトリクスビューどうしの関係（relationships） | Beta（使わない） | — | https://docs.databricks.com/aws/en/uc-semantics/metric-views/relationships |
| Genie App Builder | **Beta** | 06 | https://docs.databricks.com/aws/en/dev-tools/databricks-apps/genie-app-builder |
| AI/BI ダッシュボード | GA | 06（代わり） | https://docs.databricks.com/aws/en/ai-bi/ |
| Genie Agents | GA | 07・付録 A5 | https://docs.databricks.com/aws/en/genie-agents/ |
| Genie Agents の API（Agent mode・Chat mode） | GA | 07 | https://docs.databricks.com/aws/en/genie-agents/conversation-api |
| Genie Agent のボリュームのファイルの分析 | GA。東京は、アカウントの管理者が cross-Geo processing を有効にする必要がある | 07・付録 A5 | https://docs.databricks.com/aws/en/genie-agents/volumes |
| Lakehouse Federation（PostgreSQL） | GA | 付録 A1 | https://docs.databricks.com/aws/en/query-federation/postgresql |
| Lakeflow Connect：SQL Server | GA | 01・付録 A1 | https://docs.databricks.com/aws/en/ingestion/lakeflow-connect/sql-server-overview |
| Zerobus Ingest | GA | 付録 A2 | https://docs.databricks.com/aws/en/ingestion/zerobus-overview |
| Python Data Source | GA | 付録 A3 | https://docs.databricks.com/aws/en/pyspark/datasources |
| Lakeflow Spark Declarative Pipelines（Python の API、一時的なビュー、期待値を含む） | GA | 付録 A4 | https://docs.databricks.com/aws/en/ldp/ |
| Declarative Automation Bundles | GA | 04（紹介） | https://docs.databricks.com/aws/en/dev-tools/bundles/ |
