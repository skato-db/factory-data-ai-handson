# factory-data-ai-handson

工場の検査データ（工程ごとの検査結果の CSV、検査規格書・不具合報告書の PDF）を Databricks で取り込んで加工し、低遅延の照会、Genie Agent、アプリにつなぐハンズオン教材です。
題材は架空の駆動ユニット DU シリーズを作る架空の工場です。データと文書はすべて合成で、`00_setup` が受講者ごとに作ります。

## このリポジトリでできること

章を上から順に実行すると、受講者は次のことができるようになります。

- 毎日届く検査のファイルを、ストリーミングテーブルとマテリアライズドビューで Bronze → Silver → Gold の表にし、直行率と NG 率をメトリクスビューで定義する。
- 検査規格書や不具合報告書の PDF を AI 関数でテキストにして要約し、検査データと合わせて原因をたどる。
- 同じ表を用途に合ったコンピュートで引く：加工と集計はサーバーレス、製造番号で絞る照会は Lakehouse//RT、自然言語の問いは Genie Agent。
- コードを書かずに、品質の振り返りアプリを作る。

| 章 | ノートブック | 内容 | 時間 |
|---|---|---|---|
| 00 | `00_setup` | 設定を入れ、自分のスキーマ・ボリュームと合成データを作る | 15分 |
| 01 | `01_ingestion_overview` | データを入れる方式と選び方を知る（読むだけ） | 15分 |
| 02 | `02_ingest_medallion` | 検査のファイルを Bronze → Silver → Gold の表にし、メトリクスビューで直行率を出す | 25分 |
| 03 | `03_docs_ai` | PDF を `ai_parse_document` でテキストにし、`ai_query` で要約する | 15分 |
| 04 | `04_jobs_schedule` | 02章と03章を Lakeflow Jobs でつなぎ、毎朝流す | 15分 |
| 05 | `05_lakehouse_rt` | Lakehouse//RT で、製造番号で絞った照会を1秒未満で返す | 15分 |
| 06 | `06_genie_agent` | Genie Agent に、検査データと文書をまとめて聞く | 25分 |
| 07 | `07_app_builder` | Genie App Builder で品質の振り返りアプリを作る（使えない環境では AI/BI ダッシュボード） | 25分 |
| 08 | `08_rag_next` | RAG エージェントの作り方を知る（別の教材への案内） | 5分 |
| 99 | `99_cleanup` | 自分で作ったものを片付ける | 3分 |

付録（任意）：`A1` Lakehouse Federation と Lakeflow Connect、`A2` Zerobus Ingest、`A3` Python Data Source、`A4` Lakeflow Spark Declarative Pipelines、`A5` 設計・工程の文書を検査データとまたいで探す。

各機能の状態（GA・Preview・Beta）は [docs/feature-status.md](docs/feature-status.md) にあります。

## 構成

```
notebooks/          受講者が実行するノートブック（00〜08、99）
  appendix/         付録 A1〜A5
  05_queries/       05章で使う SQL のファイル
  lib/              共通の関数、06章の Genie Agent への指示、07章の AI/BI ダッシュボードの定義
  images/           ノートブックに埋め込む図と画面の画像
src/factory_handson/  合成の検査データと文書の PDF を作るコード
docs/               章の計画、データの設計、機能の状態、管理者の準備
  pdf/              合成した文書の PDF（00_setup がボリュームに置き、03章・06章・A5 で使う）
  diagrams/         図の元の HTML
dev/                開発用の道具
tests/              テスト
```

## 始め方

前提：Databricks on AWS、Unity Catalog、サーバーレスのコンピュートと SQL ウェアハウス。

1. 管理者が共有のもの（カタログ、S3 の外部ロケーション、Lakehouse//RT のウェアハウス）を用意し、受講者に権限を付けます。手順は [docs/admin-setup.md](docs/admin-setup.md) にあります。
2. 受講者はこのリポジトリをワークスペースに Git フォルダとしてクローンします。
3. `notebooks/00_setup` に設定（カタログ、S3 のパス、Lakehouse//RT のウェアハウス）を入れ、上から実行します。主催者からカタログとスキーマを指定されたときは、`catalog`・`schema` と自分の短い名前（`short_name`）を入れます（空なら、自分のスキーマを自動で作ります）。
4. 01章から順に実行します。終わったら `99_cleanup` で自分のものを片付けます。

章の計画は [docs/plan.md](docs/plan.md)、合成データの設計は [docs/data-design.md](docs/data-design.md) にあります。
教材を直す人は [CONTRIBUTING.md](CONTRIBUTING.md) を見てください。
