"""工場の検査データ（合成）を作る。

設計は docs/data-design.md。決まり：

- 乱数は Config.seed から、キー（表・日付・ライン・行など）ごとに作る。同じ設定からは、同じバイト列のファイルができる。
- 出力先のフォルダを毎回作り直す（clean=True）。何度実行しても同じ中身になる（冪等）。
- 出力はリポジトリにコミットしない（.gitignore と dev/check_denylist.py で止める）。00_setup が受講者のボリュームに直接書く。

いまは雛形。検査結果（ヘッダー・明細）・検査項目マスタ・規格値・品番・組付部品・ユニット台帳を作る。
小さなコード表（tester_part など4本）と、一部の癖（docs/data-design.md の「未実装」）は次の段階で足す。
"""

from __future__ import annotations

import hashlib
import json
import random
import shutil
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path

NULL = "NULL"  # 元のシステムの出力に合わせ、NULL は文字列 "NULL" で書く（一部の列は空文字。癖として）


@dataclass(frozen=True)
class Config:
    seed: int = 20261102
    start_date: date = date(2026, 11, 2)  # 最初の日（月曜）
    days: int = 3  # 最初に landing に置く日数
    future_days: int = 2  # 04章で「翌日以降に届く」分（future/ に置く）
    scale: float = 1.0  # 1.0 で 1ライン 1日 300台。テストでは小さくする
    plants: dict = field(default_factory=lambda: {"P01": ("L01", "L02"), "P02": ("L03", "L04")})


@dataclass(frozen=True)
class Proc:
    code: str
    name_ja: str
    stations: tuple[str, ...]
    items_per_station: int
    key_col: str  # ヘッダーの最後のキー列（eol/out は trace_key、asm/sub は model_key）
    offset_min: int  # 組立の開始からの時間（分）


PROCS = {
    "asm": Proc("asm", "組立検査", ("A1", "A2"), 10, "model_key", 0),
    "sub": Proc("sub", "サブユニット検査", ("B1",), 60, "model_key", -30),
    "eol": Proc("eol", "完成検査", ("E1", "E2", "E3"), 14, "trace_key", 40),
    "out": Proc("out", "出荷検査", ("F1",), 20, "trace_key", 120),
}

PRODUCTS = [  # 架空の駆動ユニット DU シリーズ
    ("駆動ユニット", "DU-100", "D10", "PJ-A", "国内", "DU1-0001-A", "C-10001"),
    ("駆動ユニット", "DU-110", "D11", "PJ-A", "国内", "DU1-0002-A", "C-10002"),
    ("駆動ユニット", "DU-120S", "D12", "PJ-B", "北米", "DU1-0003-B", "C-20001"),
    ("駆動ユニット", "DU-130H", "D13", "PJ-C", "欧州", "DU1-0004-C", "C-30001"),
]

ITEM_NAMES = {  # (項目名, 単位, 中心値, 規格の幅の半分, 小数の桁)
    "asm": [
        ("締付トルク", "N·m", 45.0, 3.0, 2),
        ("圧入荷重", "kN", 12.0, 1.5, 2),
        ("隙間", "mm", 0.30, 0.05, 3),
    ],
    "sub": [
        ("油圧", "MPa", 1.20, 0.10, 3),
        ("リーク量", "mL/min", 2.0, 2.0, 2),
        ("ソレノイド電流", "A", 0.80, 0.08, 3),
    ],
    "eol": [
        ("出力軸トルク", "N·m", 250.0, 12.0, 1),
        ("振動レベル", "dB", 62.0, 6.0, 1),
        ("絶縁抵抗", "MΩ", 500.0, 400.0, 0),
    ],
    "out": [("外観", "", 0.0, 0.5, 0), ("重量", "kg", 38.5, 0.6, 2), ("ラベル照合", "", 0.0, 0.5, 0)],
}

# ---------------------------------------------------------------- 仕込み（答えのある傾向）
DRIFT = {"line": "L02", "proc": "eol", "station": "E2", "item_index": 0, "from_day": 2, "from_hour": 13}
LOT = {"line": "L03", "part": "ベアリング", "lot": "LB-1105", "days": (1, 2), "share": 0.4}
OUT_PRODUCT = "DU-120S"  # 出荷検査の外観 NG が、この機種に偏る


def _rng(cfg: Config, *keys) -> random.Random:
    h = hashlib.sha256(("|".join(map(str, (cfg.seed, *keys)))).encode()).hexdigest()
    return random.Random(int(h[:16], 16))


def _hex8(*keys) -> str:
    return hashlib.sha256("|".join(map(str, keys)).encode()).hexdigest()[:8]


def _ts(t: datetime) -> str:
    return t.strftime("%Y-%m-%d %H:%M:%S.000")


def _fmt(v: float, digits: int, signed: bool) -> str:
    """測定値を文字列にする。signed のときは元のシステムの形（+012.345 のような符号付き・ゼロ埋め）。"""
    if signed:
        width = 4 + (digits + 1 if digits else 0)
        return f"{v:+0{width}.{digits}f}"
    return f"{v:.{digits}f}"


def _write(path: Path, header: list[str], rows: list[list[str]], newline: str = "\n") -> int:
    """CSV を書く。値は引用符で囲まない（元のシステムの出力に合わせる。値のカンマで列がずれる癖が出る）。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(",".join(header) + newline)
        for r in rows:
            f.write(",".join(r) + newline)
    return len(rows)


# ---------------------------------------------------------------- マスタ


def item_master(cfg: Config) -> dict[str, list[dict]]:
    """検査項目マスタ（工程ごと）。明細の項目の約15%は、わざとマスタに載せない（癖）。"""
    out = {}
    for pc, proc in PROCS.items():
        rows = []
        for line in [ln for lines in cfg.plants.values() for ln in lines]:
            for st in proc.stations:
                for k in range(proc.items_per_station):
                    name, unit, nominal, half, digits = ITEM_NAMES[pc][k % len(ITEM_NAMES[pc])]
                    rng = _rng(cfg, "item", pc, line, st, k)
                    rows.append(
                        {
                            "line_code": line,
                            "station_code": st,
                            "item_code": f"{st}-{k:03d}",
                            "item_sub1": "F1" if k % 2 == 0 else "*",
                            "item_sub2": "*",
                            "item_name_full": f"{name}　{k + 1}",  # 全角スペース入り（癖）
                            "item_name": f"{name}{k + 1}",
                            "unit": unit,
                            "nominal": nominal,
                            "half_width": half,
                            "digits": digits,
                            "k_sigma": rng.uniform(3.5, 5.0),  # 規格の幅の半分 ÷ σ（Cpk ≒ k/3）
                            "in_master": rng.random() >= 0.15,
                        }
                    )
        out[pc] = rows
    return out


def _master_files(cfg: Config, items: dict[str, list[dict]], root: Path) -> dict[str, int]:
    snap = cfg.start_date.isoformat()
    counts = {}
    hdr = [
        "line_code",
        "station_code",
        "item_code",
        "item_sub1",
        "item_sub2",
        "item_name_full",
        "item_name",
        "unit",
    ]
    hdr += ["updated_at", "updated_pgm", "updated_by"]
    upd = _ts(datetime.combine(cfg.start_date, datetime.min.time()) - timedelta(days=3))
    for pc, rows in items.items():
        body = [
            [r[c] if c in r else "" for c in hdr[:8]] + [upd, "MST01", "ADMIN"]
            for r in rows
            if r["in_master"]
        ]
        body = [[NULL if v == "" else str(v) for v in r] for r in body]
        counts[f"{pc}_item"] = _write(root / f"master/{pc}_item/snapshot={snap}/{pc}_item_01.csv", hdr, body)
    # 規格値マスタ（全工程の項目の規格の上下限と桁）
    hdr = [
        "line_code",
        "proc",
        "item_code",
        "item_name",
        "unit",
        "lower_limit",
        "upper_limit",
        "digits",
        "scale",
    ]
    hdr += ["updated_at", "updated_pgm", "updated_by"]
    body = []
    for pc, rows in items.items():
        for r in rows:
            lo, hi = r["nominal"] - r["half_width"], r["nominal"] + r["half_width"]
            body.append(
                [r["line_code"], pc, r["item_code"], r["item_name"], r["unit"] or ""]
                + [_fmt(lo, r["digits"], False), _fmt(hi, r["digits"], False), str(r["digits"]), "1"]
                + [upd, "MST02", "ADMIN"]
            )
    counts["spec_limits"] = _write(root / f"master/spec_limits/snapshot={snap}/spec_limits_01.csv", hdr, body)
    # 品番マスタ（列名は日本語。CRLF のファイルも混ぜる癖は次の段階）
    hdr = ["カテゴリ", "モデル", "機種コード", "プロジェクト", "仕向け", "製品品番", "顧客品番"]
    body = [list(p) for p in PRODUCTS]
    counts["product_master"] = _write(
        root / f"master/product_master/snapshot={snap}/product_master_01.csv", hdr, body, newline="\r\n"
    )
    return counts


# ---------------------------------------------------------------- 検査結果


def _shift_times(cfg: Config, d: date, line: str, n: int) -> list[datetime]:
    """1日の生産の時刻（2直。休憩を除いて等間隔に近い間隔で流す）。"""
    rng = _rng(cfg, "takt", d, line)
    shifts = [(datetime.combine(d, datetime.min.time()) + timedelta(hours=6, minutes=30), 8.75)]
    shifts.append((datetime.combine(d, datetime.min.time()) + timedelta(hours=15, minutes=30), 8.75))
    per = n // 2
    out = []
    for start, hours in shifts:
        takt = hours * 3600 / max(per, 1)
        t = start
        for _ in range(per):
            t += timedelta(seconds=takt * rng.uniform(0.8, 1.2))
            out.append(t)
    return out


def _value(item: dict, rng: random.Random, *, drift_sigma: float = 0.0, spread: float = 1.0) -> float:
    sigma = item["half_width"] / item["k_sigma"]
    return rng.gauss(item["nominal"] + drift_sigma * sigma, sigma * spread)


def _day_units(cfg: Config, di: int, d: date, line: str) -> list[dict]:
    n = max(2, round(300 * cfg.scale))
    rng = _rng(cfg, "units", d, line)
    units = []
    for i, t in enumerate(_shift_times(cfg, d, line, n)):
        prod = PRODUCTS[rng.randrange(len(PRODUCTS))]
        lot_hit = line == LOT["line"] and di in LOT["days"] and rng.random() < LOT["share"]
        units.append(
            {
                "serial": f"U{line[1:]}{d:%y%m%d}{i:04d}",
                "start": t,
                "product": prod,
                "lot": LOT["lot"] if lot_hit else f"LB-{rng.randint(1100, 1199)}",
                "operator": f"OP{rng.randint(1, 24):03d}",
            }
        )
    return units


def _inspect(cfg: Config, items: list[dict], proc: Proc, unit: dict, di: int, line: str) -> list[dict]:
    """1台・1工程の明細の行（ステーション×項目）。仕込みの傾向をここで入れる。"""
    rows = []
    for item in items:
        rng = _rng(cfg, "m", unit["serial"], proc.code, item["station_code"], item["item_code"])
        t = unit["start"] + timedelta(minutes=proc.offset_min + proc.stations.index(item["station_code"]) * 3)
        drift, spread = 0.0, 1.0
        k = int(item["item_code"].split("-")[1])
        if (
            line == DRIFT["line"]
            and proc.code == DRIFT["proc"]
            and item["station_code"] == DRIFT["station"]
            and k % len(ITEM_NAMES[proc.code]) == DRIFT["item_index"]
        ):
            start = datetime.combine(cfg.start_date + timedelta(days=DRIFT["from_day"]), datetime.min.time())
            hours = (t - start).total_seconds() / 3600 - DRIFT["from_hour"]
            drift = min(max(hours, 0) / 24 * 3.0, 4.0)  # 工具交換のあと、1日で +3σ ずれていく
        if proc.code == "eol" and unit["lot"] == LOT["lot"] and ITEM_NAMES["eol"][k % 3][0] == "振動レベル":
            drift, spread = 1.0, 2.5
        if proc.code == "out" and unit["product"][1] == OUT_PRODUCT and ITEM_NAMES["out"][k % 3][0] == "外観":
            spread = 2.2
        v = _value(item, rng, drift_sigma=drift, spread=spread)
        lo, hi = item["nominal"] - item["half_width"], item["nominal"] + item["half_width"]
        ng = not (lo <= v <= hi)
        row = {"item": item, "t": t, "value": v, "ng": ng, "retest": None}
        if ng:  # NG は再検査する。多くは再検で OK になる
            rv = _value(item, rng, drift_sigma=drift * 0.5, spread=1.0)
            row["retest"] = (rv, not (lo <= rv <= hi), rng.random() < 0.3)  # 3つ目：翌日の抽出に出る
        rows.append(row)
    return rows


def _fact_files(cfg: Config, items: dict[str, list[dict]], root: Path, future_root: Path) -> dict[str, int]:
    counts: dict[str, int] = {}
    head_cols = [
        "plant_code",
        "line_code",
        "station_code",
        "unit_serial",
        "tested_at",
        "test_ymd",
        "test_hms",
    ]
    head_cols += ["abort_flag", "product_code", "model_code", "tester_id", "rework_count", "retest_count"]
    head_cols += ["spec_no", "run_pattern", "total_judge", "operator_code", "<key>"]
    head_cols += ["updated_at", "updated_pgm", "updated_by"]
    meas_cols = [
        "plant_code",
        "line_code",
        "station_code",
        "unit_serial",
        "item_code",
        "item_sub1",
        "item_sub2",
    ]
    meas_cols += ["tested_at", "test_ymd", "test_hms", "first_judge", "first_value", "retest_judge"]
    meas_cols += ["retest_value", "lower_limit", "upper_limit", "step_no", "step_name", "<key>"]
    meas_cols += ["updated_at", "updated_pgm", "updated_by"]
    carry: dict[tuple, list[list[str]]] = {}  # 翌日の抽出に出る再検査の行（(表, 工場, ライン, 日) ごと）

    for di in range(cfg.days + cfg.future_days):
        d = cfg.start_date + timedelta(days=di)
        base = root if di < cfg.days else future_root
        for plant, lines in cfg.plants.items():
            for line in lines:
                units = _day_units(cfg, di, d, line)
                for pc, proc in PROCS.items():
                    pitems = [it for it in items[pc] if it["line_code"] == line]
                    hcols = [proc.key_col if c == "<key>" else c for c in head_cols]
                    mcols = [proc.key_col if c == "<key>" else c for c in meas_cols]
                    heads, meas = [], []
                    for u in units:
                        res = _inspect(cfg, pitems, proc, u, di, line)
                        for st in proc.stations:
                            srows = [r for r in res if r["item"]["station_code"] == st]
                            t0 = srows[0]["t"]
                            upd = t0 + timedelta(minutes=5)
                            final_ng = any(r["ng"] and (r["retest"] is None or r["retest"][1]) for r in srows)
                            key = f"{u['product'][2]}{u['serial'][-8:]}"
                            heads.append(
                                [plant, line, st, u["serial"], _ts(t0), f"{t0:%Y%m%d}", f"{t0:%H%M%S}", "0"]
                                + [u["product"][5], u["product"][2], f"T{st}{line[-1]}", "0"]
                                + [
                                    str(int(any(r["retest"] for r in srows))),
                                    NULL,
                                    NULL,
                                    "1" if final_ng else "0",
                                ]
                                + [u["operator"], key, _ts(upd), "INS01", "SYS"]
                            )
                            for j, r in enumerate(srows):
                                it = r["item"]
                                rng = _rng(cfg, "fmt", u["serial"], pc, it["item_code"])
                                signed = rng.random() < 0.05  # 符号付き・ゼロ埋めの形（癖）
                                first = _fmt(r["value"], it["digits"], signed)
                                if rng.random() < 0.002:
                                    first = rng.choice(["N/A", "---", "該当なし"])  # 数値でない測定値（癖）
                                lo = _fmt(it["nominal"] - it["half_width"], it["digits"], False)
                                hi = _fmt(it["nominal"] + it["half_width"], it["digits"], False)
                                code = it["item_code"] if it["in_master"] else f"{st}-9{j:02d}"
                                rec = [plant, line, st, u["serial"], code, it["item_sub1"], it["item_sub2"]]
                                rec += [
                                    _ts(r["t"]),
                                    f"{r['t']:%Y%m%d}",
                                    f"{r['t']:%H%M%S}",
                                    "1" if r["ng"] else "0",
                                ]
                                rec += [first, NULL, NULL, lo, hi, f"{j:03d}", it["item_name"], key]
                                rec += [_ts(upd), "INS01", "SYS"]
                                if r["retest"] and r["retest"][2] and di + 1 < cfg.days + cfg.future_days:
                                    # 当日は再検査の列が NULL の版、翌日の抽出に再検査を入れた版（updated_at が新しい）
                                    later = list(rec)
                                    later[12] = "1" if r["retest"][1] else "0"
                                    later[13] = _fmt(r["retest"][0], it["digits"], False)
                                    later[-3] = _ts(upd + timedelta(days=1))
                                    carry.setdefault((pc, plant, line, di + 1), []).append(later)
                                elif r["retest"]:
                                    rec[12] = "1" if r["retest"][1] else "0"
                                    rec[13] = _fmt(r["retest"][0], it["digits"], False)
                                meas.append(rec)
                    meas += carry.pop((pc, plant, line, di), [])
                    part = f"plant={plant}/line={line}/dt={d.isoformat()}"
                    stem = f"{plant}_{line}_{d.isoformat()}"
                    for tbl, cols, rows in ((f"{pc}_result", hcols, heads), (f"{pc}_measure", mcols, meas)):
                        p = base / f"inspection/{tbl}/{part}/{stem}_{_hex8(cfg.seed, tbl, part)}.csv"
                        counts[tbl] = counts.get(tbl, 0) + _write(p, cols, rows)
                        if _rng(cfg, "dup", tbl, part).random() < 0.05:  # 重複ファイル（抽出のやり直し。癖）
                            shutil.copyfile(p, p.with_name(f"{stem}_{_hex8(cfg.seed, tbl, part, 'dup')}.csv"))
                _unit_files(cfg, plant, line, d, units, base, counts)
    return counts


def _unit_files(
    cfg: Config, plant: str, line: str, d: date, units: list[dict], base: Path, counts: dict
) -> None:
    """組付部品の記録（unit_parts）と、ユニットの台帳（unit_trace）。"""
    part = f"plant={plant}/line={line}/dt={d.isoformat()}"
    stem = f"{plant}_{line}_{d.isoformat()}"
    pc = [
        "plant_code",
        "unit_serial",
        "part_code",
        "seq",
        "assembled_at",
        "assy_ymd",
        "assy_hms",
        "part_name",
    ]
    pc += ["part_serial", "ship_hold_flag", "updated_at", "updated_pgm", "updated_by", "lot_no"]
    rows = []
    for u in units:
        for seq, (code, name) in enumerate((("01", "ベアリング"), ("02", "ギヤ"), ("03", "ハウジング"))):
            t = u["start"] + timedelta(minutes=seq)
            lot = u["lot"] if name == LOT["part"] else f"L{code}-{_hex8(u['serial'], code)[:4].upper()}"
            rows.append(
                [plant, u["serial"], code, str(seq + 1), _ts(t), f"{t:%Y%m%d}", f"{t:%H%M%S}", name]
                + [f"{code}{_hex8(u['serial'], code, 's').upper()}", NULL, _ts(t + timedelta(minutes=2))]
                + ["ASY01", "SYS", lot]
            )
    counts["unit_parts"] = counts.get("unit_parts", 0) + _write(
        base / f"inspection/unit_parts/{part}/{stem}_{_hex8(cfg.seed, 'unit_parts', part)}.csv", pc, rows
    )
    tc = [
        "plant_code",
        "unit_serial",
        "tested_at",
        "sub_seq",
        "sub_unit_no",
        "initial_weight",
        "product_code",
    ]
    tc += ["build_type", "trace_key", "line_code", "updated_at", "updated_pgm", "updated_by"]
    rows = []
    for u in units:
        rng = _rng(cfg, "trace", u["serial"])
        rows.append(
            [plant, u["serial"], _ts(u["start"]), "1", f"B{u['serial'][1:]}", f"{rng.gauss(38.4, 0.15):.2f}"]
            + [u["product"][5], "0", f"{u['product'][2]}{u['serial'][-8:]}", line]
            + [_ts(u["start"] + timedelta(minutes=1)), "TRC01", "SYS"]
        )
    counts["unit_trace"] = counts.get("unit_trace", 0) + _write(
        base / f"inspection/unit_trace/{part}/{stem}_{_hex8(cfg.seed, 'unit_trace', part)}.csv", tc, rows
    )


# ---------------------------------------------------------------- 入口


def generate(out: str | Path, cfg: Config | None = None, clean: bool = True) -> dict:
    """out の下に landing/（最初の日数分とマスタ）と future/（翌日以降）を作り、行数の一覧を返す。"""
    cfg = cfg or Config()
    out = Path(out)
    if clean and out.exists():
        shutil.rmtree(out)
    root, future_root = out / "landing", out / "future"
    items = item_master(cfg)
    counts = _master_files(cfg, items, root)
    counts.update(_fact_files(cfg, items, root, future_root))
    manifest = {"config": {**asdict(cfg), "start_date": cfg.start_date.isoformat()}, "rows": counts}
    (out / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return manifest
