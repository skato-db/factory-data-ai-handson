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
