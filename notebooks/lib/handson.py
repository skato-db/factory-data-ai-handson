"""ハンズオンのノートブックが共通で使う関数（ノートブックから import する普通の Python ファイル）。

- 設定（カタログ、S3 のパスなど）の保存と読み込み
- 受講者ごとの名前の決まり
- LLM のエンドポイントの選び方

Genie Agent の定義などは、各章を作るときに足す（docs/plan.md）。
"""

from __future__ import annotations

import json
import os
import re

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

#: LLM を自動で選ぶときの、好む順（名前にこの文字列を含むもの。同じ順位なら名前の新しそうなもの）
LLM_PREFERENCE = ("claude-sonnet", "claude-opus", "claude", "gpt", "gemini", "llama")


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
        "landing_url": cfg["s3_base"].rstrip("/") + f"/{cfg['catalog']}/{schema}/",
        "landing": f"{vol}/landing",  # 外部ボリューム（S3）：検査データの CSV と文書の PDF が届く場所
        "work": f"{vol}/work",  # マネージドボリューム：翌日以降に届く分の控え
        "docs": f"{vol}/docs",  # マネージドボリューム：Genie Agent が読む文書の PDF
        "job_name": f"{NAME_PREFIX}-{schema}",
        "agent_name": f"検査データ アシスタント（{schema}）",
        "dashboard_name": f"検査の振り返り（{schema}）",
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
        version = [-int(x) for x in re.findall(r"\d+", name)] + [1]
        return (hit[0] if hit else len(LLM_PREFERENCE), version)

    return sorted(chat, key=rank)[0]
