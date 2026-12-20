# 計画：章の構成と、使う機能

この教材は計画の段階です。リポジトリの決まり、合成データの雛形、実データを入れないための仕組みはできていますが、各章のノートブックはまだ目次だけです。

## 方針

- 骨格は車両データ版（[vehicle-data-ai-handson](https://github.com/skato-db/vehicle-data-ai-handson)）と同じにする：`00_setup` で設定を入れ、受講者ごとのスキーマ・ボリューム・ジョブ・Genie Agent・ダッシュボードはノートブックが冪等に作り、`99_cleanup` で消す。共有のもの（カタログ、外部ロケーション、Lakehouse//RT のウェアハウス）は管理者が用意する。AWS 前提。
- 題材は架空の駆動ユニット DU シリーズ（`DU-100`・`DU-110`・`DU-120S`・`DU-130H`）を作る、架空の工場（`P01`〜）とライン（`L01`〜。既定は4本）。題材は製造設備（PLC など）のデータではなく、製品そのものと、その検査機（テスタ）が出すデータ。工程はサブユニット検査（`sub`）、組立検査（`asm`）、完成検査（`eol`）、出荷検査（`out`）。表はヘッダー・明細・検査項目マスタ・品目マスタの4本にし、検査の種類は列で区別する（[data-design.md](data-design.md)）。
- データは、工場の検査システムが毎日出す CSV と同じ形の合成データ。テーブル・列・値はすべて架空の名前で、元の名前をリポジトリに書かない（[README](../README.md) の「実データを入れないための仕組み」）。
- 合成データはリポジトリにコミットしない。`00_setup` が `src/factory_handson/synth.py` で CSV か Parquet のファイルを作り、受講者のボリュームに書く。表には直接書かず、02章でそのファイルを COPY INTO で増分に取り込む（Auto Loader 版は付録 A4）。規模は `s`（約10 MB）から `tb`（CSV で約1 TB）まで選べ、`m` 以上は Spark で並列に作る（車両版は `data/seed` をコミットしてコピーしていた。ここが一番大きな違い）。
- 文書（検査規格書・検査機の校正記録・不具合報告書の PDF）は合成したものをコミットしてよい。置き場所は `docs/pdf/<種類>/<名前>.pdf`（種類は `spec`・`calibration`・`defect`。ノートブックは `handson.DOCS_DIR` から読む）。`00_setup` がボリュームにコピーする。

## 章の対応表

状態は公式ドキュメント（AWS 版）の各ページの冒頭の表記で確かめた（[feature-status.md](feature-status.md)）。冒頭や機能の行に Preview・Beta の表記がないものは「表記なし」と書く（2026-12-20 に確かめ直した。ページに「generally available」と書いてある liquid clustering だけ GA）。

| 車両版の章 | この版の章 | 変える点 | 使う機能（状態） |
|---|---|---|---|
| 00 `00_setup` | 00 `00_setup` | 走行データのコピーをやめ、合成データを作って書く。入力欄に `rt_warehouse_id`、`data_size`（規模）、`data_format`（CSV か Parquet）を足す。同じ設定で作ったデータがあれば作り直さない（作り直すと、COPY INTO が新しいファイルとして読み直すため） | Unity Catalog のボリューム（表記なし） |
| 01 `01_extraction_overview` | 01 `01_ingestion_overview`（名前を替えた） | 方式を、データの置き場（DB・DWH、ストレージ、SaaS、ストリームの基盤、発生元のアプリ・機器）と2つの軸の3区分（A：その場で読む、B：取り込む、C：発生元から送る）で整理する。B は Lakeflow Connect（DB・ファイル・SaaS・ストリーミング）として書く。OpenSharing はストレージの行に置く。例は業種によらない一般のものにし、題材とのつながりは章の最後に書く | （読むだけ）Lakeflow Connect の SQL Server（表記なし）など |
| 02 `02_autoloader_medallion` | 02 `02_ingest_medallion`（名前を替えた。中身は COPY INTO と MERGE） | 1日1ファイルの走行サマリー → ヘッダー・明細・検査項目マスタ・品目マスタ（4本）。1つの書き方で全部の表を取り込む。Silver で、元のシステムの出力の癖を直す（再検査の行、数値でない測定値、`NULL` の文字列）。Gold は、全工程を「製造番号 × 検査項目 × 検査日時」で1表にまとめた `gold_inspection_item`（初回と再検査の値・判定、再検査の回数、規格の上下限、品目マスタの機種・仕向け）。推移図はこの表だけを読み、直行率・NG 率・Cpk は、この表の上のメトリクスビュー2つ（台の粒度・明細の粒度）で定義する。本編は SQL だけで、ふつうの表（Delta の managed table）で作る：Bronze は `COPY INTO`、Silver は `MERGE INTO`（Bronze に新しく入った行にその場で型を付け、キーごとに `updated_at` が一番新しい行を残す）、マスタ・Gold・05章で引く `rt_unit_inspection`（`CLUSTER BY (unit_serial)`）は `CREATE OR REPLACE TABLE ... AS SELECT`。SQL は `notebooks/sql/` の4つのファイルで、04章のジョブも同じファイルを流す。期待値の代わりに、数値でない測定値などを数える SQL を置く。メトリクスビューはノートブックで作る。同じ処理を Lakeflow Spark Declarative Pipelines（Python）で書いたものは付録 A4 | `COPY INTO`（表記なし）、`MERGE INTO`（表記なし）、`try_cast`（表記なし）、liquid clustering（GA、ページに記載）、メトリクスビュー（表記なし） |
| 03 `03_spec_docs_ai` | 03 `03_docs_ai` | 仕様書 → 検査規格書・検査機の校正記録・不具合報告書。本文と要約は1つの表 `inspection_docs` にする。規格値（上下限）を抜き出し、マスタと一致するかを確かめる | `ai_parse_document`（表記なし）、`ai_query`（表記なし）、`ai_extract`（表記なし） |
| 04 `04_jobs_schedule` | 04 `04_jobs_schedule` | 翌日分の CSV を置いて増分を流す。ジョブのタスクは、02章の SQL のファイル4つ（SQL のタスク、Bronze → Silver → Gold → RT 専用の表の順）と03章のノートブック。翌日分から NG が増え始める仕込みを、ここで見せる | Lakeflow Jobs のスケジュール（表記なし）、ファイル到着のトリガー（表記なし、紹介だけ） |
| 05 `05_mdf4_impulse` | **05 `05_lakehouse_rt`（新しい章）** | MDF4 と impulse は外す（走行データ固有）。代わりに Lakehouse//RT で、製造番号やラインで絞った `SELECT` を1秒未満で返す。表は作らず、02章で作った `rt_unit_inspection` と明細の粒度のメトリクスビューを、RT とサーバーレスで引いて比べる | **Lakehouse//RT（Public Preview）**、Statement Execution API（表記なし）、liquid clustering（GA、ページに記載）、`system.query.history` |
| 06 `06_app_builder` | 06 `06_app_builder` | 走行の振り返り → 品質の振り返り。概要（台の粒度のメトリクスビュー）、パレートと累積の割合・テスタの比較（明細の粒度のメトリクスビュー、分布は Gold）、製造番号で探す（RT で `rt_unit_inspection`）、機種・仕向けの絞り込み（品目マスタ）、Genie に質問 | Genie App Builder（**Beta**）、AI/BI ダッシュボード（表記なし、代わり） |
| 07 `07_genie_agent` | 07 `07_genie_agent` | 表と文書を工場向けにする。メトリクスビュー2つ・Gold・品目マスタ・文書の表を付ける。「L02 の NG が増えた理由」を、データ（テスタごとの比較）と検査機の校正記録・不具合報告書からたどる | Genie Agents（表記なし）、ボリュームのファイルの分析（表記なし。東京は cross-Geo processing が要る） |
| 08 `08_rag_next` | 08 `08_rag_next` | 案内先の題材を、作業標準書・不具合報告書の検索にする | （案内だけ） |
| 99 `99_cleanup` | 99 `99_cleanup` | 消すものの名前を変える | — |
| 付録 A1 | 付録 A1 | 外部の DB → MES の DB（SQL Server・PostgreSQL） | Lakehouse Federation（表記なし）、Lakeflow Connect の SQL Server（表記なし） |
| 付録 A2 | 付録 A2 | 走行テレメトリ → 検査機の PC からの直接送信 | Zerobus Ingest（表記なし） |
| 付録 A3 | 付録 A3 | 架空の台上試験機 → 架空の検査装置の API | Python Data Source（表記なし） |
| 付録 A4 | 付録 A4 `A4_sdp_pipeline` | 02章と同じ表を、Lakeflow Spark Declarative Pipelines の Python（Auto Loader、AUTO CDC、マテリアライズドビュー、期待値）で作る。スキーマは本編と分ける（`<スキーマ>_sdp`）。本編との違い（増分と順序をパイプラインが受け持つ、表のつながりの図、期待値）を短く書く | Lakeflow Spark Declarative Pipelines（表記なし） |
| 付録 A5 | 付録 A5 `A5_engineering_docs` | 工作図（組立図・部品図）、QC工程表、工程 FMEA の PDF を文書の表に入れる。図面の表題欄・寸法・注記を `ai_parse_document` で読めるかを確かめる。隙間の上限を文書ごとに比べ（図面 改D と規格書は 0.340、QC工程表とマスタは 0.350）、FMEA の AP が H の行と検査データを結ぶ。07章の Genie Agent で、図面・工程・故障モード・検査データ・不具合報告をまたいで答える | `ai_parse_document`（表記なし）、`ai_query`（表記なし）、Genie Agents（表記なし） |

心拍などの走行データ固有のもの、MDF4 の生成（`mdf4.py`）と読み込み（impulse）は持ってこない。

## Lakehouse//RT の章（05）

### どこに入れるか

05章（車両版で MDF4 を扱っていた位置）に入れる。理由は次の2つ。

- 02〜04章で Gold・Silver の表ができたあとでないと、引く表がない。
- 06章のアプリ、07章の Genie Agent より前に置くと、「同じ表を、用途に合ったコンピュートで引く」という対比ができる。06章のアプリは Lakehouse//RT を使えるかもしれないが、07章の Genie Agent は使えない（下の「できないこと」）。

### 公式ドキュメントで確かめたこと

- 状態は **Public Preview**（Beta ではない）。ワークスペースの管理者が **プレビュー** の **Lakehouse RT** で有効にする。開発中で、性能とできることは変わりうる。[Lakehouse Real-Time](https://docs.databricks.com/aws/en/compute/sql-warehouse/real-time)
- 東京（`ap-northeast-1`）で使える。[機能のリージョン対応](https://docs.databricks.com/aws/en/resources/feature-region-support)
- サーバーレスの SQL ウェアハウスの種類の1つで、できるのは読み取り（`SELECT`）だけ。`INSERT`・`MERGE`・CTAS・`CREATE`・`GRANT`・`OPTIMIZE` などはできない。ANSI モードだけ。
- 読めるもの：Unity Catalog のマネージドテーブル（Delta・Iceberg）、マテリアライズドビュー、ストリーミングテーブル、メトリクスビュー、システムテーブル。Lakebase のカタログの表は Beta（[Query Lakebase tables with Lakehouse//RT](https://docs.databricks.com/aws/en/oltp/projects/query-lakehouse-rt)）。
- 読めないもの：外部テーブル、Unity Catalog の既定のストレージ（default storage）の表、Federation の表（Lakebase を除く）、一時テーブル、CSV などのファイル。
- 使えないもの：Genie（Genie Agents を含む）、ジョブのタスク、AI 関数、XML 関数。
- つなぎ方：Statement Execution API だけ（Thrift は不可）。v2 は Lakehouse//RT 向けに速い。Python の SQL Connector は 4.9.0 以上を `kernel` 付きで入れる。OAuth で認証すると速い（PAT でも動くが遅い）。[Build applications and agents on Lakehouse Real-Time](https://docs.databricks.com/aws/en/compute/sql-warehouse/real-time-applications)
- 使える画面：SQL エディタ、SQL のノートブック、AI/BI ダッシュボード、カタログエクスプローラー、アラート。[Build AI/BI dashboards on Lakehouse Real-Time](https://docs.databricks.com/aws/en/compute/sql-warehouse/real-time-dashboards)
- ガードレール：実行は2分まで（文の既定のタイムアウトは1分）、刈り込み後のファイルは 10,000 本まで、など。
- 最新の書き込みが数秒遅れて見えることがある。

### 章の流れ

1. 引く表：02章で、RT 専用の表 `rt_unit_inspection` を `CREATE OR REPLACE TABLE ... CLUSTER BY (unit_serial) AS SELECT` で作る（05章では表を作らない。データの並べ方の説明は、この1行と「02章の側で、引く列の順に並べてある」の注にとどめる）。
2. Lakehouse//RT で引く：Statement Execution API に、パラメーター付きの `SELECT` を送る（「この製造番号の全工程の結果」を `rt_unit_inspection` から、「このラインの、この日の、テスタごとの NG 率」を明細の粒度のメトリクスビューから）。
   - サーバーレスの Python のノートブックから、REST（`/api/2.0/sql/statements`）で送る。Lakehouse//RT はジョブのタスクにも、Python のノートブックのコンピュートにもできないが、ノートブックから API で呼ぶことはできる。
   - Lakehouse//RT は結果を返し終えた文の状態を `SUCCEEDED` ではなく `CLOSED` で返し、形式を指定しないと結果を Arrow で返す。`format` に `JSON_ARRAY` を指定する。
3. 速さを比べる：同じ照会を、サーバーレスの SQL ウェアハウスと Lakehouse//RT で20回ずつ流し、`system.query.history` で p50・p90 を比べる。クエリータグで絞る。値を毎回変えて、結果のキャッシュを使わない。
4. できないことを試す：`ai_query` を入れたクエリーや `CREATE TABLE` を流し、エラー（`UNSUPPORTED_FEATURE`）を確かめる。
5. （任意）同じクエリーで AI/BI ダッシュボードを作り、Lakehouse//RT で動かす。

### 管理者の準備（次の段階で `docs/admin-setup.md` に書く）

- ワークスペースの **プレビュー** で **Lakehouse RT** を有効にする。
- 受講者全員で使う Lakehouse//RT のウェアハウスを1つ作り（小さいサイズ、自動停止は短く）、受講者のグループに **Can use** を付ける。ID を `rt_warehouse_id` として伝える。
- カタログに、管理されたストレージの場所（S3）を付ける。既定のストレージの表は Lakehouse//RT で読めないため。
- カタログで予測的最適化を有効にする（1. の運用の紹介）。
- `system.query.history` を受講者が読めるようにする（3. の比較）。読めないときは、ノートブックで測った時間だけで比べる。

## 進める順番

1. いま（この段階）：リポジトリの決まり、計画、データの設計、合成データの雛形、実データを入れないための仕組み。
2. 次の段階：オーナーに確かめてから、検証用のワークスペースとカタログを用意する（ワークスペースやクラウドには、まだ何も作っていない）。
3. 00・02章 → 05章（Lakehouse//RT）→ 03・04章 → 06・07章 → 付録、の順に作る。05章は Public Preview で変わりやすいので、早めに作って確かめる。
4. 各章を作るたびに、`dev/run_notebook_test.py` で上から流して確かめる。

## 決めていないこと

- 文書（PDF）の作り方。車両版のように HTML から PDF を作るか（plutoprint）。できた PDF はコミットする。
- 05章で、配置を整える前と後の差が、どの規模（`m`・`l`・`tb`）から見えるか。規模ごとに、作る時間と費用もあわせて測る。
- 06章のアプリから Lakehouse//RT のウェアハウスを使えるか（ドキュメントに書かれていない。検証が要る）。
- 05章で SDK（Statement Execution API v1）のほかに、Python の SQL Connector か v2 も見せるか（v2 の状態も、作るときに確かめる）。
