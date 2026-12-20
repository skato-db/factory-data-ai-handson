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

#: 取り込む元のファイル（landing の下のフォルダ名）。docs/data-design.md の4本の表
SOURCES = {
    "header": "inspection_header",  # ヘッダー：1台×1検査工程
    "item": "inspection_item",  # 明細：1台×1検査工程×1項目（初回と最後の再検査を1行に並べる）
    "item_master": "item_master",  # 検査項目マスタ：ライン×検査の種類×検査工程×項目
    "product_master": "product_master",  # 品目マスタ：品目（機種・仕向けなど）
}

#: 翌日以降に届く（04章で landing に置く）のは、ヘッダーと明細だけ
DAILY_SOURCES = ("header", "item")

#: 02章のパイプラインと、後の章で使う表・ビューの名前
TABLES = {
    "bronze_header": "bronze_inspection_header",
    "bronze_item": "bronze_inspection_item",
    "silver_header": "silver_inspection_header",
    "silver_item": "silver_inspection_item",
    "item_master": "item_master",
    "product_master": "product_master",
    "gold": "gold_inspection_item",  # 製造番号×検査項目×検査日時の1表
    "rt_unit": "rt_unit_inspection",  # 05章：Lakehouse//RT で製造番号から引く表（unit_serial で clustering）
    "mv_unit": "mv_inspection_unit",  # メトリクスビュー（台の粒度）：台数・直行率・最終の合格率
    "mv_item": "mv_inspection_item",  # メトリクスビュー（明細の粒度）：検査数・初回 NG・NG 率・Cpk
    "docs": "inspection_docs",  # 03章：文書の本文と要約（1行＝1文書）
    "docs_limits": "inspection_docs_limits",  # 03章：検査規格書から抜き出した規格値
}

#: 02章の SQL（リポジトリの中の相対パス）。この順に流す。04章のジョブも、同じファイルを SQL のタスクにする
SQL_STEPS = [
    ("bronze", os.path.join("notebooks", "sql", "1_bronze.sql")),  # COPY INTO：新しいファイルだけを追記
    ("silver", os.path.join("notebooks", "sql", "2_silver.sql")),  # MERGE：キーごとに最新の行。マスタ2本
    ("gold", os.path.join("notebooks", "sql", "3_gold.sql")),  # CREATE OR REPLACE TABLE：Gold の1表
    ("rt", os.path.join("notebooks", "sql", "4_rt.sql")),  # CREATE OR REPLACE TABLE：05章の RT 専用の表
]

#: 付録 A4 のパイプライン（Lakeflow Spark Declarative Pipelines の Python）のソース
APPENDIX_PIPELINE = os.path.join("notebooks", "appendix", "sdp", "inspection_pipeline.py")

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
        # 付録 A4 のパイプラインと、その表を作るスキーマ（本編とは分ける）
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
    for name in (SOURCES[k] for k in DAILY_SOURCES):
        d = os.path.join(future, name)
        if os.path.isdir(d):
            days |= {x[4:] for x in os.listdir(d) if x.startswith("day=")}
    return sorted(days)


def deliver_day(future: str, landing: str, day: str) -> int:
    """future にある1日分（ヘッダーと明細）を landing に置く。すでにあれば置き直さない。置いた数を返す。"""
    n = 0
    for name in (SOURCES[k] for k in DAILY_SOURCES):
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


# ---------------------------------------------------------------- 02章の SQL と、付録 A4 のパイプライン


def sql_statements(text: str) -> list[str]:
    """SQL のファイルの中身を、文ごとに分ける（行の終わりの ; で区切る。-- のコメントだけの行は除く）。"""
    out, cur = [], []
    for line in text.splitlines():
        if not cur and (not line.strip() or line.strip().startswith("--")):
            continue
        cur.append(line)
        if line.rstrip().endswith(";"):
            out.append("\n".join(cur).rstrip().rstrip(";"))
            cur = []
    if any(x.strip() and not x.strip().startswith("--") for x in cur):
        out.append("\n".join(cur))
    return out


def pipeline_spec(name: str, catalog: str, schema: str, source_file: str, landing: str, data_format: str) -> dict:
    """付録 A4 のパイプラインの設定（Pipelines API の本文）。source_file はワークスペースの中のパス（/Workspace を外したもの）。"""
    return {
        "name": name,
        "catalog": catalog,
        "schema": schema,  # 表を作る既定のスキーマ（自分のスキーマ）
        "serverless": True,
        "continuous": False,  # 更新を始めたときだけ動く（常に動かしておかない）
        "development": False,
        "channel": "CURRENT",
        "root_path": os.path.dirname(source_file),  # パイプラインの画面で、このフォルダのファイルが見える
        "libraries": [{"file": {"path": source_file}}],
        "configuration": {"landing": landing, "data_format": data_format},  # spark.conf.get("landing") などで読む
    }


def find_pipeline_id(api, name: str) -> str:
    """名前が同じパイプラインの ID を返す（なければ空）。api は WorkspaceClient().api_client.do。"""
    found = api("GET", "/api/2.0/pipelines", query={"filter": f"name LIKE '{name}'"}).get("statuses", [])
    return found[0]["pipeline_id"] if found else ""


def upsert_pipeline(api, spec: dict) -> str:
    """パイプラインを作る（同じ名前があれば設定を上書きする）。ID を返す。"""
    pipeline_id = find_pipeline_id(api, spec["name"])
    if pipeline_id:
        api("PUT", f"/api/2.0/pipelines/{pipeline_id}", body={**spec, "id": pipeline_id})
        return pipeline_id
    return api("POST", "/api/2.0/pipelines", body=spec)["pipeline_id"]


def run_pipeline(api, pipeline_id: str, poll_s: int = 20, log=print) -> str:
    """パイプラインの更新を1回始め、終わるまで待つ。終わったときの状態（COMPLETED など）を返す。"""
    import time

    update_id = api("POST", f"/api/2.0/pipelines/{pipeline_id}/updates", body={})["update_id"]
    last = ""
    while True:
        state = api("GET", f"/api/2.0/pipelines/{pipeline_id}/updates/{update_id}")["update"]["state"]
        if state != last:
            log(time.strftime("%H:%M:%S"), state)
            last = state
        if state in ("COMPLETED", "FAILED", "CANCELED"):
            return state
        time.sleep(poll_s)


# ---------------------------------------------------------------- メトリクスビュー（02章）

#: どちらのメトリクスビューにもある、集計の切り口（フィールド）。(名前, 式, 表示名, 説明)
_COMMON_FIELDS = [
    ("day", "date(tested_at)", "検査日", "初回の検査の日（tested_at の日付）"),
    ("plant_code", "plant_code", "工場", "工場（P01〜）"),
    ("line_code", "line_code", "ライン", "ライン（L01〜）"),
    ("inspection_type", "inspection_type", "検査の種類", "sub サブユニット検査、asm 組立検査、eol 完成検査、out 出荷検査"),
    ("inspection_process_code", "inspection_process_code", "検査工程", "検査工程（E1 など）"),
    ("tester_id", "tester_id", "テスタ", "検査したテスタ（例 E2-L02-T1）。再検査も同じテスタ"),
    ("product_code", "product_code", "品目", "品目（品目マスタのキー）"),
    ("model", "model", "機種", "機種（DU-100・DU-110・DU-120S・DU-130H）"),
    ("destination", "destination", "仕向け", "仕向け（JP 国内、NA 北米、EU 欧州、AS アジア）"),
    ("project", "project", "プロジェクト", "プロジェクト"),
    ("category", "category", "カテゴリ", "カテゴリ（標準・小型・高出力）"),
    ("bearing_lot", "bearing_lot", "ベアリングのロット", "組み付けたベアリングのロット"),
]


def _yaml_str(v: str) -> str:
    return "'" + v.replace("'", "''") + "'"


def _fields_yaml(fields) -> str:
    out = []
    for name, expr, label, comment in fields:
        out += [
            f"  - name: {name}",
            f"    expr: {expr}",
            f"    display_name: {_yaml_str(label)}",
            f"    comment: {_yaml_str(comment)}",
        ]
    return "\n".join(out)


def _measures_yaml(measures) -> str:
    out = []
    for name, expr, label, comment in measures:
        out += [
            f"  - name: {name}",
            f"    expr: {expr}",
            f"    display_name: {_yaml_str(label)}",
            f"    comment: {_yaml_str(comment)}",
        ]
    return "\n".join(out)


def metric_view_yaml(catalog: str, schema: str) -> dict:
    """02章で作るメトリクスビュー2つの YAML（名前 → YAML）。どちらも gold_inspection_item だけを元にする。"""
    gold = f"{catalog}.{schema}.gold_inspection_item"
    unit_source = (
        "SELECT unit_serial, inspection_type, inspection_process_code, tester_id, plant_code, line_code, "
        "product_code, model, destination, project, category, bearing_lot, min(tested_at) AS tested_at, "
        "max(first_judge) AS first_ng, max(total_judge) AS final_ng "
        f"FROM {gold} GROUP BY ALL"
    )
    unit = f"""version: 1.1
comment: {_yaml_str("検査の台の粒度（1行＝1台×1検査工程）のメトリクス。台数・直行台数・直行率・最終の合格率。直行は、集計の範囲の中で初回の判定（first_judge）に NG が1つもない台")}
source: {unit_source}
fields:
{_fields_yaml(_COMMON_FIELDS)}
measures:
{_measures_yaml([
    ("units", "COUNT(DISTINCT unit_serial)", "台数", "製造番号の数"),
    ("first_pass_units", "COUNT(DISTINCT unit_serial) - COUNT(DISTINCT CASE WHEN first_ng = 1 THEN unit_serial END)",
     "直行台数", "集計の範囲の中で、初回の判定に NG が1つもない台の数。再検査で OK になった台は数えない"),
    ("first_pass_yield", "try_divide(COUNT(DISTINCT unit_serial) - COUNT(DISTINCT CASE WHEN first_ng = 1 THEN unit_serial END), COUNT(DISTINCT unit_serial))",
     "直行率", "直行台数 ÷ 台数（0〜1）"),
    ("final_pass_rate", "try_divide(COUNT(DISTINCT unit_serial) - COUNT(DISTINCT CASE WHEN final_ng = 1 THEN unit_serial END), COUNT(DISTINCT unit_serial))",
     "最終の合格率", "集計の範囲の中で、総合判定（再検査のあとの結果）に NG が1つもない台の割合（0〜1）"),
])}
"""
    item_fields = _COMMON_FIELDS + [
        ("item_code", "item_code", "検査項目コード", "検査項目（E2-000 など）"),
        ("item_name", "item_name", "検査項目", "項目名（出力軸トルク1 など）"),
        ("item_base_name", "regexp_replace(item_name, '[0-9]+$', '')", "検査項目（番号なし）", "項目名から末尾の番号を除いたもの（出力軸トルク など）"),
        ("unit", "unit", "単位", "測定値の単位"),
    ]
    cpk = (
        "try_divide(LEAST(MAX(upper_limit) - AVG(first_value), AVG(first_value) - MIN(lower_limit)), "
        "3 * STDDEV(first_value))"
    )
    item = f"""version: 1.1
comment: {_yaml_str("検査の明細の粒度（1行＝1台×1検査工程×1項目）のメトリクス。検査数・初回 NG の件数・NG 率・平均・標準偏差・Cpk")}
source: {gold}
fields:
{_fields_yaml(item_fields)}
measures:
{_measures_yaml([
    ("inspections", "COUNT(1)", "検査数", "明細の件数（項目ごとの検査の数）"),
    ("first_ng_count", "SUM(first_judge)", "初回 NG の件数", "初回の判定が NG の明細の件数"),
    ("ng_rate", "try_divide(SUM(first_judge), COUNT(1))", "NG 率", "初回 NG の件数 ÷ 検査数（0〜1）"),
    ("mean_value", "AVG(first_value)", "平均", "初回の測定値の平均"),
    ("stddev_value", "STDDEV(first_value)", "標準偏差", "初回の測定値の標準偏差"),
    ("cpk", cpk, "Cpk",
     "工程能力指数。min(上限−平均, 平均−下限) ÷ (3×標準偏差)。検査項目（item_code、ライン）ごとにまとめたときだけ意味がある。項目をまたいでまとめた値は使わない"),
])}
"""
    return {"mv_inspection_unit": unit, "mv_inspection_item": item}


def metric_view_sql(catalog: str, schema: str) -> dict:
    """メトリクスビューを作る SQL（名前 → CREATE OR REPLACE VIEW ... WITH METRICS）。"""
    return {
        name: f"CREATE OR REPLACE VIEW `{catalog}`.`{schema}`.`{name}`\nWITH METRICS\nLANGUAGE YAML\nAS $$\n{yaml}$$"
        for name, yaml in metric_view_yaml(catalog, schema).items()
    }


# ---------------------------------------------------------------- Genie Agent


def _id(key: str) -> str:
    """Genie Agent の定義の中で使う ID（32 桁の16進数）。同じ文字列からは同じ ID になる。"""
    return hashlib.md5(key.encode()).hexdigest()


INSTRUCTION = """あなたは、架空の駆動ユニット DU シリーズ（機種 DU-100・DU-110・DU-120S・DU-130H）を作る架空の工場の、品質の振り返りを手伝うアシスタントです。日本語で答えます。

テーブルとビュー：
- mv_inspection_unit（メトリクスビュー、台の粒度）：台数 units、直行台数 first_pass_units、直行率 first_pass_yield（0〜1）、最終の合格率 final_pass_rate。直行は、集計の範囲で初回の判定に NG が1つもない台。直行率・合格率はこのビューの MEASURE() で出す。
- mv_inspection_item（メトリクスビュー、明細の粒度）：検査数 inspections、初回 NG の件数 first_ng_count、NG 率 ng_rate（0〜1）、平均 mean_value、標準偏差 stddev_value、Cpk cpk。Cpk は検査項目（item_code、ライン）ごとにまとめたときだけ使う。
- gold_inspection_item：1行＝製造番号×検査項目×検査日時。unit_serial、inspection_type（sub サブユニット検査、asm 組立検査、eol 完成検査、out 出荷検査）、inspection_process_code、tester_id（例 E2-L02-T1）、line_code、product_code・model・destination（品目マスタから）、bearing_lot、item_code・item_name・unit、tested_at、first_value・first_judge（初回の値と判定。1＝NG）、retest_value・retest_judge（最後の再検査）、retest_count、total_judge、lower_limit・upper_limit。値の分布や1台の履歴を見るときに使う。
- product_master：品目マスタ（product_code、product_name、model、destination、project、category）。
- inspection_docs：文書（検査規格書・検査機の校正記録・不具合報告書・4M 変更連絡書・工作図・QC工程表・工程 FMEA）の本文と日本語の要約。doc_type はフォルダ名（spec、calibration、defect、change、drawing、qc-plan、fmea）。

ボリューム docs：検査規格書（規格値の上下限。版ごと）、検査機の校正記録・校正証明書・校正作業記録票（テスタごとの校正の日と結果）、不具合報告書、4M 変更連絡書（部品のロットの切り替えなど）、工作図（組立図・部品図。表題欄に図面番号と改訂の記号）、QC工程表（工程番号 OP00〜OP70 ごとの管理項目・規格・測定器）、工程 FMEA（故障モード、S・O・D と AP、処置と期日）。

文書の番号のつながり：図面番号（DW-DU-1000 など）→ QC工程表の工程番号（OP20 など）→ 工程 FMEA の行 → 検査規格書（QS-101〜104）→ 検査データ（inspection_type、inspection_process_code）→ 不具合報告書（DR-2026-111 など）。設計変更は ECN の番号で追う。

答え方：
- 「なぜ」を聞かれたら、まずテーブルで事実（日時、ライン、テスタ、機種、ロット、数値）を確かめ、次に文書で理由を探し、文書の名前を添えて答える。
- NG 率・直行率は % で示す。テスタやロットで差があるかは、同じ検査の種類・同じ項目どうしで比べる。
- 同じ値（規格の上下限など）が文書ごとに違うときは、文書ごとの値と版（改訂の記号、rev）と日付を並べ、どれが最新かを示す。最新の版を正とし、古い版を引いたままの文書やマスタを挙げる。
- 数値を推測しない。データにないことは「データにない」と言う。"""

TABLE_DESCRIPTIONS = {
    "gold_inspection_item": "製造番号×検査項目×検査日時の1表。値の分布、1台の全工程の結果を見るときに使う。",
    "inspection_docs": "文書（PDF）の本文と、ai_query で作った日本語の要約。",
    "mv_inspection_item": "メトリクスビュー（明細の粒度）：検査数・初回 NG の件数・NG 率・平均・標準偏差・Cpk。",
    "mv_inspection_unit": "メトリクスビュー（台の粒度）：台数・直行台数・直行率・最終の合格率。",
    "product_master": "品目マスタ：品目・機種・仕向け・プロジェクト・カテゴリ。",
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
            f"SELECT day, line_code, tester_id, MEASURE(inspections) AS inspections, "
            f"round(MEASURE(ng_rate) * 100, 2) AS ng_pct, round(MEASURE(mean_value), 2) AS mean_value "
            f"FROM {fq}.mv_inspection_item WHERE inspection_type = 'eol' AND item_base_name = '出力軸トルク' "
            f"GROUP BY ALL ORDER BY day, line_code, tester_id",
        ),
        (
            "ラインごとの直行率",
            f"SELECT day, line_code, MEASURE(units) AS units, round(MEASURE(first_pass_yield) * 100, 2) AS fpy_pct "
            f"FROM {fq}.mv_inspection_unit WHERE inspection_type = 'eol' GROUP BY ALL ORDER BY day, line_code",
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
                    "description": "架空の DU シリーズの工場の文書（PDF）。検査規格書・検査機の校正記録・校正証明書・"
                    "不具合報告書・4M 変更連絡書・工作図・QC工程表・工程 FMEA。NG が増えた理由、テスタの校正、ロットの切り替え、"
                    "規格値、図面の改訂、工程の管理項目、故障モードを調べるときに引用する。",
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
                    "fields": [{"fieldName": field, "displayName": label, "queryName": f"{name}_{ds}"} for ds in datasets]
                },
                "frame": {"showTitle": True, "title": label},
            },
        },
        "position": pos,
    }


def build_dashboard(catalog: str, schema: str) -> dict:
    """品質の振り返りのダッシュボード（AI/BI、serialized_dashboard の中身）を作る。

    数字はメトリクスビュー2つから、値の分布は gold_inspection_item から引く。パレートの累積の割合は、
    データセットの SQL の側で計算する（メトリクスビューには入れない）。
    """
    fq = f"{catalog}.{schema}"
    datasets = [
        {"name": "ds_unit", "displayName": "台の粒度（メトリクスビュー）", "asset_name": f"{fq}.mv_inspection_unit"},
        {"name": "ds_item", "displayName": "明細の粒度（メトリクスビュー）", "asset_name": f"{fq}.mv_inspection_item"},
        {
            "name": "ds_pareto",
            "displayName": "NG のパレート（累積の割合つき。全体）",
            "queryLines": [
                "WITH ng AS (\n",
                "  SELECT concat(inspection_type, ' ', item_base_name) AS item, MEASURE(first_ng_count) AS ng\n",
                f"  FROM {fq}.mv_inspection_item GROUP BY ALL\n",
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
                f"FROM {fq}.gold_inspection_item\n",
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
            {"version": 2, "widgetType": "counter", "encodings": {"value": enc}, "frame": {"showTitle": True, "title": label}},
            {"x": x, "y": 2, "width": 2, "height": 3},
        )

    layout = [
        {
            "widget": {
                "name": "title",
                "multilineTextboxSpec": {
                    "lines": [
                        "## DU 検査の振り返り\n",
                        "02章のメトリクスビュー（台の粒度・明細の粒度）と Gold の表から作ったダッシュボード（Genie App Builder が使えない環境の代わり）。",
                    ]
                },
            },
            "position": {"x": 0, "y": 0, "width": 4, "height": 2},
        },
        _filter("f_model", "model", "機種", ["ds_unit", "ds_item", "ds_values"], {"x": 4, "y": 0, "width": 1, "height": 2}),
        _filter("f_dest", "destination", "仕向け", ["ds_unit", "ds_item", "ds_values"], {"x": 5, "y": 0, "width": 1, "height": 2}),
        counter("c_units", "ds_unit", "units", "台数", 0),
        counter("c_fpy", "ds_unit", "first_pass_yield", "直行率", 2, pct),
        counter("c_ng", "ds_item", "first_ng_count", "初回 NG の件数", 4),
        _widget(
            "yield",
            "ds_unit",
            [_field("day"), _field("line_code"), _field("measure(first_pass_yield)", "MEASURE(`first_pass_yield`)")],
            {
                "version": 3,
                "widgetType": "line",
                "encodings": {
                    "x": {"fieldName": "day", "scale": {"type": "temporal"}, "displayName": "日"},
                    "y": {"fieldName": "measure(first_pass_yield)", "scale": q, "displayName": "直行率", "format": pct},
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
                    "x": {"fieldName": "item", "scale": {"type": "categorical", "sort": {"by": "y-reversed"}}, "displayName": "検査の種類・項目"},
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
                "frame": {"showTitle": True, "title": "パレートの累積の割合（全体。機種・仕向けの絞り込みは効かない）"},
            },
            {"x": 0, "y": 18, "width": 3, "height": 5},
            disaggregated=True,
        ),
        _widget(
            "tester",
            "ds_item",
            [
                _field("tester_id"),
                _field("item_name"),
                _field("measure(inspections)", "MEASURE(`inspections`)"),
                _field("measure(ng_rate)", "MEASURE(`ng_rate`)"),
                _field("measure(mean_value)", "MEASURE(`mean_value`)"),
                _field("measure(cpk)", "MEASURE(`cpk`)"),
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
                        {"fieldName": "measure(cpk)", "displayName": "Cpk"},
                    ]
                },
                "frame": {"showTitle": True, "title": "テスタの比較（テスタ×検査項目。Cpk は項目ごとの値）"},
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
                    "x": {"fieldName": "tested_at", "scale": {"type": "temporal"}, "displayName": "検査の日時"},
                    "y": {"fieldName": "first_value", "scale": q, "displayName": "出力軸トルク N·m"},
                    "color": {"fieldName": "tester_id", "scale": cat, "displayName": "テスタ"},
                },
                "frame": {"showTitle": True, "title": "値の分布：L02 完成検査 E2 の出力軸トルク（テスタごと）"},
            },
            {"x": 3, "y": 11, "width": 3, "height": 7},
            disaggregated=True,
        ),
    ]
    return {
        "datasets": datasets,
        "pages": [{"name": "review", "displayName": "品質の振り返り", "pageType": "PAGE_TYPE_CANVAS", "layout": layout}],
    }
