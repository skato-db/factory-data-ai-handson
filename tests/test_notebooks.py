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
