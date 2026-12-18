"""文書（docs.py）が、合成データの仕込みと検査項目マスタに合っていることを確かめる。"""

import pathlib

import pandas as pd
import pytest

from factory_handson import docs, synth

PDF_DIR = pathlib.Path(__file__).resolve().parents[1] / "docs" / "pdf"
HKEY = ["unit_serial", "inspection_type", "inspection_process_code"]


def _doc(no: str) -> docs.Doc:
    return next(d for d in docs.build_docs() if d.doc_no == no)


def test_four_types_and_unique_files():
    ds = docs.build_docs()
    assert {d.doc_type for d in ds} == set(docs.TYPE_LABEL)
    assert len({d.path for d in ds}) == len(ds)
    assert [d.doc_no for d in ds if d.scan] == ["CAL-2026-1104"]


def test_committed_pdfs_match_the_docs():
    """docs/pdf にある PDF は build_docs() と同じ一覧。ページは合わせて20ページ以下（AI で読む費用を抑える）。"""
    files = {str(p.relative_to(PDF_DIR)) for p in PDF_DIR.rglob("*.pdf")}
    assert files == {d.path for d in docs.build_docs()}
    pypdf = pytest.importorskip("pypdf")
    pages = sum(len(pypdf.PdfReader(PDF_DIR / f).pages) for f in files)
    assert 10 <= pages <= 20, pages
    for d in docs.build_docs():
        r = pypdf.PdfReader(PDF_DIR / d.path)
        box = r.pages[0].mediabox
        assert (box.width > box.height) == d.landscape, d.doc_no
        text = "".join(pg.extract_text() or "" for pg in r.pages)
        # スキャン風の1本は画像だけ（テキストの層がない。ai_parse_document が OCR で読む）
        assert (text.strip() == "") == d.scan, d.doc_no


def test_spec_differs_from_item_master_in_exactly_one_limit():
    """検査規格書の上下限は、検査項目マスタ（番号を除いた項目名ごと）と1か所だけ違う（QS-102 rev2 の隙間の上限）。"""
    m = synth.master_frame(synth.Config())
    m = m.assign(base=m.item_name.str.replace(r"\d+$", "", regex=True))
    diffs = []
    for pc, rows in docs.spec_limits().items():
        for name, unit, lo, hi in rows:
            g = m[(m.inspection_type == pc) & (m.base == name)]
            assert set(g.unit) == {unit}
            for side, v in (("lower", lo), ("upper", hi)):
                col = set(g[f"{side}_limit"])
                assert len(col) == 1
                if col != {v}:
                    diffs.append((pc, name, side, col.pop(), v))
    assert diffs == [("asm", "隙間", "upper", "0.350", "0.340")]
    assert _doc("QS-102").rev == 2 and "0.340" in docs.render_html(_doc("QS-102"))
    h = docs.render_html(_doc("QS-103"))
    assert "238.0" in h and "262.0" in h


def test_names_in_docs_exist_in_data():
    """文書に書いたテスタ・ライン・ロット・機種・検査工程は、合成データにある。"""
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
    rows = docs.ledger_rows()
    assert len(rows) == 24
    assert [r[0] for r in rows if r[8] == "DC 1000 V"] == [synth.TESTER_BIAS["tester"]]
    drift = next(r for r in rows if r[0] == synth.DRIFT["tester"])
    assert drift[4] == "2026-11-04" and drift[7] == docs.CERT_NO
    assert synth.DRIFT["tester"] in docs.render_html(_doc("CAL-2026-11"))


def test_work_record_leaves_the_temperature_compensation_check_blank():
    """スキャン風の作業記録票：温度補償を ON に戻した確認（No.6）の欄だけが空欄。"""
    h = docs.render_html(_doc("CAL-2026-1104"))
    row = h.split("温度補償を ON に戻した")[1].split("</tr>")[0]
    assert "hand" not in row
    assert h.count("class='hand") > 20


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
    """不具合報告書・4M 変更連絡書に書いた件数（docs.FACTS）が、合成データと同じ。"""
    x, f = latest, docs.FACTS
    e2 = x[(x.line_code == "L02") & (x.inspection_process_code == "E2") & (x.item_code == "E2-000")]
    assert e2[e2.d <= "2026-11-04"].ng.sum() == 0
    for day, (ng, n) in f["torque_ng"].items():
        g = e2[e2.d == day]
        assert (g.ng.sum(), len(g)) == (ng, n)
        assert (g.retest_judge == "1").sum() == f["torque_final_ng"][day]
    out = x[(x.item_code == "F1-000") & (x.d <= "2026-11-03")]
    du = out.model == synth.OUT_MODEL
    assert (out[du].ng.sum(), du.sum()) == f["visual"]["du"]
    assert (out[~du].ng.sum(), (~du).sum()) == f["visual"]["others"]
    vib = x[(x.line_code == "L03") & (x.inspection_type == "eol") & x.item_code.str.endswith("-001")]
    vib = vib[vib.d.isin(["2026-11-03", "2026-11-04"])]
    lot = vib.bearing_lot == synth.LOT["lot"]
    assert (vib[lot].ng.sum(), lot.sum()) == f["vibration"]["lot"]
    assert (vib[~lot].ng.sum(), (~lot).sum()) == f["vibration"]["others"]
    for serial, vals in f["first_articles"].items():
        got = vib[vib.unit_serial == serial].sort_values("item_code").first_value.tolist()
        assert tuple(got) == vals, serial


def test_lot_units_in_the_change_notice_match_the_data():
    cfg = synth.Config()
    for di, day in ((1, "2026-11-03"), (2, "2026-11-04")):
        h = synth.chunk(cfg, di, synth.line_codes(cfg).index(synth.LOT["line"]), 0)["header"]
        h = h[h.inspection_type == "sub"].drop_duplicates("unit_serial")
        assert (h.bearing_lot == synth.LOT["lot"]).sum() == docs.FACTS["vibration"]["lot_units"][day]
