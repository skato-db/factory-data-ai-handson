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


def test_percentile():
    assert handson.percentile([1, 2, 3, 4], 0.5) == 2.5
    assert handson.percentile([5], 0.9) == 5
    assert handson.percentile([10, 20, 30, 40, 50], 0.9) == 46


def test_deliver_day_copies_once(tmp_path):
    future, landing = tmp_path / "future", tmp_path / "landing"
    for name in ("inspection_result", "inspection_measure"):
        for day in ("2026-11-05", "2026-11-06"):
            d = future / name / f"day={day}"
            d.mkdir(parents=True)
            (d / "part-0.csv").write_text("a\n1\n")
            (d / "_SUCCESS").write_text("")
    assert handson.future_days(str(future)) == ["2026-11-05", "2026-11-06"]
    assert handson.deliver_day(str(future), str(landing), "2026-11-05") == 2  # _SUCCESS は置かない
    assert handson.deliver_day(str(future), str(landing), "2026-11-05") == 0  # 2回目は置き直さない
    assert (landing / "inspection_measure" / "day=2026-11-05" / "part-0.csv").exists()


def test_genie_definition_is_sorted_and_names_my_tables():
    d = handson.build_definition(
        "handson", "factory_handson_taro", "/Volumes/handson/factory_handson_taro/docs"
    )
    ids = [t["identifier"] for t in d["resources"]["tables"]]
    assert ids == sorted(ids) and all(i.startswith("handson.factory_handson_taro.") for i in ids)
    for key in ("sample_questions",):
        xs = [x["id"] for x in d["config"][key]]
        assert xs == sorted(xs)
    assert d["resources"]["volumes"][0]["path"].endswith("/docs/")


def test_dashboard_uses_my_schema():
    import json

    spec = handson.build_dashboard("handson", "factory_handson_taro")
    text = json.dumps(spec, ensure_ascii=False)
    assert "handson.factory_handson_taro.gold_line_daily_yield" in text
    names = {ds["name"] for ds in spec["datasets"]}
    for item in spec["pages"][0]["layout"]:
        for q in item["widget"].get("queries", []):
            assert q["query"]["datasetName"] in names
