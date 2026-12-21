"""工場の検査データ（合成）を作る。

設計は docs/data-design.md。決まり：

- 表は4本：検査のヘッダー（inspection_header）、検査項目ごとの明細（inspection_item）、検査項目マスタ（item_master）、
  品目マスタ（product_master）。
- ヘッダーは1台×1検査工程で1行（再検査の回数は列 retest_count）。明細は1行に初回と再検査の値・判定を並べる。
- 行は「1日×1ライン×1区切り（units_per_chunk 台）」の単位で作る（chunk）。乱数はその単位のキーから作るので、
  同じ設定からは、どこで・どの順に作っても同じ値になる。手元では generate() が順に、Databricks では
  synth_spark.write_spark() が Spark のタスクに分けて並列に作る（TB 級まで同じ関数）。
- 規模は PRESETS（s・m・l・tb）か Config の値で選ぶ。形式は CSV か Parquet。
- 出力はリポジトリにコミットしない（.gitignore と dev/check_denylist.py で止める）。
"""

from __future__ import annotations

import hashlib
import json
import shutil
from dataclasses import asdict, dataclass, replace
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

NULL = "NULL"  # 元のシステムの出力に合わせ、NULL は文字列 "NULL" で書く（癖）
FORMATS = ("csv", "parquet")


@dataclass(frozen=True)
class Config:
    seed: int = 20261102
    start_date: date = date(2026, 11, 2)  # 最初の日（月曜）
    days: int = 3  # 最初に landing に置く日数
    future_days: int = 2  # 04章で「翌日以降に届く」分（future に置く）
    lines: int = 4  # ラインの数（L01〜）。2本ずつ1つの工場（P01〜）にする
    units_per_line_day: int = 300  # 1ライン1日の台数
    items_per_station: int = 3  # 1ステーションの検査項目の数（3の倍数だと、3つの項目名が同じ数ずつ並ぶ）
    units_per_chunk: int = 2000  # 1つのタスクで作る台数（値はこの区切りで決まるので、規模の中では変えない）


#: 規模の目安（明細の CSV の大きさ。Parquet はこれより小さい）。estimate() で行数と大きさを出せる
PRESETS = {
    "s": Config(),  # 約13万行・約10 MB。ハンズオンの既定
    "m": Config(lines=20, units_per_line_day=1200, items_per_station=6),  # 約500万行・約0.5 GB
    "l": Config(lines=50, units_per_line_day=2400, items_per_station=15, days=8),  # 約1.3億行・約12 GB
    "tb": Config(lines=100, units_per_line_day=2400, items_per_station=17, days=363),  # 約100億行・約1 TB
}


@dataclass(frozen=True)
class Proc:
    code: str
    name_ja: str
    stations: tuple[str, ...]
    offset_min: int  # 組立の開始からの時間（分）


PROCS = {
    "sub": Proc("sub", "サブユニット検査", ("B1",), -30),
    "asm": Proc("asm", "組立検査", ("A1", "A2"), 0),
    "eol": Proc("eol", "完成検査", ("E1", "E2", "E3"), 40),
    "out": Proc("out", "出荷検査", ("F1",), 120),
}
TESTERS_PER_STATION = 2  # 1つの検査工程に検査装置（テスタ）が2台。台ごとに、どちらかで検査する
RERUN_MIN = 30  # 初回で NG の項目がある台は、この分だけあとに同じ検査工程で再検査する（最大2回）

MODELS = ("DU-100", "DU-110", "DU-120S", "DU-130H")  # 架空の駆動ユニット DU シリーズ
CATEGORIES = {"DU-100": "標準", "DU-110": "標準", "DU-120S": "小型", "DU-130H": "高出力"}
DESTINATIONS = (("JP", "国内"), ("NA", "北米"), ("EU", "欧州"), ("AS", "アジア"))  # 仕向け
VARIANTS = 2  # 機種×仕向けごとの品目の数

ITEM_NAMES = {  # (項目名, 単位, 中心値, 規格の幅の半分, 小数の桁)。項目 k は k % 3 番目の名前
    "sub": [
        ("油圧", "MPa", 1.20, 0.10, 3),
        ("リーク量", "mL/min", 2.0, 2.0, 2),
        ("ソレノイド電流", "A", 0.80, 0.08, 3),
    ],
    "asm": [
        ("締付トルク", "N·m", 45.0, 3.0, 2),
        ("圧入荷重", "kN", 12.0, 1.5, 2),
        ("隙間", "mm", 0.30, 0.05, 3),
    ],
    "eol": [
        ("出力軸トルク", "N·m", 250.0, 12.0, 1),
        ("振動レベル", "dB", 62.0, 6.0, 1),
        ("絶縁抵抗", "MΩ", 500.0, 400.0, 0),
    ],
    # 外観は画像検査の点数、ラベル照合は読み取った文字の一致率（どちらも連続値。上下限が丸めで同じにならないこと）
    "out": [("外観", "点", 80.0, 15.0, 1), ("重量", "kg", 38.5, 0.6, 2), ("ラベル照合", "%", 98.0, 2.0, 2)],
}

#: 表の名前（フォルダの名前も同じ）
TABLES = {"header": "inspection_header", "item": "inspection_item"}
HEADER_COLS = [
    "unit_serial",
    "inspection_type",
    "inspection_process_code",
    "tester_id",
    "plant_code",
    "line_code",
    "product_code",
    "bearing_lot",
    "tested_at",
    "total_judge",
    "retest_count",
    "updated_at",
]
ITEM_COLS = [
    "unit_serial",
    "inspection_type",
    "inspection_process_code",
    "item_code",
    "tested_at",
    "first_value",
    "first_judge",
    "retest_value",
    "retest_judge",
    "updated_at",
]
PRODUCT_COLS = ["product_code", "product_name", "model", "destination", "project", "category"]
MASTER_COLS = [
    "line_code",
    "inspection_type",
    "inspection_process_code",
    "item_code",
    "item_name",
    "unit",
    "lower_limit",
    "upper_limit",
]

# ---------------------------------------------------------------- 仕込み（答えのある傾向）
# 日は「landing の最後の日」からの相対で決める（規模を変えても、翌日分から傾向が見える）
# 1. 検査機の校正のずれ：L02 の完成検査（検査工程 E2）のテスタ T1 だけ、出力軸トルクの値が上へずれていく
DRIFT = {
    "line": "L02",
    "inspection_type": "eol",
    "process": "E2",
    "tester": "E2-L02-T1",
    "name": "出力軸トルク",
    "from_hour": 13,
}
# 4. テスタの差：同じ項目でも、L04 の完成検査 E3 のテスタ T2 は、絶縁抵抗をいつも低めに出す（σ の倍数）
TESTER_BIAS = {"tester": "E3-L04-T2", "name": "絶縁抵抗", "sigma": -1.5}
LOT = {"line": "L03", "lot": "LB-1105", "share": 0.4}  # landing の最後の2日に、このロットのベアリングが多い
OUT_MODEL = "DU-120S"  # 出荷検査の外観 NG が、この機種に偏る（品目マスタの model から引く）


def line_codes(cfg: Config) -> list[str]:
    return [f"L{i + 1:02d}" for i in range(cfg.lines)]


def plant_of(line_index: int) -> str:
    return f"P{line_index // 2 + 1:02d}"


def day_of(cfg: Config, di: int) -> date:
    return cfg.start_date + timedelta(days=di)


def shards(cfg: Config) -> int:
    return -(-cfg.units_per_line_day // cfg.units_per_chunk)


def _seed(cfg: Config, *keys) -> int:
    h = hashlib.sha256("|".join(map(str, (cfg.seed, *keys))).encode()).hexdigest()
    return int(h[:15], 16)


# ---------------------------------------------------------------- マスタ


def product_frame() -> pd.DataFrame:
    """品目マスタ（架空。機種×仕向け×VARIANTS 行）。ヘッダーの product_code から機種・仕向けなどを引く。"""
    rows = []
    for mi, model in enumerate(MODELS):
        for di, (dest, dest_ja) in enumerate(DESTINATIONS):
            for v in range(1, VARIANTS + 1):
                code = f"{model.replace('-', '')}-{dest}{v}"
                project = f"PJ-{chr(ord('A') + (mi * 2 + di + v) % 6)}"
                rows.append((code, f"{model} {dest_ja}向け {v}型", model, dest, project, CATEGORIES[model]))
    return pd.DataFrame(rows, columns=PRODUCT_COLS)


def items(cfg: Config) -> pd.DataFrame:
    """検査項目と規格値（ライン×工程×ステーション×項目）。k_sigma は「規格の幅の半分 ÷ σ」（Cpk ≒ k/3）。"""
    rows = []
    for line in line_codes(cfg):
        for pc, proc in PROCS.items():
            for st in proc.stations:
                for k in range(cfg.items_per_station):
                    name, unit, nominal, half, digits = ITEM_NAMES[pc][k % 3]
                    k_sigma = np.random.default_rng(_seed(cfg, "item", line, pc, st, k)).uniform(3.5, 5.0)
                    rows.append(
                        (line, pc, st, f"{st}-{k:03d}", f"{name}{k // 3 + 1}", name, unit)
                        + (nominal, half, digits, k_sigma)
                    )
    cols = [
        "line_code",
        "inspection_type",
        "inspection_process_code",
        "item_code",
        "item_name",
        "base_name",
        "unit",
    ]
    return pd.DataFrame(rows, columns=cols + ["nominal", "half_width", "digits", "k_sigma"])


def master_frame(cfg: Config) -> pd.DataFrame:
    it = items(cfg)
    out = it[MASTER_COLS[:6]].copy()
    out["lower_limit"] = _fmt(it["nominal"] - it["half_width"], it["digits"])
    out["upper_limit"] = _fmt(it["nominal"] + it["half_width"], it["digits"])
    return out


# ---------------------------------------------------------------- 検査結果（1つの区切り）


def _fmt(values, digits) -> np.ndarray:
    """数値を、桁ごとに決まった小数の桁の文字列にする。"""
    values, digits = np.asarray(values, dtype=float), np.asarray(digits)
    out = np.empty(len(values), dtype=object)
    for d in np.unique(digits):
        m = digits == d
        out[m] = np.char.mod(f"%.{int(d)}f", values[m])
    return out


def _ts(t: np.ndarray) -> np.ndarray:
    """datetime64[s] の配列を 'YYYY-MM-DD HH:MM:SS' の文字列にする。"""
    return np.char.replace(np.datetime_as_string(t, unit="s"), "T", " ")


def chunk(
    cfg: Config, di: int, li: int, shard: int, it: pd.DataFrame | None = None
) -> dict[str, pd.DataFrame]:
    """1日（di）×1ライン（li）×1区切り（shard）のヘッダーと明細を作る（キーは "header"・"item"）。

    列 file_day は、その行が届く日。再検査を入れた版の一部は、翌日の抽出にもう一度出る。
    """
    it = items(cfg) if it is None else it
    line = line_codes(cfg)[li]
    d = day_of(cfg, di)
    n_day = cfg.units_per_line_day
    idx = np.arange(shard * cfg.units_per_chunk, min(n_day, (shard + 1) * cfg.units_per_chunk))
    n = len(idx)
    if n == 0:
        return {
            "header": pd.DataFrame(columns=HEADER_COLS + ["file_day"]),
            "item": pd.DataFrame(columns=ITEM_COLS + ["file_day"]),
        }
    rng = np.random.default_rng(_seed(cfg, "chunk", di, li, shard))
    last_landing = cfg.days - 1

    # 台：品目（機種は品目マスタから）、ベアリングのロット、組立の開始時刻（2直。6:30〜と15:30〜に、タクトを揺らして流す）
    products = product_frame()
    pi = rng.integers(0, len(products), n)
    product = products["product_code"].to_numpy()[pi]
    model = products["model"].to_numpy()[pi]
    lot_hit = (
        (line == LOT["line"]) & (di in (last_landing - 1, last_landing)) & (rng.random(n) < LOT["share"])
    )
    lot = np.where(lot_hit, LOT["lot"], np.char.add("LB-", rng.integers(1100, 1200, n).astype(str)))
    per = max(n_day // 2, 1)
    takt = 8.75 * 3600 / per
    second_shift = idx >= per
    pos = np.where(second_shift, idx - per, idx)
    base = np.datetime64(d.isoformat()) + np.where(second_shift, 15 * 3600 + 1800, 6 * 3600 + 1800).astype(
        "timedelta64[s]"
    )
    start = base + ((pos + 1 + rng.uniform(-0.2, 0.2, n)) * takt).astype("timedelta64[s]")
    serial = np.char.add(f"U{line[1:]}{d:%y%m%d}", np.char.zfill(idx.astype(str), 5))

    heads, rows = [], []
    drift_start = np.datetime64(day_of(cfg, last_landing).isoformat()) + np.timedelta64(
        DRIFT["from_hour"], "h"
    )
    unit = {"serial": serial, "product": product, "model": model, "lot": lot, "lot_hit": lot_hit}
    ctx = {"cfg": cfg, "di": di, "li": li, "line": line, "rng": rng, "drift_start": drift_start}
    for pc, proc in PROCS.items():
        for si, st in enumerate(proc.stations):
            sit = it[
                (it["line_code"] == line)
                & (it["inspection_type"] == pc)
                & (it["inspection_process_code"] == st)
            ]
            tester = np.char.add(f"{st}-{line}-T", (rng.integers(0, TESTERS_PER_STATION, n) + 1).astype(str))
            t_st = start + np.timedelta64(proc.offset_min + si * 3, "m")
            head, item = _station(ctx, pc, st, sit, unit, tester, t_st)
            heads.append(head)
            rows.append(item)
    return {"header": pd.concat(heads, ignore_index=True), "item": pd.concat(rows, ignore_index=True)}


def _out(v, lo, hi):
    return (v < lo) | (v > hi)


def _station(ctx, pc, st, sit, unit, tester, t_st):
    """1つの検査工程のヘッダーと明細（初回と再検査を1行に並べる）。"""
    cfg, di, li, line, rng = (ctx[k] for k in ("cfg", "di", "li", "line", "rng"))
    n, k = len(t_st), len(sit)
    serial, model, lot_hit = unit["serial"], unit["model"], unit["lot_hit"]
    nominal = sit["nominal"].to_numpy()[None, :]
    half = sit["half_width"].to_numpy()[None, :]
    sigma = half / sit["k_sigma"].to_numpy()[None, :]
    names = sit["base_name"].to_numpy()[None, :]
    drift = np.zeros((n, k))
    spread = np.ones((n, k))
    if (
        line == DRIFT["line"] and pc == DRIFT["inspection_type"] and st == DRIFT["process"]
    ):  # 検査機の校正のずれ
        hours = (t_st - ctx["drift_start"]).astype("timedelta64[s]").astype(float) / 3600
        ramp = np.minimum(np.maximum(hours, 0) / 24 * 3.0, 4.0) * (tester == DRIFT["tester"])
        drift = ramp[:, None] * (names == DRIFT["name"])
    drift = (
        drift
        + (tester == TESTER_BIAS["tester"])[:, None] * (names == TESTER_BIAS["name"]) * TESTER_BIAS["sigma"]
    )  # テスタの差
    if pc == "eol":  # ロットの仕込み：振動レベルがずれて、ばらつく
        hit = lot_hit[:, None] & (names == "振動レベル")
        drift, spread = np.where(hit, 1.0, drift), np.where(hit, 2.5, spread)
    if pc == "out":  # 機種の仕込み：外観がばらつく
        spread = np.where((model == OUT_MODEL)[:, None] & (names == "外観"), 2.2, spread)
    lo, hi = nominal - half, nominal + half
    value = nominal + drift * sigma + rng.standard_normal((n, k)) * sigma * spread
    ng = _out(value, lo, hi)
    # 再検査：初回 NG の項目を同じテスタで測り直す。まだ NG なら、もう一度（2回目）。明細には最後の再検査の値を入れる。
    # ずれ（校正・テスタの差・ロット）は再検査でも残る。ばらつき（spread）は残らない
    r1 = nominal + drift * sigma + rng.standard_normal((n, k)) * sigma
    r2 = nominal + drift * sigma + rng.standard_normal((n, k)) * sigma
    twice = ng & _out(r1, lo, hi)
    retest = np.where(twice, r2, r1)
    retest_ng = ng & _out(retest, lo, hi)
    retest_count = np.where(twice.any(axis=1), 2, np.where(ng.any(axis=1), 1, 0))
    later = (retest_count > 0) & (rng.random(n) < 0.3) & (di + 1 < cfg.days + cfg.future_days)  # 翌日に出る
    odd = rng.random((n, k)) < 0.002  # 数値でない測定値（癖）

    upd = t_st + np.timedelta64(5, "m") + (retest_count * RERUN_MIN).astype("timedelta64[m]")
    head = pd.DataFrame(
        {
            "unit_serial": serial,
            "inspection_type": pc,
            "inspection_process_code": st,
            "tester_id": tester,
            "plant_code": plant_of(li),
            "line_code": line,
            "product_code": unit["product"],
            "bearing_lot": unit["lot"],
            "tested_at": _ts(t_st),
            "total_judge": retest_ng.any(axis=1).astype(int).astype(str),
            "retest_count": retest_count.astype(str),
            "updated_at": _ts(upd),
            "file_day": di,
        }
    )
    digits = np.broadcast_to(sit["digits"].to_numpy()[None, :], (n, k)).ravel()
    v = _fmt(value.ravel(), digits)
    v[odd.ravel()] = np.array(["N/A", "---", "該当なし"], dtype=object)[rng.integers(0, 3, odd.sum())]
    rv = np.where(ng.ravel(), _fmt(retest.ravel(), digits), NULL)
    rj = np.where(ng.ravel(), retest_ng.ravel().astype(int).astype(str), NULL)
    item = pd.DataFrame(
        {
            "unit_serial": np.repeat(serial, k),
            "inspection_type": pc,
            "inspection_process_code": st,
            "item_code": np.tile(sit["item_code"].to_numpy(), n),
            "tested_at": np.repeat(_ts(t_st), k),
            "first_value": v,
            "first_judge": ng.ravel().astype(int).astype(str),
            "retest_value": rv,
            "retest_judge": rj,
            "updated_at": np.repeat(_ts(upd), k),
            "file_day": di,
        }
    )
    if later.any():
        # 当日の抽出は再検査を入れる前の版（再検査の列が NULL）。翌日の抽出に、再検査を入れた版が
        # updated_at を新しくして、もう一度出る（ヘッダーも明細も）
        first_upd = _ts(t_st + np.timedelta64(5, "m"))
        nxt_upd = _ts(upd + np.timedelta64(1, "D"))
        nh = head[later].copy()
        nh["file_day"], nh["updated_at"] = di + 1, nxt_upd[later]
        head.loc[later, "retest_count"] = "0"
        head.loc[later, "total_judge"] = "1"
        head.loc[later, "updated_at"] = first_upd[later]
        lt = np.repeat(later, k)
        ni = item[lt].copy()
        ni["file_day"], ni["updated_at"] = di + 1, np.repeat(nxt_upd, k)[lt]
        item.loc[lt, ["retest_value", "retest_judge"]] = NULL
        item.loc[lt, "updated_at"] = np.repeat(first_upd, k)[lt]
        head = pd.concat([head, nh], ignore_index=True)
        item = pd.concat([item, ni], ignore_index=True)
    return head, item


def chunk_keys(cfg: Config, lo: int, hi: int) -> list[tuple[int, int, int]]:
    """届く日が [lo, hi) の行を作るのに要る区切り（前の日の区切りから、翌日に届く再検査の行が出る）。"""
    return [
        (di, li, s) for di in range(max(lo - 1, 0), hi) for li in range(cfg.lines) for s in range(shards(cfg))
    ]


def rows_for(cfg: Config, table: str, key: tuple[int, int, int], lo: int, hi: int, it=None) -> pd.DataFrame:
    """1つの区切りから、届く日が [lo, hi) の行だけを返す（table は "header" か "item"。列 day に届く日）。"""
    df = chunk(cfg, *key, it=it)[table]
    fd = df.pop("file_day").astype(int)
    keep = (fd >= lo) & (fd < hi)
    df = df[keep].copy()
    df["day"] = [day_of(cfg, int(x)).isoformat() for x in fd[keep]]
    return df


# ---------------------------------------------------------------- 規模の見積もり


def estimate(cfg: Config) -> dict:
    """行数と、CSV の大きさの目安（明細1行 約95バイト、ヘッダー1行 約90バイト）。"""
    units = cfg.lines * cfg.units_per_line_day * (cfg.days + cfg.future_days)
    stations = sum(len(p.stations) for p in PROCS.values())
    item = units * stations * cfg.items_per_station
    header = units * stations
    return {
        "units": units,
        "header_rows": header,
        "item_rows": item,
        "csv_gb": round((item * 95 + header * 90) / 1e9, 2),
    }


# ---------------------------------------------------------------- 手元で書く（小さい規模）


#: Parquet で型を付ける列（列名 → 型）。CSV は元のシステムの出力に合わせて、すべて文字列のまま書く
PARQUET_TYPES = {
    "tested_at": "timestamp",
    "updated_at": "timestamp",
    "first_value": "double",
    "retest_value": "double",
    "lower_limit": "double",
    "upper_limit": "double",
    "first_judge": "int",
    "retest_judge": "int",
    "total_judge": "int",
    "retest_count": "int",
}


def typed_for_parquet(df: pd.DataFrame) -> pd.DataFrame:
    """Parquet に書く前に型を付ける。文字列の NULL は本当の NULL に、数値でない測定値（N/A など）は NULL になる。

    Parquet の列が文字列のままだと、02章の read_files の schemaHints は型を変えずに、値を _rescued_data に回すため。
    """
    out = df.astype(str).replace(NULL, None)
    for col, kind in PARQUET_TYPES.items():
        if col not in out:
            continue
        if kind == "timestamp":
            out[col] = pd.to_datetime(out[col], errors="coerce").astype(
                "datetime64[us]"
            )  # Spark はナノ秒を読めない
        elif kind == "double":
            out[col] = pd.to_numeric(out[col], errors="coerce").astype("float64")
        else:
            out[col] = pd.to_numeric(out[col], errors="coerce").astype("Int64")
    return out


def _write(df: pd.DataFrame, path: Path, fmt: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if fmt == "csv":
        df.to_csv(path, index=False, lineterminator="\n")
    else:
        typed_for_parquet(df).to_parquet(path, index=False)


def generate(out: str | Path, cfg: Config | None = None, fmt: str = "csv", clean: bool = True) -> dict:
    """out の下に landing/（最初の日数分と2つのマスタ）と future/（翌日以降）を作り、行数の一覧を返す。

    フォルダは <表>/day=<YYYY-MM-DD>/ で、1日1ファイル（Spark で書くときは、1日に複数のファイル）。
    """
    cfg = cfg or Config()
    assert fmt in FORMATS, fmt
    out = Path(out)
    if clean and out.exists():
        shutil.rmtree(out)
    it = items(cfg)
    products = product_frame()
    counts = {
        **{name: 0 for name in TABLES.values()},
        "item_master": len(it),
        "product_master": len(products),
    }
    _write(master_frame(cfg), out / f"landing/item_master/item_master.{fmt}", fmt)
    _write(products, out / f"landing/product_master/product_master.{fmt}", fmt)
    for root, lo, hi in (("landing", 0, cfg.days), ("future", cfg.days, cfg.days + cfg.future_days)):
        for table, name in TABLES.items():
            frames = [rows_for(cfg, table, key, lo, hi, it) for key in chunk_keys(cfg, lo, hi)]
            df = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
            for day, g in df.groupby("day", sort=True):
                _write(g.drop(columns="day"), out / f"{root}/{name}/day={day}/{name}_{day}.{fmt}", fmt)
                counts[name] += len(g)
    manifest = {"config": config_dict(cfg), "format": fmt, "rows": counts}
    (out / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return manifest


def config_dict(cfg: Config) -> dict:
    return {**asdict(cfg), "start_date": cfg.start_date.isoformat()}


def config_from(size: str = "s", **overrides) -> Config:
    """規模の名前（PRESETS）から設定を作る。overrides で値を変えられる。"""
    return replace(PRESETS[size], **overrides)
