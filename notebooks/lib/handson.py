"""ハンズオンのノートブックが共通で使う関数（ノートブックから import する普通の Python ファイル）。

- 設定（カタログ、S3 のパスなど）の保存と読み込み。00_setup の準備（設定の入力欄、スキーマ・ボリューム、合成データ）
- 受講者ごとの名前の決まり、表の名前
- LLM のエンドポイントの選び方
- Genie Agent を名前で探す
- 07章の AI/BI ダッシュボードの定義（notebooks/lib/dashboard.lvdash.json を作る元。tests で中身が同じかを確かめる）
"""

from __future__ import annotations

import json
import os
import re
import shutil

# ---------------------------------------------------------------- 設定と名前

#: 設定の既定値。00_setup のウィジェットで変えられる。
DEFAULTS = {
    "catalog": "",  # 必須：受講者全員で使うカタログ（管理者が用意）
    "schema": "",  # 主催者が指定したスキーマ（何人かで同じスキーマを使う）。空なら <schema_prefix><自分の名前> を作る
    "short_name": "",  # schema を指定したときに、自分の表・ボリュームの名前の頭に付ける短い名前。空ならメールアドレスから作る
    "s3_base": "",  # 必須：外部ロケーションの中の S3 のパス（例 s3://my-bucket/factory-handson）
    "schema_prefix": "factory_handson_",  # 自分のスキーマ名の接頭辞。スキーマ名は <接頭辞><自分の名前>
    "llm_endpoint": "",  # 空なら、使えるものから自動で選ぶ
    "warehouse_id": "",  # 空なら、使える SQL ウェアハウス（サーバーレス）から自動で選ぶ
    "rt_warehouse_id": "",  # 05章：管理者が用意した Lakehouse//RT のウェアハウスの ID
    "data_size": "s",  # 合成データの規模（s・m・l・tb。factory_handson.synth.PRESETS）。tb は CSV で約1 TB
    "data_format": "csv",  # 合成データの形式（csv か parquet）
}

#: ジョブなどの名前の接頭辞
NAME_PREFIX = "factory-handson"

#: 00_setup が作るスキーマのコメント（99_cleanup は、このコメントの付いた自分のスキーマを探す）
SCHEMA_COMMENT = "factory-data-ai-handson の自分の作業場所"

#: LLM を自動で選ぶときの、好む順（名前にこの文字列を含むもの。同じ順位なら名前の新しそうなもの）
LLM_PREFERENCE = ("claude-sonnet", "claude-opus", "claude", "gpt", "gemini", "llama")

#: 取り込む元のファイル（landing の下のフォルダ名）。docs/data-design.md の4本の表
SOURCES = {
    "header": "inspection_header",  # ヘッダー：1台×1検査工程
    "item": "inspection_item",  # 明細：1台×1検査工程×1項目（初回と最後の再検査を1行に並べる）
    "item_master": "item_master",  # 検査項目マスタ：ライン×検査の種類×検査工程×項目
    "product_master": "product_master",  # 品目マスタ：品目（機種・仕向けなど）
}

#: 02・03章で作り、後の章で使う表・ビューの名前
TABLES = {
    "bronze_header": "bronze_inspection_header",
    "bronze_item": "bronze_inspection_item",
    "silver_header": "silver_inspection_header",
    "silver_item": "silver_inspection_item",
    "item_master": "item_master",
    "product_master": "product_master",
    "gold": "gold_inspection_item",  # 1台×1検査工程×1項目の1表（MV。unit_serial で clustering。05章の RT も読む）
    "mv": "mv_inspection",  # メトリクスビュー：台数・直行率・検査数・NG 率・平均
    "docs_text": "inspection_docs_text",  # 03章：文書の本文（1行＝1文書）
    "docs": "inspection_docs",  # 03章：文書の本文と要約（1行＝1文書）
    "docs_limits": "inspection_docs_limits",  # 付録 A5：検査規格書から抜き出した規格値
}

#: 00_setup が作るボリューム（landing は S3 の外部ボリューム、work・docs はマネージド）
VOLUMES = ("landing", "work", "docs")

#: 文書の PDF の置き場所（リポジトリの中の相対パス）。00_setup がボリュームにコピーする
DOCS_DIR = os.path.join("docs", "pdf")


def user_key(email: str) -> str:
    """メールアドレスから、名前に使える短い文字列を作る（taro.yamada@example.com → taro_yamada）。"""
    return re.sub(r"[^0-9a-z]+", "_", email.split("@")[0].lower()).strip("_")


def config_path(email: str) -> str:
    """自分の設定ファイルの場所（ワークスペースの自分のホーム。どのノートブックからも同じ場所）。"""
    return f"/Workspace/Users/{email}/.factory_handson/config.json"


def load_config(email: str) -> dict:
    p = config_path(email)
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            return {**DEFAULTS, **json.load(f)}
    return dict(DEFAULTS)


def save_config(email: str, cfg: dict) -> str:
    p = config_path(email)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    return p


def derived(cfg: dict, email: str, shared: bool | None = None) -> dict:
    """設定から、スキーマ名・表の名前・ボリュームのパスなど、決まった名前を作る。

    - schema が空（または自動で決まる名前と同じ）：スキーマは <schema_prefix><自分の名前>。表・ボリュームの名前はそのまま
    - schema を指定した：そのスキーマを何人かで使う。表・ボリュームの名前の頭に <短い名前>_ を付けて、人ごとに分ける
    - shared=False：schema を指定していても、自分だけのスキーマとして扱う（99_cleanup が、前に 00_setup で作ったスキーマを片付けるとき）
    """
    key = user_key(email)
    auto = f"{cfg['schema_prefix']}{key}"
    given = (cfg.get("schema") or "").strip()
    schema = given or auto
    given = "" if given == auto or shared is False else given
    short = user_key(cfg.get("short_name") or "") or key
    prefix = f"{short}_" if given else ""
    label = f"{schema}-{short}" if given else schema  # ジョブ・Genie Agent などの名前に入れる、人ごとの印
    vol = f"/Volumes/{cfg['catalog']}/{schema}"
    return {
        "user_key": key,
        "schema": schema,
        "schema_given": bool(given),  # True なら、指定されたスキーマ（00_setup は作らず、99_cleanup は消さない）
        "short_name": short,
        "prefix": prefix,  # 表・ボリュームの名前の頭に付けるもの（スキーマを指定しないときは空）
        "tables": {k: f"{prefix}{v}" for k, v in TABLES.items()},  # 例 tables["gold"] は <prefix>gold_inspection_item
        "volumes": {v: f"{prefix}{v}" for v in VOLUMES},
        # 外部ボリューム landing の実体（S3）。カタログ・スキーマ（と短い名前）ごとに別のパスにする
        # （外部ボリュームは、ほかの外部ボリュームと同じ場所や、その上下の場所を使えないため）
        "landing_url": cfg["s3_base"].rstrip("/")
        + f"/{cfg['catalog']}/{schema}/"
        + (f"{short}/" if given else ""),
        "landing": f"{vol}/{prefix}landing",  # 外部ボリューム（S3）：検査データと文書の PDF が届く場所
        "work": f"{vol}/{prefix}work",  # マネージドボリューム：翌日以降に届く分の控え
        "docs": f"{vol}/{prefix}docs",  # マネージドボリューム：Genie Agent が読む文書の PDF
        # ジョブ・Genie Agent・ダッシュボードの名前。人ごとに別の名前にする（名前で探して作り直す・消す）
        "job_name": f"{NAME_PREFIX}-{label}",
        "agent_name": f"DU 検査データ アシスタント（{label}）",
        "dashboard_name": f"DU 検査の振り返り（{label}）",
        # 付録 A4 のパイプラインと、その表（スキーマを指定しないときは別のスキーマ、指定したときは同じスキーマに頭の名前を変えて作る）
        "pipeline_name": f"{NAME_PREFIX}-sdp-{label}",
        "sdp_schema": schema if given else f"{schema}_sdp",
        "sdp_prefix": f"{prefix}sdp_" if given else "",
    }


def sql_names(names: dict, **values: str) -> dict:
    """render_sql で { } の中に書ける名前：表の名前（例 {gold_inspection_item}）、ボリュームのパス（{landing}・{work}）、values。"""
    out = {base: names["tables"][k] for k, base in TABLES.items()}
    out.update({"landing": names["landing"], "work": names["work"]})
    out.update(values)
    return out


def prefix_tables(text: str, prefix: str) -> str:
    """SQL の中の表の名前（TABLES の名前。パスや文字列の中は除く）の頭に prefix を付ける（付録 A4 のパイプラインのソース）。"""
    if not prefix:
        return text
    names = "|".join(sorted(TABLES.values(), key=len, reverse=True))
    return re.sub(rf"(?<![/\w.'{{])({names})(?![/\w}}])", lambda m: prefix + m.group(1), text)


def render_sql(text: str, names: dict) -> str:
    """SQL の中の {名前} を、names の値に置き換える（names にない { } はそのまま残す。YAML の {type: ...} など）。"""
    return re.sub(r"\{(\w+)\}", lambda m: str(names.get(m.group(1), m.group(0))), text)


def pick_llm(endpoints: list[dict], preferred: str = "") -> str:
    """使う LLM のエンドポイントを選ぶ。

    endpoints は {"name", "task", "ready", "foundation_model"} の一覧（00_setup がワークスペースから集める）。
    preferred があればそれを使う。なければ、準備ができているチャット用の基盤モデルから、LLM_PREFERENCE の順に選ぶ。
    """
    if preferred:
        return preferred
    chat = [
        e["name"] for e in endpoints if e["task"] == "llm/v1/chat" and e["ready"] and e["foundation_model"]
    ]
    if not chat:
        raise ValueError(
            "使える LLM のエンドポイントがありません。00_setup の入力欄 llm_endpoint に名前を入れてください。"
        )

    def rank(name: str) -> tuple[int, list[int]]:
        hit = [i for i, k in enumerate(LLM_PREFERENCE) if k in name]
        # 名前の中の数字を版として比べ、新しい版を先にする（5-5 は 5 より、5 は 4-8 より新しい）
        version = [-int(x) for x in re.findall(r"\d+", name)] + [1]
        return (hit[0] if hit else len(LLM_PREFERENCE), version)

    return sorted(chat, key=rank)[0]


def copy_tree(src: str, dst: str) -> int:
    """src の下のファイルを dst にコピーする（同じ名前のファイルがあれば飛ばす）。コピーした数を返す。

    ボリューム（/Volumes/...）は、ふつうのファイルのパスで読み書きできる。
    """
    n = 0
    for root, _dirs, files in os.walk(src):
        for name in files:
            if name.startswith((".", "_")):  # Spark の _SUCCESS などは置かない
                continue
            rel = os.path.relpath(os.path.join(root, name), src)
            target = os.path.join(dst, rel)
            if os.path.exists(target):
                continue
            os.makedirs(os.path.dirname(target), exist_ok=True)
            shutil.copyfile(os.path.join(root, name), target)
            n += 1
    return n


# ---------------------------------------------------------------- 00_setup の準備（受講者は中身を読まなくてよい）


def setup_config(spark, dbutils, w) -> dict:
    """00_setup の入力欄（ウィジェット）を出し、値を確かめて保存する。空の値は、使えるものから自動で選ぶ。"""
    from databricks.sdk.service.sql import StatementState

    me = spark.sql("SELECT current_user()").first()[0]
    saved = load_config(me)  # 前に保存した値があれば、それを初期値にする
    for key in DEFAULTS:
        dbutils.widgets.text(key, saved.get(key, "") or DEFAULTS[key], key)
    cfg = {key: dbutils.widgets.get(key).strip() for key in DEFAULTS}
    for key in ("schema_prefix", "data_size", "data_format"):
        cfg[key] = cfg[key] or DEFAULTS[key]
    missing = [k for k in ("catalog", "s3_base") if not cfg[k]]
    assert not missing, f"上の入力欄に {missing} を入れてから、もう一度このセルを実行してください。"
    for k in ("schema", "short_name"):
        assert not cfg[k] or re.fullmatch(r"[A-Za-z0-9_]+", cfg[k]), (
            f"{k} には、英数字と _ だけの名前を入れてください（空なら自動で決まります）。"
        )
    assert cfg["s3_base"].startswith("s3://"), "s3_base は s3:// で始まる S3 のパスにしてください。"
    assert cfg["data_size"] in ("s", "m", "l", "tb"), "data_size は s・m・l・tb のどれかにしてください。"
    assert cfg["data_format"] in ("csv", "parquet"), "data_format は csv か parquet にしてください。"
    try:
        spark.sql(f"USE CATALOG `{cfg['catalog']}`")
    except Exception:  # noqa: BLE001
        raise RuntimeError(
            f"カタログ {cfg['catalog']} がないか、使う権限（USE CATALOG）がありません。"
            "カタログの名前を確かめるか、管理者に権限を付けてもらってください（docs/admin-setup.md）。"
        ) from None
    if not cfg["llm_endpoint"]:  # 空なら、このワークスペースにあるチャット用の基盤モデルから選ぶ
        endpoints = [
            {
                "name": e.name,
                "task": e.task,
                "ready": bool(e.state and e.state.ready and e.state.ready.value == "READY"),
                "foundation_model": any(
                    se.foundation_model for se in ((e.config and e.config.served_entities) or [])
                ),
            }
            for e in w.serving_endpoints.list()
        ]
        cfg["llm_endpoint"] = pick_llm(endpoints)
    warehouses = w.api_client.do("GET", "/api/2.0/sql/warehouses").get("warehouses", [])

    def usable(warehouse_id: str) -> bool:
        try:
            r = w.statement_execution.execute_statement(
                statement="SELECT 1", warehouse_id=warehouse_id, wait_timeout="50s"
            )
            return r.status.state in (StatementState.SUCCEEDED, StatementState.CLOSED)  # RT は CLOSED で返す
        except Exception:  # noqa: BLE001
            return False

    if not cfg["warehouse_id"]:  # サーバーレスで動いているものを優先する（Lakehouse//RT は除く）
        cands = [x for x in warehouses if x.get("warehouse_type") != "REALTIME"]
        cands.sort(key=lambda x: (not x.get("enable_serverless_compute"), x.get("state") != "RUNNING"))
        cfg["warehouse_id"] = next((x["id"] for x in cands if usable(x["id"])), "")
        assert cfg["warehouse_id"], (
            "使える SQL ウェアハウスがありません。管理者に、ウェアハウスの CAN USE の権限を付けてもらうか、"
            "入力欄 warehouse_id に使うウェアハウスの ID を入れてください。"
        )
    by_id = {x["id"]: x for x in warehouses}
    rt = by_id.get(cfg["rt_warehouse_id"]) if cfg["rt_warehouse_id"] else None
    if cfg["rt_warehouse_id"] and (not rt or rt.get("warehouse_type") != "REALTIME"):
        print(
            f"注意：rt_warehouse_id {cfg['rt_warehouse_id']} は、見える Lakehouse//RT のウェアハウスではありません。"
        )
    print("保存した:", save_config(me, cfg))
    names = derived(cfg, me)
    for k in (
        "catalog",
        "s3_base",
        "llm_endpoint",
        "warehouse_id",
        "rt_warehouse_id",
        "data_size",
        "data_format",
    ):
        note = (
            f"（{by_id.get(cfg[k], {}).get('name', '見つかりません')}）"
            if k.endswith("warehouse_id") and cfg[k]
            else ""
        )
        print(f"  {k:16}: {cfg[k] or '（なし）'}{note}")
    if names["schema_given"]:
        print(f"  スキーマ        : {cfg['catalog']}.{names['schema']}（指定した名前。何人かで使う）")
        print(f"  自分の短い名前  : {names['short_name']}（表の名前は {names['tables']['gold']} のようになります）")
    else:
        print(f"  自分のスキーマ  : {cfg['catalog']}.{names['schema']}（自動で決めた名前）")
    print(f"  自分の S3      : {names['landing_url']}")
    return cfg


def create_my_place(spark, catalog: str, schema: str, landing_url: str, volumes: dict | None = None) -> None:
    """自分のスキーマと、ボリューム3つ（landing は S3 の外部ボリューム、work・docs はマネージド）を作る。

    スキーマがすでにあれば、作らずにそのまま使う（スキーマを作る権限がなくても、あるスキーマには書ける）。
    カタログは作らない。volumes はボリュームの名前（derived の volumes。何人かで同じスキーマを使うときは頭に短い名前が付く）。
    """
    vols = volumes or {v: v for v in VOLUMES}
    fq = f"`{catalog}`.`{schema}`"
    if spark.sql(f"SHOW SCHEMAS IN `{catalog}` LIKE '{schema}'").count():
        print(f"スキーマ {catalog}.{schema} はすでにあるので、そのまま使います。")
    else:
        try:
            spark.sql(f"CREATE SCHEMA IF NOT EXISTS {fq} COMMENT '{SCHEMA_COMMENT}'")
        except Exception:  # noqa: BLE001
            raise RuntimeError(
                f"スキーマ {catalog}.{schema} が見えず、作る権限（CREATE SCHEMA）もありません。"
                "スキーマの名前を確かめるか、管理者にスキーマを用意して権限を付けてもらってください（docs/admin-setup.md）。"
            ) from None
    try:
        spark.sql(
            f"CREATE EXTERNAL VOLUME IF NOT EXISTS {fq}.`{vols['landing']}` LOCATION '{landing_url}' "
            "COMMENT '検査データのファイルと文書の PDF が届く場所（S3）'"
        )
    except Exception as e:  # noqa: BLE001
        if "LOCATION_OVERLAP" not in str(e):
            raise
        raise RuntimeError(  # 同じ S3 のパスを、別のスキーマの外部ボリュームがすでに使っている
            f"S3 のパス {landing_url} は、別の外部ボリュームがすでに使っています。"
            "前に別のスキーマ名で実行していたら、そのスキーマを 99_cleanup で片付けるか、s3_base を別の値にしてください。"
        ) from None
    loc = spark.sql(f"DESCRIBE VOLUME {fq}.`{vols['landing']}`").first()["storage_location"]
    if loc.rstrip("/") != landing_url.rstrip("/"):
        print(f"注意：{vols['landing']} は前に作った場所 {loc} のまま使います（いまの設定では {landing_url}）。")
    spark.sql(f"CREATE VOLUME IF NOT EXISTS {fq}.`{vols['work']}` COMMENT '翌日以降に届く分の控え'")
    spark.sql(f"CREATE VOLUME IF NOT EXISTS {fq}.`{vols['docs']}` COMMENT 'Genie Agent が読む文書の PDF'")


def prepare_data(spark, size: str, fmt: str, landing: str, future: str, work: str) -> None:
    """合成の検査データを作って landing（と、翌日以降の分を future）に置く。同じ設定のデータがあれば作り直さない。"""
    import tempfile

    from factory_handson import synth

    syn_cfg = synth.config_from(size)
    want = {"config": synth.config_dict(syn_cfg), "format": fmt}
    manifest_path = f"{work}/manifest.json"
    print("規模の見積もり:", synth.estimate(syn_cfg))
    have = None
    if os.path.exists(manifest_path):
        with open(manifest_path, encoding="utf-8") as f:
            have = json.load(f)
    header_dir = f"{landing}/{SOURCES['header']}"
    if have and not (os.path.isdir(header_dir) and os.listdir(header_dir)):
        print("控えはありますが、取り込み元のファイルがありません。同じ設定で作り直します:", header_dir)
        have = None  # S3 の場所を作り直したときなど
    if have and {k: have.get(k) for k in want} == want:
        print("同じ設定で作ったデータがあるので、作り直しません:", manifest_path)
        return
    if have:
        raise RuntimeError(
            f"前に別の設定（{have.get('config', {}).get('lines')} ライン、形式 {have.get('format')}）で作ったデータがあります。"
            "作り直すときは、99_cleanup で片付けてから、もう一度 00_setup を実行してください。"
        )
    if size == "s":  # このノートブックのコンピュートの一時フォルダに作ってからコピーする
        with tempfile.TemporaryDirectory() as tmp:
            m = synth.generate(tmp, syn_cfg, fmt=fmt)
            print("landing:", copy_tree(f"{tmp}/landing", landing), "ファイル →", landing)
            print("future :", copy_tree(f"{tmp}/future", future), "ファイル →", future)
        want["rows"] = m["rows"]
    else:  # m 以上は Spark で並列に作る
        from factory_handson import synth_spark

        want.update(synth_spark.write_spark(spark, syn_cfg, landing, future, fmt=fmt))
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(want, f, ensure_ascii=False, indent=2)
    print("書いた:", manifest_path, json.dumps(want.get("rows", want.get("estimate")), ensure_ascii=False))


# ---------------------------------------------------------------- Genie Agent（06章。定義は notebooks/lib/genie_instructions.md と、06章のセル）


def find_agent_id(api, display_name: str) -> str:
    """表示名が同じ Genie Agent の ID を返す（なければ空）。api は WorkspaceClient().api_client.do。"""
    token = ""
    while True:
        r = api(
            "GET",
            "/api/2.0/genie/agents",
            query={"page_size": 100, **({"page_token": token} if token else {})},
        )
        for a in r.get("genie_agents", []):
            if a.get("display_name") == display_name:
                return a["name"].split("/")[-1]
        token = r.get("next_page_token", "")
        if not token:
            return ""


# ---------------------------------------------------------------- 07章の AI/BI ダッシュボード


def _field(name: str, expr: str | None = None) -> dict:
    return {"name": name, "expression": expr or f"`{name}`"}


def _widget(name, dataset, fields, spec, pos, disaggregated=False) -> dict:
    return {
        "widget": {
            "name": name,
            "queries": [
                {
                    "name": "main_query",
                    "query": {"datasetName": dataset, "fields": fields, "disaggregated": disaggregated},
                }
            ],
            "spec": spec,
        },
        "position": pos,
    }


def _filter(name, field, label, datasets, pos) -> dict:
    """機種・仕向けの絞り込み。field を持つすべてのデータセットに効く。"""
    return {
        "widget": {
            "name": name,
            "queries": [
                {
                    "name": f"{name}_{ds}",
                    "query": {"datasetName": ds, "fields": [_field(field)], "disaggregated": False},
                }
                for ds in datasets
            ],
            "spec": {
                "version": 2,
                "widgetType": "filter-multi-select",
                "encodings": {
                    "fields": [
                        {"fieldName": field, "displayName": label, "queryName": f"{name}_{ds}"}
                        for ds in datasets
                    ]
                },
                "frame": {"showTitle": True, "title": label},
            },
        },
        "position": pos,
    }


def build_dashboard(catalog: str, schema: str, prefix: str = "") -> dict:
    """品質の振り返りのダッシュボード（AI/BI、serialized_dashboard の中身）を作る。

    数字はメトリクスビュー mv_inspection から、パレートと値の分布は gold_inspection_item から引く。
    パレートの累積の割合は、データセットの SQL の側で計算する。prefix は表の名前の頭（derived の prefix）。
    """
    fq = f"{catalog}.{schema}.{prefix}"
    datasets = [
        {
            "name": "ds_mv",
            "displayName": "検査の指標（メトリクスビュー）",
            "asset_name": f"{fq}mv_inspection",
        },
        {
            "name": "ds_pareto",
            "displayName": "NG のパレート（累積の割合つき。全体）",
            "queryLines": [
                "WITH ng AS (\n",
                "  SELECT concat(inspection_type, ' ', regexp_replace(item_name, '[0-9]+$', '')) AS item, sum(first_judge) AS ng\n",
                f"  FROM {fq}gold_inspection_item GROUP BY ALL\n",
                ")\n",
                "SELECT item, ng, sum(ng) OVER (ORDER BY ng DESC, item ROWS UNBOUNDED PRECEDING) / sum(ng) OVER () AS cum_share\n",
                "FROM ng WHERE ng > 0 ORDER BY ng DESC, item\n",
            ],
        },
        {
            "name": "ds_values",
            "displayName": "L02 完成検査 E2 の出力軸トルク（値の分布）",
            "queryLines": [
                "SELECT tested_at, tester_id, model, destination, first_value, lower_limit, upper_limit\n",
                f"FROM {fq}gold_inspection_item\n",
                "WHERE line_code = 'L02' AND inspection_type = 'eol' AND inspection_process_code = 'E2' AND item_name LIKE '出力軸トルク%'\n",
            ],
        },
    ]
    q = {"type": "quantitative"}
    cat = {"type": "categorical"}
    pct = {"type": "number-percent", "decimalPlaces": {"type": "exact", "places": 2}}

    def counter(name, ds, measure, label, x, fmt=None):
        enc = {"fieldName": f"measure({measure})", "displayName": label}
        if fmt:
            enc["format"] = fmt
        return _widget(
            name,
            ds,
            [_field(f"measure({measure})", f"MEASURE(`{measure}`)")],
            {
                "version": 2,
                "widgetType": "counter",
                "encodings": {"value": enc},
                "frame": {"showTitle": True, "title": label},
            },
            {"x": x, "y": 2, "width": 2, "height": 3},
        )

    layout = [
        {
            "widget": {
                "name": "title",
                "multilineTextboxSpec": {
                    "lines": [
                        "## DU 検査の振り返り\n",
                        "02章のメトリクスビューと Gold の表から作ったダッシュボード（Genie App Builder が使えない環境の代わり）。",
                    ]
                },
            },
            "position": {"x": 0, "y": 0, "width": 4, "height": 2},
        },
        _filter(
            "f_model", "model", "機種", ["ds_mv", "ds_values"], {"x": 4, "y": 0, "width": 1, "height": 2}
        ),
        _filter(
            "f_dest",
            "destination",
            "仕向け",
            ["ds_mv", "ds_values"],
            {"x": 5, "y": 0, "width": 1, "height": 2},
        ),
        counter("c_units", "ds_mv", "units", "台数", 0),
        counter("c_fpy", "ds_mv", "first_pass_yield", "直行率", 2, pct),
        counter("c_ng", "ds_mv", "ng_rate", "NG 率（初回）", 4, pct),
        _widget(
            "yield",
            "ds_mv",
            [
                _field("day"),
                _field("line_code"),
                _field("measure(first_pass_yield)", "MEASURE(`first_pass_yield`)"),
            ],
            {
                "version": 3,
                "widgetType": "line",
                "encodings": {
                    "x": {"fieldName": "day", "scale": {"type": "temporal"}, "displayName": "日"},
                    "y": {
                        "fieldName": "measure(first_pass_yield)",
                        "scale": q,
                        "displayName": "直行率",
                        "format": pct,
                    },
                    "color": {"fieldName": "line_code", "scale": cat, "displayName": "ライン"},
                },
                "frame": {"showTitle": True, "title": "ラインごとの直行率（全検査の種類）"},
            },
            {"x": 0, "y": 5, "width": 3, "height": 6},
        ),
        _widget(
            "pareto",
            "ds_pareto",
            [_field("item"), _field("sum(ng)", "SUM(`ng`)")],
            {
                "version": 3,
                "widgetType": "bar",
                "encodings": {
                    "x": {
                        "fieldName": "item",
                        "scale": {"type": "categorical", "sort": {"by": "y-reversed"}},
                        "displayName": "検査の種類・項目",
                    },
                    "y": {"fieldName": "sum(ng)", "scale": q, "displayName": "初回 NG の件数"},
                },
                "frame": {"showTitle": True, "title": "NG のパレート（初回 NG の件数。全体）"},
            },
            {"x": 3, "y": 5, "width": 3, "height": 6},
        ),
        _widget(
            "pareto_table",
            "ds_pareto",
            [_field("item"), _field("ng"), _field("cum_share")],
            {
                "version": 2,
                "widgetType": "table",
                "encodings": {
                    "columns": [
                        {"fieldName": "item", "displayName": "検査の種類・項目"},
                        {"fieldName": "ng", "displayName": "初回 NG の件数"},
                        {"fieldName": "cum_share", "displayName": "累積の割合", "format": pct},
                    ]
                },
                "frame": {
                    "showTitle": True,
                    "title": "パレートの累積の割合（全体。機種・仕向けの絞り込みは効かない）",
                },
            },
            {"x": 0, "y": 18, "width": 3, "height": 5},
            disaggregated=True,
        ),
        _widget(
            "tester",
            "ds_mv",
            [
                _field("tester_id"),
                _field("item_name"),
                _field("measure(inspections)", "MEASURE(`inspections`)"),
                _field("measure(ng_rate)", "MEASURE(`ng_rate`)"),
                _field("measure(mean_value)", "MEASURE(`mean_value`)"),
            ],
            {
                "version": 2,
                "widgetType": "table",
                "encodings": {
                    "columns": [
                        {"fieldName": "tester_id", "displayName": "テスタ"},
                        {"fieldName": "item_name", "displayName": "項目"},
                        {"fieldName": "measure(inspections)", "displayName": "検査数"},
                        {"fieldName": "measure(ng_rate)", "displayName": "NG 率", "format": pct},
                        {"fieldName": "measure(mean_value)", "displayName": "平均"},
                    ]
                },
                "frame": {"showTitle": True, "title": "テスタの比較（テスタ×検査項目）"},
            },
            {"x": 0, "y": 11, "width": 3, "height": 7},
        ),
        _widget(
            "values",
            "ds_values",
            [_field("tested_at"), _field("first_value"), _field("tester_id")],
            {
                "version": 3,
                "widgetType": "scatter",
                "encodings": {
                    "x": {
                        "fieldName": "tested_at",
                        "scale": {"type": "temporal"},
                        "displayName": "検査の日時",
                    },
                    "y": {"fieldName": "first_value", "scale": q, "displayName": "出力軸トルク N·m"},
                    "color": {"fieldName": "tester_id", "scale": cat, "displayName": "テスタ"},
                },
                "frame": {
                    "showTitle": True,
                    "title": "値の分布：L02 完成検査 E2 の出力軸トルク（テスタごと）",
                },
            },
            {"x": 3, "y": 11, "width": 3, "height": 7},
            disaggregated=True,
        ),
    ]
    return {
        "datasets": datasets,
        "pages": [
            {
                "name": "review",
                "displayName": "品質の振り返り",
                "pageType": "PAGE_TYPE_CANVAS",
                "layout": layout,
            }
        ],
    }
