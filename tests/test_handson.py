"""notebooks/lib/handson.py の名前の決まり。"""

import handson


def test_user_key_and_names():
    cfg = {**handson.DEFAULTS, "catalog": "handson", "s3_base": "s3://b/factory-handson/"}
    n = handson.derived(cfg, "taro.yamada@example.com")
    assert n["schema"] == "factory_handson_taro_yamada"
    assert n["landing_url"] == "s3://b/factory-handson/handson/factory_handson_taro_yamada/"
    assert n["job_name"] == "factory-handson-factory_handson_taro_yamada"
    assert n["agent_name"].endswith("（factory_handson_taro_yamada）")


def test_empty_schema_keeps_the_names_as_before():
    """schema が空、または自動で決まる名前と同じなら、表・ボリューム・ジョブの名前は前と同じ（頭に何も付けない）。"""
    base = {**handson.DEFAULTS, "catalog": "handson", "s3_base": "s3://b/factory-handson/"}
    for extra in ({}, {"schema": "factory_handson_taro_yamada"}, {"short_name": "taro"}):
        n = handson.derived({**base, **extra}, "taro.yamada@example.com")
        assert n["schema"] == "factory_handson_taro_yamada" and not n["schema_given"]
        assert n["prefix"] == "" and n["tables"]["gold"] == "gold_inspection_item"
        assert n["landing"] == "/Volumes/handson/factory_handson_taro_yamada/landing"
        assert n["landing_url"] == "s3://b/factory-handson/handson/factory_handson_taro_yamada/"
        assert n["sdp_schema"] == "factory_handson_taro_yamada_sdp" and n["sdp_prefix"] == ""
        assert n["pipeline_name"] == "factory-handson-sdp-factory_handson_taro_yamada"


def test_given_schema_is_used_as_is_and_names_get_my_prefix():
    cfg = {
        **handson.DEFAULTS,
        "catalog": "handson",
        "schema": "handson_shared",
        "s3_base": "s3://b/factory-handson",
    }
    a = handson.derived(cfg, "taro.yamada@example.com")
    b = handson.derived({**cfg, "short_name": "Hanako"}, "hanako.sato@example.com")
    assert a["schema"] == b["schema"] == "handson_shared" and a["schema_given"]
    assert a["prefix"] == "taro_yamada_" and b["prefix"] == "hanako_"
    assert (
        b["tables"]["gold"] == "hanako_gold_inspection_item" and b["tables"]["mv"] == "hanako_mv_inspection"
    )
    assert b["landing"] == "/Volumes/handson/handson_shared/hanako_landing"
    assert b["landing_url"] == "s3://b/factory-handson/handson/handson_shared/hanako/"
    assert b["sdp_schema"] == "handson_shared" and b["sdp_prefix"] == "hanako_sdp_"
    # ジョブ・Genie Agent・ダッシュボードの名前も人ごと
    for k in ("job_name", "agent_name", "dashboard_name", "pipeline_name", "landing_url", "work", "docs"):
        assert a[k] != b[k], k
    # 99_cleanup が、前に 00_setup で作った自分のスキーマを片付けるとき
    c = handson.derived(cfg, "taro.yamada@example.com", shared=False)
    assert c["schema"] == "handson_shared" and c["prefix"] == "" and not c["schema_given"]


def test_render_sql_and_prefix_tables():
    cfg = {**handson.DEFAULTS, "catalog": "c", "schema": "s", "short_name": "hanako", "s3_base": "s3://b"}
    names = handson.sql_names(handson.derived(cfg, "x@example.com"), data_format="csv")
    text = "SELECT * FROM {gold_inspection_item} WHERE f = '{data_format}' -- {landing}/inspection_item/ {type: date}"
    assert handson.render_sql(text, names) == (
        "SELECT * FROM hanako_gold_inspection_item WHERE f = 'csv' -- /Volumes/c/s/hanako_landing/inspection_item/ {type: date}"
    )
    sdp = "CREATE MATERIALIZED VIEW item_master AS SELECT * FROM read_files('${landing}/item_master/') JOIN silver_inspection_item"
    assert handson.prefix_tables(sdp, "p_") == (
        "CREATE MATERIALIZED VIEW p_item_master AS SELECT * FROM read_files('${landing}/item_master/') JOIN p_silver_inspection_item"
    )
    assert handson.prefix_tables(sdp, "") == sdp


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
        "__CATALOG__", "__SCHEMA__", "__PREFIX__"
    )


def test_genie_instructions_name_the_tables():
    import pathlib

    text = pathlib.Path(handson.__file__).with_name("genie_instructions.md").read_text(encoding="utf-8")
    for name in ("mv_inspection", "gold_inspection_item", "inspection_docs", "product_master"):
        assert name in text
    assert "mv_inspection_unit" not in text and "item_base_name" not in text
