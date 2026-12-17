"""合成データの決まり（docs/data-design.md）を確かめる。小さな規模で作る。"""

import hashlib
from datetime import date

import pandas as pd
import pytest

from factory_handson import synth

CFG = synth.Config(units_per_line_day=40, units_per_chunk=16, days=2, future_days=1)
TABLES = {"inspection_result", "inspection_measure", "item_master"}


def _digest(root):
    h = hashlib.sha256()
    for p in sorted(root.rglob("*.csv")):
        h.update(str(p.relative_to(root)).encode())
        h.update(p.read_bytes())
    return h.hexdigest()


@pytest.fixture(scope="module")
def out(tmp_path_factory):
    root = tmp_path_factory.mktemp("synth")
    m = synth.generate(root, CFG)
    return root, m


def _read(root, table, where="*"):
    files = sorted(root.glob(f"{where}/{table}/**/*.csv"))
    return pd.concat([pd.read_csv(p, dtype=str, keep_default_na=False) for p in files], ignore_index=True)


def test_three_tables_and_daily_folders(out):
    """表は3本。フォルダは <表>/day=<日付>/ だけ（工場・ラインで分けない）。"""
    root, m = out
    assert set(m["rows"]) == TABLES and all(n > 0 for n in m["rows"].values())
    assert (root / "landing/inspection_result/day=2026-11-02").is_dir()
    assert (root / "future/inspection_measure/day=2026-11-04").is_dir()
    assert not (root / "landing/inspection_measure/day=2026-11-04").exists()
    assert list(_read(root, "inspection_measure").columns) == synth.MEASURE_COLS


def test_deterministic_and_idempotent(out, tmp_path):
    root, _ = out
    synth.generate(tmp_path, CFG)
    synth.generate(tmp_path, CFG)  # 2回目は作り直し（冪等）
    assert _digest(tmp_path) == _digest(root)


def test_values_do_not_depend_on_where_rows_are_made(out):
    """区切りごとに作っても（Spark のタスクに分けても）、まとめて作ったものと同じ行になる。"""
    root, _ = out
    lo, hi = 0, CFG.days
    parts = [synth.rows_for(CFG, "measure", k, lo, hi) for k in reversed(synth.chunk_keys(CFG, lo, hi))]
    a = pd.concat(parts).drop(columns="day").sort_values(synth.MEASURE_COLS).reset_index(drop=True)
    b = _read(root, "inspection_measure", "landing").sort_values(synth.MEASURE_COLS).reset_index(drop=True)
    pd.testing.assert_frame_equal(a.astype(str), b)


def test_measure_rows_have_header_and_master(out):
    root, _ = out
    head = _read(root, "inspection_result")
    meas = _read(root, "inspection_measure")
    master = _read(root, "item_master")
    keys = set(zip(head.unit_serial, head.proc, head.station_code, strict=True))
    assert all(k in keys for k in zip(meas.unit_serial, meas.proc, meas.station_code, strict=True))
    line = meas.unit_serial.str[1:3].radd("L")
    mk = set(zip(master.line_code, master.proc, master.item_code, strict=True))
    assert all(k in mk for k in zip(line, meas.proc, meas.item_code, strict=True))


def test_retest_rows_reappear_next_day_with_newer_update(out):
    root, _ = out
    meas = _read(root, "inspection_measure")
    g = meas.groupby(["unit_serial", "proc", "station_code", "item_code"])
    twice = g.filter(lambda x: x.updated_at.nunique() > 1)
    assert len(twice), "翌日の抽出に再検査の行が出ていない"
    latest = (
        twice.sort_values("updated_at").groupby(["unit_serial", "proc", "station_code", "item_code"]).last()
    )
    assert (latest.retest_value != synth.NULL).all()


def test_quirks_null_string_and_non_numeric():
    df = synth.rows_for(synth.Config(), "measure", (0, 0, 0), 0, 3)
    assert (df.retest_value == synth.NULL).mean() > 0.9
    assert df.value.isin(["N/A", "---", "該当なし"]).any()


def test_drift_raises_ng_rate_on_target_line(tmp_path):
    """仕込み：L02 の完成検査 E2 の出力軸トルクは、landing の最後の日の午後からずれ、翌日分で NG が増える。"""
    cfg = synth.Config(start_date=date(2026, 11, 2))
    root = tmp_path
    synth.generate(root, cfg)
    meas = _read(root, "inspection_measure")
    m = meas[(meas.unit_serial.str[1:3] == "02") & (meas.station_code == "E2") & (meas.item_code == "E2-000")]
    m = m.drop_duplicates(["unit_serial", "item_code"])
    rate = m.assign(d=m.tested_at.str[:10]).groupby("d").judge.apply(lambda s: (s == "1").mean())
    assert rate["2026-11-02"] < 0.02
    assert rate["2026-11-05"] > 0.10


def test_lot_and_model_are_in_the_header(out):
    """仕込み：ベアリングのロットと機種は、ヘッダーの列からたどれる。"""
    df = synth.rows_for(synth.Config(), "result", (2, 2, 0), 0, 3)
    assert (df.bearing_lot == synth.LOT["lot"]).mean() > 0.3
    assert synth.OUT_MODEL in set(df.model)


def test_parquet_has_the_same_rows(out, tmp_path):
    root, _ = out
    synth.generate(tmp_path, CFG, fmt="parquet")
    p = pd.concat(
        [pd.read_parquet(f) for f in sorted(tmp_path.glob("landing/inspection_result/**/*.parquet"))]
    )
    assert len(p) == len(_read(root, "inspection_result", "landing"))


def test_presets_scale_up_to_tb():
    est = {k: synth.estimate(c)["csv_gb"] for k, c in synth.PRESETS.items()}
    assert est["s"] < 0.1 < est["m"] < est["l"] < est["tb"]
    assert 900 < est["tb"] < 1200  # 約1 TB


def test_four_processes_and_testers(out):
    root, _ = out
    head = _read(root, "inspection_result")
    assert set(head.proc) == set(synth.PROCS)
    assert head.tester_id.str.fullmatch(r"[A-Z]\d-L\d{2}-T[12]").all()


def test_ng_units_are_inspected_again():
    """総合判定が NG の台は、同じステーションでもう一度検査される（回次 2）。"""
    head = synth.chunk(synth.Config(), 3, 1, 0)["result"]  # L02 の翌日分（校正のずれで NG が多い）
    second = head[head.attempt_no == "2"]
    assert len(second)
    first = head[head.attempt_no == "1"].set_index(["unit_serial", "proc", "station_code"])
    keys = list(zip(second.unit_serial, second.proc, second.station_code, strict=True))
    assert (first.loc[keys].total_judge == "1").all()
    assert (second.tested_at.to_numpy() > first.loc[keys].tested_at.to_numpy()).all()


def _eol_items(df, line, station, item):
    m = df[(df.unit_serial.str[1:3] == line) & (df.station_code == station) & (df.item_code == item)]
    return m.drop_duplicates(["unit_serial", "item_code", "attempt_no"])


def test_drift_comes_from_one_tester(tmp_path):
    """仕込み：L02 の E2 で、出力軸トルクがずれるのはテスタ T1 だけ（検査機の校正のずれ）。"""
    synth.generate(tmp_path, synth.Config())
    head = _read(tmp_path, "inspection_result")[
        ["unit_serial", "proc", "station_code", "attempt_no", "tester_id"]
    ]
    meas = _read(tmp_path, "inspection_measure").merge(
        head, on=["unit_serial", "proc", "station_code", "attempt_no"]
    )
    m = _eol_items(meas, "02", "E2", "E2-000")
    m = m[m.tested_at.str[:10] == "2026-11-05"]
    rate = m.groupby("tester_id").judge.apply(lambda s: (s == "1").mean())
    assert rate["E2-L02-T1"] > 0.15 and rate["E2-L02-T2"] < 0.05


def test_one_tester_reads_low():
    """仕込み：L04 の E3 のテスタ T2 は、絶縁抵抗をいつも低めに出す（テスタの差）。"""
    cfg = synth.Config()
    parts = [synth.chunk(cfg, di, 3, 0) for di in range(3)]
    head = pd.concat([p["result"] for p in parts])
    meas = pd.concat([p["measure"] for p in parts]).merge(
        head[["unit_serial", "proc", "station_code", "attempt_no", "tester_id"]],
        on=["unit_serial", "proc", "station_code", "attempt_no"],
    )
    m = meas[(meas.station_code == "E3") & (meas.item_code == "E3-002") & (meas.attempt_no == "1")]
    mean = pd.to_numeric(m.value, errors="coerce").groupby(m.tester_id).mean()
    assert mean["E3-L04-T2"] < mean["E3-L04-T1"] - 50


def test_every_item_has_a_real_spec_range_and_spread():
    """どの項目も、丸めたあとの規格の下限が上限より小さく、値にばらつきがある（Cpk が計算できる）。"""
    m = synth.master_frame(synth.Config())
    assert (m.lower_limit.astype(float) < m.upper_limit.astype(float)).all()
    assert not m.lower_limit.str.startswith("-0").any()
    meas = synth.rows_for(synth.Config(), "measure", (0, 0, 0), 0, 3)
    v = pd.to_numeric(meas.value, errors="coerce")
    std = v.groupby(meas.item_code).std()
    assert (std > 0).all(), std[std <= 0]
    ng = (meas.judge == "1").groupby(meas.item_code).mean()
    assert (ng < 0.05).all(), ng[ng >= 0.05]  # ふだんの NG はごくわずか（仕込みのない日・ライン）
