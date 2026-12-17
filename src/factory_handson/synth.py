"""工場の検査データ（合成）を作る。

設計は docs/data-design.md。決まり：

- 表は3本：検査結果のヘッダー（inspection_result）、明細（inspection_measure）、検査項目マスタ（item_master）。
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
TESTERS_PER_STATION = 2  # 1ステーションに検査装置（テスタ）が2台。台ごとに、どちらかで検査する
RERUN_MIN = 30  # 総合判定が NG の台は、この分だけあとに同じステーションでもう一度検査する（回次 2）

MODELS = ("DU-100", "DU-110", "DU-120S", "DU-130H")  # 架空の駆動ユニット DU シリーズ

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

RESULT_COLS = [
    "unit_serial",
    "proc",
    "station_code",
    "tester_id",
    "attempt_no",
    "plant_code",
    "line_code",
    "model",
    "bearing_lot",
    "tested_at",
    "total_judge",
    "updated_at",
]
MEASURE_COLS = [
    "unit_serial",
    "proc",
    "station_code",
    "item_code",
    "attempt_no",
    "tested_at",
    "value",
    "judge",
    "retest_value",
    "retest_judge",
    "updated_at",
]
MASTER_COLS = [
    "line_code",
    "proc",
    "station_code",
    "item_code",
    "item_name",
    "unit",
    "lower_limit",
    "upper_limit",
]

# ---------------------------------------------------------------- 仕込み（答えのある傾向）
# 日は「landing の最後の日」からの相対で決める（規模を変えても、翌日分から傾向が見える）
# 1. 検査機の校正のずれ：L02 の完成検査 E2 のテスタ T1 だけ、出力軸トルクの値が上へずれていく
DRIFT = {
    "line": "L02",
    "proc": "eol",
    "station": "E2",
    "tester": "E2-L02-T1",
    "name": "出力軸トルク",
    "from_hour": 13,
}
# 4. テスタの差：同じ項目でも、L04 の完成検査 E3 のテスタ T2 は、絶縁抵抗をいつも低めに出す（σ の倍数）
TESTER_BIAS = {"tester": "E3-L04-T2", "name": "絶縁抵抗", "sigma": -1.5}
LOT = {"line": "L03", "lot": "LB-1105", "share": 0.4}  # landing の最後の2日に、このロットのベアリングが多い
OUT_MODEL = "DU-120S"  # 出荷検査の外観 NG が、この機種に偏る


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
    cols = ["line_code", "proc", "station_code", "item_code", "item_name", "base_name", "unit"]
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
    """1日（di）×1ライン（li）×1区切り（shard）のヘッダーと明細を作る。

    明細の file_day は、その行が届く日（再検査の行の一部は翌日に届く）。ヘッダーは検査の日に届く。
    """
    it = items(cfg) if it is None else it
    line = line_codes(cfg)[li]
    d = day_of(cfg, di)
    n_day = cfg.units_per_line_day
    idx = np.arange(shard * cfg.units_per_chunk, min(n_day, (shard + 1) * cfg.units_per_chunk))
    n = len(idx)
    empty = {
        "result": pd.DataFrame(columns=RESULT_COLS),
        "measure": pd.DataFrame(columns=MEASURE_COLS + ["file_day"]),
    }
    if n == 0:
        return empty
    rng = np.random.default_rng(_seed(cfg, "chunk", di, li, shard))
    last_landing = cfg.days - 1

    # 台：機種、ベアリングのロット、組立の開始時刻（2直。6:30〜と15:30〜に、タクトを揺らして流す）
    model = np.array(MODELS)[rng.integers(0, len(MODELS), n)]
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

    results, measures = [], []
    drift_start = np.datetime64(day_of(cfg, last_landing).isoformat()) + np.timedelta64(
        DRIFT["from_hour"], "h"
    )
    unit = {"serial": serial, "model": model, "lot": lot, "lot_hit": lot_hit}
    ctx = {"cfg": cfg, "di": di, "li": li, "line": line, "rng": rng, "drift_start": drift_start}
    for pc, proc in PROCS.items():
        for si, st in enumerate(proc.stations):
            sit = it[(it["line_code"] == line) & (it["proc"] == pc) & (it["station_code"] == st)]
            tester = np.char.add(f"{st}-{line}-T", (rng.integers(0, TESTERS_PER_STATION, n) + 1).astype(str))
            t_st = start + np.timedelta64(proc.offset_min + si * 3, "m")
            rows = np.arange(n)
            for attempt in (1, 2):  # 回次 1 で総合判定が NG の台だけ、回次 2 でもう一度検査する
                head, meas, final_ng = _station(ctx, pc, st, sit, unit, rows, tester[rows], t_st, attempt)
                results.append(head)
                measures.append(meas)
                rows, t_st = rows[final_ng], t_st[final_ng] + np.timedelta64(RERUN_MIN, "m")
                if not len(rows):
                    break
    return {
        "result": pd.concat(results, ignore_index=True),
        "measure": pd.concat(measures, ignore_index=True),
    }


def _station(ctx, pc, st, sit, unit, rows, tester, t_st, attempt):
    """1つのステーション・1つの回次のヘッダーと明細。rows は区切りの中の台の番号。総合判定 NG の印も返す。"""
    cfg, di, li, line, rng = (ctx[k] for k in ("cfg", "di", "li", "line", "rng"))
    n, k = len(rows), len(sit)
    serial, model, lot_hit = unit["serial"][rows], unit["model"][rows], unit["lot_hit"][rows]
    nominal = sit["nominal"].to_numpy()[None, :]
    half = sit["half_width"].to_numpy()[None, :]
    sigma = half / sit["k_sigma"].to_numpy()[None, :]
    names = sit["base_name"].to_numpy()[None, :]
    drift = np.zeros((n, k))
    spread = np.ones((n, k))
    if line == DRIFT["line"] and pc == DRIFT["proc"] and st == DRIFT["station"]:  # 検査機の校正のずれ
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
    value = nominal + drift * sigma + rng.standard_normal((n, k)) * sigma * spread
    lo, hi = nominal - half, nominal + half
    ng = (value < lo) | (value > hi)
    retest = nominal + drift * 0.5 * sigma + rng.standard_normal((n, k)) * sigma
    retest_ng = (retest < lo) | (retest > hi)
    later = ng & (rng.random((n, k)) < 0.3) & (di + 1 < cfg.days + cfg.future_days)  # 翌日の抽出に出る
    odd = rng.random((n, k)) < 0.002  # 数値でない測定値（癖）
    final_ng = (ng & retest_ng).any(axis=1)

    upd = t_st + np.timedelta64(5, "m")
    head = pd.DataFrame(
        {
            "unit_serial": serial,
            "proc": pc,
            "station_code": st,
            "tester_id": tester,
            "attempt_no": str(attempt),
            "plant_code": plant_of(li),
            "line_code": line,
            "model": model,
            "bearing_lot": unit["lot"][rows],
            "tested_at": _ts(t_st),
            "total_judge": final_ng.astype(int).astype(str),
            "updated_at": _ts(upd),
        }
    )
    digits = np.broadcast_to(sit["digits"].to_numpy()[None, :], (n, k)).ravel()
    v = _fmt(value.ravel(), digits)
    v[odd.ravel()] = np.array(["N/A", "---", "該当なし"], dtype=object)[rng.integers(0, 3, odd.sum())]
    rv = np.where(ng.ravel(), _fmt(retest.ravel(), digits), NULL)
    rj = np.where(ng.ravel(), retest_ng.ravel().astype(int).astype(str), NULL)
    m = pd.DataFrame(
        {
            "unit_serial": np.repeat(serial, k),
            "proc": pc,
            "station_code": st,
            "item_code": np.tile(sit["item_code"].to_numpy(), n),
            "attempt_no": str(attempt),
            "tested_at": np.repeat(_ts(t_st), k),
            "value": v,
            "judge": ng.ravel().astype(int).astype(str),
            "retest_value": rv,
            "retest_judge": rj,
            "updated_at": np.repeat(_ts(upd), k),
            "file_day": di,
        }
    )
    lt = later.ravel()
    if lt.any():  # 当日は再検査の列が NULL の版、翌日の抽出に、再検査を入れた版（updated_at が新しい）
        nxt = m[lt].copy()
        nxt["file_day"] = di + 1
        nxt["updated_at"] = _ts(np.repeat(upd + np.timedelta64(1, "D"), k)[lt])
        m.loc[lt, ["retest_value", "retest_judge"]] = NULL
        m = pd.concat([m, nxt], ignore_index=True)
    return head, m, final_ng


def chunk_keys(cfg: Config, lo: int, hi: int) -> list[tuple[int, int, int]]:
    """届く日が [lo, hi) の行を作るのに要る区切り（前の日の区切りから、翌日に届く再検査の行が出る）。"""
    return [
        (di, li, s) for di in range(max(lo - 1, 0), hi) for li in range(cfg.lines) for s in range(shards(cfg))
    ]


def rows_for(cfg: Config, table: str, key: tuple[int, int, int], lo: int, hi: int, it=None) -> pd.DataFrame:
    """1つの区切りから、届く日が [lo, hi) の行だけを返す（列 day に届く日を入れる）。"""
    di = key[0]
    df = chunk(cfg, *key, it=it)[table]
    fd = df.pop("file_day") if table == "measure" else pd.Series(di, index=df.index)
    df = df[(fd >= lo) & (fd < hi)].copy()
    df["day"] = [day_of(cfg, int(x)).isoformat() for x in fd[(fd >= lo) & (fd < hi)]]
    return df


# ---------------------------------------------------------------- 規模の見積もり


def estimate(cfg: Config) -> dict:
    """行数と、CSV の大きさの目安（明細1行 約95バイト、ヘッダー1行 約90バイト）。"""
    units = cfg.lines * cfg.units_per_line_day * (cfg.days + cfg.future_days)
    stations = sum(len(p.stations) for p in PROCS.values())
    measure = units * stations * cfg.items_per_station
    result = units * stations
    return {
        "units": units,
        "result_rows": result,
        "measure_rows": measure,
        "csv_gb": round((measure * 95 + result * 90) / 1e9, 2),
    }


# ---------------------------------------------------------------- 手元で書く（小さい規模）


def _write(df: pd.DataFrame, path: Path, fmt: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if fmt == "csv":
        df.to_csv(path, index=False, lineterminator="\n")
    else:
        df.astype(str).to_parquet(path, index=False)


def generate(out: str | Path, cfg: Config | None = None, fmt: str = "csv", clean: bool = True) -> dict:
    """out の下に landing/（最初の日数分とマスタ）と future/（翌日以降）を作り、行数の一覧を返す。

    フォルダは <表>/day=<YYYY-MM-DD>/ で、1日1ファイル（Spark で書くときは、1日に複数のファイル）。
    """
    cfg = cfg or Config()
    assert fmt in FORMATS, fmt
    out = Path(out)
    if clean and out.exists():
        shutil.rmtree(out)
    it = items(cfg)
    counts = {"inspection_result": 0, "inspection_measure": 0, "item_master": len(it)}
    _write(master_frame(cfg), out / f"landing/item_master/item_master.{fmt}", fmt)
    for root, lo, hi in (("landing", 0, cfg.days), ("future", cfg.days, cfg.days + cfg.future_days)):
        for table, name in (("result", "inspection_result"), ("measure", "inspection_measure")):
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
