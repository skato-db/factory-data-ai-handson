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
- CSV は UTF-8、改行は LF、1行目は列名です。値はすべて文字列で書きます（Parquet も、列はすべて文字列）。
- NULL は文字列 `NULL` です。

## 表

Bronze はすべての列を文字列で取り込みます。下の「型」は Silver で付ける型です。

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
| 1. 検査機の校正のずれ | `L02` の完成検査 `E2` のテスタ `E2-L02-T1` だけ、「出力軸トルク」の値が landing の最後の日の 13時から上へずれる（1日で +3σ）。初回の NG は、翌日分で約3割、その次の日で約6割になる。再検査でもずれが残るので、総合判定の NG も増える | 04章で翌日分を流すと見える。テスタごとに比べると T1 だけと分かる。07章で、検査機の校正記録・不具合報告書とつなぐ |
| 2. 部品のロット | `L03` で landing の最後の2日に、ベアリングのロット `LB-1105` を組んだユニット（約4割）は、完成検査の「振動レベル」がずれて、ばらつく | ヘッダーの `bearing_lot` で集計する |
| 3. 機種 | 出荷検査の「外観」の初回 NG が、機種 `DU-120S` に偏る（約8%。ほかの機種はほぼ 0） | ヘッダーの `product_code` で品目マスタとつなぎ、`model` で集計する |
| 4. テスタの差 | 同じ機種・同じ項目でも、`L04` の完成検査 `E3` のテスタ `E3-L04-T2` は「絶縁抵抗」をいつも低めに出す（−1.5σ）。規格の中に収まることが多く、NG だけを見ても気づきにくい | ライン・テスタごとに測定値の平均と分布を比べる |

### 元のシステムの出力の癖（Silver で直すもの）

| 癖 | 入れた量 | Silver での直し方 |
|---|---|---|
| 再検査の結果を入れた行が、翌日の抽出にもう一度出る。当日に届く行は再検査の前（`retest_count` が 0、明細の再検査の列が `NULL`）で、翌日に届く行は `updated_at` が新しい（ヘッダーも明細も） | 再検査した検査の約3割 | キーごとに `updated_at` が一番新しい行を残す（AUTO CDC）。キーはヘッダーが `unit_serial`・`inspection_type`・`inspection_process_code`、明細はこれに `item_code` を足したもの |
| 測定値が数値でない（`N/A`・`---`・`該当なし`） | 約0.2% | `try_cast` で NULL にし、元の文字列を別の列に残す |
| NULL が文字列 `NULL` | すべて | `NULLIF(col, 'NULL')` |
| 夜中の検査で、`tested_at` が翌日の 0時台 | 2直の終わり | フォルダの日付と `tested_at` の日付を分けて扱う |

## Gold の1表（02章で作る）

全工程の検査を「製造番号 × 検査項目 × 検査日時」の粒度で1つの表 `gold_inspection_item` にまとめます。推移図はこの表だけを読みます。直行率・NG 率・Cpk はこの表の上のメトリクスビュー2つで定義します。

- 結合：Silver のヘッダー・明細・検査項目マスタ・品目マスタ。
- 主な列：`unit_serial`、`inspection_type`、`inspection_process_code`、`tester_id`、`plant_code`、`line_code`、`product_code`、`model`・`destination`・`project`・`category`（品目マスタから）、`bearing_lot`、`item_code`、`item_name`、`unit`、`tested_at`、`first_value`・`first_judge`（初回の値と判定）、`retest_value`・`retest_judge`（最後の再検査の値と判定）、`retest_count`（ヘッダーから）、`total_judge`（ヘッダーから）、`lower_limit`・`upper_limit`（規格の上下限）。
- メトリクスビュー（台の粒度）：台数と直行率。直行率は「初回判定（`first_judge`）で全項目が OK の台の割合」。集計の範囲（ライン、日、検査の種類など）の中で、`first_judge` が1つも 1 でない製造番号を数え、製造番号の数で割る。再検査で OK になった台は直行に数えない。
- メトリクスビュー（明細の粒度）：初回 NG の件数、NG 率（初回 NG の件数 ÷ 明細の件数）、Cpk（`first_value` と規格の上下限から）。

## 文書の PDF（03章・07章）

`src/factory_handson/docs.py` が作り、`docs/pdf/<種類>/<文書番号>_<名前>_rev<版>.pdf` にコミットしてあります（`python -m factory_handson.cli docs --out docs/pdf`。plutoprint が要る）。名前と値はすべて架空です。合わせて9本、11ページです。

| 種類 | 文書 | 結び付く仕込み |
|---|---|---|
| `spec` | QS-101〜104：検査の種類ごとの検査規格書。上下限は検査項目マスタと同じ値 | 03章でマスタと突き合わせる。QS-103 に、テスタの校正の決まりと絶縁抵抗の印加電圧（DC 500 V） |
| `calibration` | CAL-2026-11：完成検査のテスタの校正の一覧 | 1（`E2-L02-T1` を 11-04 に校正）、4（`E3-L04-T2` だけ印加電圧が DC 1000 V） |
| `calibration` | CAL-2026-1104：`E2-L02-T1` の校正の作業記録 | 1（校正のあと、温度補償を戻した記入がない） |
| `defect` | DR-2026-111：出荷検査の外観の NG が `DU-120S` に多い | 3 |
| `defect` | DR-2026-112：`L03` の振動レベルのばらつき（ロット `LB-1105`） | 2 |
| `defect` | DR-2026-113：`L02` の E2 で出力軸トルクの NG が増えた（テスタごとの内訳はこれから確かめる、とだけ書く） | 1 |

- 文書の日付と割合は、既定の日数（`days=3`。規模 `s`・`m`）の合成データに合わせてあります。`l`・`tb` では仕込みの日が後ろにずれるので、文書の日付とは合いません。
- 文書に書いた割合が合成データと合うことは、`tests/test_docs.py` で確かめます。

## リポジトリに入れないもの

- 合成データの出力（`build/`、`*.csv`、`*.parquet` など）。`.gitignore` と `dev/check_denylist.py` で止める。
- 元のデータの名前と値。名前の対応表を作るときは、リポジトリの外（禁止語の一覧と同じフォルダ）に置く。
