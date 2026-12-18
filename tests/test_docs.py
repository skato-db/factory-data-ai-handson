"""文書（docs.py）が、合成データの仕込みと検査項目マスタに合っていることを確かめる。"""

import pathlib

import pandas as pd
import pytest

from factory_handson import docs, synth

PDF_DIR = pathlib.Path(__file__).resolve().parents[1] / "docs" / "pdf"
HKEY = ["unit_serial", "inspection_type", "inspection_process_code"]


def test_three_types_and_unique_files():
    ds = docs.build_docs()
    assert {d.doc_type for d in ds} == set(docs.TYPE_LABEL)
    assert len({d.path for d in ds}) == len(ds)


def test_committed_pdfs_match_the_docs():
    """docs/pdf にある PDF は build_docs() と同じ一覧。ページは合わせて20ページ以下（AI で読む費用を抑える）。"""
    files = {str(p.relative_to(PDF_DIR)) for p in PDF_DIR.rglob("*.pdf")}
    assert files == {d.path for d in docs.build_docs()}
    pypdf = pytest.importorskip("pypdf")
    pages = sum(len(pypdf.PdfReader(PDF_DIR / f).pages) for f in files)
    assert 8 <= pages <= 20, pages


def test_spec_limits_equal_item_master():
    """検査規格書の上下限は、検査項目マスタ（番号を除いた項目名ごと）と同じ。"""
    m = synth.master_frame(synth.Config())
    m = m.assign(base=m.item_name.str.replace(r"\d+$", "", regex=True))
    lim = docs.spec_limits()
    for pc, rows in lim.items():
        for name, unit, lo, hi in rows:
            g = m[(m.inspection_type == pc) & (m.base == name)]
            assert set(g.lower_limit) == {lo} and set(g.upper_limit) == {hi} and set(g.unit) == {unit}
    h = docs.render_html(next(d for d in docs.build_docs() if d.doc_no == "QS-103"))
    assert "238.0" in h and "262.0" in h


def test_names_in_docs_exist_in_data():
    """文書に書いたテスタ・ライン・ロット・機種は、合成データにある。"""
    cfg = synth.Config()
    head = pd.concat(
        [synth.chunk(cfg, d, li, 0)["header"] for d in range(cfg.days) for li in range(cfg.lines)]
    )
    names = (
        set(head.tester_id)
        | set(head.line_code)
        | set(head.bearing_lot)
        | set(head.inspection_process_code)
        | set(synth.product_frame().model)
    )
    for d in docs.build_docs():
        for r in d.refers:
            assert r in names, (d.doc_no, r)


def test_calibration_ledger_points_at_the_planted_testers():
    ledger = docs.render_html(next(d for d in docs.build_docs() if d.doc_no == "CAL-2026-11"))
    assert synth.DRIFT["tester"] in ledger and "DC 1000 V" in ledger
    rows = [r for r in docs._calibration_docs()[0].sections[1][1][0][1:] if r[4] == "DC 1000 V"]
    assert [r[0] for r in rows] == [synth.TESTER_BIAS["tester"]]


@pytest.fixture(scope="module")
def latest():
    cfg = synth.Config()
    parts = [synth.chunk(cfg, d, li, 0) for d in range(cfg.days + cfg.future_days) for li in range(cfg.lines)]
    h = pd.concat([p["header"] for p in parts]).sort_values("updated_at").drop_duplicates(HKEY, keep="last")
    i = pd.concat([p["item"] for p in parts]).sort_values("updated_at")
    i = i.drop_duplicates(HKEY + ["item_code"], keep="last")
    x = i.merge(h[HKEY + ["line_code", "product_code", "bearing_lot"]], on=HKEY)
    x = x.merge(synth.product_frame(), on="product_code")
    return x.assign(d=x.tested_at.str[:10], ng=x.first_judge == "1")


def test_numbers_in_defect_reports_match_the_data(latest):
    """不具合報告書に書いた割合（約15 %・約29 %・約8 %・約13 %）が、合成データと合う。"""
    x = latest
    e2 = x[(x.line_code == "L02") & (x.inspection_process_code == "E2") & (x.item_code == "E2-000")]
    rate = e2.groupby("d").ng.mean()
    assert rate[["2026-11-02", "2026-11-03", "2026-11-04"]].max() == 0
    assert abs(rate["2026-11-05"] - 0.15) < 0.03 and abs(rate["2026-11-06"] - 0.29) < 0.03
    out = x[(x.item_code == "F1-000") & (x.d <= "2026-11-03")]
    du = out.groupby(out.model == synth.OUT_MODEL).ng.mean()
    assert abs(du[True] - 0.08) < 0.03 and du[False] < 0.005
    vib = x[(x.line_code == "L03") & (x.inspection_type == "eol") & x.item_code.str.endswith("-001")]
    vib = vib[vib.d.isin(["2026-11-03", "2026-11-04"])]
    lot = vib.groupby(vib.bearing_lot == synth.LOT["lot"]).ng.mean()
    assert abs(lot[True] - 0.13) < 0.03
