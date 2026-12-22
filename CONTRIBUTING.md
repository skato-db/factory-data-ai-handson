# 教材を直す人へ

開発のルールは [CLAUDE.md](CLAUDE.md) にあります。ここでは、手元の準備と、実データを入れないための仕組みを説明します。

## 手元の準備

```bash
uv venv && uv pip install -e '.[dev]'
git config core.hooksPath .githooks   # クローンごとに1回
```

## テストと道具

```bash
python -m pytest -q && ruff check . && ruff format --check .
python -m factory_handson.cli data --out build/synth --size s   # 合成データを作る（build/ はコミットしない）
python3 dev/nb_convert.py notebooks/<名前>.py                       # 下書きの .py を .ipynb（環境バージョン 4）にする
python3 dev/run_notebook_test.py --profile <p> --upload -p catalog=<c> -p s3_base=s3://<bucket>/<prefix> 00_setup
# 作業中の src/ や文書の PDF を試すとき：--src <フォルダ> --docs <フォルダ>
# 1つのスキーマを何人かで使う形を試すとき：-p schema=<スキーマ> -p short_name=<短い名前> を足す（--root で自分の試し用のフォルダに上げる）
dev/render_diagrams.sh                                            # docs/diagrams/ の HTML から notebooks/images/ の図を作る
```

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

python3 dev/check_denylist.py --all   # 試しに全ファイルを見る
```

- 別の場所に置くときは、環境変数 `FACTORY_HANDSON_DENYLIST` にパスを入れる。
- 書き方：1行に1語。`#` で始まる行はコメント。`re:` で始めると正規表現。大文字・小文字は区別しない。
- 見つかった語は先頭の2文字だけを表示する。
