# 合成データの設計

工場の検査システムが毎日 CSV で出すデータと同じ形の、合成データの設計です。名前と値はすべて架空です。
作るのは `src/factory_handson/synth.py`（乱数のシードは固定。同じ設定からは同じファイルができる）。

```bash
python -m factory_handson.cli data --out build/synth --scale 1.0   # build/ はコミットしない
```

## 題材

- 製品：架空の駆動ユニット DU シリーズ（機種 `DU-100`・`DU-110`・`DU-120S`・`DU-130H`）
- 工場とライン：`P01`（`L01`・`L02`）、`P02`（`L03`・`L04`）
- 生産：1ライン1日 300台（`scale=1.0`）。2直（6:30〜15:15、15:30〜0:15）
- 期間：2026-11-02（月）から3日分を `landing/` に、続く2日分を `future/`（04章で「翌日に届く」分）に置く
- 製造番号 `unit_serial`：`U<ラインの番号><YYMMDD><連番4桁>`（例 `U022611040123`）

工程は次の4つです（1台が流れる順）。

| 工程 | 記号 | ステーション | 1ステーションの項目 | 組立の開始からの時間 |
|---|---|---|---|---|
| サブユニット検査 | `sub` | `B1` | 60 | −30分（サブユニットは先に作る） |
| 組立検査 | `asm` | `A1`・`A2` | 10 | 0分 |
| 完成検査 | `eol` | `E1`・`E2`・`E3` | 14 | +40分 |
| 出荷検査 | `out` | `F1` | 20 | +120分 |

## フォルダとファイル

元のシステムの出力に合わせ、表ごと・工場ごと・ラインごと・日ごとのフォルダに、1本の CSV を置きます。

```
landing/
  inspection/<表>/plant=<工場>/line=<ライン>/dt=<YYYY-MM-DD>/<工場>_<ライン>_<日付>_<8桁の16進>.csv
  master/<表>/snapshot=<YYYY-MM-DD>/<表>_<連番>.csv
future/
  inspection/...（翌日以降の分。04章で landing/ にコピーする）
manifest.json  … 設定と、表ごとの行数
```

- 文字コードは UTF-8、改行は LF（品番マスタだけ CRLF）。1行目は列名。
- 値は引用符で囲まない（値にカンマがあると列がずれる。癖の1つ）。
- NULL は文字列 `NULL`。一部の列は空文字も混ざる。

## 表の一覧

Bronze はすべての列を文字列で取り込みます。下の「型」は Silver で付ける型です。

### 検査結果（工程ごとにヘッダーと明細。8本）

`<工程>_result` はヘッダーで、1行が1台×1ステーションです。

| 列 | 型 | 意味 |
|---|---|---|
| `plant_code` | STRING | 工場（`P01`・`P02`） |
| `line_code` | STRING | ライン（`L01`〜`L04`） |
| `station_code` | STRING | ステーション（`E1` など） |
| `unit_serial` | STRING | 製造番号 |
| `tested_at` | TIMESTAMP | 検査の日時 |
| `test_ymd` / `test_hms` | STRING | 検査の日付・時刻（`YYYYMMDD`・`HHMMSS`。`tested_at` と同じ時点） |
| `abort_flag` | INT | 検査の中断（0／1） |
| `product_code` | STRING | 製品品番（品番マスタの `製品品番`） |
| `model_code` | STRING | 機種コード（品番マスタの `機種コード`） |
| `tester_id` | STRING | 検査装置の ID |
| `rework_count` | INT | 手直しの回数 |
| `retest_count` | INT | 再検査の回数 |
| `spec_no` | STRING | 規格の番号（多くは NULL） |
| `run_pattern` | STRING | 運転パターンの番号（多くは NULL） |
| `total_judge` | INT | 総合判定（0＝OK、1＝NG。再検査のあとの結果） |
| `operator_code` | STRING | 作業者のコード（架空） |
| `trace_key`（`eol`・`out`）／`model_key`（`asm`・`sub`） | STRING | ユニットの台帳とつなぐキー |
| `updated_at` | TIMESTAMP | 行の更新日時（再検査で新しくなる） |
| `updated_pgm` / `updated_by` | STRING | 更新したプログラム・利用者 |

`<工程>_measure` は明細で、1行が1台×1ステーション×1項目です。

| 列 | 型 | 意味 |
|---|---|---|
| `plant_code`・`line_code`・`station_code`・`unit_serial` | STRING | ヘッダーと同じ |
| `item_code` / `item_sub1` / `item_sub2` | STRING | 検査項目のキー（検査項目マスタとつなぐ） |
| `tested_at`・`test_ymd`・`test_hms` | | ヘッダーと同じ |
| `first_judge` | INT | 初回の判定（0＝OK、1＝NG） |
| `first_value` | DOUBLE | 初回の測定値（文字列で届く。`+012.345` のような形や、`N/A` も混ざる） |
| `retest_judge` / `retest_value` | INT / DOUBLE | 再検査の判定・測定値（再検査しなければ NULL） |
| `lower_limit` / `upper_limit` | DOUBLE | 規格の下限・上限 |
| `step_no` / `step_name` | STRING | 検査の手順の番号・名前 |
| `trace_key`／`model_key` | STRING | ヘッダーと同じ |
| `updated_at`・`updated_pgm`・`updated_by` | | ヘッダーと同じ |

`sub_measure` には次の段階で `special_flag`・`special_name`（特別な検査の区分・名前）を足す。

### マスタ

| 表 | 1行 | 主な列 | 行数の目安 |
|---|---|---|---|
| `<工程>_item`（4本） | ライン×ステーション×検査項目 | `line_code`・`station_code`・`item_code`・`item_sub1`・`item_sub2`、`item_name_full`、`item_name`、`unit`、`updated_*` | 合わせて約 480 |
| `spec_limits` | ライン×工程×検査項目 | `line_code`・`proc`・`item_code`、`item_name`、`unit`、`lower_limit`・`upper_limit`、`digits`（小数の桁）、`scale`、`updated_*` | 約 570 |
| `product_master` | 製品品番 | `カテゴリ`・`モデル`・`機種コード`・`プロジェクト`・`仕向け`・`製品品番`・`顧客品番`（列名が日本語） | 4 |
| `tester_part`（次の段階） | 検査装置のコード | 装置のコード、部品のコード、部品の名前 | 数十 |
| `station_check_map`（次の段階） | ステーション×部品 | ステーション、部品、検査の区分 | 数百 |
| `station_group`（次の段階） | ステーション | ステーションのグループ、表示の順 | 数十 |
| `part_station`（次の段階） | 部品×ステーション | 部品、ステーション | 数十 |

### 部品とユニット

| 表 | 1行 | 主な列 |
|---|---|---|
| `unit_parts` | 1台×組み付けた部品 | `plant_code`・`unit_serial`・`part_code`・`seq`、`assembled_at`、`part_name`（ベアリング・ギヤ・ハウジング）、`part_serial`、`ship_hold_flag`、`lot_no`、`updated_*` |
| `unit_trace` | 1台 | `plant_code`・`unit_serial`、`tested_at`、`sub_unit_no`、`initial_weight`、`product_code`、`build_type`、`trace_key`、`line_code`、`updated_*` |

## 表のつながり

```
product_master.製品品番 ──< <工程>_result.product_code
<工程>_result (plant_code, line_code, station_code, unit_serial) ──< <工程>_measure
<工程>_measure (line_code, station_code, item_code) >── <工程>_item       ※約15%はマスタにない
<工程>_measure (line_code, item_code) >── spec_limits (line_code, item_code, proc)
unit_trace.unit_serial ──< <工程>_result.unit_serial（全工程で同じ製造番号）
unit_trace.trace_key ── eol_result.trace_key ・ out_result.trace_key
unit_parts.unit_serial >── unit_trace.unit_serial（1台に部品3つ）
```

## 行数の目安（`scale=1.0`、5日分の合計）

| 表 | 行数 |
|---|---:|
| `asm_result` / `asm_measure` | 1.2万 / 12万 |
| `sub_result` / `sub_measure` | 0.6万 / 36万 |
| `eol_result` / `eol_measure` | 1.8万 / 25万 |
| `out_result` / `out_measure` | 0.6万 / 12万 |
| `unit_parts` / `unit_trace` | 1.8万 / 0.6万 |
| マスタ | 約 1,100 |
| **合計** | **約 92万行、CSV で約 160MB。手元の PC で約20秒** |

ハンズオンでは `scale` を下げて、00_setup の待ち時間を短くする（例 `scale=0.3` で約30万行）。

## 値の作り方

- 測定値：項目ごとに中心値と規格の幅（上下限）を決め、正規分布で作る。σ は「規格の幅の半分 ÷ k」、k は項目ごとに 3.5〜5.0 の一様乱数（Cpk ≒ 1.2〜1.7）。ふだんの NG はごくわずか。
- 判定：測定値が上下限の外なら `first_judge=1`。NG の項目は再検査し、再検査の値で `retest_judge` を決める。多くは再検査で OK になる。
- 小数の桁：項目ごとの `digits` で丸める。
- 時刻：2直のそれぞれで、1台の間隔をタクトの 0.8〜1.2 倍で揺らす。2直の終わりの台は次の日の 0時台に検査される。
- 乱数：`(シード, 表, 日付, ライン, 製造番号, 項目)` のハッシュから乱数を作る。行の順番や、ほかの表を変えても値は変わらない。

### 仕込み（答えのある傾向）

| 仕込み | 内容 | 見つけ方 |
|---|---|---|
| 1. ドリフト | `L02` の完成検査 `E2` の「出力軸トルク」が、3日目（11/04）の 13時から上へずれる（1日で +3σ）。翌日分から NG が10%を超える | 04章で翌日分を流すと見える。07章で、保全記録（工具の交換）とつなぐ |
| 2. 部品のロット | `L03` で2〜3日目に、ベアリングのロット `LB-1105` を組んだユニット（約4割）は、完成検査の「振動レベル」がばらつく（NG 約6%） | `unit_parts.lot_no` と `eol_measure` をつなぐ（トレーサビリティ） |
| 3. 機種 | 出荷検査の「外観」の NG が、機種 `DU-120S` に偏る | 品番マスタとつなぎ、機種ごとに集計する |

### 元のシステムの出力の癖（Silver で直すもの）

| 癖 | いま | Silver での直し方 |
|---|---|---|
| 重複ファイル（抽出のやり直し）：同じフォルダに同じ中身の2本目 | 入れた（フォルダの約5%） | キーと `updated_at` で重複を除く |
| 再検査の行が、翌日の抽出にもう一度出る（`updated_at` が新しく、再検査の列が入った版） | 入れた（NG の約3割） | キーごとに `updated_at` が一番新しい行を残す |
| 明細の検査項目が、マスタにない | 入れた（約15%） | 左外部結合にし、項目名が NULL の行を数える |
| 測定値が符号付き・ゼロ埋め（`+012.345`） | 入れた（約5%） | `try_cast` |
| 測定値が数値でない（`N/A`・`---`・`該当なし`） | 入れた（約0.2%） | `try_cast` で NULL にし、元の文字列を別の列に残す |
| NULL が文字列 `NULL` | 入れた | `NULLIF(col, 'NULL')` |
| 全角スペースを含む値（項目名） | 入れた（`item_name_full`） | `regexp_replace` で全角スペースも除く（`trim` では消えない） |
| 夜中の検査で、`tested_at` が翌日の 0時台 | 入れた（2直の終わり） | フォルダの日付と `tested_at` の日付を分けて扱う |
| 品番マスタだけ CRLF、列名が日本語 | 入れた | 列名を英語に付け替える |
| 値の中のカンマ（引用符なし）で、列が1つ以上ずれる | **未実装** | 列の数で見分け、別の表に分ける |
| 空文字と `NULL` の混在 | **未実装** | 両方を NULL にする |
| 半角カナ・丸数字・全角英数を含む項目名 | **未実装** | `normalize`（NFKC）で揃える |
| 改行を含む値（1行が2行に割れる） | **未実装** | 列の数で見分ける |
| 明細だけあってヘッダーがない（更新日時が検査日時より前） | **未実装** | 明細側を基準に数える |
| `tested_at` が NULL の行 | **未実装** | 除いて数える |
| 何日も前の検査の行が、更新されて今日の抽出に出る | **未実装** | `tested_at` の日付で集計する |

## リポジトリに入れないもの

- 合成データの出力（`build/`、`*.csv` など）。`.gitignore` と `dev/check_denylist.py` で止める。
- 元のデータの名前と値。名前の対応表を作るときは、リポジトリの外（禁止語の一覧と同じフォルダ）に置く。
