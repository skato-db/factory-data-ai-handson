# factory-data-ai-handson

工場の検査データ（工程ごとの検査結果の CSV、検査規格書・不具合報告書の PDF）を、Databricks で取り込み・加工し、低遅延の照会、アプリ、エージェントにつなぐハンズオン教材です。
題材は架空の駆動ユニット DU シリーズを作る架空の工場（`P01`・`P02`、ライン `L01`〜`L04`）。データと文書はすべて合成です。

受講者はリポジトリを Git フォルダとしてクローンし、`notebooks/00_setup` に設定を入れて、上から順に実行します。計画は [docs/plan.md](docs/plan.md)、データの設計は [docs/data-design.md](docs/data-design.md)、管理者の準備は [docs/admin-setup.md](docs/admin-setup.md) にあります。

## 狙い

- 工程ごとに分かれた検査結果（ヘッダー・明細・マスタ）を、ストリーミングテーブルとマテリアライズドビューの SQL の1文ずつで、増分に取り込めるようになる。元のシステムの出力の癖（再検査の行、`NULL` の文字列、数値でない測定値）は、読み込みの設定と AUTO CDC で吸収する。
- 全工程の検査を1つの Gold の表にまとめ、直行率と NG 率をメトリクスビューで定義し、検査機の校正のずれ、テスタの差、部品のロットの影響を、データと文書の両方からたどれるようになる。
- 同じ表を、用途に合ったコンピュートで引けるようになる：集計と加工はサーバーレス、現場の端末やアプリからの選択的な照会は **Lakehouse//RT**、自然言語の問いは Genie Agent。

## 章

| 章 | ノートブック | 内容 | 時間 |
|---|---|---|---|
| 00 | `00_setup` | 設定を入れ、自分のスキーマ・ボリュームを作り、合成の検査データを作って置く | 15分 |
| 01 | `01_ingestion_overview` | データを入れる方式を、データの置き場と3つの区分（その場で読む・取り込む・発生元から送る）で整理し、選び方を知る（読むだけ） | 15分 |
| 02 | `02_ingest_medallion` | 毎日届く検査のファイルを、ストリーミングテーブル（AUTO CDC）とマテリアライズドビューで Bronze → Silver → Gold の表にし、メトリクスビューで直行率を出す | 25分 |
| 03 | `03_docs_ai` | 検査規格書・検査機の校正記録・不具合報告書の PDF を `ai_parse_document` でテキストにし、`ai_query` で日本語に要約する | 15分 |
| 04 | `04_jobs_schedule` | 02と03のノートブックを Lakeflow Jobs でつなぎ、毎朝流す。次の日のファイルを置いて、NG が増え始めるのを見る | 15分 |
| 05 | `05_lakehouse_rt` | **Lakehouse//RT**（Public Preview）で、製造番号で絞った照会を1秒未満で返し、サーバーレスと速さを比べる | 15分 |
| 06 | `06_genie_agent` | Genie Agent に、検査データと文書をまとめて聞く。API で呼ぶ | 25分 |
| 07 | `07_app_builder` | Genie App Builder で品質の振り返りアプリ（Beta。使えない環境は AI/BI ダッシュボード）。06章の Genie Agent に聞けるチャットを付ける | 25分 |
| 08 | `08_rag_next` | RAG エージェント（別の教材への案内） | 5分 |
| 99 | `99_cleanup` | 自分で作ったものを片付ける | 3分 |

付録（任意）：`A1` MES の DB を Federation・Lakeflow Connect で読む、`A2` 検査機の PC から Zerobus Ingest で直接送る、`A3` Python Data Source で架空の検査装置の API を読む、`A4` 02章の表を1つの Lakeflow Spark Declarative Pipelines のパイプラインにまとめる（ほかの書き方として COPY INTO・MERGE も）、`A5` 検査規格書の規格値をマスタと突き合わせ、工作図・QC工程表・工程 FMEA を検査データとまたいで探す。

各機能の状態は [docs/feature-status.md](docs/feature-status.md) にあります。

## 環境の前提

- Databricks on AWS。Lakehouse//RT は東京（`ap-northeast-1`）で使える（Public Preview）。
- Unity Catalog、サーバーレスのコンピュート（ノートブックは環境バージョン 4 以上）、サーバーレスの SQL ウェアハウス。
- 管理者が用意する共有のもの：カタログ（管理されたストレージの場所を付ける）、S3 の外部ロケーション、Lakehouse//RT のウェアハウス。手順は [docs/admin-setup.md](docs/admin-setup.md)。
- 受講者はリポジトリを Git フォルダとしてクローンし、`00_setup` に設定を入れて上から実行する。

## 実データを入れないための仕組み

この教材の合成データは実際の工場のデータに近い形にしています。元のデータの名前（表・列・社名・工場など）や値がリポジトリに入らないように、次の3つで止めます。

1. データファイルをコミットしない：`.gitignore` で CSV・zip・parquet・xlsx などを除く。合成データも `00_setup` や手元で毎回作り、コミットしない。文書の PDF は合成したものだけをコミットする。フックは PDF の中身を読まないので、PDF は禁止語の検査を通した元の文から作る。
2. 禁止語の検査：Git のフック（`pre-commit`・`commit-msg`・`pre-push`）が `dev/check_denylist.py` を動かし、ステージした内容、ファイル名、コミットのメッセージ、push する前のすべてのファイルに禁止語がないかを見る。データの拡張子のファイルも止める（`git add -f` で `.gitignore` を越えたとき）。
3. 禁止語の一覧はリポジトリの外に置く：一覧そのものが元の名前を含むため。一覧がないと、フックは失敗する（検査せずに通さない）。

### 禁止語の一覧の置き方

```bash
mkdir -p ~/.config/factory-data-ai-handson
chmod 700 ~/.config/factory-data-ai-handson
# 一覧はオーナーから受け取る（リポジトリ・チャット・課題管理には貼らない）
cp <受け取ったファイル> ~/.config/factory-data-ai-handson/denylist.txt
chmod 600 ~/.config/factory-data-ai-handson/denylist.txt

git config core.hooksPath .githooks   # クローンごとに1回
python3 dev/check_denylist.py --all   # 試しに全ファイルを見る
```

- 別の場所に置くときは、環境変数 `FACTORY_HANDSON_DENYLIST` にパスを入れる。
- 書き方：1行に1語。`#` で始まる行はコメント。`re:` で始めると正規表現。大文字・小文字は区別しない。
- 見つかった語は先頭の2文字だけを表示する。

## 開発

```bash
uv venv && uv pip install -e '.[dev]'
python -m pytest -q && ruff check . && ruff format --check .
python -m factory_handson.cli data --out build/synth --size s   # 合成データを作る（build/ はコミットしない）
python3 dev/nb_convert.py notebooks/<名前>.py                       # 下書きの .py を .ipynb（環境バージョン 4）にする
python3 dev/run_notebook_test.py --profile <p> --upload -p catalog=<c> -p s3_base=s3://<bucket>/<prefix> 00_setup
# 作業中の src/ や文書の PDF を試すとき：--src <フォルダ> --docs <フォルダ>
```

ルールは [CLAUDE.md](CLAUDE.md)。
