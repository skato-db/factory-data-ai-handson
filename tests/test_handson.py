"""notebooks/lib/handson.py の名前の決まり。"""

import handson


def test_user_key_and_names():
    cfg = {**handson.DEFAULTS, "catalog": "handson", "s3_base": "s3://b/factory-handson/"}
    n = handson.derived(cfg, "taro.yamada@example.com")
    assert n["schema"] == "factory_handson_taro_yamada"
    assert n["landing_url"] == "s3://b/factory-handson/handson/factory_handson_taro_yamada/"
    assert n["job_name"] == "factory-handson-factory_handson_taro_yamada"
    assert n["agent_name"].endswith("（factory_handson_taro_yamada）")


def test_pick_llm_prefers_claude_and_newer():
    eps = [
        {"name": "databricks-llama-4", "task": "llm/v1/chat", "ready": True, "foundation_model": True},
        {
            "name": "databricks-claude-sonnet-4",
            "task": "llm/v1/chat",
            "ready": True,
            "foundation_model": True,
        },
        {
            "name": "databricks-claude-sonnet-5",
            "task": "llm/v1/chat",
            "ready": True,
            "foundation_model": True,
        },
    ]
    assert handson.pick_llm(eps) == "databricks-claude-sonnet-5"
    assert handson.pick_llm(eps, "mine") == "mine"


def test_dashboard_uses_my_schema():
    import json

    spec = handson.build_dashboard("handson", "factory_handson_taro")
    text = json.dumps(spec, ensure_ascii=False)
    assert "handson.factory_handson_taro.mv_inspection" in text
    assert "mv_inspection_unit" not in text and "cpk" not in text
    names = {ds["name"] for ds in spec["datasets"]}
    for item in spec["pages"][0]["layout"]:
        for q in item["widget"].get("queries", []):
            assert q["query"]["datasetName"] in names


def test_dashboard_file_matches_the_definition():
    """07章が読む notebooks/lib/dashboard.lvdash.json は、build_dashboard の中身と同じ（直したら作り直す）。"""
    import json
    import pathlib

    path = pathlib.Path(handson.__file__).with_name("dashboard.lvdash.json")
    assert json.loads(path.read_text(encoding="utf-8")) == handson.build_dashboard(
        "__CATALOG__", "__SCHEMA__"
    )


def test_genie_instructions_name_the_tables():
    import pathlib

    text = pathlib.Path(handson.__file__).with_name("genie_instructions.md").read_text(encoding="utf-8")
    for name in ("mv_inspection", "gold_inspection_item", "inspection_docs", "product_master"):
        assert name in text
    assert "mv_inspection_unit" not in text and "item_base_name" not in text
