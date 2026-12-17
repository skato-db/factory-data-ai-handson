# 管理者の準備（下書き）

受講者全員で**共有するもの**を、管理者が一度だけ用意します。受講者ごとのもの（スキーマ、ボリューム、表、ジョブ、Genie Agent、ダッシュボード）は、受講者が `00_setup` 以降のノートブックで自分で作ります。

> 下書きです。手順は、車両データ版の `docs/admin-setup.md` と同じ形にして、各章を作るときに確かめながら書きます。

受講者に伝えるのは次の3つです。

| 値 | 例 | 00_setup の入力欄 |
|---|---|---|
| カタログの名前 | `handson` | `catalog` |
| 外部ロケーションの中の S3 のパス | `s3://my-bucket/factory-handson` | `s3_base` |
| Lakehouse//RT のウェアハウスの ID | | `rt_warehouse_id` |

## 用意するもの（予定）

| もの | 内容 | 使う章 |
|---|---|---|
| S3、IAM ロール、ストレージ資格情報、外部ロケーション | 受講者の外部ボリューム `landing` を、この下に作る | 00〜04 |
| カタログ | **管理されたストレージの場所（S3）を付ける**。既定のストレージ（default storage）の表は、Lakehouse//RT で読めない | 全部 |
| 受講者のグループへの権限 | カタログの `USE CATALOG`・`CREATE SCHEMA`、外部ロケーションの `CREATE EXTERNAL VOLUME`・`READ FILES`・`WRITE FILES` | 00 |
| サーバーレスのコンピュート | 環境バージョン 4 以上 | 全部 |
| SQL ウェアハウス（サーバーレス） | 受講者に `CAN USE` | 05〜07 |
| **Lakehouse//RT のウェアハウス** | **プレビュー** で **Lakehouse RT** を有効にし、**SQL ウェアハウス** → **作成** → **Real-Time** で1つ作る（Query size は Small、自動停止は短く）。受講者のグループに **Can use** | 05 |
| `system.query.history` の読み取り | 05章で、ウェアハウスごとの速さを比べる | 05 |
| 基盤モデル・AI 関数 | `ai_parse_document`・`ai_query` が使えること | 03 |
| Genie App Builder（Beta）、Genie Agent、cross-Geo processing | 車両データ版と同じ | 06・07 |

Lakehouse//RT の状態と、できないこと（DDL・書き込み・Genie・ジョブのタスク・AI 関数・外部テーブル）は [feature-status.md](feature-status.md) と [plan.md](plan.md) にあります。
