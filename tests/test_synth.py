"""合成データの決まり（docs/data-design.md）を確かめる。小さな scale で作る。"""

import csv
import hashlib
from datetime import date

import pytest

from factory_handson import synth

CFG = synth.Config(scale=0.05, days=2, future_days=1)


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


def _rows(root, table):
    rows = []
    for p in sorted(root.glob(f"*/inspection/{table}/**/*.csv")):
        with open(p, encoding="utf-8") as f:
            rows += list(csv.DictReader(f))
    return rows


def test_deterministic_and_idempotent(out, tmp_path):
    root, _ = out
    first = _digest(root)
    synth.generate(tmp_path, CFG)
    synth.generate(tmp_path, CFG)  # 2回目は作り直し（冪等）
    assert _digest(tmp_path) == first


def test_tables_and_folders(out):
    root, m = out
    for pc in synth.PROCS:
        for t in (f"{pc}_result", f"{pc}_measure", f"{pc}_item"):
            assert m["rows"][t] > 0, t
    assert (root / "landing/inspection/eol_result/plant=P01/line=L01/dt=2026-11-02").is_dir()
    assert (root / "future/inspection/eol_result/plant=P01/line=L01/dt=2026-11-04").is_dir()
    assert not (root / "landing/inspection/eol_result/plant=P01/line=L01/dt=2026-11-04").exists()


def test_measure_rows_have_a_header(out):
    root, _ = out
    heads = {(r["unit_serial"], r["station_code"]) for r in _rows(root, "eol_result")}
    meas = _rows(root, "eol_measure")
    assert meas and all((r["unit_serial"], r["station_code"]) in heads for r in meas)


def test_some_items_are_missing_from_master(out):
    root, _ = out
    master = set()
    for p in root.glob("landing/master/eol_item/**/*.csv"):
        with open(p, encoding="utf-8") as f:
            master |= {(r["line_code"], r["station_code"], r["item_code"]) for r in csv.DictReader(f)}
    meas = _rows(root, "eol_measure")
    missing = sum((r["line_code"], r["station_code"], r["item_code"]) not in master for r in meas) / len(meas)
    assert 0.03 < missing < 0.35


def test_retest_rows_reappear_next_day_with_newer_update(out):
    root, _ = out
    by_key = {}
    for r in _rows(root, "eol_measure"):
        by_key.setdefault((r["unit_serial"], r["station_code"], r["item_code"]), []).append(r)
    twice = [v for v in by_key.values() if len({x["updated_at"] for x in v}) > 1]
    assert twice, "翌日の抽出に再検査の行が出ていない"
    for v in twice:
        latest = max(v, key=lambda x: x["updated_at"])
        assert latest["retest_value"] != synth.NULL


def test_drift_raises_ng_rate_on_target_line(tmp_path):
    """仕込み：L02 の完成検査 E2 の出力軸トルクは、3日目の午後からずれて NG が増える。"""
    synth.generate(tmp_path, synth.Config(scale=0.2, days=2, future_days=2, start_date=date(2026, 11, 2)))
    rate = {}
    for r in _rows(tmp_path, "eol_measure"):
        if (
            r["line_code"] == "L02"
            and r["station_code"] == "E2"
            and r["step_name"].startswith("出力軸トルク")
        ):
            n, ng = rate.get(r["test_ymd"], (0, 0))
            rate[r["test_ymd"]] = (n + 1, ng + (r["first_judge"] == "1"))
    assert rate["20261102"][1] / rate["20261102"][0] < 0.02
    assert rate["20261105"][1] / rate["20261105"][0] > 0.05
