"""禁止語の検査（dev/check_denylist.py）。一覧はテストの中で作る架空の語だけを使う。"""

import check_denylist as cd


def _pats(tmp_path, text):
    p = tmp_path / "deny.txt"
    p.write_text(text, encoding="utf-8")
    return cd.load_patterns(p)


def test_word_boundary_and_case(tmp_path):
    pats = _pats(tmp_path, "# comment\n\nFOO_COL\n")
    assert cd.scan_text("a", "select foo_col from t", pats)
    assert not cd.scan_text("a", "select xfoo_colx from t", pats)


def test_regex_and_japanese(tmp_path):
    pats = _pats(tmp_path, "re:\\bQZ\\d{3}\\b\n架空社\n")
    assert cd.scan_text("a", "table QZ123", pats)
    assert cd.scan_text("a", "これは架空社の資料", pats)
    assert not cd.scan_text("a", "QZ12", pats)


def test_hits_are_masked(tmp_path):
    pats = _pats(tmp_path, "SECRETWORD\n")
    (hit,) = cd.scan_text("f.md", "x SECRETWORD y", pats)
    assert "SECRETWORD" not in hit and "SE" in hit


def test_data_files_are_rejected(tmp_path):
    pats = _pats(tmp_path, "NOTHING_HERE\n")
    hits = cd.check_files([("data/x.csv", b"a,b\n"), ("docs/a.md", b"ok")], pats)
    assert len(hits) == 1 and "data/x.csv" in hits[0]


def test_missing_list_fails(tmp_path, monkeypatch):
    monkeypatch.setenv("FACTORY_HANDSON_DENYLIST", str(tmp_path / "none.txt"))
    assert cd.main(["--paths", __file__]) == 2
