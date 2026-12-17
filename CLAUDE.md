# factory-data-ai-handson — 開発ルール

## 原則

1. **受講者が上から実行すれば通る**ノートブック。日本語。各章の頭に目的と所要時間、終わりに「次に見るもの」。
2. **ノートブックだけで完結**：受講者はリポジトリを Git フォルダとしてクローンし、`00_setup` に設定（カタログ、S3 のパス、Lakehouse//RT のウェアハウス）を入れて上から実行する。受講者ごとのもの（スキーマ、ボリューム、ジョブ、Genie Agent、ダッシュボード）はノートブックが冪等に作り、`99_cleanup` で消す。共有のもの（カタログ、外部ロケーション、Lakehouse//RT のウェアハウス）は管理者が用意する（`docs/admin-setup.md`）。AWS 前提。
3. **実データを入れない**：元のデータの表名・列名・値、品番、工場・ライン名、人名、社名をリポジトリに書かない（コード、文書、コミットのメッセージ、PR の説明、ノートブックの出力も）。名前の対応表と禁止語の一覧はリポジトリの外（`~/.config/factory-data-ai-handson/`）。フック（`git config core.hooksPath .githooks`）で検査する。
4. **データをコミットしない**：合成データも含め、CSV などのデータファイルは `.gitignore` で除く。合成データは `src/factory_handson/synth.py` が作る（シード固定、冪等）。ノートブックの出力はコミットしない。
5. **名前に社名・顧客名を入れない**（リポジトリ、スキーマ、App、ジョブ、データ、文書）。題材は架空の DU シリーズ。
6. 教材に、作り手の環境の名前（ワークスペース名、検証した日付と結果など）を書かない。受講者はこの教材が作られた経緯を知らない前提。
7. **シークレットは UC シークレット**（`<catalog>.<schema>.<name>`）。値は表示・ログ・コミットしない。
8. 既存の無関係なリソース（既存のカタログの権限など）を変えない。
9. **日本語は yomiyasu で推敲する**（スキル `yomiyasu`）。ノートブックの説明、docs、README、コミットや PR の説明など。
10. 機能の状態（GA／Preview／Beta）は、公式ドキュメント（AWS 版）で確かめてから書き、`docs/feature-status.md` にリンクを付ける。

## 構成

```
notebooks/                # 受講者のノートブック（.ipynb、サーバーレスの環境バージョン 4）
  _config                 # 各章の頭で %run。設定は ~/.factory_handson/config.json（00_setup が作る）
  lib/handson.py          # 共通の関数（設定、名前の決まり）
  appendix/               # 付録
src/factory_handson/      # 合成データの生成（synth.py）と CLI
dev/                      # check_denylist（禁止語の検査）、nb_convert、run_notebook_test、render_diagrams
docs/                     # plan（章の計画）、data-design（合成データの設計）、feature-status、admin-setup
tests/                    # pytest（合成データ、禁止語の検査、ノートブックの形式、名前の決まり）
```

## テスト

- `python -m pytest -q`、`ruff check .`、`ruff format --check .`。pre-push フックで強制（禁止語の検査も）。
- データを変えたら、`tests/test_synth.py` と `docs/data-design.md` を先に直す。
- 図は Mermaid ではなく画像で埋め込む。元の HTML（`docs/diagrams/`）を直して `dev/render_diagrams.sh`。
- ノートブックを変えたら、`python3 dev/run_notebook_test.py --profile <p> --upload -p catalog=<c> -p s3_base=<s3> 00_setup` のあと、変えた章を流して確かめる。

## ブランチ

- GitHub Flow。`main` に直接コミットしない（リポジトリを作ったときの最初のコミットだけは main）。PR でマージする。
- コミットの末尾に `Co-authored-by: Isaac <no-reply@databricks.com>`。
