# 管理者の準備

受講者全員で**共有するもの**を、管理者が一度だけ用意します。受講者ごとのもの（スキーマ、ボリューム、表、ジョブ、Genie Agent、ダッシュボード）は、受講者が `00_setup` 以降のノートブックで自分で作ります。

受講者に伝えるのは次の3つです。

| 値 | 例 | 00_setup の入力欄 |
|---|---|---|
| カタログの名前 | `handson` | `catalog` |
| 外部ロケーションの中の S3 のパス | `s3://my-bucket/factory-handson` | `s3_base` |
| Lakehouse//RT のウェアハウスの ID | `0000000012345678` | `rt_warehouse_id` |

受講者は、`<s3_base>/<カタログ>/<自分のスキーマ名>/` を自分の外部ボリューム `landing` として作り、合成の検査データをそこに書きます（管理者がデータを置く必要はありません）。外部ボリュームはほかの外部ボリュームと同じ場所やその上下の場所を使えません。パスにカタログとスキーマの名前が入るので、1つの外部ロケーションの下で重なりません。

すでに使えるカタログ・外部ロケーションがあれば、それを使ってかまいません。下の 3. の権限だけを付けてください。

## 1. S3 と IAM ロール（AWS）

参考：S3 への接続（[AWS](https://docs.databricks.com/aws/ja/connect/unity-catalog/cloud-storage/s3/s3-external-location-manual)）、ストレージ資格情報（[AWS](https://docs.databricks.com/aws/ja/connect/unity-catalog/cloud-storage/storage-credentials)）

1. S3 バケットを用意します（ワークスペースと同じリージョン。例 `ap-northeast-1`）。
2. IAM ロールを作り、バケットの読み書き（`s3:GetObject`・`s3:PutObject`・`s3:DeleteObject`・`s3:ListBucket`・`s3:GetBucketLocation` など）と、ロール自身の `sts:AssumeRole` を許すポリシーを付けます。
3. Databricks で **カタログ** → **外部データ** → **資格情報** → **資格情報を作成** を押し、ロールの ARN を入れて、ストレージ資格情報を作ります。画面に出る **外部 ID** を控えます。
4. IAM ロールの信頼ポリシーに、Unity Catalog のロールとロール自身を入れ、条件に外部 ID を入れます（詳しくは参考のページ）。

### 検証用のサンドボックスのアカウントを使うとき

社内の検証用のサンドボックスの AWS アカウントは、決まった日に中身が全部消えます（例：毎月第1・第3日曜の 00:00 UTC。アカウントの決まりを確かめてください）。タグを付けても残る保証はありません。S3 のバケットと IAM ロールが消えると、外部ボリューム `landing` の読み書きが「the AWS IAM role in the Unity Catalog credential is not configured correctly」で失敗します。

消えたときは同じ名前で作り直します。Databricks の側（ストレージ資格情報、外部ロケーション、カタログ）はそのまま使えます。

1. S3 バケットを同じ名前・同じリージョンで作り、公開アクセスを止めます。
2. IAM ロールを同じ名前で作ります。信頼ポリシーにはストレージ資格情報の詳細に出ている Unity Catalog のロールとロール自身を入れ、条件にストレージ資格情報の外部 ID を入れます（上の 4.）。権限はバケットの読み書きに加えて、ファイルイベントに要るもの（`s3:GetBucketNotification`・`s3:PutBucketNotification`、名前が `csms-` で始まる SNS・SQS の操作）を付けます（参考：S3 への接続のページの、ファイルイベントのポリシー（[AWS](https://docs.databricks.com/aws/ja/connect/unity-catalog/cloud-storage/s3/s3-external-location-manual)））。
3. バケットとロールに、アカウントの決まりのタグ（`Owner` など）を付けます。
4. ファイルイベントの通知の設定もバケットと一緒に消えているので、外部ロケーションの **ファイルイベント** を有効にし直して、作り直させます（CLI では `databricks external-locations update <名前> --json '{"enable_file_events": true, "file_event_queue": {"managed_sqs": {}}}'`）。
5. 外部ロケーションの **接続をテスト**（API では `validate-credentials`）で、すべての項目が通ることを確かめます。キューの準備には十数分〜数十分かかります。
6. 中の合成データも消えているので、受講者は `99_cleanup`（消す）→ `00_setup` を流し直します。

## 2. 外部ロケーションとカタログ

参考：外部ロケーション（[AWS](https://docs.databricks.com/aws/ja/connect/unity-catalog/cloud-storage/external-locations)）、カタログの作成（[AWS](https://docs.databricks.com/aws/ja/catalogs/create-catalog)）、管理されたストレージの場所（[AWS](https://docs.databricks.com/aws/ja/connect/unity-catalog/cloud-storage/managed-storage)）

必要な権限：メタストアの `CREATE EXTERNAL LOCATION`、`CREATE CATALOG`（とストレージ資格情報の `CREATE EXTERNAL LOCATION`）。

```sql
-- S3 のパスを外部ロケーションとして登録する（受講者の外部ボリュームは、この下に作られる）
CREATE EXTERNAL LOCATION IF NOT EXISTS factory_handson_landing
  URL 's3://<bucket>/factory-handson/'
  WITH (STORAGE CREDENTIAL <ストレージ資格情報>)
  COMMENT 'factory-data-ai-handson の受講者の landing';

-- 管理された表を置く場所（別の外部ロケーションの中のパス。受講者の landing とは重ならないようにする）
CREATE EXTERNAL LOCATION IF NOT EXISTS factory_handson_managed
  URL 's3://<bucket>/factory-handson-managed/'
  WITH (STORAGE CREDENTIAL <ストレージ資格情報>);

-- 受講者全員で使うカタログ。管理されたストレージの場所（S3）を付ける
CREATE CATALOG IF NOT EXISTS handson
  MANAGED LOCATION 's3://<bucket>/factory-handson-managed/'
  COMMENT 'ハンズオン';
```

**カタログに管理されたストレージの場所を付けるのは、05章の Lakehouse//RT のためです。** Unity Catalog の既定のストレージ（default storage）に置かれた表は、Lakehouse//RT で読めません。すでにあるカタログを使うときは、カタログの詳細で **ストレージの場所** に S3 のパスが入っていることを確かめます。

## 3. 受講者に付ける権限

受講者をグループ（例 `handson-users`）にまとめ、グループに付けます。

```sql
-- カタログ：使う、自分のスキーマを作る
GRANT USE CATALOG, CREATE SCHEMA ON CATALOG handson TO `handson-users`;

-- 外部ロケーション：自分の外部ボリュームを作る、ファイルを読み書きする
GRANT CREATE EXTERNAL VOLUME, READ FILES, WRITE FILES ON EXTERNAL LOCATION factory_handson_landing TO `handson-users`;
```

受講者は自分で作ったスキーマの持ち主になるので、その中の表・ボリュームの権限は要りません。ほかの受講者のスキーマは見えません。

そのほかに要るもの：

| もの | 内容 | 使う章 |
|---|---|---|
| サーバーレスのコンピュート | ノートブックとジョブ。環境バージョン 4 以上が選べること | 全部 |
| ストリーミングテーブル・マテリアライズドビュー | 02・03章の表は、作ると裏でサーバーレスのパイプラインが1つずつできる。受講者が自分のスキーマの中で作れること | 02・03・04・05 |
| SQL ウェアハウス（サーバーレス） | 受講者に `CAN USE`。00_setup は、受講者が使えるウェアハウスを自動で選ぶ（サーバーレスで動いているものを優先。Lakehouse//RT は除く）。決めたいときは、その ID を `warehouse_id` として受講者に伝える | 05・06・07 |
| 基盤モデル（Foundation Model APIs） | チャット用の基盤モデルのエンドポイントを使えること。00_setup が、ワークスペースにあるものから自動で選ぶ。決めたいときは、その名前を `llm_endpoint` として受講者に伝える | 03 |
| AI 関数 | `ai_parse_document`・`ai_query` が使えるリージョン。パートナーのモデルを使う AI 機能が有効なこと | 03 |
| ワークスペースの権限 | Databricks SQL の利用、ジョブの作成（既定で可） | 04・06・07 |

## 4. Lakehouse//RT のウェアハウス（05章）

参考：Lakehouse Real-Time（[AWS](https://docs.databricks.com/aws/en/compute/sql-warehouse/real-time)）、ワークスペースのプレビューの管理（[AWS](https://docs.databricks.com/aws/ja/admin/workspace-settings/manage-previews)）

Lakehouse//RT は Public Preview です（[feature-status.md](feature-status.md)）。

1. ワークスペースの管理者が、**設定** → **プレビュー** で **Lakehouse RT** を有効にします。
2. **コンピュート** → **SQL ウェアハウス** → **SQL ウェアハウスを作成** → **Real-Time** を選び、受講者全員で使うウェアハウスを1つ作ります（Query size は **Small**、自動停止は短く）。CLI で作るときは次のとおりです。

   ```bash
   databricks warehouses create --json '{"name": "factory-handson-rt", "warehouse_type": "REALTIME",
     "cluster_size": "Small", "auto_stop_mins": 5, "enable_serverless_compute": true, "max_num_clusters": 1}'
   ```

3. 受講者のグループに **Can use** を付け、ウェアハウスの ID を `rt_warehouse_id` として伝えます。
4. 05章では、受講者が `system.query.history` を読んで、ウェアハウスごとの速さを比べます。読めるようにするときは、メタストアの管理者が `system` カタログの `query` スキーマに `USE SCHEMA`・`SELECT` を付けます（読めなくても、ノートブックで測った時間で比べられます）。
5. 運用の紹介として、カタログで予測的最適化（predictive optimization）を有効にしておくとよいです（任意）。

Lakehouse//RT は読み取り（`SELECT`）だけで、表を作れません。05章の表は、受講者がサーバーレスのノートブックで作ります。動いている間は費用がかかるので、ハンズオンの後は止めるか消します。

## 5. プレビューと設定（ワークスペースの管理者）

**設定** → **プレビュー** で有効にします。状態は [feature-status.md](feature-status.md) を見てください。

| 項目 | 内容 | 使う章 |
|---|---|---|
| Lakehouse RT | Public Preview。上の 4. | 05 |
| Governed agentic app-building（Genie App Builder・App Spaces） | Beta。無効ならダッシュボードで代える（06章の代わりの手順） | 06 |
| Genie Agent のボリュームのファイルの分析 | ボリュームの PDF を読む | 07 |
| cross-Geo processing（アカウント管理者） | 東京など、モデルがない地域で、ボリュームのファイルの分析を使うとき | 07 |

## 6. 参考：付録 A1・A2 を実際に動かすとき

付録 A1・A2 はコードの説明だけで、動かさなくても進められます。動かすときに管理者が用意するもの：

- **A1（Federation）**：MES の DB（SQL Server・PostgreSQL など）へのネットワークの経路、DB の読み取り用ユーザー、`CREATE CONNECTION` の権限。パスワードは UC シークレット（`databricks secrets-uc`）に入れ、接続から `{{secrets/<カタログ>.<スキーマ>.<名前>}}` で参照します。
- **A1（Lakeflow Connect の SQL Server）**：DB の変更の追跡（Change Tracking）か CDC、ゲートウェイ用のクラシックのコンピュート。
- **A2（Zerobus）**：宛先の表、送信用のサービスプリンシパルと OAuth シークレット（UC シークレットに入れる）、表への `SELECT, MODIFY`。

## 7. 片付け

受講者は `99_cleanup` で自分のものを消します。そのあと管理者は、必要なら次を消します。

```bash
databricks warehouses delete <Lakehouse//RT のウェアハウスの ID>
```

```sql
DROP EXTERNAL LOCATION factory_handson_landing;   -- 中のファイルは S3 に残る
DROP CATALOG handson CASCADE;                     -- ハンズオンのためだけに作ったとき
```

S3 の `factory-handson/` の下、ストレージ資格情報、IAM ロールは、AWS と Databricks の画面で消します。
