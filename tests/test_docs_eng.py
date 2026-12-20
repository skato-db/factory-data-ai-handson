"""付録の技術の文書（docs_eng.py）：番号のつながりと、文書をまたぐ仕掛け（隙間の上限）を確かめる。"""

import re

from factory_handson import docs, docs_eng, synth

E = docs_eng


def _doc(no: str) -> docs.Doc:
    return next(d for d in docs.build_docs() if d.doc_no == no)


def _html(no: str) -> str:
    return docs.render_html(_doc(no))


def _ops(op: str) -> set[str]:
    """'OP40〜OP60' や 'OP20・OP30' を工程番号の集合にする。"""
    nums = sorted(int(n) for n in re.findall(r"OP(\d+)", op))
    if "〜" in op:
        return {f"OP{n:02d}" for n in range(nums[0], nums[-1] + 1, 10)}
    return {f"OP{n:02d}" for n in nums}


def test_drawing_numbers_and_revisions_match_the_spec():
    assert docs.DRAWING["asm"].startswith(f"{E.ASSY_DWG} 改{E.ASSY_REV}")
    assert _doc(E.ASSY_DWG).rev == E.ASSY_REV and _doc(E.SPACER_DWG).rev == E.SPACER_REV
    assy, spacer, qs102 = _html(E.ASSY_DWG), _html(E.SPACER_DWG), _html("QS-102")
    for h in (assy, spacer, qs102):
        assert E.ECN in h
    assert f"{E.SPACER_DWG} 改{E.SPACER_REV}" in assy
    assert f"{E.ASSY_DWG} 改{E.ASSY_REV}" in spacer and f"{E.ASSY_DWG} 改{E.ASSY_REV}" in _html(E.FMEA_NO)


def test_process_numbers_are_shared():
    known = {"OP00", *docs.PROCESS_NO.values()}
    covered = set()
    for r in E.control_rows():
        assert _ops(r["op"]) <= known, r["op"]
        covered |= _ops(r["op"])
    assert covered == known
    for r in E.FMEA_ROWS:
        assert _ops(r["op"]) <= known, r["op"]
    assert "OP50" in _html("CC-2611-004")  # 証明書の取り付け先も同じ工程番号


def test_instrument_ids_match_the_spec_and_the_ledger():
    specs = {pc: _html(docs.SPEC_NO[pc]) for pc in synth.PROCS}
    ledger = [r[1] for r in docs.ledger_rows()] + [r[2] for r in docs.ledger_rows()]
    for r in E.control_rows():
        inst = r["inst"].split("（")[0]
        if r["product"] and r["op"] != "OP00":
            pc = next(pc for pc, p in synth.PROCS.items() if r["name"].startswith(E._PROC_LABEL[pc]))
            assert f"管理番号 {inst}" in specs[pc], inst
        elif inst.startswith("ET-"):
            pat = re.compile(
                "^" + inst.replace("□□", "[0-9]{2}").replace("□", "[0-9]").replace("-n", "-[12]") + "$"
            )
            assert any(pat.match(x) for x in ledger), inst
        elif inst.startswith("STD-"):
            for std in re.findall(r"STD-[A-Z]+-\d+", inst):
                assert std in _html("CAL-2026-11")


def test_special_characteristic_symbols_agree():
    for r in E.control_rows():
        name = r["product"].split("（")[0]
        if name in docs.INSTR:
            assert r["sc"] == docs.INSTR[name][0], name
    for r in E.FMEA_ROWS:
        for name, (sc, *_x) in docs.INSTR.items():
            if name in r["func"] or name in r["mode"]:
                assert r["sc"] == sc, (r["func"], name)
    assert docs.INSTR["隙間"][0] == "◇" and "0.340 ◇" in _html(E.ASSY_DWG)


def test_gap_limit_is_stale_in_the_qc_plan_and_the_master():
    """仕掛け：隙間の上限は、図面 改D と規格書 rev2 が 0.340、QC工程表（改C を引く）とマスタが 0.350。"""
    spec = {r[0]: r for r in docs.spec_limits()["asm"]}["隙間"]
    assert spec[3] == E.GAP_NEW
    qc = next(r for r in E.control_rows() if r["product"].startswith("隙間"))
    m = synth.master_frame(synth.Config())
    assert set(m[m.item_name.str.startswith("隙間")].upper_limit) == {E.GAP_OLD}
    assert qc["spec"].split("〜")[1].split()[0] == E.GAP_OLD
    assert f"〜{E.GAP_NEW}" in _html(E.ASSY_DWG) and f"{E.GAP_OLD}→{E.GAP_NEW}" in _html(E.ASSY_DWG)
    qc_html = _html(E.QC_NO)
    assert f"{E.ASSY_DWG} 改{E.QC_DRAWING_REV}" in qc_html and E.GAP_NEW not in qc_html
    open_action = next(r for r in E.FMEA_ROWS if E.QC_NO in r["action"])
    assert "未完了" in open_action["action"] and E.ECN in open_action["action"]


def test_fmea_uses_action_priority():
    ap = E.action_priority
    assert [ap(9, 4, 6), ap(7, 4, 8), ap(6, 6, 5), ap(7, 3, 3), ap(4, 7, 3), ap(8, 2, 2)] == list("HHMLML")
    h = _html(E.FMEA_NO)
    assert "RPN" not in h
    reviewed = [r["review"] for r in E.FMEA_ROWS if r["review"]]
    assert reviewed == ["DR-2026-112", "DR-2026-111"]
    # 仕込みとのつながり：温度補償の戻し忘れは検出が弱い（AP=H）、ベアリングの行は 4M 変更
    tc = next(r for r in E.FMEA_ROWS if "温度補償" in r["mode"])
    assert tc["d"] >= 7 and ap(tc["s"], tc["o"], tc["d"]) == "H"
    assert "4M" in next(r for r in E.FMEA_ROWS if "BR-2040" in r["func"])["cause"]
