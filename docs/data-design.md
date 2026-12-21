# 合成データの設計

工場の検査システムが毎日ファイルで出すデータを、4本の表（ヘッダー・明細・2つのマスタ）に簡素化した合成データです。名前と値はすべて架空です。
`src/factory_handson/synth.py` が作り、乱数のシードは固定なので、同じ設定からは同じ値ができます。

```bash
python -m factory_handson.cli data --out build/synth --size s --format csv   # build/ はコミットしない
python -m factory_handson.cli estimate                                       # 規模ごとの行数と大きさ
```

## 題材

- 製品：架空の駆動ユニット DU シリーズ（機種 `DU-100`・`DU-110`・`DU-120S`・`DU-130H`）。品目（`product_code`）は機種×仕向けごとにあり、品目マスタで機種・仕向けなどを引く
- 工場とライン：ライン `L01` から順に、2本ずつ1つの工場（`P01`・`P02`…）にする。本数は規模で変わる
- 生産：2直（6:30〜15:15、15:30〜0:15）。1ライン1日の台数は規模で変わる
- 期間：2026-11-02（月）から、`days` 日分を `landing/` に、続く `future_days` 日分（04章で「翌日に届く」分）を `future/` に置く
- 製造番号 `unit_serial`：`U<ラインの番号><YYMMDD><連番5桁>`（例 `U0226110400123`）

題材は製造設備（PLC など）のデータではなく、製品そのものと、その検査機（テスタ）が出すデータです。検査の種類 `inspection_type` は次の4つです（1台が流れる順）。1つの種類に1つ以上の検査工程 `inspection_process_code` があります。表は検査の種類で分けず、列で区別します。

| 検査の種類 | `inspection_type` | 検査工程 `inspection_process_code` | 組立の開始からの時間 |
|---|---|---|---|
| サブユニット検査 | `sub` | `B1` | −30分（サブユニットは先に作る） |
| 組立検査 | `asm` | `A1`・`A2` | 0分 |
| 完成検査 | `eol` | `E1`・`E2`・`E3` | +40分 |
| 出荷検査 | `out` | `F1` | +120分 |

- 1つの検査工程にテスタが2台あり（`E2-L02-T1` のような ID）、台ごとにどちらかで検査します。
- 初回で NG の項目がある台は、30分後に同じテスタで、NG の項目を再検査します。再検査でも NG なら、もう一度再検査します（最大2回）。再検査しても、ヘッダーの行は増えません。回数をヘッダーの `retest_count` に、最後の再検査の値と判定を明細の `retest_value`・`retest_judge` に入れます。

1つの検査工程の検査項目の数は規模で変わります。項目は検査の種類ごとに3つの名前を順にくり返します。サブユニット検査は「油圧・リーク量・ソレノイド電流」、組立検査は「締付トルク・圧入荷重・隙間」、完成検査は「出力軸トルク・振動レベル・絶縁抵抗」、出荷検査は「外観・重量・ラベル照合」です。外観は画像検査の点数、ラベル照合は読み取った文字の一致率で、どの項目も小数のある連続値にします（規格の上下限が丸めで同じ値にならないように）。

## 規模と形式

規模は `00_setup` の入力欄 `data_size` で選びます。形式は `data_format` で CSV か Parquet を選びます。大きさは明細の CSV の目安で、Parquet はこれより小さくなります。

| 規模 | ライン | 1ライン1日の台数 | 1検査工程の項目 | 日数（landing＋future） | 明細の行数 | CSV の大きさ |
|---|---:|---:|---:|---:|---:|---:|
| `s`（既定） | 4 | 300 | 3 | 3＋2 | 約13万 | 約10 MB |
| `m` | 20 | 1,200 | 6 | 3＋2 | 約500万 | 約0.5 GB |
| `l` | 50 | 2,400 | 15 | 8＋2 | 約1.3億 | 約13 GB |
| `tb` | 100 | 2,400 | 17 | 363＋2 | 約104億 | 約1 TB |

- 行は「1日×1ライン×2,000台」の区切りごとに作ります。乱数はその区切りのキーから作るので、区切りをどこで、どの順に作っても値は同じです。
- 手元と `s` の規模では `generate()` が区切りを順に作ります。Databricks では `synth_spark.write_spark()` が区切りを Spark のタスクに分けて、並列に作って書きます。`m` 以上はこちらを使います。
- 1区切り（`tb` の規模で明細約24万行）を作って CSV にするのに、手元の PC の1コアで約1秒かかります。`tb` の全体ではヘッダーの分を合わせて約25コア時間なので、作る時間は Spark が並列に使えるコアの数で決まります。
- 規模が大きいほど、作る時間、保存の費用、02章以降の取り込みと集計の時間が増えます。受講者が多いときは、人数分かかります。

## フォルダとファイル

表ごとに、届いた日のフォルダに置きます。工場やラインでは分けません。

```
landing/
  inspection_header/day=<YYYY-MM-DD>/…csv（または .parquet）
  inspection_item/day=<YYYY-MM-DD>/…
  item_master/…（1ファイル）
  product_master/…（1ファイル）
future/
  inspection_header/day=<YYYY-MM-DD>/…（翌日以降の分。04章で landing/ にコピーする）
  inspection_item/day=<YYYY-MM-DD>/…
manifest.json  … 設定と、表ごとの行数（手元で作ったとき）
```

- 手元で作ると、1日1ファイルです。Spark で作ると、1日のフォルダに複数のファイルができます。
- CSV は UTF-8、改行は LF、1行目は列名です。値はすべて文字列で書きます。
- Parquet は型を付けて書きます（日時・測定値・規格値・判定・再検査の回数。`synth.PARQUET_TYPES`）。NULL は本当の NULL で、数値でない測定値（`N/A` など）は NULL になります。下の「元のシステムの出力の癖」のうち、文字列の `NULL` と数値でない測定値は CSV だけの癖です（Parquet の列が文字列のままだと、02章の `schemaHints` が型を変えず、値が `_rescued_data` に回るため）。
- NULL は文字列 `NULL` です。

## 表

02章の Bronze は、`read_files` の `schemaHints` で日時と測定値の型を決め、ほかの列は型を推定して読みます。下の「型」は、読み込んだあとの型です。

### `inspection_header`（検査のヘッダー）

1行が1台×1検査工程の1回の検査です。再検査の結果を入れた行が、翌日の抽出にもう一度届くことがあります（下の「元のシステムの出力の癖」）。

| 列 | 型 | 意味 |
|---|---|---|
| `unit_serial` | STRING | 製造番号 |
| `inspection_type` | STRING | 検査の種類（`sub`・`asm`・`eol`・`out`） |
| `inspection_process_code` | STRING | 検査工程（`E1` など） |
| `tester_id` | STRING | 検査したテスタ（`E2-L02-T1` など。再検査も同じテスタ） |
| `plant_code` | STRING | 工場 |
| `line_code` | STRING | ライン |
| `product_code` | STRING | 品目（品目マスタとつなぐ。機種・仕向けはマスタから引く） |
| `bearing_lot` | STRING | 組み付けたベアリングのロット |
| `tested_at` | TIMESTAMP | 初回の検査の日時 |
| `total_judge` | INT | 総合判定（0＝OK、1＝NG。再検査のあとの結果） |
| `retest_count` | INT | 再検査の回数（0〜2） |
| `updated_at` | TIMESTAMP | 行の更新日時 |

### `inspection_item`（検査項目ごとの明細）

1行が1台×1検査工程×1項目です。初回と再検査の値・判定を1行に並べます。

| 列 | 型 | 意味 |
|---|---|---|
| `unit_serial`・`inspection_type`・`inspection_process_code` | | ヘッダーと同じ（この3列でヘッダーとつなぐ） |
| `item_code` | STRING | 検査項目（`E2-000` など。検査項目マスタとつなぐ） |
| `tested_at` | TIMESTAMP | 初回の検査の日時 |
| `first_value` | DOUBLE | 初回の測定値（文字列で届く。`N/A` なども混ざる） |
| `first_judge` | INT | 初回の判定（0＝OK、1＝NG） |
| `retest_value` / `retest_judge` | DOUBLE / INT | 最後の再検査の測定値・判定（初回が OK の項目は `NULL`） |
| `updated_at` | TIMESTAMP | 行の更新日時（再検査の結果を入れた行で新しくなる） |

### `item_master`（検査項目マスタ）

1行がライン×検査の種類×検査工程×項目です。

| 列 | 型 | 意味 |
|---|---|---|
| `line_code`・`inspection_type`・`inspection_process_code`・`item_code` | STRING | 検査項目のキー |
| `item_name` | STRING | 項目名（`出力軸トルク1` など） |
| `unit` | STRING | 単位 |
| `lower_limit` / `upper_limit` | DOUBLE | 規格の下限・上限 |

### `product_master`（品目マスタ）

1行が1品目です。機種4つ×仕向け4つ×2型の32行で、規模によらず同じです。

| 列 | 型 | 意味 |
|---|---|---|
| `product_code` | STRING | 品目（`DU120S-EU1` など） |
| `product_name` | STRING | 品目名（`DU-120S 欧州向け 1型` など） |
| `model` | STRING | 機種（`DU-100`・`DU-110`・`DU-120S`・`DU-130H`） |
| `destination` | STRING | 仕向け（`JP`＝国内、`NA`＝北米、`EU`＝欧州、`AS`＝アジア） |
| `project` | STRING | プロジェクト（`PJ-A`〜`PJ-F`） |
| `category` | STRING | カテゴリ（`標準`・`小型`・`高出力`） |

## 表のつながり

```
inspection_header (unit_serial, inspection_type, inspection_process_code) ──< inspection_item
inspection_header (product_code) >── product_master
inspection_item (line_code, inspection_type, inspection_process_code, item_code) >── item_master
                                                                   ※ line_code はヘッダーから取る
```

## 値の作り方

- 測定値：項目ごとに中心値と規格の幅（上下限）を決め、正規分布で作る。σ は「規格の幅の半分 ÷ k」、k は項目ごとに 3.5〜5.0 の一様乱数（Cpk ≒ 1.2〜1.7）。ふだんの NG はごくわずか。
- 判定：測定値が上下限の外なら `first_judge=1`。NG の項目は再検査し、その値で `retest_judge` を決める。多くは再検査で OK になる。テスタのずれ（校正のずれ・テスタの差）とロットのずれは、再検査でも残る。
- 時刻：2直のそれぞれで台を等間隔に並べ、1台ずつタクトの ±0.2 倍の範囲で前後にずらす。2直の終わりの台は次の日の 0時台に検査される。

### 仕込み（答えのある傾向）

日は「landing の最後の日」から数えます。規模を変えても、04章で翌日分を流すと傾向が見えます。

| 仕込み | 内容 | 見つけ方 |
|---|---|---|
| 1. 検査機の校正のずれ | `L02` の完成検査 `E2` のテスタ `E2-L02-T1` だけ、「出力軸トルク」の値が landing の最後の日の 13時から上へずれる（1日で +3σ）。初回の NG は、翌日分で約3割、その次の日で約6割になる。再検査でもずれが残るので、総合判定の NG も増える | 04章で翌日分を流すと見える。テスタごとに比べると T1 だけと分かる。06章の Genie Agent で、検査機の校正記録・不具合報告書とつなぐ |
| 2. 部品のロット | `L03` で landing の最後の2日に、ベアリングのロット `LB-1105` を組んだユニット（約4割）は、完成検査の「振動レベル」がずれて、ばらつく | ヘッダーの `bearing_lot` で集計する（06章の Genie Agent に聞く） |
| 3. 機種 | 出荷検査の「外観」の初回 NG が、機種 `DU-120S` に偏る（約8%。ほかの機種はほぼ 0） | ヘッダーの `product_code` で品目マスタとつなぎ、`model` で集計する（02章の最後の問い） |
| 4. テスタの差 | 同じ機種・同じ項目でも、`L04` の完成検査 `E3` のテスタ `E3-L04-T2` は「絶縁抵抗」をいつも低めに出す（−1.5σ）。規格の中に収まることが多く、NG だけを見ても気づきにくい | ライン・テスタごとに測定値の平均と分布を比べる（06章の Genie Agent、07章のアプリ・ダッシュボード、付録 A5） |

### 元のシステムの出力の癖（02章の読み込みの設定と AUTO CDC で吸収するもの）

| 癖 | 入れた量 | 02章での吸収のしかた |
|---|---|---|
| 再検査の結果を入れた行が、翌日の抽出にもう一度出る。当日に届く行は再検査の前（`retest_count` が 0、明細の再検査の列が `NULL`）で、翌日に届く行は `updated_at` が新しい（ヘッダーも明細も） | 再検査した検査の約3割 | キーごとに `updated_at` が一番新しい行を残す（AUTO CDC）。キーはヘッダーが `unit_serial`・`inspection_type`・`inspection_process_code`、明細はこれに `item_code` を足したもの |
| 測定値が数値でない（`N/A`・`---`・`該当なし`） | 約0.2% | `schemaHints` で `first_value DOUBLE` にすると NULL になり、元の文字は `_rescued_data` の列に残る。期待値 `value_is_number`（`_rescued_data IS NULL`）で件数を記録する |
| NULL が文字列 `NULL` | すべて | `read_files` の `nullValue => 'NULL'` |
| 夜中の検査で、`tested_at` が翌日の 0時台 | 2直の終わり | フォルダの日付は列 `day`（届いた日）として読まれる。メトリクスビューの `day` は `date(tested_at)`（検査の日） |

## Gold の1表（02章で作る）

全工程の検査を「1台 × 1検査工程 × 1項目」の粒度で1つの表 `gold_inspection_item`（マテリアライズドビュー、`CLUSTER BY (unit_serial)`）にまとめます。ファイルは `delta.targetFileSize` で 16 MB ほどに分けます（1つのファイルのままだと、製造番号で引くときに読み飛ばせないため）。05章の Lakehouse//RT も、この表を製造番号で引きます。直行率・NG 率は、この表の上のメトリクスビュー `mv_inspection` で定義します。

- 結合：Silver のヘッダー・明細・検査項目マスタ・品目マスタ。
- 主な列：`unit_serial`、`inspection_type`、`inspection_process_code`、`tester_id`、`plant_code`、`line_code`、`product_code`、`model`・`destination`（品目マスタから）、`bearing_lot`、`day`（届いた日）、`item_code`、`item_name`、`unit`、`tested_at`、`first_value`・`first_judge`（初回の値と判定）、`retest_value`・`retest_judge`（最後の再検査の値と判定）、`retest_count`（ヘッダーから）、`total_judge`（ヘッダーから）、`lower_limit`・`upper_limit`（規格の上下限）。
- メトリクスビュー `mv_inspection`（Gold の明細の粒度）：台数 `units`（製造番号の数）、直行率 `first_pass_yield`、検査数 `inspections`、NG 率 `ng_rate`（初回 NG ÷ 検査数）、平均 `mean_value`。直行率は「集計の範囲（ライン、日、検査の種類など）の中で、初回の判定（`first_judge`）に NG が1つもない台の割合」で、`1 - COUNT(DISTINCT unit_serial) FILTER (WHERE first_judge = 1) / COUNT(DISTINCT unit_serial)`。再検査で OK になった台は直行に数えない。切り口は `day`（`date(tested_at)`）、`line_code`、`inspection_type`、`tester_id`、`model`、`destination`、`bearing_lot`、`item_name`。どの項目にも `display_name`（日本語の名前）、`comment`、`synonyms`（日本語と英語の言い換え。例：直行率＝初回合格率・FPY）、`format`（割合・件数・日付）を付ける。

## 文書の PDF（03章・06章）

`src/factory_handson/docs.py` が作り、`docs/pdf/<種類>/<文書番号>_<名前>_rev<版>.pdf` にコミットしてあります（`python -m factory_handson.cli docs --out docs/pdf`。`pip install '.[docs]'` で plutoprint と Pillow を入れる）。名前・値・人の名字・印影はすべて架空です。合わせて15本、16ページです。工作図・QC工程表・工程 FMEA（`src/factory_handson/docs_eng.py`）は付録の章で読みます。

| 種類 | 文書 | 向き | 結び付く仕込み |
|---|---|---|---|
| `spec` | QS-101〜104：検査の種類ごとの検査規格書（管理情報、承認の欄、検査項目の表、測定の条件、改訂の履歴） | 横 | 付録 A5 でマスタと突き合わせる。QS-102 だけ rev2 |
| `calibration` | CAL-2026-11：完成検査のテスタ24台の校正の台帳 | 横 | 1（`E2-L02-T1` を 11-04 に校正）、4（`E3-L04-T2` だけ印加電圧が DC 1000 V） |
| `calibration` | CC-2611-004：`E2-L02-T1` のトルク検出器の校正証明書（調整の前と後の4点、拡張不確かさ） | 縦 | 1（校正そのものは合格。設定は対象外と書いてある） |
| `calibration` | CAL-2026-1104：`E2-L02-T1` の校正作業記録票（手で記入してスキャンした見た目） | 縦 | 1（温度補償を ON に戻した確認の欄だけが空欄） |
| `defect` | DR-2026-111：出荷検査の外観の NG が `DU-120S` に多い | 縦 | 3 |
| `defect` | DR-2026-112：`L03` の振動レベルのばらつき（ロット `LB-1105`。8D の様式） | 縦 | 2 |
| `defect` | DR-2026-113：`L02` の E2 で出力軸トルクの NG が増えた（テスタごとの内訳はこれから確かめる、とだけ書く） | 縦 | 1 |
| `change` | 4M-2026-031：`L03` のベアリングのロットを `LB-1105` に切り替えた 4M 変更連絡書 | 縦 | 2（初品の3台は規格の中。11-05 に保留） |
| `drawing` | DW-DU-1000 改D：駆動ユニットの組立図（出力軸まわりの断面、部品欄）。A3 | 横 | 軸方向の隙間 0.250〜0.340 mm ◇（改D で上限を変えた。ECN-2026-027） |
| `drawing` | DW-DU-1040 改B：スペーサの部品図（厚さ 4.000 ±0.010 ◇、平行度・平面度）。A3 | 横 | 厚さが隙間を決める |
| `qc-plan` | QC-DU-01 rev3：QC工程表（OP00〜OP70 の管理項目・規格・測定器・異常時の処置） | 横 | 1・4（温度補償と印加電圧の始業点検）、2（受入と 4M の初品） |
| `fmea` | PF-DU-01 rev4：工程 FMEA（AIAG-VDA に倣い、RPN ではなく AP） | 横 | 1（温度補償の戻し忘れは検出が弱く AP＝H）、2（4M。DR-2026-112 を受けて見直した）、3（DR-2026-111 を受けて見直した）、4（印加電圧） |

- 付録 A5 の題材：QS-102 は rev2（2026-10-15）で「隙間」の上限を 0.350 mm から 0.340 mm に変えましたが、検査項目マスタは 0.350 のままです。規格書とマスタの上下限が違うのはこの1か所だけです（`docs.SPEC_CHANGES`）。合成データの値はマスタの上下限で判定しているので、新しい上限を超える隙間は規模 `s` で 12,000 件のうち1件です。
- 文書をまたぐ仕掛け：隙間の上限は組立図 改D と QS-102 rev2 では 0.340 mm です。QC工程表 rev3 は組立図の改C を引いていて 0.350 mm のままで、検査項目マスタと同じ値です。工程 FMEA には「ECN-2026-027 の上限を QC工程表とマスタに反映する」処置が、期日を過ぎて未完了のまま残っています。図面・規格書・QC工程表・マスタを並べると、03章の食い違いの元が分かります。
- 番号のつながり：規格書の図面番号（`DW-DU-1000 改D` など）、工程番号（`OP10`〜`OP70`。検査工程ごと）、特殊特性の記号（◆・◇）、測定器の管理番号（`TQ-L02-E2-1` など）を、校正の台帳・証明書・作業記録票、不具合報告書の関連する文書の欄、4M 変更の変更管理番号、工作図・QC工程表・工程 FMEA とつないであります。番号が文書の間で合うことは `tests/test_docs_eng.py` で確かめます。
- スキャン風の1本：HTML（記入した字は手書き風の書体）を 150 dpi の画像にし、紙の色、とじ側の影、0.8° の傾き、インクのかすれ、ざらつきを足して、画像だけの PDF にします（テキストの層なし。`ai_parse_document` が OCR で読む）。
- 図面：JIS B 0001:2019 に倣い、表題欄を右下に置き、第三角法で、線の太さを細線・太線・極太線＝1:2:4（0.175・0.35・0.7 mm）にしました。FreeCAD は使わず、SVG を HTML に埋めて plutoprint で PDF にします。
- 書体：BIZ UDPゴシック・BIZ UDP明朝・よもぎ（手書き風）。どれも SIL Open Font License で、作るときに `build/fonts` に取ってきます（ライセンスの文 `OFL.txt` も一緒。リポジトリには入れない）。PDF には使った字だけが埋め込まれます。
- 文書の日付と件数は、既定の日数（`days=3`。規模 `s`）の合成データに合わせてあります。割合は規模 `m` でもほぼ同じです。`l`・`tb` では仕込みの日が後ろにずれるので、文書の日付とは合いません。
- 文書に書いた件数が合成データと同じことは、`tests/test_docs.py` で確かめます。

## リポジトリに入れないもの

- 合成データの出力（`build/`、`*.csv`、`*.parquet` など）。`.gitignore` と `dev/check_denylist.py` で止める。
- 元のデータの名前と値。名前の対応表を作るときは、リポジトリの外（禁止語の一覧と同じフォルダ）に置く。
