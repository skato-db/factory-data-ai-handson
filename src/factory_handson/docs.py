"""03章・07章で読む文書（HTML → PDF）を作る。すべて教材用の架空の文書。

- 種類は3つ：検査規格書（spec）、検査機の校正記録（calibration）、不具合報告書（defect）。
- 置き場所は docs/pdf/<種類>/<文書番号>_<名前>_rev<版>.pdf（notebooks/lib/handson.py の DOCS_DIR）。
- 規格書の上下限は synth.master_frame() から作る（検査項目マスタと同じ値。03章で突き合わせる）。
- 校正記録と不具合報告書は、synth.py の仕込みと合わせてある（tests/test_docs.py で確かめる）。
  日付は既定の設定（days=3、2026-11-02 から）の日付。days を変えると、仕込みの日がずれる。

python -m factory_handson.cli docs --out docs/pdf   # plutoprint が要る（pip install '.[docs]'）
"""

from __future__ import annotations

import html
import pathlib
from dataclasses import dataclass, field

from factory_handson import synth

NOTICE = "本書は教材用に作成した架空の文書であり、実在の製品・組織とは関係ありません。"
DEPT_QA = "品質保証課"
DEPT_TEST = "検査技術係"

TYPE_LABEL = {"spec": "検査規格書", "calibration": "検査機の校正記録", "defect": "不具合報告書"}

Block = str | list[list[str]]


@dataclass
class Doc:
    doc_no: str
    rev: int
    doc_type: str  # spec / calibration / defect
    slug: str
    title: str
    issued: str
    dept: str
    status: str
    sections: list[tuple[str, list[Block]]] = field(default_factory=list)
    #: 文書に書いた、データの中の名前（テスタの ID、ライン、ロット、機種）。テストで合成データと突き合わせる
    refers: list[str] = field(default_factory=list)

    @property
    def file_stem(self) -> str:
        return f"{self.doc_no}_{self.slug}_rev{self.rev}"

    @property
    def path(self) -> str:
        return f"{self.doc_type}/{self.file_stem}.pdf"


# ---------------------------------------------------------------- 検査規格書

#: 測定の方法（検査規格書に書く）。項目名は synth.ITEM_NAMES と同じ
METHOD = {
    "油圧": "作動油 40 °C、ポンプ回転数 1,500 rpm で、吐出口の圧力を測る",
    "リーク量": "0.5 MPa で加圧し、10 秒間の漏れ量を流量計で測る",
    "ソレノイド電流": "定格電圧 12 V を加え、通電 1 秒後の電流を測る",
    "締付トルク": "ナットランナーの締め終わりのトルク（全ボルト）",
    "圧入荷重": "ベアリングを圧入するときの最大の荷重",
    "隙間": "組み付けたあとの軸方向の隙間を、変位計で測る",
    "出力軸トルク": "入力 1,000 rpm で回し、出力軸のトルクをトルク検出器で測る",
    "振動レベル": "入力 3,000 rpm で回し、ハウジングの振動を加速度センサーで測る",
    "絶縁抵抗": "モーターの端子とハウジングの間に DC 500 V を 1 秒加えて測る",
    "外観": "画像検査で、傷・塗装のむら・打痕を点数にする（100 点満点）",
    "重量": "出荷の姿（梱包の前）で量る",
    "ラベル照合": "銘板のラベルを読み取り、品目の情報と文字が一致する割合",
}

SPEC_NO = {"sub": "QS-101", "asm": "QS-102", "eol": "QS-103", "out": "QS-104"}
SPEC_SLUG = {"sub": "subunit-spec", "asm": "assembly-spec", "eol": "eol-spec", "out": "outgoing-spec"}


def spec_limits(cfg: synth.Config | None = None) -> dict[str, list[list[str]]]:
    """検査の種類ごとの [項目名, 単位, 下限, 上限]。検査項目マスタの値（番号を除いた項目名ごと）と同じ。"""
    m = synth.master_frame(cfg or synth.Config())
    m = m.assign(base=m["item_name"].str.replace(r"\d+$", "", regex=True))
    out: dict[str, list[list[str]]] = {}
    for pc in synth.PROCS:
        g = m[m["inspection_type"] == pc].drop_duplicates("base")
        out[pc] = [[r.base, r.unit, r.lower_limit, r.upper_limit] for r in g.itertuples()]
    return out


def _spec_docs() -> list[Doc]:
    limits = spec_limits()
    models = "・".join(synth.MODELS)
    docs = []
    for pc, proc in synth.PROCS.items():
        stations = "・".join(proc.stations)
        rows = [["項目名", "単位", "下限", "上限", "測定の方法"]] + [[*r, METHOD[r[0]]] for r in limits[pc]]
        body = [
            (
                "適用",
                [
                    f"DU シリーズの全機種（{models}）・全仕向けの{proc.name_ja}に適用する。"
                    f"検査の種類の記号は {pc}、検査工程は {stations} とする。",
                    "1つの検査工程にテスタを2台置き、1台の製品はどちらか1台で検査する。"
                    f"テスタの ID は「検査工程-ライン-T1」「検査工程-ライン-T2」とする（例：{proc.stations[0]}-L01-T1）。",
                ],
            ),
            (
                "検査項目と規格",
                [
                    rows,
                    "測定値が下限以上かつ上限以下のとき OK とする。1つの検査工程で同じ項目を複数の位置で測るときは、"
                    "項目名に番号を付ける（例：出力軸トルク1、出力軸トルク2）。規格は番号によらず上の表のとおり。",
                ],
            ),
            (
                "判定と再検査",
                [
                    "初回の検査で NG の項目がある製品は、30 分後に同じテスタで NG の項目だけを再検査する。"
                    "再検査でも NG なら、もう一度だけ再検査する（再検査は最大2回）。",
                    "総合判定は最後の再検査のあとの結果とする。初回の判定で全項目が OK の製品の割合を直行率とする。",
                ],
            ),
        ]
        if pc == "eol":
            body.append(
                (
                    "テスタの校正",
                    [
                        "テスタは6か月ごとに校正する。出力軸トルクは基準トルク 250.0 N·m、絶縁抵抗は基準抵抗 500 MΩ を測り、"
                        "指示値の差が ±1 % 以内なら合格とする。",
                        "校正のあとは温度補償・印加電圧などの設定が本書のとおりかを確かめてから、生産に戻す。"
                        "絶縁抵抗の印加電圧はすべてのテスタで DC 500 V とする。",
                    ],
                )
            )
        if pc == "out":
            body.append(
                (
                    "機種ごとの注意",
                    [
                        "DU-120S（小型）はハウジングが小さく、塗装の面が曲面になる。外観の画像検査は全機種で同じ条件で行う。"
                    ],
                )
            )
        docs.append(
            Doc(
                SPEC_NO[pc],
                1,
                "spec",
                SPEC_SLUG[pc],
                f"{proc.name_ja} 検査規格書",
                "2026-04-01",
                DEPT_QA,
                "現行",
                body,
                refers=list(proc.stations),
            )
        )
    return docs


# ---------------------------------------------------------------- 検査機の校正記録

#: 完成検査のテスタの校正（最後の校正日・結果・設定）。仕込み1と4のテスタだけ、ほかと違う
_CAL_DAYS = {"L01": "2026-08-18", "L02": "2026-09-08", "L03": "2026-08-25", "L04": "2026-09-15"}


def _eol_testers() -> list[str]:
    lines = synth.line_codes(synth.Config())
    return [f"{st}-{ln}-T{t}" for ln in lines for st in synth.PROCS["eol"].stations for t in (1, 2)]


def _calibration_docs() -> list[Doc]:
    rows = [["テスタ", "最後の校正日", "次の期限", "結果", "絶縁抵抗の印加電圧", "備考"]]
    for tid in _eol_testers():
        st, ln, _t = tid.split("-")
        day, note = _CAL_DAYS[ln], ""
        if tid == synth.DRIFT["tester"]:
            day, note = "2026-11-04", "定期校正。作業記録は CAL-2026-1104"
        y, mo = divmod(int(day[5:7]) + 5, 12)  # 6か月あと
        nxt = f"{int(day[:4]) + y}-{mo + 1:02d}-{day[8:]}"
        volt = "-" if st != "E3" else ("DC 1000 V" if tid == synth.TESTER_BIAS["tester"] else "DC 500 V")
        if tid == synth.TESTER_BIAS["tester"]:
            note = "2026-09 の校正のあと、設定の確認の記録なし"
        rows.append([tid, day, nxt, "合格", volt, note])
    ledger = Doc(
        "CAL-2026-11",
        1,
        "calibration",
        "eol-tester-ledger",
        "完成検査のテスタの校正の一覧（2026年11月）",
        "2026-11-04",
        DEPT_TEST,
        "2026-11-04 時点",
        [
            (
                "対象",
                [
                    "全ラインの完成検査（検査工程 E1・E2・E3）のテスタ。各検査工程に T1・T2 の2台がある。"
                    "校正の周期と合格の基準は、検査規格書 QS-103 の「テスタの校正」による。",
                ],
            ),
            ("校正の状況", [rows]),
            (
                "記入の決まり",
                [
                    "校正のたびに作業記録を作り、校正のあとの設定の確認（温度補償・印加電圧）の欄に、確かめた人が記入する。"
                ],
            ),
        ],
        refers=[synth.DRIFT["tester"], synth.TESTER_BIAS["tester"]],
    )
    t = synth.DRIFT["tester"]
    work = Doc(
        "CAL-2026-1104",
        1,
        "calibration",
        "e2-l02-t1-torque",
        f"校正の作業記録 {t}（出力軸トルク）",
        "2026-11-04",
        DEPT_TEST,
        "完了",
        [
            (
                "作業の概要",
                [
                    [
                        ["項目", "内容"],
                        ["テスタ", f"{t}（ライン L02、完成検査、検査工程 E2 の1台目）"],
                        ["作業", "定期校正（6か月ごと）。トルク検出器のゼロ点とスパンを合わせる"],
                        ["日時", "2026-11-04 12:20〜12:55"],
                        ["基準器", "基準トルクレンチ（250.0 N·m）"],
                    ]
                ],
            ),
            (
                "測定の結果",
                [
                    [
                        ["測定", "基準値", "校正の前", "校正のあと", "判定"],
                        ["ゼロ点", "0.0 N·m", "+0.4 N·m", "0.0 N·m", "合格"],
                        ["スパン", "250.0 N·m", "251.1 N·m", "250.2 N·m", "合格（差 +0.08 %）"],
                    ]
                ],
            ),
            (
                "校正のあとの設定の確認",
                [
                    [
                        ["確認する設定", "作業の前", "作業のあと", "確かめた人"],
                        ["温度補償", "ON", "OFF（校正の間は切る）", "（記入なし）"],
                        ["測定の回転数", "1,000 rpm", "1,000 rpm", "検査技術係 担当A"],
                    ],
                    "13:00 から生産に戻した。温度補償は、校正の間は検出器の温度の影響を除くために切る決まりになっている。",
                ],
            ),
        ],
        refers=[t, "L02", "E2"],
    )
    return [ledger, work]


# ---------------------------------------------------------------- 不具合報告書


def _defect_docs() -> list[Doc]:
    du = synth.OUT_MODEL
    du_codes = "・".join(
        c for c in synth.product_frame()["product_code"] if c.startswith(du.replace("-", ""))
    )
    lot, lot_line = synth.LOT["lot"], synth.LOT["line"]
    t = synth.DRIFT["tester"]
    return [
        Doc(
            "DR-2026-111",
            1,
            "defect",
            "du120s-visual-ng",
            f"出荷検査の外観の NG が {du} に多い",
            "2026-11-04",
            DEPT_QA,
            "調査中",
            [
                (
                    "現象",
                    [
                        f"出荷検査（検査工程 F1）の「外観」の初回 NG が、機種 {du} に偏っている。"
                        f"2026-11-02〜11-03 の全ラインで、{du} の初回 NG は約 8 %、ほかの機種はほぼ 0 % だった。",
                        f"品目（{du_codes}）・仕向けによらず起きている。重量とラベル照合には偏りがない。",
                    ],
                ),
                (
                    "これまでに分かったこと",
                    [
                        f"NG の多くは塗装のむらで、点数のばらつきが大きい（{du} の外観の点数の標準偏差は、ほかの機種の約2倍）。"
                        "再検査ではほとんどが OK になる。",
                        "画像検査の条件は全機種で同じ。小型のハウジングの曲面で、照明の反射が強く出ている可能性がある。",
                    ],
                ),
                (
                    "対策（予定）",
                    [f"{du} の撮影の条件（照明の角度）を試験で変えて、点数のばらつきが減るかを確かめる。"],
                ),
            ],
            refers=[du, "F1"],
        ),
        Doc(
            "DR-2026-112",
            1,
            "defect",
            "l03-vibration-lot",
            f"{lot_line} の完成検査で振動レベルがばらつく",
            "2026-11-05",
            DEPT_QA,
            "調査中（部品の仕入れ先に問い合わせ）",
            [
                (
                    "現象",
                    [
                        f"ライン {lot_line} の完成検査（検査工程 E1・E2・E3）で、2026-11-03 から「振動レベル」が高めになり、ばらついた。"
                        f"ベアリングのロット {lot} を組んだユニットでは、平均が約 1.5 dB 高く、標準偏差がほかの約 2.5 倍で、"
                        "初回 NG が約 13 % あった。ほかのロットは今までどおり。",
                    ],
                ),
                (
                    "これまでに分かったこと",
                    [
                        f"{lot} は 2026-11-03・11-04 に {lot_line} で多く使った（その2日の約4割）。ほかのラインではほとんど使っていない。",
                        "テスタ（T1・T2）によらず起きているので、検査機ではなく部品の側と考えている。",
                    ],
                ),
                (
                    "対策（予定）",
                    [f"{lot} の残りの部品を使わずに止め、仕入れ先に寸法と潤滑の記録を問い合わせる。"],
                ),
            ],
            refers=[lot, lot_line],
        ),
        Doc(
            "DR-2026-113",
            1,
            "defect",
            "l02-e2-torque-ng",
            "L02 の完成検査 E2 で出力軸トルクの NG が増えた",
            "2026-11-06",
            DEPT_QA,
            "調査中",
            [
                (
                    "現象",
                    [
                        "ライン L02 の完成検査（検査工程 E2）で、「出力軸トルク」の初回 NG が増えた。"
                        "2026-11-04 までは 0 % だったが、11-05 は約 15 %、11-06 は約 29 % になった。NG はどれも上限（262.0 N·m）を超えた側。",
                        "同じライン L02 の E1・E3、ほかのラインの E2 では増えていない。",
                    ],
                ),
                (
                    "これまでに分かったこと",
                    [
                        "11-04 の午後から、出力軸トルクの測定値が少しずつ上がっている。製品の部品・機種には偏りがない。",
                        "再検査でも NG のままになる製品が増えていて、総合判定の NG も出始めた。",
                        f"E2 にはテスタが2台（{t}・E2-L02-T2）ある。テスタごとの内訳と、検査機の校正記録は、これから確かめる。",
                    ],
                ),
                (
                    "対策（予定）",
                    [
                        "テスタごとに測定値の推移を比べる。基準トルクで E2 の2台を点検し、ずれていれば校正し直す。"
                        "ずれていた期間に OK と判定した製品は、出荷の前にもう一度検査する。"
                    ],
                ),
            ],
            refers=[t, "L02", "E2"],
        ),
    ]


def build_docs() -> list[Doc]:
    return _spec_docs() + _calibration_docs() + _defect_docs()


# ---------------------------------------------------------------- HTML と PDF

_CSS = """
@page { size: A4; margin: 18mm 16mm; }
body { font-family: 'Hiragino Kaku Gothic ProN', 'Hiragino Sans', 'Noto Sans CJK JP', sans-serif; font-size: 10.5pt; line-height: 1.6; }
h1 { font-size: 16pt; border-bottom: 2px solid #333; padding-bottom: 4px; }
h2 { font-size: 12.5pt; margin-top: 16px; border-left: 5px solid #1b5e7a; padding-left: 6px; }
table { border-collapse: collapse; width: 100%; margin: 6px 0; }
th, td { border: 1px solid #888; padding: 3px 6px; font-size: 9.5pt; vertical-align: top; }
th { background: #e8eef2; }
.notice { font-size: 8.5pt; color: #666; margin-top: 20px; }
"""


def _block(b: Block) -> str:
    if isinstance(b, str):
        return f"<p>{html.escape(b)}</p>"
    head, *rows = b
    th = "".join(f"<th>{html.escape(c)}</th>" for c in head)
    trs = "".join("<tr>" + "".join(f"<td>{html.escape(c)}</td>" for c in r) + "</tr>" for r in rows)
    return f"<table><tr>{th}</tr>{trs}</table>"


def render_html(d: Doc) -> str:
    meta = [
        ("文書番号", d.doc_no),
        ("版", f"rev{d.rev}"),
        ("種類", TYPE_LABEL[d.doc_type]),
        ("製品", "架空の駆動ユニット DU シリーズ"),
        ("発行日", d.issued),
        ("作成", d.dept),
        ("状態", d.status),
    ]
    meta_html = "".join(f"<tr><th>{k}</th><td>{html.escape(v)}</td></tr>" for k, v in meta)
    body = "".join(f"<h2>{html.escape(h)}</h2>" + "".join(_block(b) for b in bs) for h, bs in d.sections)
    return (
        f"<!DOCTYPE html><html lang='ja'><head><meta charset='utf-8'><title>{html.escape(d.title)}</title>"
        f"<style>{_CSS}</style></head><body><h1>{html.escape(d.title)}</h1>"
        f"<table>{meta_html}</table>{body}<p class='notice'>{NOTICE}</p></body></html>"
    )


def write_docs(out: str | pathlib.Path, html_dir: str | pathlib.Path = "build/docs_html") -> list[str]:
    """out（docs/pdf）の下に <種類>/<名前>.pdf を書き、書いたファイルの一覧を返す。"""
    import plutoprint  # docs の extra で入る

    out, html_dir = pathlib.Path(out), pathlib.Path(html_dir)
    written = []
    for d in build_docs():
        src = html_dir / d.doc_type / f"{d.file_stem}.html"
        src.parent.mkdir(parents=True, exist_ok=True)
        src.write_text(render_html(d), encoding="utf-8")
        dst = out / d.path
        dst.parent.mkdir(parents=True, exist_ok=True)
        book = plutoprint.Book(plutoprint.PAGE_SIZE_A4)
        book.load_url(str(src.resolve()))
        book.write_to_pdf(str(dst))
        written.append(d.path)
    return written
