"""ハンズオンのノートブックが共通で使う関数（ノートブックから import する普通の Python ファイル）。

- 設定（カタログ、S3 のパスなど）の保存と読み込み
- 受講者ごとの名前の決まり、表の名前
- LLM のエンドポイントの選び方
- Genie Agent の定義と、作成・更新
- 06章の AI/BI ダッシュボードの定義
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil

# ---------------------------------------------------------------- 設定と名前

#: 設定の既定値。00_setup のウィジェットで変えられる。
DEFAULTS = {
    "catalog": "",  # 必須：受講者全員で使うカタログ（管理者が用意）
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

#: 取り込む元のファイル（landing の下のフォルダ名）。docs/data-design.md の3本の表
SOURCES = {
    "result": "inspection_result",  # ヘッダー：1台×1ステーション×1回次
    "measure": "inspection_measure",  # 明細：1台×1ステーション×1回次×1項目
    "master": "item_master",  # 検査項目マスタ：ライン×工程×ステーション×項目
}

#: 02章で作る表の名前（後の章はこの名前で読む）
TABLES = {
    "bronze_result": "bronze_inspection_result",
    "bronze_measure": "bronze_inspection_measure",
    "silver_result": "silver_inspection_result",
    "silver_measure": "silver_inspection_measure",
    "item_master": "item_master",
    "gold": "gold_inspection_item",  # 製造番号×検査項目×検査日時の1表
    "gold_fpy": "gold_line_daily_yield",  # 日×ライン×工程の直行率
    "gold_cpk": "gold_item_cpk",  # ライン×テスタ×検査項目の Cpk
    "gold_pareto": "gold_ng_pareto",  # 工程×項目の NG の件数
    "docs_text": "inspection_docs_text",  # 03章：文書のテキスト
    "docs_summary": "inspection_docs_summary",  # 03章：文書の要約
    "docs_limits": "inspection_docs_limits",  # 03章：検査規格書から抜き出した規格値
    "rt_unit": "rt_unit_inspection",  # 05章：製造番号で引く表
    "rt_hourly": "rt_line_hourly",  # 05章：ライン×1時間の NG 率
}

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


def derived(cfg: dict, email: str) -> dict:
    """設定から、スキーマ名・ボリュームのパスなど、決まった名前を作る。"""
    key = user_key(email)
    schema = cfg.get("schema") or f"{cfg['schema_prefix']}{key}"
    vol = f"/Volumes/{cfg['catalog']}/{schema}"
    return {
        "user_key": key,
        "schema": schema,
        # 外部ボリューム landing の実体（S3）。カタログとスキーマごとに別のパスにする
        # （外部ボリュームは、ほかの外部ボリュームと同じ場所や、その上下の場所を使えないため）
        "landing_url": cfg["s3_base"].rstrip("/") + f"/{cfg['catalog']}/{schema}/",
        "landing": f"{vol}/landing",  # 外部ボリューム（S3）：検査データと文書の PDF が届く場所
        "work": f"{vol}/work",  # マネージドボリューム：翌日以降に届く分の控え
        "docs": f"{vol}/docs",  # マネージドボリューム：Genie Agent が読む文書の PDF
        # ジョブ・Genie Agent・ダッシュボードの名前。スキーマごとに別の名前にする（名前で探して作り直す・消す）
        "job_name": f"{NAME_PREFIX}-{schema}",
        "agent_name": f"DU 検査データ アシスタント（{schema}）",
        "dashboard_name": f"DU 検査の振り返り（{schema}）",
        # 付録 A4 の SDP のパイプラインと、その表を作るスキーマ
        "pipeline_name": f"{NAME_PREFIX}-sdp-{schema}",
        "sdp_schema": f"{schema}_sdp",
    }


def pick_llm(endpoints: list[dict], preferred: str = "") -> str:
    """使う LLM のエンドポイントを選ぶ。

    endpoints は {"name", "task", "ready", "foundation_model"} の一覧（00_setup がワークスペースから集める）。
    preferred があればそれを使う。なければ、準備ができているチャット用の基盤モデルから、LLM_PREFERENCE の順に選ぶ。
    """
    if preferred:
        return preferred
    chat = [e["name"] for e in endpoints if e["task"] == "llm/v1/chat" and e["ready"] and e["foundation_model"]]
    if not chat:
        raise ValueError("使える LLM のエンドポイントがありません。00_setup の入力欄 llm_endpoint に名前を入れてください。")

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


def future_days(future: str) -> list[str]:
    """future（翌日以降の控え）にある日（day=YYYY-MM-DD の YYYY-MM-DD）を、古い順に返す。"""
    days = set()
    for name in SOURCES.values():
        d = os.path.join(future, name)
        if os.path.isdir(d):
            days |= {x[4:] for x in os.listdir(d) if x.startswith("day=")}
    return sorted(days)


def deliver_day(future: str, landing: str, day: str) -> int:
    """future にある1日分（ヘッダーと明細）を landing に置く。すでにあれば置き直さない。置いた数を返す。"""
    n = 0
    for name in SOURCES.values():
        src = os.path.join(future, name, f"day={day}")
        if os.path.isdir(src):
            n += copy_tree(src, os.path.join(landing, name, f"day={day}"))
    return n


def percentile(values: list[float], q: float) -> float:
    """values の q 分位（0〜1）。線形補間。05章で p50・p90 を出すのに使う。"""
    if not values:
        return float("nan")
    xs = sorted(values)
    pos = (len(xs) - 1) * q
    lo = int(pos)
    hi = min(lo + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (pos - lo)


# ---------------------------------------------------------------- Genie Agent


def _id(key: str) -> str:
    """Genie Agent の定義の中で使う ID（32 桁の16進数）。同じ文字列からは同じ ID になる。"""
    return hashlib.md5(key.encode()).hexdigest()


INSTRUCTION = """あなたは、架空の駆動ユニット DU シリーズ（機種 DU-100・DU-110・DU-120S・DU-130H）を作る架空の工場の、品質の振り返りを手伝うアシスタントです。日本語で答えます。

テーブル：
- gold_inspection_item：1行＝製造番号×検査項目×検査日時。unit_serial（製造番号）、proc（工程：sub サブユニット検査、asm 組立検査、eol 完成検査、out 出荷検査）、station_code、tester_id（検査したテスタ。例 E2-L02-T1）、plant_code、line_code（L01〜）、model（機種）、bearing_lot（ベアリングのロット）、item_code・item_name・unit、tested_at、attempt_no（検査の回次。NG の台をもう一度検査すると 2）、is_final（その台・ステーションの最後の回次）、first_value・first_judge（初回の値と判定。1＝NG）、retest_value・retest_judge、lower_limit・upper_limit。
- gold_line_daily_yield：日×ライン×工程の直行率（回次 1 で総合判定が OK の台の割合）。
- gold_item_cpk：ライン×工程×ステーション×テスタ×検査項目の、平均・標準偏差・Cpk・NG 率。
- gold_ng_pareto：工程×検査項目の NG の件数（パレート）。
- inspection_docs_summary：文書（検査規格書・検査機の校正記録・不具合報告書）の日本語の要約。

ボリューム docs：検査規格書（規格値の上下限）、検査機の校正記録（テスタごとの校正の日と結果）、不具合報告書。

答え方：
- 「なぜ」を聞かれたら、まずテーブルで事実（日時、ライン、テスタ、機種、ロット、数値）を確かめ、次に文書で理由を探し、文書の名前を添えて答える。
- NG 率・直行率は % で示す。テスタやロットで差があるかは、同じ工程・同じ項目どうしで比べる。
- 数値を推測しない。データにないことは「データにない」と言う。"""

TABLE_DESCRIPTIONS = {
    "gold_inspection_item": "製造番号×検査項目×検査日時の1表。全工程の検査の値・判定・規格値・テスタ・機種・ロットを持つ中心の表。",
    "gold_line_daily_yield": "日×ライン×工程の直行率（回次 1 の総合判定が OK の台の割合）と台数。",
    "gold_item_cpk": "ライン×工程×ステーション×テスタ×検査項目の平均・標準偏差・Cpk・NG 率。テスタの差を見るときに使う。",
    "gold_ng_pareto": "工程×検査項目の初回 NG の件数と、全体に占める割合（パレート）。",
    "inspection_docs_summary": "文書（PDF）を ai_parse_document と ai_query で日本語に要約した表。",
}

SAMPLE_QUESTIONS = [
    "L02 の完成検査で NG が増えたのはいつから？テスタごとに比べて、理由も文書から教えて",
    "ベアリングのロットごとに、L03 の完成検査の振動レベルの NG 率を比べて",
    "出荷検査の外観の NG は、機種ごとにどう違う？",
    "完成検査の絶縁抵抗の平均を、ラインとテスタごとに比べて。差のあるテスタはある？",
    "直近の日の、ラインごとの直行率を見せて",
]


def build_definition(catalog: str, schema: str, docs_volume: str) -> dict:
    """Genie Agent の定義（definition）を作る。

    API の決まり：リストは決まった順に並べる（tables は identifier の順、その他は id の順）。
    ID は 32 桁の16進数で、エージェントの中で重ならないこと。
    """
    fq = f"{catalog}.{schema}"
    tables = sorted(
        [{"identifier": f"{fq}.{name}", "description": desc} for name, desc in TABLE_DESCRIPTIONS.items()],
        key=lambda t: t["identifier"],
    )
    sqls = [
        (
            "テスタごとの、完成検査の出力軸トルクの NG 率（日ごと）",
            f"SELECT date(tested_at) AS day, line_code, tester_id, count(*) AS n, "
            f"round(avg(first_judge) * 100, 2) AS ng_pct, round(avg(first_value), 2) AS avg_value "
            f"FROM {fq}.gold_inspection_item WHERE proc = 'eol' AND item_name LIKE '出力軸トルク%' "
            f"GROUP BY ALL ORDER BY day, line_code, tester_id",
        ),
        (
            "ラインごとの直行率",
            f"SELECT day, line_code, proc, units, round(fpy * 100, 2) AS fpy_pct "
            f"FROM {fq}.gold_line_daily_yield ORDER BY day, line_code, proc",
        ),
    ]
    return {
        "config": {
            "sample_questions": sorted(
                [{"id": _id("sq" + q), "question": q} for q in SAMPLE_QUESTIONS], key=lambda x: x["id"]
            )
        },
        "resources": {
            "tables": tables,
            "volumes": [
                {
                    "path": docs_volume.rstrip("/") + "/",
                    "description": "架空の DU シリーズの工場の文書（PDF）。検査規格書・検査機の校正記録・不具合報告書。"
                    "NG が増えた理由、テスタの校正、規格値を調べるときに引用する。",
                }
            ],
        },
        "instructions": {
            "text_instruction": {"id": _id("ti"), "content": INSTRUCTION},
            "example_question_sqls": sorted(
                [{"id": _id("ex" + q), "question": q, "sql": s} for q, s in sqls], key=lambda x: x["id"]
            ),
        },
    }


def find_agent_id(api, display_name: str) -> str:
    """表示名が同じ Genie Agent の ID を返す（なければ空）。api は WorkspaceClient().api_client.do。"""
    token = ""
    while True:
        r = api("GET", "/api/2.0/genie/agents", query={"page_size": 100, **({"page_token": token} if token else {})})
        for a in r.get("genie_agents", []):
            if a.get("display_name") == display_name:
                return a["name"].split("/")[-1]
        token = r.get("next_page_token", "")
        if not token:
            return ""


def upsert_agent(api, display_name: str, warehouse_id: str, definition: dict, agent_id: str = "") -> str:
    """Genie Agent を作る（同じ表示名があれば更新する）。api は WorkspaceClient().api_client.do。ID を返す。"""
    body = {
        "display_name": display_name,
        "description": "架空の DU シリーズの工場の検査データと文書に答える（ハンズオン教材）。",
        "warehouse_id": warehouse_id,
        "definition": definition,
    }
    if agent_id:
        try:
            api("GET", f"/api/2.0/genie/agents/{agent_id}")
        except Exception:  # noqa: BLE001  消されていたら作り直す
            agent_id = ""
    agent_id = agent_id or find_agent_id(api, display_name)  # 同じ名前のものがあれば、それを更新する
    if agent_id:
        api("PATCH", f"/api/2.0/genie/agents/{agent_id}?update_mask=description,warehouse_id,definition", body=body)
        return agent_id
    r = api("POST", "/api/2.0/genie/agents", body=body)
    return r["name"].split("/")[-1]


# ---------------------------------------------------------------- 06章の AI/BI ダッシュボード


def _field(name: str, expr: str | None = None) -> dict:
    return {"name": name, "expression": expr or f"`{name}`"}


def _widget(name, dataset, fields, spec, pos, disaggregated=True) -> dict:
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


def build_dashboard(catalog: str, schema: str) -> dict:
    """品質の振り返りのダッシュボード（AI/BI、serialized_dashboard の中身）を作る。"""
    fq = f"{catalog}.{schema}"
    datasets = [
        {
            "name": "ds_yield",
            "displayName": "直行率",
            "queryLines": [f"SELECT day, line_code, proc, units, fpy * 100 AS fpy_pct FROM {fq}.gold_line_daily_yield"],
        },
        {
            "name": "ds_pareto",
            "displayName": "NG のパレート",
            "queryLines": [
                f"SELECT concat(proc, ' ', item_name) AS item, ng_count FROM {fq}.gold_ng_pareto "
                "ORDER BY ng_count DESC LIMIT 15"
            ],
        },
        {
            "name": "ds_tester",
            "displayName": "テスタごとの NG 率",
            "queryLines": [
                f"SELECT date(tested_at) AS day, tester_id, avg(first_judge) * 100 AS ng_pct "
                f"FROM {fq}.gold_inspection_item WHERE proc = 'eol' AND line_code = 'L02' "
                "AND item_name LIKE '出力軸トルク%' GROUP BY ALL"
            ],
        },
        {
            "name": "ds_cpk",
            "displayName": "Cpk の低い項目",
            "queryLines": [
                f"SELECT line_code, proc, station_code, tester_id, item_name, n, round(mean, 3) AS mean, "
                f"round(cpk, 2) AS cpk, round(ng_rate * 100, 2) AS ng_pct FROM {fq}.gold_item_cpk "
                "ORDER BY cpk ASC LIMIT 20"
            ],
        },
    ]
    q = {"type": "quantitative"}
    cat = {"type": "categorical"}
    layout = [
        {
            "widget": {
                "name": "title",
                "multilineTextboxSpec": {
                    "lines": [
                        "## DU 検査の振り返り\n",
                        "02章の Gold から作ったダッシュボード（Genie App Builder が使えない環境の代わり）。",
                    ]
                },
            },
            "position": {"x": 0, "y": 0, "width": 6, "height": 2},
        },
        _widget(
            "yield",
            "ds_yield",
            [_field("day"), _field("line_code"), _field("avg(fpy_pct)", "AVG(`fpy_pct`)")],
            {
                "version": 3,
                "widgetType": "line",
                "encodings": {
                    "x": {"fieldName": "day", "scale": {"type": "temporal"}, "displayName": "日"},
                    "y": {"fieldName": "avg(fpy_pct)", "scale": q, "displayName": "直行率 %"},
                    "color": {"fieldName": "line_code", "scale": cat, "displayName": "ライン"},
                },
                "frame": {"showTitle": True, "title": "ラインごとの直行率（工程の平均）"},
            },
            {"x": 0, "y": 2, "width": 3, "height": 6},
            disaggregated=False,
        ),
        _widget(
            "pareto",
            "ds_pareto",
            [_field("item"), _field("sum(ng_count)", "SUM(`ng_count`)")],
            {
                "version": 3,
                "widgetType": "bar",
                "encodings": {
                    "x": {"fieldName": "item", "scale": cat, "displayName": "工程・項目"},
                    "y": {"fieldName": "sum(ng_count)", "scale": q, "displayName": "NG の件数"},
                },
                "frame": {"showTitle": True, "title": "NG のパレート（上位15）"},
            },
            {"x": 3, "y": 2, "width": 3, "height": 6},
            disaggregated=False,
        ),
        _widget(
            "tester",
            "ds_tester",
            [_field("day"), _field("tester_id"), _field("ng_pct")],
            {
                "version": 3,
                "widgetType": "bar",
                "encodings": {
                    "x": {"fieldName": "day", "scale": cat, "displayName": "日"},
                    "y": {"fieldName": "ng_pct", "scale": q, "displayName": "NG 率 %"},
                    "color": {"fieldName": "tester_id", "scale": cat, "displayName": "テスタ"},
                },
                "mark": {"layout": "group"},
                "frame": {"showTitle": True, "title": "L02 完成検査 出力軸トルクの NG 率（テスタごと）"},
            },
            {"x": 0, "y": 8, "width": 3, "height": 6},
        ),
        _widget(
            "cpk",
            "ds_cpk",
            [
                _field(c)
                for c in ("line_code", "proc", "station_code", "tester_id", "item_name", "n", "mean", "cpk", "ng_pct")
            ],
            {
                "version": 2,
                "widgetType": "table",
                "encodings": {
                    "columns": [
                        {"fieldName": f, "displayName": n}
                        for f, n in (
                            ("line_code", "ライン"),
                            ("proc", "工程"),
                            ("station_code", "ステーション"),
                            ("tester_id", "テスタ"),
                            ("item_name", "項目"),
                            ("n", "件数"),
                            ("mean", "平均"),
                            ("cpk", "Cpk"),
                            ("ng_pct", "NG 率 %"),
                        )
                    ]
                },
                "frame": {"showTitle": True, "title": "Cpk の低い項目（上位20）"},
            },
            {"x": 3, "y": 8, "width": 3, "height": 6},
        ),
    ]
    return {
        "datasets": datasets,
        "pages": [{"name": "review", "displayName": "品質の振り返り", "pageType": "PAGE_TYPE_CANVAS", "layout": layout}],
    }
