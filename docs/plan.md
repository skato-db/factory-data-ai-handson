# 計画：章の構成と、使う機能

この教材は計画の段階です。リポジトリの決まり、合成データの雛形、実データを入れないための仕組みはできていますが、各章のノートブックはまだ目次だけです。

## 方針

- 骨格は車両データ版（[vehicle-data-ai-handson](https://github.com/skato-db/vehicle-data-ai-handson)）と同じにする：`00_setup` で設定を入れ、受講者ごとのスキーマ・ボリューム・ジョブ・Genie Agent・ダッシュボードはノートブックが冪等に作り、`99_cleanup` で消す。共有のもの（カタログ、外部ロケーション、Lakehouse//RT のウェアハウス）は管理者が用意する。AWS 前提。
- 題材は架空の駆動ユニット DU シリーズ（`DU-100`・`DU-110`・`DU-120S`・`DU-130H`）を作る、架空の2つの工場（`P01`・`P02`）と4本のライン（`L01`〜`L04`）。工程は組立検査（`asm`）、サブユニット検査（`sub`）、完成検査（`eol`）、出荷検査（`out`）。
- データは、工場の検査システムが毎日出す CSV と同じ形の合成データ。テーブル・列・値はすべて架空の名前で、元の名前をリポジトリに書かない（[README](../README.md) の「実データを入れないための仕組み」）。
- 合成データはリポジトリにコミットしない。`00_setup` が `src/factory_handson/synth.py` を動かし、受講者のボリュームに直接書く（車両版は `data/seed` をコミットしてコピーしていた。ここが一番大きな違い）。

## 章の対応表

状態は公式ドキュメント（AWS 版）の各ページの冒頭の表記で確かめた（[feature-status.md](feature-status.md)）。冒頭に Preview・Beta の表記がないものを GA とした。

| 車両版の章 | この版の章 | 変える点 | 使う機能（状態） |
|---|---|---|---|
| 00 `00_setup` | 00 `00_setup` | 走行データのコピーをやめ、合成データを作って書く。入力欄に `rt_warehouse_id` を足す | Unity Catalog のボリューム（GA） |
| 01 `01_extraction_overview` | 01 `01_extraction_overview` | 方式の表を工場向けにする：検査装置 → MES の DB → 毎日の CSV（いまの形）、DB の CDC、Federation、設備からの直接送信 | （読むだけ）Lakeflow Connect の SQL Server（GA）など |
| 02 `02_autoloader_medallion` | 02 `02_autoloader_medallion` | 1日1ファイルの走行サマリー → 工程ごとのヘッダー・明細・マスタ（20本）。1つの書き方で全部の表を取り込む。Silver で、元のシステムの出力の癖を直す（重複ファイル、再検査の行、符号付きの数値、`NULL` の文字列、全角スペース、列のずれ）。Gold は直行率・Cpk・NG のパレート | Auto Loader（GA）、ストリーミングテーブル・マテリアライズドビュー（GA）、`try_cast`（GA） |
| 03 `03_spec_docs_ai` | 03 `03_docs_ai` | 仕様書 → 検査規格書・作業標準書・不具合報告書・設備保全記録。規格値（上下限）を抜き出し、マスタと突き合わせる | `ai_parse_document`（GA）、`ai_query`（GA）、`ai_extract`（GA） |
| 04 `04_jobs_schedule` | 04 `04_jobs_schedule` | 翌日分の CSV を置いて増分を流す。翌日分から NG が増え始める仕込みを、ここで見せる | Lakeflow Jobs のスケジュール（GA）、ファイル到着のトリガー（GA、紹介だけ） |
| 05 `05_mdf4_impulse` | **05 `05_lakehouse_rt`（新しい章）** | MDF4 と impulse は外す（走行データ固有）。代わりに Lakehouse//RT で、製造番号やラインで絞った `SELECT` を1秒未満で返す | **Lakehouse//RT（Public Preview）**、Statement Execution API（GA）、liquid clustering（GA）、`system.query.history` |
| 06 `06_app_builder` | 06 `06_app_builder` | 走行の振り返り → 品質の振り返り（ラインの直行率、NG の多い項目、製造番号ごとの結果） | Genie App Builder（**Beta**）、AI/BI ダッシュボード（GA、代わり） |
| 07 `07_genie_agent` | 07 `07_genie_agent` | 表と文書を工場向けにする。「L02 の NG が増えた理由」を、データと保全記録からたどる | Genie Agents（GA）、ボリュームのファイルの分析（GA。東京は cross-Geo processing が要る） |
| 08 `08_rag_next` | 08 `08_rag_next` | 案内先の題材を、作業標準書・不具合報告書の検索にする | （案内だけ） |
| 99 `99_cleanup` | 99 `99_cleanup` | 消すものの名前を変える | — |
| 付録 A1 | 付録 A1 | 外部の DB → MES の DB（SQL Server・PostgreSQL） | Lakehouse Federation（GA）、Lakeflow Connect の SQL Server（GA） |
| 付録 A2 | 付録 A2 | 走行テレメトリ → 検査装置・設備の PC からの直接送信 | Zerobus Ingest（GA） |
| 付録 A3 | 付録 A3 | 架空の台上試験機 → 架空の検査装置の API | Python Data Source（GA） |
| 付録 A4 | 付録 A4 | 02章の SDP のパイプライン。期待値（expectations）で癖のある行を数える | Lakeflow Spark Declarative Pipelines（GA） |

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

### 章の流れ（予定）

1. 表の準備（サーバーレスのコンピュートで）：Lakehouse//RT では作れないので、ノートブックのサーバーレスで作る。
   - Silver の明細（`eol_measure` など）を、`unit_serial`・`line_code`・`tested_at` で liquid clustering にする。
   - 「ラインごと・時間ごとの NG 率」をマテリアライズドビューで先に集計しておく。
2. Lakehouse//RT で引く：Statement Execution API に、パラメーター付きの `SELECT` を送る（「この製造番号の全工程の結果」「直近1時間の L02 の NG 率」）。
3. 速さを比べる：同じクエリーを、サーバーレスの SQL ウェアハウスと Lakehouse//RT で20回ずつ流し、`system.query.history` で p50・p90 を比べる。クエリータグで絞る。
4. できないことを試す：`ai_query` を入れたクエリーや `CREATE TABLE` を流し、エラー（`UNSUPPORTED_FEATURE`）を確かめる。
5. （任意）同じクエリーで AI/BI ダッシュボードを作り、Lakehouse//RT で動かす。

### 管理者の準備（次の段階で `docs/admin-setup.md` に書く）

- ワークスペースの **プレビュー** で **Lakehouse RT** を有効にする。
- 受講者全員で使う Lakehouse//RT のウェアハウスを1つ作り（小さいサイズ、自動停止は短く）、受講者のグループに **Can use** を付ける。ID を `rt_warehouse_id` として伝える。
- カタログに、管理されたストレージの場所（S3）を付ける。既定のストレージの表は Lakehouse//RT で読めないため。
- `system.query.history` を受講者が読めるようにする（3. の比較）。読めないときは、ノートブックで測った時間だけで比べる。

## 進める順番

1. いま（この段階）：リポジトリの決まり、計画、データの設計、合成データの雛形、実データを入れないための仕組み。
2. 次の段階：オーナーに確かめてから、検証用のワークスペースとカタログを用意する（ワークスペースやクラウドには、まだ何も作っていない）。
3. 00・02章 → 05章（Lakehouse//RT）→ 03・04章 → 06・07章 → 付録、の順に作る。05章は Public Preview で変わりやすいので、早めに作って確かめる。
4. 各章を作るたびに、`dev/run_notebook_test.py` で上から流して確かめる。

## 決めていないこと

- 文書（PDF）の作り方。車両版のように HTML から PDF を作るか（plutoprint）。PDF もコミットしないなら、00_setup で作る。
- 06章のアプリから Lakehouse//RT のウェアハウスを使えるか（ドキュメントに書かれていない。検証が要る）。
- 05章で Python の SQL Connector を使うか、REST を直接呼ぶか（Statement Execution API v2 の状態も、作るときに確かめる）。
