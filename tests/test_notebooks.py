"""受講者のノートブック（.ipynb）の形式と中身の決まり。"""

import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
NB = ROOT / "notebooks"


def _notebooks():
    return sorted(NB.rglob("*.ipynb"))


def _text(p):
    nb = json.loads(p.read_text(encoding="utf-8"))
    return nb, "".join("".join(c["source"]) for c in nb["cells"])


def test_notebooks_are_ipynb_with_env_version():
    assert _notebooks(), "notebooks/ に .ipynb がない"
    drafts = [
        p
        for p in NB.rglob("*.py")
        if p.read_text(encoding="utf-8").startswith("# Databricks notebook source")
    ]
    assert not drafts, f".ipynb にしていないノートブック: {drafts}"
    for p in _notebooks():
        nb, _ = _text(p)
        meta = nb["metadata"]["application/vnd.databricks.v1+notebook"]
        assert int(meta["environmentMetadata"]["environment_version"]) >= 4, p.name


def test_no_outputs_committed():
    """実行結果（表の中身が入りうる）をコミットしない。"""
    for p in _notebooks():
        nb, _ = _text(p)
        for c in nb["cells"]:
            assert not c.get("outputs"), f"{p.name}: 出力が残っている"


def test_chapters_have_purpose_time_and_next():
    for p in _notebooks():
        if p.name.startswith("_"):
            continue
        _, text = _text(p)
        assert "所要時間" in text and "目的" in text, p.name
        assert "次に見るもの" in text, p.name


def test_images_exist():
    for p in _notebooks():
        _, text = _text(p)
        for part in text.split("](./images/")[1:]:
            name = part.split(")")[0]
            assert (p.parent / "images" / name).exists(), f"{p.name}: {name}"


def test_markdown_did_not_end_up_in_code_cells():
    """%md の見出しの行が抜けて、説明の文がコードのセルになっていないこと。"""
    for p in _notebooks():
        nb, _ = _text(p)
        for c in nb["cells"]:
            if c["cell_type"] == "code" and c["source"]:
                assert not c["source"][0].startswith("## "), f"{p.name}: {c['source'][0][:40]}"


#: 受講者の章（00・99・共通のノートブックを除く）。見えない道具（handson.*、run_step）をセルで使わない
LEARNER = [p for p in sorted(NB.rglob("*.ipynb")) if not p.name.startswith(("_", "00_", "99_"))]


#: 量の目安と「図は画像」を確かめる章（本編と、02章から続く付録 A4・A5。A1〜A3 は読むだけのコードの例）
SIZED = [p for p in LEARNER if not p.name.startswith(("A1_", "A2_", "A3_"))]


def _code_cells(nb):
    return ["".join(c["source"]) for c in nb["cells"] if c["cell_type"] == "code"]


def test_learner_cells_do_not_use_hidden_helpers():
    for p in LEARNER:
        nb, _ = _text(p)
        for src in _code_cells(nb):
            hits = [m for m in ("handson.", "run_step") if m in src]
            assert not hits, f"{p.name}: {hits} — {src[:60]}"


def test_learner_chapters_stay_small():
    """docs/plan.md の量の目安：コードのセルは 10 まで（%run を除く）、1つのセルは 20 行まで。

    メトリクスビューの YAML だけは、項目ごとに説明・言い換え・表示の形を書くので 100 行まで。
    """
    for p in SIZED:
        nb, _ = _text(p)
        cells = [s for s in _code_cells(nb) if not s.startswith("%run")]
        assert len(cells) <= 10, f"{p.name}: コードのセルが {len(cells)} 個"
        for src in cells:
            limit = 100 if "WITH METRICS LANGUAGE YAML" in src else 20
            assert len(src.splitlines()) <= limit, f"{p.name}: {len(src.splitlines())} 行のセル — {src[:60]}"


def test_no_text_diagrams_in_markdown():
    """図は画像にする（矢印の文字の図をコードブロックに書かない）。"""
    for p in SIZED:
        nb, _ = _text(p)
        for c in nb["cells"]:
            src = "".join(c["source"])
            if c["cell_type"] == "markdown":
                for block in src.split("```")[1::2]:
                    assert "─▶" not in block and "──" not in block, f"{p.name}: 文字の図"
