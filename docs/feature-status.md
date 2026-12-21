# 使う機能の状態（Preview / Beta の表記）

公式ドキュメント（docs.databricks.com、AWS）の各ページの冒頭の表記で確かめた。最初は 2026-12-17 に（メトリクスビューの行は 2026-12-18 に）確かめ、2026-12-20 にすべての行を確かめ直した。02〜05章を宣言的な書き方（ストリーミングテーブル・マテリアライズドビュー・AUTO CDC）に替えたとき（2026-12-20）、その行を足した。02章に SDP の紹介とメトリクスビューのメタデータを足したとき（2026-12-21）、表ごとのパイプライン・期待値・パイプラインの画面・メトリクスビューのメタデータの行を確かめ直し、足した。
ページの冒頭や機能の行に Preview・Beta の表記がないものは「表記なし」と書く（GA とみなせることが多いが、ページには書いていない）。ページに「generally available」と書いてあるものだけを GA と書く。
各章を作るとき、ハンズオンの前に、もう一度確かめる。

| 機能 | 状態 | 使う章 | 根拠 |
|---|---|---|---|
| Auto Loader（`cloudFiles`。`STREAM read_files` の裏で動く） | 表記なし（2026-12-20） | 02・03 | https://docs.databricks.com/aws/en/ingestion/cloud-object-storage/auto-loader/ |
| `read_files`（`schemaHints`、`_rescued_data`、Hive 形式のフォルダの列。CSV の `nullValue` などのオプション） | 表記なし（2026-12-20。ページの更新 2026-11-10。`nullValue` は CSV のオプションの一覧、2026-12-15） | 00・02・03 | https://docs.databricks.com/aws/en/sql/language-manual/functions/read_files 、https://docs.databricks.com/aws/en/spark/api-options |
| ストリーミングテーブル・マテリアライズドビュー（Databricks SQL とサーバーレスのノートブックで作る。表ごとにパイプラインが1つできる） | 表記なし（2026-12-21。`REORG` だけ Public Preview。ページの更新 2026-12-17）。「A pipeline is automatically created for each streaming table」「A serverless pipeline is automatically created for every standalone materialized view」。02章の7つの表は、表ごとに別の `pipeline_id` を持つ（`tables get` で確かめた。A4 のパイプラインの表は7つとも同じ `pipeline_id`）。このパイプラインは、ふつうのパイプラインの一覧には出ない（定期の更新をかけたものは、**ジョブとパイプライン** の **System Managed** のタブに出る。このタブは Beta） | 02・03・A4・A5 | https://docs.databricks.com/aws/en/ldp/dbsql/streaming 、https://docs.databricks.com/aws/en/ldp/dbsql/materialized 、https://docs.databricks.com/aws/en/ldp/concepts/streaming-tables |
| マテリアライズドビューの `CLUSTER BY`（liquid clustering） | 表記なし（2026-12-20。ページの更新 2026-12-04） | 02・05 | https://docs.databricks.com/aws/en/sql/language-manual/sql-ref-syntax-ddl-create-materialized-view |
| `CREATE STREAMING TABLE ... FLOW AUTO CDC`（SQL の AUTO CDC） | 表記なし（2026-12-20。`FROM SNAPSHOT` だけ Beta。ページの更新 2026-12-04・2026-12-16） | 02・A4 | https://docs.databricks.com/aws/en/sql/language-manual/sql-ref-syntax-ddl-create-streaming-table 、https://docs.databricks.com/aws/en/ldp/cdc |
| 期待値（`CONSTRAINT ... EXPECT`） | 表記なし（2026-12-21。ページの更新 2026-12-04）。動きは3つ：`EXPECT`（合わない行も書く。件数を記録）、`ON VIOLATION DROP ROW`（合わない行を落とす）、`ON VIOLATION FAIL UPDATE`（更新を止める。件数は記録しない）。パイプラインの画面の **テーブル** のタブの **エクスペクテーション** の列で件数を見る。パイプラインの外で作った表の期待値の結果は、パイプラインの画面に出ない（イベントログで見る） | 02・A4 | https://docs.databricks.com/aws/en/ldp/expectations |
| `COPY INTO` | 表記なし（2026-12-20） | 付録 A4（ほかの書き方） | https://docs.databricks.com/aws/en/ingestion/cloud-object-storage/copy-into/ |
| `MERGE INTO` | 表記なし（2026-12-20） | 付録 A4（ほかの書き方） | https://docs.databricks.com/aws/en/sql/language-manual/delta-merge-into |
| `ai_parse_document` | 表記なし（2026-12-20） | 03・付録 A5 | https://docs.databricks.com/aws/en/sql/language-manual/functions/ai_parse_document |
| `ai_query` | 表記なし（2026-12-20） | 03・付録 A5 | https://docs.databricks.com/aws/en/sql/language-manual/functions/ai_query |
| Lakeflow Jobs のスケジュール | 表記なし（2026-12-20） | 04 | https://docs.databricks.com/aws/en/jobs/scheduled |
| Lakeflow Jobs のファイル到着のトリガー | 表記なし（2026-12-20） | 04（紹介） | https://docs.databricks.com/aws/en/jobs/file-arrival-triggers |
| **Lakehouse//RT（Lakehouse Real-Time）** | **Public Preview**。ワークスペースの **プレビュー** の **Lakehouse RT** で有効にする。東京（`ap-northeast-1`）で使える。読み取り（`SELECT`）だけ。マネージドの表、マテリアライズドビュー・ストリーミングテーブル、メトリクスビューを読める（ページの更新 2026-12-15） | 05 | https://docs.databricks.com/aws/en/compute/sql-warehouse/real-time |
| Lakehouse//RT のリージョン | 東京は対応（表の「Lakehouse Real-Time (Public Preview)」の列） | 05 | https://docs.databricks.com/aws/en/resources/feature-region-support |
| Lakehouse//RT でアプリ・エージェントから引く | Public Preview | 05 | https://docs.databricks.com/aws/en/compute/sql-warehouse/real-time-applications |
| Lakehouse//RT で AI/BI ダッシュボード | Public Preview | 05（紹介）・07 | https://docs.databricks.com/aws/en/compute/sql-warehouse/real-time-dashboards |
| Lakehouse//RT で Lakebase の表を読む | Beta | （参考） | https://docs.databricks.com/aws/en/oltp/projects/query-lakehouse-rt |
| Lakehouse//RT で UC の Python UDF | Beta（一部のリージョン） | （使わない） | https://docs.databricks.com/aws/en/compute/sql-warehouse/real-time-python-udfs |
| Statement Execution API | 表記なし（2026-12-20。v2 は Lakehouse//RT 向け） | 05 | https://docs.databricks.com/aws/en/dev-tools/sql-execution-tutorial |
| liquid clustering | GA（ページに「generally available」と記載。2026-12-20） | 02（Gold の MV）・05 | https://docs.databricks.com/aws/en/tables/clustering |
| 表のプロパティ `delta.targetFileSize`（ファイルの大きさの目安） | 表記なし（2026-12-21。ページの更新 2026-12-15） | 02（Gold の MV）・05 | https://docs.databricks.com/aws/en/delta/tune-file-size |
| `REFRESH MATERIALIZED VIEW … FULL`（全件を作り直す） | 表記なし（2026-12-21。ページの更新 2026-12-16）。2026-12-21 に試し用のスキーマで確かめた：多くの行が変わる増分の更新（ROW_BASED）のあとは、Gold のファイルが製造番号の順に並ばず、Lakehouse//RT の読み飛ばしが効かない（予測的最適化の OPTIMIZE のあとも同じ）。`FULL` で作り直すと並び直る。翌日分を足す更新（APPEND_ONLY）や少しの更新では起きない | 05（注） | https://docs.databricks.com/aws/en/sql/language-manual/sql-ref-syntax-ddl-refresh-full 、https://docs.databricks.com/aws/en/optimizations/incremental-refresh |
| `OPTIMIZE ... EXTENDED`（キーを選ぶ） | Beta | （使わない） | https://docs.databricks.com/aws/en/tables/operations/optimize-extended |
| メトリクスビュー（YAML の定義、`fields`・`measures`、`MEASURE()` での照会） | 表記なし（2026-12-20。ページの更新 2026-11-24。YAML の書き方のページは 2026-12-08） | 02・04・05・06・07 | https://docs.databricks.com/aws/en/uc-semantics/metric-views/ 、https://docs.databricks.com/aws/en/metric-views/data-modeling/syntax |
| メトリクスビューのメタデータ（`comment`、`display_name`、`synonyms`、`format`） | 表記なし（2026-12-21。ページの更新 2026-10-09）。YAML 1.1 と Databricks Runtime 17.3 以上。`display_name` は 255 文字まで、`synonyms` は1項目に 10 個まで（1つ 255 文字まで）。`format` の種類は number・currency・percentage・byte・date・date_time。言い換えは Genie Agent に自動で取り込まれる。`display_name` と `format` は AI/BI ダッシュボードのデータセットに使われる。YAML 1.1 では `#` のコメントは保存のときに消える | 02・06・07 | https://docs.databricks.com/aws/en/metric-views/data-modeling/semantic-metadata 、https://docs.databricks.com/aws/en/metric-views/data-modeling/syntax |
| メトリクスビューの照会のときの結合 | Beta（使わない） | — | https://docs.databricks.com/aws/en/uc-semantics/metric-views/user-joins |
| メトリクスビューどうしの関係（relationships） | Beta（使わない） | — | https://docs.databricks.com/aws/en/uc-semantics/metric-views/relationships |
| Genie App Builder | **Beta** | 07 | https://docs.databricks.com/aws/en/dev-tools/databricks-apps/genie-app-builder |
| AI/BI ダッシュボード | 表記なし（2026-12-20） | 07（代わり） | https://docs.databricks.com/aws/en/ai-bi/ |
| Genie Agents | 表記なし（2026-12-20） | 06・付録 A5 | https://docs.databricks.com/aws/en/genie-agents/ |
| Genie Agents の API（Agent mode・Chat mode） | 表記なし（2026-12-20） | 06 | https://docs.databricks.com/aws/en/genie-agents/conversation-api |
| Genie Agent のボリュームのファイルの分析 | 表記なし（2026-12-20）。東京は、アカウントの管理者が cross-Geo processing を有効にする必要がある | 06・付録 A5 | https://docs.databricks.com/aws/en/genie-agents/volumes |
| Lakehouse Federation（PostgreSQL） | 表記なし（2026-12-20） | 付録 A1 | https://docs.databricks.com/aws/en/query-federation/postgresql |
| Lakeflow Connect：SQL Server | 表記なし（2026-12-20） | 01・付録 A1 | https://docs.databricks.com/aws/en/ingestion/lakeflow-connect/sql-server-overview |
| Zerobus Ingest | 表記なし（2026-12-20） | 付録 A2 | https://docs.databricks.com/aws/en/ingestion/zerobus-overview |
| Python Data Source | 表記なし（2026-12-20） | 付録 A3（01章からは外した） | https://docs.databricks.com/aws/en/pyspark/datasources |
| Lakeflow Spark Declarative Pipelines（SQL のソースのファイル、パイプラインの設定 `${...}`） | 表記なし（2026-12-21。ページの更新 2026-10-22）。パイプラインは表の依存を調べ、順番と並列を自動で決める（concepts のページ、2026-11-13）。ジョブの **パイプライン** のタスクにして、ジョブのスケジュールやトリガーで動かす（2026-11-13） | 02（紹介）・付録 A4 | https://docs.databricks.com/aws/en/ldp/ 、https://docs.databricks.com/aws/en/ldp/concepts 、https://docs.databricks.com/aws/en/ldp/workflows |
| パイプラインの画面のグラフ（表のつながり。表を選ぶと、下に件数とデータの品質） | 表記なし（2026-12-21。ページの更新 2026-12-17。同じページの streaming observability と Unified Runs List は Public Preview。どちらも使わない） | 02（画像）・付録 A4 | https://docs.databricks.com/aws/en/ldp/monitoring-ui |
| Declarative Automation Bundles | 表記なし（2026-12-20） | 04（紹介） | https://docs.databricks.com/aws/en/dev-tools/bundles/ |

## 01章の図に載せた取り込みの機能

01章の表（`docs/diagrams/01_sources.html`）に載せたもの。上の表にあるものは除く。2026-12-20 に確かめた。図には状態を書かない。

| 機能 | 状態 | 図の区分 | 根拠 |
|---|---|---|---|
| データの取り込みの概要（種類の分け方：DB・SaaS・ファイル・ストリーミング・クエリーベース・直接の書き込み、取り込みの代わりの Federation と OpenSharing） | — | 01 | https://docs.databricks.com/aws/en/ingestion/overview |
| Lakeflow Connect：MySQL | 表記なし | B | https://docs.databricks.com/aws/en/ingestion/lakeflow-connect/mysql-source-setup |
| Lakeflow Connect：PostgreSQL | **Public Preview**（アカウントのチームに申し込む） | B | https://docs.databricks.com/aws/en/ingestion/lakeflow-connect/postgresql-source-setup |
| Lakeflow Connect：Oracle（integrated CDC） | **Beta** | B | https://docs.databricks.com/aws/en/ingestion/lakeflow-connect/oracle-integrated-overview |
| Lakeflow Connect：クエリーベースのコネクター | 表記なし（物理削除の追跡は Beta） | B | https://docs.databricks.com/aws/en/ingestion/lakeflow-connect/query-based-overview |
| Lakeflow Connect：Salesforce | 表記なし | B | https://docs.databricks.com/aws/en/ingestion/lakeflow-connect/salesforce |
| Lakeflow Connect：ServiceNow | 表記なし | B | https://docs.databricks.com/aws/en/ingestion/lakeflow-connect/servicenow-overview |
| Lakeflow Connect：Workday Reports | 表記なし | B | https://docs.databricks.com/aws/en/ingestion/lakeflow-connect/workday-reports |
| Lakeflow Connect：Google Analytics | 表記なし | B | https://docs.databricks.com/aws/en/ingestion/lakeflow-connect/google-analytics |
| Lakeflow Connect のファイル・ストリーミングの分け方（マネージドのコネクターと、SQL・Spark の API） | — | B | https://docs.databricks.com/aws/en/ingestion/lakeflow-connect/file-connectors-overview 、https://docs.databricks.com/aws/en/ingestion/lakeflow-connect/streaming-overview |
| Lakeflow Connect：SharePoint（マネージド） | 表記なし | B | https://docs.databricks.com/aws/en/ingestion/lakeflow-connect/sharepoint |
| Lakeflow Connect：Google Drive（マネージド） | 表記なし | B | https://docs.databricks.com/aws/en/ingestion/lakeflow-connect/google-drive |
| Lakeflow Connect：OneDrive（マネージド） | **Beta** | B | https://docs.databricks.com/aws/en/ingestion/lakeflow-connect/onedrive |
| SFTP から取り込む（標準のコネクター） | 表記なし | B | https://docs.databricks.com/aws/en/ingestion/sftp |
| SharePoint・Google Drive から Auto Loader・`read_files` で読む（標準のコネクター） | 表記なし | B | https://docs.databricks.com/aws/en/ingestion/sharepoint 、https://docs.databricks.com/aws/en/ingestion/google-drive |
| Lakeflow Connect：Kafka | **Beta**（ワークスペースの **プレビュー** で **Lakeflow Connect for Kafka** を有効にする） | B | https://docs.databricks.com/aws/en/ingestion/lakeflow-connect/kafka |
| Lakeflow Connect：RabbitMQ | **Beta** | B | https://docs.databricks.com/aws/en/ingestion/lakeflow-connect/rabbitmq |
| カスタムコネクター | **Beta** | B | https://docs.databricks.com/aws/en/ingestion/custom-connectors |
| コミュニティのコネクター | **Beta** | B | https://docs.databricks.com/aws/en/ingestion/community-connectors |
| Structured Streaming：Kafka | 表記なし | B | https://docs.databricks.com/aws/en/connect/streaming/kafka/ |
| Structured Streaming：Kinesis | 表記なし | B | https://docs.databricks.com/aws/en/connect/streaming/kinesis |
| Zerobus Ingest：MQTT | GA（ページに「generally available」と記載。ワークスペースによっては **プレビュー** で有効にする） | C | https://docs.databricks.com/aws/en/ingestion/zerobus-mqtt |
| Zerobus Ingest：Kafka 互換の API | 表記なし | C | https://docs.databricks.com/aws/en/ingestion/zerobus-kafka |
| ファイルのアップロード | 表記なし | C | https://docs.databricks.com/aws/en/ingestion/create-or-modify-table |
| ボリューム（外部ボリューム） | 表記なし | A | https://docs.databricks.com/aws/en/volumes/ |
| Lakehouse Federation：SQL Server・MySQL・Oracle・Teradata | 表記なし | A | https://docs.databricks.com/aws/en/query-federation/sql-server 、https://docs.databricks.com/aws/en/query-federation/mysql 、https://docs.databricks.com/aws/en/query-federation/oracle 、https://docs.databricks.com/aws/en/query-federation/teradata |
| Lakehouse Federation：Snowflake・Amazon Redshift・BigQuery | 表記なし | A | https://docs.databricks.com/aws/en/query-federation/snowflake 、https://docs.databricks.com/aws/en/query-federation/redshift 、https://docs.databricks.com/aws/en/query-federation/bigquery |
| Lakehouse Federation：Salesforce Data 360 | 表記なし | A | https://docs.databricks.com/aws/en/query-federation/salesforce-data-cloud |
| Lakehouse Federation：Workday Data Connect（カタログのフェデレーション） | **Beta**（ワークスペースの **プレビュー** で **Workday Data Connect Connector** を有効にする） | A | https://docs.databricks.com/aws/en/query-federation/workday-data-connect |
| OpenSharing（旧 Delta Sharing）。共有できるのは Delta の表、マネージド Iceberg の表、ボリューム、モデルなど（表に置くのはストレージの行） | 表記なし（メールでの共有などは Beta） | A | https://docs.databricks.com/aws/en/opensharing/ |
