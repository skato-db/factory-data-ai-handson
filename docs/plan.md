# 計画：章の構成と、使う機能

章の構成と、使う機能の計画です。各章のノートブックはできています。2026-12-20 に、受講者（SQL や Python のデータ加工に明るくない人）に合わせて、02〜07章を宣言的な書き方と画面の操作を中心に作り直しました（下の「量の目安」）。

## 方針

- 骨格は車両データ版（[vehicle-data-ai-handson](https://github.com/skato-db/vehicle-data-ai-handson)）と同じにする：`00_setup` で設定を入れ、受講者ごとのスキーマ・ボリューム・ジョブ・Genie Agent・ダッシュボードはノートブックが冪等に作り、`99_cleanup` で消す。共有のもの（カタログ、外部ロケーション、Lakehouse//RT のウェアハウス）は管理者が用意する。AWS 前提。
- 題材は架空の駆動ユニット DU シリーズ（`DU-100`・`DU-110`・`DU-120S`・`DU-130H`）を作る、架空の工場（`P01`〜）とライン（`L01`〜。既定は4本）。題材は製造設備（PLC など）のデータではなく、製品そのものと、その検査機（テスタ）が出すデータ。工程はサブユニット検査（`sub`）、組立検査（`asm`）、完成検査（`eol`）、出荷検査（`out`）。表はヘッダー・明細・検査項目マスタ・品目マスタの4本にし、検査の種類は列で区別する（[data-design.md](data-design.md)）。
- データは、工場の検査システムが毎日出す CSV と同じ形の合成データ。テーブル・列・値はすべて架空の名前で、元の名前をリポジトリに書かない（[CONTRIBUTING.md](../CONTRIBUTING.md) の「実データを入れないための仕組み」）。
- 合成データはリポジトリにコミットしない。`00_setup` が `src/factory_handson/synth.py` で CSV か Parquet のファイルを作り、受講者のボリュームに書く。表には直接書かず、02章でそのファイルをストリーミングテーブル（`STREAM read_files`）で増分に取り込む。規模は `s`（約10 MB）から `tb`（CSV で約1 TB）まで選べ、`m` 以上は Spark で並列に作る（車両版は `data/seed` をコミットしてコピーしていた。ここが一番大きな違い）。
- 文書（検査規格書・検査機の校正記録・不具合報告書の PDF）は合成したものをコミットしてよい。置き場所は `docs/pdf/<種類>/<名前>.pdf`（種類は `spec`・`calibration`・`defect`。ノートブックは `handson.DOCS_DIR` から読む）。`00_setup` がボリュームにコピーする。

## 章の対応表

状態は公式ドキュメント（AWS 版）の各ページの冒頭の表記で確かめた（[feature-status.md](feature-status.md)）。冒頭や機能の行に Preview・Beta の表記がないものは「表記なし」と書く（2026-12-20 に確かめ直した。ページに「generally available」と書いてある liquid clustering だけ GA）。

| 車両版の章 | この版の章 | 変える点 | 使う機能（状態） |
|---|---|---|---|
| 00 `00_setup` | 00 `00_setup` | 走行データのコピーをやめ、合成データを作って書く。入力欄に `rt_warehouse_id`、`data_size`（規模）、`data_format`（CSV か Parquet）を足す。同じ設定で作ったデータがあれば作り直さない（作り直すと、COPY INTO が新しいファイルとして読み直すため） | Unity Catalog のボリューム（表記なし） |
| 01 `01_extraction_overview` | 01 `01_ingestion_overview`（名前を替えた） | 方式を、データの置き場（DB・DWH、ストレージ、SaaS、ストリームの基盤、発生元のアプリ・機器）と2つの軸の3区分（A：その場で読む、B：取り込む、C：発生元から送る）で整理する。B は Lakeflow Connect（DB・ファイル・SaaS・ストリーミング）として書く。OpenSharing はストレージの行に置く。例は業種によらない一般のものにし、題材とのつながりは章の最後に書く | （読むだけ）Lakeflow Connect の SQL Server（表記なし）など |
| 02 `02_autoloader_medallion` | 02 `02_ingest_medallion`（名前を替えた） | 1日1ファイルの走行サマリー → ヘッダー・明細・検査項目マスタ・品目マスタ（4本）。車両版と同じく、表を1つずつセルで宣言する（SQL は `sql("""...""")` で実行し、表とボリュームの名前は `{gold_inspection_item}` のように書いて、自分の名前に置き換える。スキーマを何人かで使うとき、名前の頭に短い名前を付けるため。`FLOW AUTO CDC FROM STREAM IDENTIFIER(...)` は動かず、メトリクスビューの YAML の中にも `IDENTIFIER()` は書けない）：Bronze は `STREAM read_files` のストリーミングテーブル（`nullValue => 'NULL'`、`schemaHints`。数値でない測定値は `_rescued_data` に残り、期待値で数える）、Silver は `FLOW AUTO CDC`（キーごとに `updated_at` が新しい行）、マスタ2本と Gold はマテリアライズドビュー（Gold は `CLUSTER BY (unit_serial)` と `delta.targetFileSize`（16 MB）。05章の RT もこの表を読む）。直行率・NG 率はメトリクスビュー1つ（`mv_inspection`、YAML をセルに書く。項目ごとに `display_name`・`comment`・`synonyms`・`format` を付け、使う理由を2〜3行で書く）。仕込みの問いは1つ（機種）。ストリーミングテーブルとマテリアライズドビューが何者かを、2文と図1枚で示す。終わりに、表ごとにパイプラインができることと、SDP のパイプラインにまとめると何ができるか（まとめて更新、期待値、動かすきっかけ）を Markdown で紹介し、付録 A4 に流す。`COPY INTO`・`MERGE` の書き方は付録 A4 | ストリーミングテーブル・マテリアライズドビュー（表記なし）、`FLOW AUTO CDC`（表記なし）、期待値（表記なし）、`read_files`（表記なし）、メトリクスビュー（表記なし） |
| 03 `03_spec_docs_ai` | 03 `03_docs_ai` | 仕様書 → 検査規格書・検査機の校正記録・不具合報告書。車両版と同じく、テキストの表 `inspection_docs_text` と要約の表 `inspection_docs` の2つ。規格値の抜き出しとマスタとの照合は付録 A5 | `ai_parse_document`（表記なし）、`ai_query`（表記なし） |
| 04 `04_jobs_schedule` | 04 `04_jobs_schedule` | 車両版と同じく、02章と03章のノートブックを2つのタスクにする（画面で作るのを主にし、コードは短く）。次の日の分を `dbutils.fs.cp` で置いて流し、NG が増え始める仕込みを、ここで見せる | Lakeflow Jobs のスケジュール（表記なし）、ファイル到着のトリガー（表記なし、紹介だけ） |
| 05 `05_mdf4_impulse` | **05 `05_lakehouse_rt`（新しい章）** | MDF4 と impulse は外す（走行データ固有）。代わりに Lakehouse//RT で、製造番号で絞った `SELECT` を1秒未満で返す。照会は `notebooks/05_queries/` の SQL のファイル（雛形）にし、ノートブックが自分のカタログ・スキーマと製造番号・日を入れたものを `05_queries/mine/`（Git の管理の外）に作る。受講者はそのファイルを SQL エディタで開き、ウェアハウスを替えて流し、時間を見比べる（SQL は書かない）。API の呼び出しは1つのセル。表は作らず、02章の Gold（MV、`CLUSTER BY (unit_serial)`、ファイルは 16 MB ほどに分ける）を読む | **Lakehouse//RT（Public Preview）**、Statement Execution API（表記なし）、liquid clustering（GA、ページに記載） |
| 06 `06_app_builder` | 07 `07_app_builder`（06章と入れ替えた） | 走行の振り返り → 品質の振り返り。概要・パレート・テスタの比較（メトリクスビュー `mv_inspection`、分布は Gold）、製造番号で探す（RT で Gold）、機種・仕向けの絞り込み、06章の Genie Agent に質問。代わりのダッシュボードは `notebooks/lib/dashboard.lvdash.json` を読んで作る | Genie App Builder（**Beta**）、AI/BI ダッシュボード（表記なし、代わり） |
| 07 `07_genie_agent` | 06 `06_genie_agent`（07章と入れ替えた。アプリのチャットが Agent の ID を使うため） | 表と文書を工場向けにする。メトリクスビュー・Gold・品目マスタ・文書の表と、文書のボリュームを付ける。画面で作るのを主にし、API で作るセルは定義をそのまま書く（指示は `notebooks/lib/genie_instructions.md`）。「L02 の NG が増えた理由」を、データと検査機の校正記録・不具合報告書からたどる | Genie Agents（表記なし）、ボリュームのファイルの分析（表記なし。東京は cross-Geo processing が要る） |
| 08 `08_rag_next` | 08 `08_rag_next` | 案内先の題材を、作業標準書・不具合報告書の検索にする | （案内だけ） |
| 99 `99_cleanup` | 99 `99_cleanup` | 消すものの名前を変える | — |
| 付録 A1 | 付録 A1 | 外部の DB → MES の DB（SQL Server・PostgreSQL） | Lakehouse Federation（表記なし）、Lakeflow Connect の SQL Server（表記なし） |
| 付録 A2 | 付録 A2 | 走行テレメトリ → 検査機の PC からの直接送信 | Zerobus Ingest（表記なし） |
| 付録 A3 | 付録 A3 | 架空の台上試験機 → 架空の検査装置の API | Python Data Source（表記なし） |
| 付録 A4 | 付録 A4 `A4_sdp_pipeline` | 02章の SQL を、1つの Lakeflow Spark Declarative Pipelines のパイプライン（SQL のファイル `appendix/sdp/inspection_pipeline.sql`）にまとめる。スキーマは本編と分ける（`<スキーマ>_sdp`。スキーマを何人かで使うときは、同じスキーマに `<短い名前>_sdp_` を頭に付けた名前で作る）。最後に「ほかの書き方」として、`COPY INTO`・`MERGE` で書いた Bronze・Silver を見せる | Lakeflow Spark Declarative Pipelines（表記なし）、`COPY INTO`・`MERGE INTO`（表記なし） |
| 付録 A5 | 付録 A5 `A5_engineering_docs` | 工作図（組立図・部品図）、QC工程表、工程 FMEA の PDF を文書の表に入れる。図面の表題欄・寸法・注記を `ai_parse_document` で読めるかを確かめる。03章から移した「検査規格書の規格値を抜き出し、マスタと照らし合わせる」で始める。隙間の上限を文書ごとに比べ（図面 改D と規格書は 0.340、QC工程表とマスタは 0.350）、FMEA の AP が H の行と検査データを結ぶ。06章の Genie Agent で、図面・工程・故障モード・検査データ・不具合報告をまたいで答える | `ai_parse_document`（表記なし）、`ai_query`（表記なし）、Genie Agents（表記なし） |

心拍などの走行データ固有のもの、MDF4 の生成（`mdf4.py`）と読み込み（impulse）は持ってこない。

## Lakehouse//RT の章（05）

### どこに入れるか

05章（車両版で MDF4 を扱っていた位置）に入れる。理由は次の2つ。

- 02〜04章で Gold・Silver の表ができたあとでないと、引く表がない。
- 06章の Genie Agent、07章のアプリより前に置くと、「同じ表を、用途に合ったコンピュートで引く」という対比ができる。07章のアプリは「製造番号で探す」の照会を Lakehouse//RT で動かすが、06章の Genie Agent は使えない（下の「できないこと」）。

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

1. 引く表：02章の Gold（マテリアライズドビュー、`CLUSTER BY (unit_serial)`、`delta.targetFileSize` 16 MB）。05章では表を作らない。
2. ノートブックのセルが、雛形（`notebooks/05_queries/*.sql`）に自分のカタログ・スキーマと製造番号・日を入れたファイルを `05_queries/mine/` に作り、SQL エディタで開くリンクを出す。受講者はファイルを開き、ウェアハウスを Lakehouse//RT とサーバーレスに替えて流し、時間を見比べる（主な手順。画面の画像を入れる）。SQL のファイルの画面には、カタログ・スキーマを選ぶ欄がなく、パラメーターも実行するまで入力欄が出ないため、値を入れたファイルを作る方法にした。
3. アプリと同じ形で呼ぶ：Statement Execution API に、パラメーター付きの `SELECT` を2つのウェアハウスへ送り、2回目の時間を出す（1つのセル）。Lakehouse//RT は結果を返し終えた文を `CLOSED` で返し、形式を指定しないと Arrow で返すので、`JSON_ARRAY` を指定する。
4. 規模ごとの目安（`system.query.history` の中央値）は、表で示す（受講者は計らない）。

### 管理者の準備（次の段階で `docs/admin-setup.md` に書く）

- ワークスペースの **プレビュー** で **Lakehouse RT** を有効にする。
- 受講者全員で使う Lakehouse//RT のウェアハウスを1つ作り（小さいサイズ、自動停止は短く）、受講者のグループに **Can use** を付ける。ID を `rt_warehouse_id` として伝える。
- カタログに、管理されたストレージの場所（S3）を付ける。既定のストレージの表は Lakehouse//RT で読めないため。

## 量の目安（受講者は、SQL や Python のデータ加工に明るくない人）

`tests/test_notebooks.py` で、上の2つ（コードのセルの数、1つのセルの行の数）と、見えない道具を使わないことを確かめる。

| 目安 | 本編（01〜08）と付録 A4・A5 |
|---|---|
| 1章の目的 | 1つ。新しい概念は3つまで（章の頭の表に「名前｜何をするか」で並べる） |
| コードのセル | 10 まで（`%run` を除く）。02章のように表を作る章でも、1つのセルに1つの表 |
| 1つのセルの行 | 20 行まで。ふつうは 10 行前後。メトリクスビューの YAML だけは、項目ごとに説明・言い換え・表示の形を書くので 100 行まで |
| Python のセル | SQL でできないこと（ファイルを置く、ジョブ・Genie Agent・ダッシュボード・パイプラインを作る、API を呼ぶ）だけ |
| 見えない道具 | 00・99章以外の受講者のセルでは、`handson.*` や `run_step` を使わない（`%run ./_config`・`%run ./_genie_client` は使う） |
| 説明 | 章の頭は目的・所要時間・前提の表、概念の表、図1枚。各節は箇条書き3つまで。参考のリンクは章の頭に1行 |
| 図 | 文字の図（コードブロックの矢印）は使わず、`docs/diagrams/` の HTML から画像にする。色は1つの意味だけに使い、図の間でそろえる（ファイル＝緑。表は枠線だけ）。機能の名前に1行の説明。章のタグと状態のしるしは載せない |
| 画面の操作 | 02〜05章にも画面の画像を入れる（名前は伏せる） |

## 決めていないこと

- 文書（PDF）の作り方。車両版のように HTML から PDF を作るか（plutoprint）。できた PDF はコミットする。
- 05章で SDK（Statement Execution API v1）のほかに、Python の SQL Connector か v2 も見せるか（v2 の状態も、作るときに確かめる）。
- `data_format` を `parquet` にしたとき（合成データは列がすべて文字列）、02章の `schemaHints` で型が付くか。
