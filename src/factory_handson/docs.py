"""03章・07章で読む文書（HTML → PDF）を作る。すべて教材用の架空の文書。

- 種類は4つ：検査規格書（spec）、検査機の校正記録（calibration）、不具合報告書（defect）、4M 変更連絡書（change）。
- 置き場所は docs/pdf/<種類>/<文書番号>_<名前>_rev<版>.pdf。
- 規格書の上下限は synth.master_frame() から作る。ただし QS-102 rev2 の「隙間」の上限だけは、
  規格書を改訂したのにマスタが古いまま、という食い違いにしてある（SPEC_CHANGES。03章で見つける）。
- 校正記録・不具合報告書・4M 変更連絡書は、synth.py の仕込みと合わせてある（tests/test_docs.py で確かめる）。
  日付と件数は既定の設定（days=3、2026-11-02 から、規模 s）のもの。
- CAL-2026-1104（校正の作業記録票）だけは、手で記入してスキャンした見た目の画像の PDF（テキストの層なし）。
- 書体は OFL の BIZ UDPゴシック・BIZ UDP明朝・よもぎ（手書き風）。build/fonts に取ってきて使う（コミットしない）。
  PDF には使った字だけが埋め込まれる。

python -m factory_handson.cli docs --out docs/pdf   # pip install '.[docs]'（plutoprint、Pillow）
"""

from __future__ import annotations

import html
import io
import pathlib
import urllib.request
from dataclasses import dataclass, field

import numpy as np

from factory_handson import synth

NOTICE = "本書は教材用に作成した架空の文書であり、実在の製品・組織・人物とは関係ありません。"
TYPE_LABEL = {
    "spec": "検査規格書",
    "calibration": "検査機の校正記録",
    "defect": "不具合報告書",
    "change": "4M 変更連絡書",
    "drawing": "工作図",
    "qc-plan": "QC工程表",
    "fmea": "工程 FMEA",
}

# 印影と署名の名字（架空）。役割ごとに決めておく
PEOPLE = {
    "qa_mgr": ("品証", "朝霧"),  # 品質保証課 課長
    "qa_lead": ("品証", "白砂"),  # 品質保証課 係長
    "qa": ("品証", "遠矢"),  # 品質保証課 担当
    "test_lead": ("検技", "灯野"),  # 検査技術係 係長
    "test": ("検技", "風見"),  # 検査技術係 担当
    "mfg": ("製造", "千草"),  # 製造課 L03 職長
    "eng": ("生技", "水城"),  # 生産技術課
}

# ---------------------------------------------------------------- 書体（OFL。build/fonts に取ってくる）

FONT_BASE = "https://github.com/google/fonts/raw/main/ofl/"
FONTS = {
    "G": ["bizudpgothic/BIZUDPGothic-Regular.ttf", "bizudpgothic/BIZUDPGothic-Bold.ttf"],
    "M": ["bizudpmincho/BIZUDPMincho-Regular.ttf"],
    "H": ["yomogi/Yomogi-Regular.ttf"],
}
FONT_LICENSES = ["bizudpgothic/OFL.txt", "bizudpmincho/OFL.txt", "yomogi/OFL.txt"]


def fetch_fonts(font_dir: str | pathlib.Path = "build/fonts") -> pathlib.Path:
    """書体とライセンスの文（OFL.txt）を font_dir に取ってくる（あれば取らない）。"""
    font_dir = pathlib.Path(font_dir)
    for rel in [f for fs in FONTS.values() for f in fs] + FONT_LICENSES:
        dst = font_dir / rel
        if not dst.exists():
            dst.parent.mkdir(parents=True, exist_ok=True)
            with urllib.request.urlopen(FONT_BASE + rel, timeout=60) as r:  # noqa: S310  固定の URL
                dst.write_bytes(r.read())
    return font_dir


def _font_css(font_dir: pathlib.Path | None) -> str:
    if font_dir is None:
        return ""
    out = []
    for fam, files in FONTS.items():
        for f in files:
            weight = "bold" if f.endswith("Bold.ttf") else "normal"
            url = (font_dir / f).resolve().as_uri()
            out.append(f"@font-face{{font-family:'{fam}';font-weight:{weight};src:url('{url}')}}")
    return "".join(out)


# ---------------------------------------------------------------- 文書


@dataclass
class Doc:
    doc_no: str
    rev: int | str  # 図面は改訂の記号（D など）
    doc_type: str  # TYPE_LABEL のキー
    slug: str
    title: str
    issued: str
    form: str  # 様式の番号（フッターに出す）
    body: str  # HTML（<body> の中身）
    landscape: bool = False
    scan: bool = False  # 手で記入してスキャンした見た目の画像の PDF にする
    sheet: str | None = (
        None  # 図面の用紙（"A3"）。body は枠と表題欄を含む SVG で、ヘッダー・フッターを付けない
    )
    #: 文書に書いた、データの中の名前（テスタの ID、ライン、ロット、機種、検査工程）。テストで合成データと突き合わせる
    refers: list[str] = field(default_factory=list)

    @property
    def file_stem(self) -> str:
        return f"{self.doc_no}_{self.slug}_rev{self.rev}"

    @property
    def path(self) -> str:
        return f"{self.doc_type}/{self.file_stem}.pdf"


# ---------------------------------------------------------------- HTML の部品

_e = html.escape


class Raw(str):
    """エスケープしない HTML。"""


def _c(v) -> str:
    return v if isinstance(v, Raw) else _e(str(v))


def cell(v, cls: str = "", span: int = 1, rows: int = 1, tag: str = "td") -> Raw:
    a = (f" class='{cls}'" if cls else "") + (f" colspan='{span}'" if span > 1 else "")
    a += f" rowspan='{rows}'" if rows > 1 else ""
    return Raw(f"<{tag}{a}>{_c(v)}</{tag}>")


def table(rows: list[list], head: list | None = None, cls: str = "", widths: list[str] | None = None) -> Raw:
    out = [f"<table class='{cls}'>"]
    if widths:
        out.append("<colgroup>" + "".join(f"<col style='width:{w}'>" for w in widths) + "</colgroup>")
    if head:
        out.append(
            "<tr>"
            + "".join(h if isinstance(h, Raw) and h.startswith("<t") else f"<th>{_c(h)}</th>" for h in head)
            + "</tr>"
        )
    for r in rows:
        out.append(
            "<tr>"
            + "".join(v if isinstance(v, Raw) and v.startswith("<t") else f"<td>{_c(v)}</td>" for v in r)
            + "</tr>"
        )
    return Raw("".join(out) + "</table>")


def kv(pairs: list[tuple[str, object]], per_row: int = 2, label_w: str = "11%") -> Raw:
    """ラベル（網掛け）と値を、1行に per_row 組ずつ並べる。値に (値, 組の数) を渡すと横につなげる。"""
    rows, cur, used = [], [], 0
    for label, v in pairs:
        span = 1
        if isinstance(v, tuple):
            v, span = v
        if used + span > per_row:
            rows.append(cur)
            cur, used = [], 0
        cur += [cell(label, "lb"), cell(v, span=span * 2 - 1)]
        used += span
    if cur:
        rows.append(cur)
    vw = f"{100 / per_row - float(label_w[:-1]):.1f}%"
    return table(rows, widths=[label_w, vw] * per_row, cls="kv")


def sec(title: str) -> Raw:
    return Raw(f"<div class='sec'>{_e(title)}</div>")


def p(text: str, cls: str = "") -> Raw:
    return Raw(f"<p class='{cls}'>{_e(text)}</p>")


def checks(options: list[str], on: set[str] | str) -> Raw:
    on = {on} if isinstance(on, str) else on
    return Raw("　".join(("■" if o in on else "□") + _e(o) for o in options))


def stamp(role: str | None, date: str | None = None, size: str = "14mm", tilt: float = -6) -> Raw:
    """赤い印影（SVG）。date があればデータ印（部署・日付・名字）、なければ名字だけの丸い印。"""
    if role is None:
        return Raw("")
    dept, name = PEOPLE[role]
    red = "#cf2a27"
    g = [f"<circle cx='30' cy='30' r='27' fill='none' stroke='{red}' stroke-width='2.6'/>"]
    t = (
        "<text x='30' y='{y}' font-family='{f}' font-size='{s}' fill='"
        + red
        + "' text-anchor='middle'>{v}</text>"
    )
    if date:
        g += [
            f"<line x1='5' y1='22' x2='55' y2='22' stroke='{red}' stroke-width='1.4'/>",
            f"<line x1='5' y1='38' x2='55' y2='38' stroke='{red}' stroke-width='1.4'/>",
            t.format(y=18.5, f="M", s=10.5, v=dept),
            t.format(y=34.5, f="G", s=10, v=date[2:].replace("-", ".")),
            t.format(y=52, f="M", s=12, v=name),
        ]
    else:
        g += [t.format(y=27, f="M", s=21, v=name[0]), t.format(y=50, f="M", s=21, v=name[1])]
    return Raw(
        f"<svg width='{size}' height='{size}' viewBox='0 0 60 60'><g transform='rotate({tilt} 30 30)' "
        f"opacity='0.88'>{''.join(g)}</g></svg>"
    )


def approvals(boxes: list[tuple[str, str | None, str | None]]) -> Raw:
    """承認欄。boxes は (欄の名前, 役割 or None, 日付)。None の欄は空欄のまま。"""
    head = "".join(f"<th>{_e(b[0])}</th>" for b in boxes)
    body = "".join(f"<td class='seal'>{stamp(r, d) if r else ''}</td>" for _, r, d in boxes)
    return Raw(f"<table class='appr'><tr>{head}</tr><tr>{body}</tr></table>")


def head(title: str, sub: str, boxes: list[tuple[str, str | None, str | None]]) -> Raw:
    return Raw(
        "<table class='head'><tr>"
        f"<td class='ttl'><div class='t1'>{_e(title)}</div><div class='t2'>{_e(sub)}</div></td>"
        f"<td class='ap'>{approvals(boxes)}</td></tr></table>"
    )


def page_break() -> Raw:
    return Raw("<div style='page-break-before:always'></div>")


# ---------------------------------------------------------------- 番号の決まり（後で工作図や FMEA を足しても使える形）

#: 検査工程 → 工程番号（QC 工程表・FMEA の工程の番号に使う）
PROCESS_NO = {
    "B1": "OP10",
    "A1": "OP20",
    "A2": "OP30",
    "E1": "OP40",
    "E2": "OP50",
    "E3": "OP60",
    "F1": "OP70",
}
#: 検査の種類 → 図面番号と改訂の記号
DRAWING = {
    "sub": "DW-DU-2100 改B（油圧サブユニット組立図）",
    "asm": "DW-DU-1000 改D（駆動ユニット組立図）",
    "eol": "DW-DU-1000 改D（駆動ユニット組立図）・DW-DU-5000 改A（電気回路図）",
    "out": "DW-DU-9000 改C（銘板・梱包の仕様図）",
}
#: 特殊特性の記号
SC_LEGEND = "◆＝保安・法規に関わる特殊特性、◇＝機能に関わる重要特性、空欄＝一般の特性"
#: 項目名 → (特殊特性, 測定器の記号, 測定器（形式・分解能）, 測定の方法)
INSTR = {
    "油圧": (
        "◇",
        "PS",
        "圧力センサー（形式 PSX-20、分解能 0.001 MPa）",
        "作動油 40 °C、ポンプ 1,500 rpm で吐出口の圧力を測る",
    ),
    "リーク量": (
        "◇",
        "LF",
        "リークテスタ（形式 LKX-10、分解能 0.01 mL/min）",
        "0.5 MPa で加圧し、10 秒間の漏れ量を測る",
    ),
    "ソレノイド電流": (
        "",
        "CA",
        "電流計（形式 CMX-5、分解能 0.001 A）",
        "定格 12.0 V を加え、通電 1 秒後の電流を測る",
    ),
    "締付トルク": ("◇", "NR", "ナットランナー（形式 NRX-60、分解能 0.01 N·m）", "全6本の締め終わりのトルク"),
    "圧入荷重": (
        "",
        "LD",
        "ロードセル（形式 LCX-20、分解能 0.01 kN）",
        "ベアリングを 2 mm/s で圧入するときの最大の荷重",
    ),
    "隙間": (
        "◇",
        "DG",
        "変位計（形式 DGX-1、分解能 0.001 mm）",
        "軸を上下に3回動かし、軸方向の隙間の平均を測る",
    ),
    "出力軸トルク": (
        "◇",
        "TQ",
        "トルク検出器（形式 TQD-25、分解能 0.1 N·m）",
        "入力 1,000 rpm で回し、出力軸のトルクを測る（温度補償 ON）",
    ),
    "振動レベル": (
        "",
        "VB",
        "加速度センサー（形式 AVX-3、分解能 0.1 dB）",
        "入力 3,000 rpm で回し、ハウジング上面の位置 V1 で測る",
    ),
    "絶縁抵抗": (
        "◆",
        "IR",
        "絶縁抵抗計（形式 IRX-1K、分解能 1 MΩ）",
        "モーターの端子とハウジングの間に DC 500 V を 1 秒加えて測る",
    ),
    "外観": (
        "",
        "VS",
        "画像検査装置（形式 VSX-8、分解能 0.1 点）",
        "照度 1,000 lx で6面を撮り、傷・塗装のむら・打痕を点数にする",
    ),
    "重量": ("", "WS", "はかり（形式 WSX-50、分解能 0.01 kg）", "梱包の前の姿で量る"),
    "ラベル照合": (
        "◆",
        "OC",
        "文字読取り装置（形式 OCX-2、分解能 0.01 %）",
        "銘板のラベルを読み取り、品目の情報と文字が一致する割合",
    ),
}
#: 測定の条件（検査の種類ごと）
CONDITIONS = {
    "sub": [
        "作動油は VG32、油温 40±2 °C で測る。",
        "ポンプは 1,500 rpm で 20 秒の慣らし運転をしてから測る。",
    ],
    "asm": [
        "室温 20±5 °C で測る。",
        "隙間は圧入のあと 60 秒置いてから測る（ベアリングの温度が下がるまで）。",
    ],
    "eol": [
        "測る前に、入力 1,000 rpm で 30 秒の慣らし運転をする。油温は 40±3 °C。",
        "トルク検出器の温度補償は ON とする（検出器の温度による指示値のずれを補正する）。",
        "絶縁抵抗の印加電圧は、すべてのテスタで DC 500 V とする。",
    ],
    "out": [
        "外観の画像検査は、全機種で同じ照明・同じ撮影の条件で行う。",
        "重量は梱包の前に、付属品を外して量る。",
    ],
}

#: 規格書の改訂。改訂した上下限は (検査の種類, 項目名) → {"upper"/"lower": 値}。マスタはこれを反映していない（03章の題材）
SPEC_REV = {"sub": 1, "asm": 2, "eol": 1, "out": 1}
SPEC_CHANGES = {("asm", "隙間"): {"upper": "0.340"}}
SPEC_NO = {"sub": "QS-101", "asm": "QS-102", "eol": "QS-103", "out": "QS-104"}
SPEC_SLUG = {"sub": "subunit-spec", "asm": "assembly-spec", "eol": "eol-spec", "out": "outgoing-spec"}
SPEC_HISTORY = {
    "asm": [
        (
            "rev2",
            "2026-10-15",
            "「隙間」の上限を 0.350 mm から 0.340 mm に変えた（図面 DW-DU-1000 改C → 改D、設計変更 ECN-2026-027）",
        )
    ],
}


def spec_limits(cfg: synth.Config | None = None) -> dict[str, list[list[str]]]:
    """検査の種類ごとの [項目名, 単位, 下限, 上限]（規格書に書く値）。SPEC_CHANGES の1件のほかは検査項目マスタと同じ。"""
    m = synth.master_frame(cfg or synth.Config())
    m = m.assign(base=m["item_name"].str.replace(r"\d+$", "", regex=True))
    out: dict[str, list[list[str]]] = {}
    for pc in synth.PROCS:
        g = m[m["inspection_type"] == pc].drop_duplicates("base")
        rows = []
        for r in g.itertuples():
            ch = SPEC_CHANGES.get((pc, r.base), {})
            rows.append([r.base, r.unit, ch.get("lower", r.lower_limit), ch.get("upper", r.upper_limit)])
        out[pc] = rows
    return out


def _spec_docs() -> list[Doc]:
    limits = spec_limits()
    docs = []
    for pc, proc in synth.PROCS.items():
        rev, sts = SPEC_REV[pc], proc.stations
        revised = SPEC_HISTORY.get(pc, [])
        last = revised[-1][1] if revised else "2026-04-01"
        ops = "・".join(f"{s}（{PROCESS_NO[s]}）" for s in sts)
        info = kv(
            [
                ("文書番号", f"{SPEC_NO[pc]}"),
                ("版", f"rev{rev}"),
                ("制定日", "2026-04-01"),
                ("改訂日", last if revised else "―"),
                ("品名", ("駆動ユニット DU シリーズ（DU-100・DU-110・DU-120S・DU-130H）", 2)),
                ("品目", ("全品目（品目マスタの 32 品目。例：DU120S-EU1）", 2)),
                ("図面番号", (DRAWING[pc], 2)),
                ("検査工程", (f"{ops}　全ライン", 2)),
                ("検査の種類", f"{proc.name_ja}（記号 {pc}）"),
                ("保管", "品質保証課（10 年）"),
                ("関連文書", ("QS-101〜104、CAL-2026-11（検査機の校正の一覧）", 2)),
            ],
            per_row=4,
            label_w="7%",
        )
        rows = []
        for no, (name, unit, lo, hi) in enumerate(limits[pc], 1):
            sc, sym, inst, method = INSTR[name]
            codes = "・".join(f"{s}-{no - 1:03d}" for s in sts)
            mgmt = f"{sym}-L□□-{sts[0][0]}□-n"
            react = (
                "30 分後に同じテスタで再検査（最大2回）。NG のままなら不良品の置き場へ移し、職長に連絡する"
            )
            if name == "出力軸トルク":
                react += "。同じテスタで1直に5台以上 NG なら、テスタを止めて基準トルクで点検する"
            if sc == "◆":
                react += "。保安の項目のため、再検査で OK でも NG の記録を品質保証課に回す"
            rows.append(
                [
                    cell(no, "c"),
                    name,
                    cell(codes, "c sm"),
                    cell(sc, "c"),
                    cell(unit, "c"),
                    cell(lo, "r"),
                    cell(hi, "r hl" if (pc, name) in SPEC_CHANGES else "r"),
                    Raw(f"<td class='sm'>{_e(inst)}<br>管理番号 {_e(mgmt)}</td>"),
                    cell(method, "sm"),
                    cell("全数", "c"),
                    cell("テスタが検査システムに自動で記録", "sm"),
                    cell(react, "sm"),
                ]
            )
        items = table(
            rows,
            head=[
                "No.",
                "検査項目",
                "項目コード",
                "特殊特性",
                "単位",
                "下限",
                "上限",
                "測定器（形式・分解能）／管理番号",
                "測定の方法",
                "抜取・頻度",
                "記録の方法",
                "異常時の処置",
            ],
            widths=["3%", "7%", "8%", "4%", "4%", "5%", "5%", "16%", "15%", "4%", "8%", "21%"],
            cls="grid",
        )
        notes = [
            f"特殊特性：{SC_LEGEND}。",
            f"管理番号の □□ はライン、{sts[0][0]}□ は検査工程、n はテスタの台（1＝T1、2＝T2）。例：{INSTR[limits[pc][0][0]][1]}-L01-{sts[0]}-1。",
            "1つの検査工程で同じ項目を複数の位置で測るときは、項目名に番号を付ける（例：出力軸トルク1、出力軸トルク2）。"
            "項目コードは末尾が 3 増えるごとに同じ項目になる（例：-000・-003）。規格は番号によらず上の表のとおり。",
            "判定：測定値が下限以上かつ上限以下なら OK。総合判定は最後の再検査のあとの結果。初回の判定で全項目が OK の製品の割合を直行率とする。",
        ]
        body = [
            head(
                "検 査 規 格 書",
                f"{proc.name_ja}（{pc}）",
                [("承認", "qa_mgr", last), ("確認", "qa_lead", last), ("作成", "qa", last)],
            ),
            info,
            sec("1. 検査項目と規格"),
            items,
            Raw("".join(p("・" + n, "note") for n in notes)),
            sec("2. 測定の条件"),
            Raw("".join(p(f"({i}) {c}") for i, c in enumerate(CONDITIONS[pc], 1))),
        ]
        if pc == "eol":
            body += [
                sec("3. テスタの校正"),
                table(
                    [
                        ["周期", "6 か月ごと（校正期限は台帳 CAL-2026-11 で管理する）"],
                        [
                            "方法",
                            "出力軸トルクは基準トルクレンチ（STD-TQ-01）で 25・50・75・100 % の4点、絶縁抵抗は標準抵抗器（STD-IR-01、500 MΩ）で測る",
                        ],
                        ["合格の基準", "各校正点で、指示値の誤差が ±1 % 以内"],
                        [
                            "校正のあと",
                            "温度補償・印加電圧・回転数が本書の「測定の条件」のとおりかを確かめ、作業記録票（様式 F-CAL-03）の確認の欄に記入してから生産に戻す",
                        ],
                    ],
                    widths=["12%", "88%"],
                    cls="grid lbcol",
                ),
            ]
        if pc == "out":
            body += [
                sec("3. 機種ごとの注意"),
                p(
                    "DU-120S（小型）はハウジングが小さく、塗装の面が曲面になる。外観の画像検査は、全機種で同じ条件で行う。"
                ),
            ]
        hist = [["rev1", "2026-04-01", "制定", stamp("qa_mgr", "2026-04-01", "6.5mm")]] + [
            [r, d, t, stamp("qa_mgr", d, "6.5mm")] for r, d, t in revised
        ]
        body += [
            sec(f"{4 if pc in ('eol', 'out') else 3}. 改訂の履歴"),
            table(
                hist, head=["版", "日付", "内容", "承認"], widths=["6%", "10%", "74%", "10%"], cls="grid hist"
            ),
        ]
        docs.append(
            Doc(
                SPEC_NO[pc],
                rev,
                "spec",
                SPEC_SLUG[pc],
                f"{proc.name_ja} 検査規格書",
                last,
                "様式 F-QA-01（rev3）",
                "".join(body),
                landscape=True,
                refers=list(sts),
            )
        )
    return docs


# ---------------------------------------------------------------- 検査機の校正記録

_CAL_DAYS = {"L01": "2026-08-18", "L02": "2026-09-08", "L03": "2026-08-25", "L04": "2026-09-15"}
CERT_NO = "CC-2611-004"  # E2-L02-T1 のトルク検出器の校正証明書


def _signed(v: float) -> str:
    return "0.0" if abs(v) < 0.05 else f"{v:+.1f}"


def _add_6m(day: str) -> str:
    y, mo = divmod(int(day[5:7]) + 5, 12)
    return f"{int(day[:4]) + y}-{mo + 1:02d}-{day[8:]}"


def ledger_rows() -> list[list[str]]:
    """校正の台帳の行（完成検査のテスタ24台）。[テスタ, 管理番号, 測定器, 周期, 校正日, 期限, 結果, 証明書, 印加電圧, 備考]"""
    rows, seq = [], {}
    for ln in synth.line_codes(synth.Config()):
        for st in synth.PROCS["eol"].stations:
            for t in (1, 2):
                tid = f"{st}-{ln}-T{t}"
                day, note = _CAL_DAYS[ln], ""
                if tid == synth.DRIFT["tester"]:
                    day, note = "2026-11-04", "定期校正。作業記録 CAL-2026-1104"
                ym = day[2:4] + day[5:7]
                seq[ym] = seq.get(ym, 0) + 1
                cert = CERT_NO if tid == synth.DRIFT["tester"] else f"CC-{ym}-{seq[ym] + 10:03d}"
                volt = "DC 500 V"
                if tid == synth.TESTER_BIAS["tester"]:
                    volt, note = "DC 1000 V", "2026-09 の校正のあと、設定の確認の記入なし"
                mg = f"{ln}-{st}-{t}"
                rows.append(
                    [
                        tid,
                        f"ET-{mg}",
                        f"TQ・VB・IR-{mg}",
                        "6 か月",
                        day,
                        _add_6m(day),
                        "合格",
                        cert,
                        volt,
                        note,
                    ]
                )
    return rows


def _calibration_docs() -> list[Doc]:
    lrows = ledger_rows()
    ledger_body = [
        head(
            "検査機の校正の台帳",
            "完成検査のテスタ（2026-11-04 時点）",
            [("承認", "test_lead", "2026-11-04"), ("作成", "test", "2026-11-04")],
        ),
        kv(
            [
                ("台帳番号", "CAL-2026-11"),
                ("版", "rev1"),
                ("管理", "検査技術係"),
                ("対象", "全ラインの完成検査（E1・E2・E3）のテスタ 24 台"),
                ("周期と基準", ("検査規格書 QS-103「3. テスタの校正」による（6 か月、各校正点で ±1 %）", 2)),
                (
                    "管理番号",
                    (
                        "テスタは ET-<ライン>-<検査工程>-<台>。内蔵の測定器は頭を TQ（トルク検出器）・VB（加速度センサー）・IR（絶縁抵抗計）に替える",
                        2,
                    ),
                ),
                (
                    "記入の決まり",
                    (
                        "校正のたびに作業記録票（様式 F-CAL-03）を作り、校正のあとの設定の確認（温度補償・印加電圧・回転数）の欄に、確かめた人が記入する",
                        4,
                    ),
                ),
            ],
            per_row=4,
            label_w="7%",
        ),
        sec("1. テスタと内蔵の測定器"),
        table(
            [
                [cell(i, "c")] + [cell(v, "c" if j in (3, 6) else "") for j, v in enumerate(r)]
                for i, r in enumerate(lrows, 1)
            ],
            head=[
                "No.",
                "テスタ",
                "管理番号",
                "内蔵の測定器",
                "周期",
                "最後の校正日",
                "校正期限",
                "結果",
                "証明書番号",
                "絶縁抵抗の印加電圧",
                "備考",
            ],
            widths=["3%", "8%", "9%", "13%", "5%", "8%", "8%", "4%", "10%", "10%", "22%"],
            cls="grid dense",
        ),
        sec("2. 標準器（社内の校正に使う）"),
        table(
            [
                [
                    "STD-TQ-01",
                    "基準トルクレンチ（0〜300 N·m）",
                    "RTX-300",
                    "18-2207",
                    "外部の校正事業者（国家標準にトレーサブル）",
                    "EX-2026-0311",
                    "2027-03-10",
                ],
                [
                    "STD-IR-01",
                    "標準抵抗器（500 MΩ）",
                    "SRX-500M",
                    "21-0093",
                    "外部の校正事業者（国家標準にトレーサブル）",
                    "EX-2026-0544",
                    "2027-05-19",
                ],
            ],
            head=["管理番号", "品名", "形式", "器物番号", "校正", "証明書番号", "有効期限"],
            widths=["9%", "20%", "8%", "8%", "29%", "13%", "13%"],
            cls="grid dense",
        ),
    ]
    ledger = Doc(
        "CAL-2026-11",
        1,
        "calibration",
        "eol-tester-ledger",
        "検査機の校正の台帳（完成検査のテスタ）",
        "2026-11-04",
        "様式 F-CAL-01（rev2）",
        "".join(ledger_body),
        landscape=True,
        refers=[synth.DRIFT["tester"], synth.TESTER_BIAS["tester"]],
    )

    t = synth.DRIFT["tester"]
    pts = ["0.0", "62.5", "125.0", "187.5", "250.0"]
    found = ["0.4", "62.8", "125.5", "188.4", "251.1"]
    left = ["0.0", "62.5", "125.1", "187.6", "250.2"]
    unc = ["0.10", "0.12", "0.15", "0.20", "0.25"]

    def res(ind: list[str]) -> list[list]:
        out = []
        for i, (r, v, u) in enumerate(zip(pts, ind, unc, strict=True)):
            err = float(v) - float(r)
            ok = "合格" if abs(err) <= max(float(r) * 0.01, 0.5) else "不合格"
            pct = ["0", "25", "50", "75", "100"][i]
            out.append(
                [
                    cell(pct + " %", "c"),
                    cell(r, "r"),
                    cell(v, "r"),
                    cell(_signed(err), "r"),
                    cell(_signed(-err), "r"),
                    cell(u, "r"),
                    cell(ok, "c"),
                ]
            )
        return out

    rh = [
        "校正点",
        "基準値（N·m）",
        "指示値（N·m）",
        "誤差（指示値−基準値）",
        "補正値",
        "拡張不確かさ U（N·m）",
        "判定",
    ]
    cert_body = [
        head(
            "校 正 証 明 書",
            f"証明書番号 {CERT_NO}",
            [("承認", "test_lead", "2026-11-04"), ("校正", "test", "2026-11-04")],
        ),
        kv(
            [
                ("証明書番号", CERT_NO),
                ("発行日", "2026-11-04"),
                ("総ページ", "2 ページ"),
                ("発行", "検査技術係 校正室（社内校正）"),
                ("依頼", ("製造課 L02 完成検査（定期校正）", 2)),
            ]
        ),
        sec("1. 校正の対象"),
        kv(
            [
                ("品名", "トルク検出器"),
                ("形式", "TQD-25（定格 300 N·m）"),
                ("器物番号", "25-0417"),
                ("管理番号", "TQ-L02-E2-1"),
                (
                    "取り付け",
                    (f"テスタ {t}（ライン L02、完成検査、検査工程 E2、工程番号 {PROCESS_NO['E2']}）", 2),
                ),
            ]
        ),
        sec("2. 校正の方法・場所・環境"),
        kv(
            [
                (
                    "方法",
                    (
                        "社内の校正手順 CP-TQ-01 による比較校正。基準トルクレンチで静的なトルクを加え、指示値を読む",
                        2,
                    ),
                ),
                ("場所", ("テスタの設置場所（L02 E2。検出器はテスタに付けたまま）", 2)),
                ("年月日", "2026-11-04 12:20〜12:55"),
                ("環境", "温度 23.4 °C、湿度 46 %RH"),
            ]
        ),
        sec("3. 標準器とトレーサビリティ"),
        table(
            [
                [
                    "STD-TQ-01",
                    "基準トルクレンチ RTX-300（器物番号 18-2207）",
                    "EX-2026-0311（外部の校正事業者）",
                    "2027-03-10",
                ]
            ],
            head=["管理番号", "標準器", "標準器の証明書", "有効期限"],
            widths=["14%", "40%", "30%", "16%"],
            cls="grid",
        ),
        p("標準器は、外部の校正事業者で国家標準にトレーサブルな校正を受けている。", "note"),
        sec("4. 結果の要約"),
        kv(
            [
                ("判定", "合格（調整のあと、全校正点で誤差 ±1 % 以内）"),
                ("調整", "ゼロ点とスパンを調整した"),
                ("次回の校正日", "2027-05-04（校正期限）"),
                ("備考", "結果の詳細は 2 ページ"),
            ]
        ),
        page_break(),
        sec("5. 校正の結果（調整の前）"),
        table(res(found), head=rh, cls="grid"),
        sec("6. 校正の結果（調整のあと）"),
        table(res(left), head=rh, cls="grid"),
        Raw(
            "".join(
                p("・" + n, "note")
                for n in [
                    "拡張不確かさ U は、合成標準不確かさに包含係数 k=2 を掛けたもの（信頼の水準は約 95 %）。",
                    "判定の基準は検査規格書 QS-103 による（各校正点で ±1 %。0 % の点は ±0.5 N·m）。",
                    "本証明書は、校正したときの検出器の状態を示す。温度補償など、テスタの測定の設定は校正の対象に含まない。"
                    "生産に戻す前の設定の確認は、作業記録票（様式 F-CAL-03、CAL-2026-1104）に記入する。",
                ]
            )
        ),
    ]
    cert = Doc(
        CERT_NO,
        1,
        "calibration",
        "e2-l02-t1-torque-certificate",
        f"校正証明書 {t}（トルク検出器）",
        "2026-11-04",
        "様式 F-CAL-02（rev1）",
        "".join(cert_body),
        refers=[t, "L02", "E2"],
    )
    return [ledger, cert, _scan_doc()]


def _hand(v: str, cls: str = "") -> Raw:
    return Raw(f"<span class='hand {cls}'>{_e(v)}</span>")


def _scan_doc() -> Doc:
    """校正の作業記録票（紙に手で記入してスキャンしたもの）。温度補償を ON に戻した確認の欄が空欄。"""
    t = synth.DRIFT["tester"]
    H = _hand
    rows = [
        [
            cell("1", "c"),
            "生産を止め、テスタの電源を校正の状態にした",
            cell(H("○"), "c"),
            cell(H("12:20"), "c"),
            cell(H("風見"), "c"),
        ],
        [
            cell("2", "c"),
            "トルク検出器の温度補償を OFF にした（校正の間は切る）",
            cell(H("○"), "c"),
            cell(H("12:22"), "c"),
            cell(H("風見"), "c"),
        ],
        [
            cell("3", "c"),
            Raw("<td>ゼロ点　調整の前 " + H("+0.4") + " N·m → 調整のあと " + H("0.0") + " N·m</td>"),
            cell(H("○"), "c"),
            cell(H("12:31"), "c"),
            cell(H("風見"), "c"),
        ],
        [
            cell("4", "c"),
            Raw("<td>スパン（250.0 N·m）　調整の前 " + H("251.1") + " → 調整のあと " + H("250.2") + "</td>"),
            cell(H("○"), "c"),
            cell(H("12:48"), "c"),
            cell(H("風見"), "c"),
        ],
        [
            cell("5", "c"),
            Raw("<td>校正証明書の番号　" + H(CERT_NO) + "</td>"),
            cell(H("○"), "c"),
            cell(H("12:55"), "c"),
            cell(H("風見"), "c"),
        ],
    ]
    after = [
        [cell("6", "c"), "温度補償を ON に戻した", cell("", "c tall"), cell("", "c"), cell("", "c")],
        [
            cell("7", "c"),
            "測定の回転数が 1,000 rpm",
            cell(H("○"), "c"),
            cell(H("12:57"), "c"),
            cell(H("灯野"), "c"),
        ],
        [
            cell("8", "c"),
            "絶縁抵抗の印加電圧が DC 500 V（E3 のみ）",
            cell(H("―"), "c"),
            cell("", "c"),
            cell("", "c"),
        ],
        [
            cell("9", "c"),
            "基準の製品（マスターワーク）を1台流し、出力軸トルクが規格内",
            cell(H("○"), "c"),
            cell(H("12:59"), "c"),
            cell(H("灯野"), "c"),
        ],
    ]
    hd = ["No.", "作業", "結果（○×）", "時刻", "確かめた人"]
    w = ["6%", "58%", "12%", "10%", "14%"]
    body = [
        head(
            "校 正 作 業 記 録 票",
            "検査機（テスタ）の定期校正",
            [("承認", None, None), ("確認", None, None), ("作業者", "test", None)],
        ),
        Raw(
            "<table class='kv'><colgroup><col style='width:14%'><col style='width:36%'><col style='width:14%'><col style='width:36%'></colgroup>"
            f"<tr><td class='lb'>記録番号</td><td>CAL-2026-1104</td><td class='lb'>日付</td><td>{H('2026 / 11 / 4')}</td></tr>"
            f"<tr><td class='lb'>テスタ</td><td>{H(t)}</td><td class='lb'>管理番号</td><td>{H('TQ-L02-E2-1')}</td></tr>"
            f"<tr><td class='lb'>作業</td><td>□臨時　{H('✓')}定期（6か月）</td><td class='lb'>時刻</td><td>{H('12:20')} 〜 {H('12:55')}</td></tr>"
            f"<tr><td class='lb'>基準器</td><td>{H('STD-TQ-01')}</td><td class='lb'>作業者</td><td>{H('検査技術係　風見')}</td></tr></table>"
        ),
        sec("A. 校正の作業"),
        table(rows, head=hd, widths=w, cls="grid form"),
        sec("B. 校正のあとの設定の確認（生産に戻す前に、作業者と別の人が確かめる）"),
        table(after, head=hd, widths=w, cls="grid form"),
        Raw(
            "<table class='kv'><colgroup><col style='width:18%'><col style='width:82%'></colgroup>"
            f"<tr><td class='lb'>生産に戻した時刻</td><td>{H('13:00')}</td></tr>"
            f"<tr><td class='lb'>備考</td><td class='memo'>{H('昼休みの間に実施。午後の始業に間に合わせた。')}</td></tr></table>"
        ),
        p(
            "※ 校正のあとは、温度補償・印加電圧・回転数を検査規格書 QS-103 のとおりに戻し、確かめた人が記入してから生産に戻すこと。",
            "note",
        ),
    ]
    return Doc(
        "CAL-2026-1104",
        1,
        "calibration",
        "e2-l02-t1-work-record",
        f"校正作業記録票 {t}",
        "2026-11-04",
        "様式 F-CAL-03（rev2）",
        "".join(body),
        scan=True,
        refers=[t, "L02", "E2"],
    )


# ---------------------------------------------------------------- 不具合報告書と 4M 変更連絡書

#: 文書に書いた件数（tests/test_docs.py で合成データと突き合わせる）
FACTS = {
    "torque_ng": {
        "2026-11-05": (45, 300),
        "2026-11-06": (87, 300),
    },  # L02 E2 出力軸トルクの初回 NG ／検査した台
    "torque_final_ng": {"2026-11-05": 6, "2026-11-06": 16},  # 再検査でも NG
    "visual": {"du": (40, 565), "others": (0, 1679)},  # 出荷検査の外観の初回 NG（11-02〜11-03、全ライン）
    "vibration": {"lot": (91, 699), "others": (1, 1101), "lot_units": {"2026-11-03": 127, "2026-11-04": 115}},
    #: 4M 変更の初品（LB-1105 を組んだ最初の3台の完成検査の振動レベル。E1・E2・E3）
    "first_articles": {
        "U0326110300001": ("59.0", "56.4", "59.0"),
        "U0326110300008": ("63.2", "61.0", "62.9"),
        "U0326110300014": ("64.5", "64.5", "66.3"),
    },
}


def _pct(a: int, b: int) -> str:
    return f"{a} 台／{b:,} 台（{a / b * 100:.1f} %）"


def _defect_form(
    no: str,
    title: str,
    issued: str,
    status: str,
    severity: str,
    outflow: str,
    found: str,
    proc: str,
    target: list[tuple[str, object]],
    sections: list[Raw],
    boxes: list[tuple[str, str | None, str | None]],
) -> str:
    info = kv(
        [
            ("報告書番号", no),
            ("発行日", issued),
            ("発行", "品質保証課"),
            ("状態", status),
            ("件名", (title, 2)),
            ("重要度", (checks(["重大", "中程度", "軽微"], severity), 2)),
            ("流出", (checks(["あり", "なし", "調査中"], outflow), 2)),
            ("発見日時", found),
            ("発見した工程", proc),
            *target,
        ],
        per_row=2,
        label_w="13%",
    )
    return "".join([head("不 具 合 報 告 書", title, boxes), info, *sections])


def _whys(rows: list[tuple[str, str]]) -> Raw:
    body = [[cell(f"なぜ{i}", "c lb"), q, f] for i, (q, f) in enumerate(rows, 1)]
    body += [[cell(f"なぜ{i}", "c lb"), cell("（調査中）", "muted"), ""] for i in range(len(rows) + 1, 6)]
    return table(body, head=["段階", "なぜ？", "事実・根拠"], widths=["9%", "45%", "46%"], cls="grid")


def _defect_docs() -> list[Doc]:
    du = synth.OUT_MODEL
    du_codes = "・".join(
        c for c in synth.product_frame()["product_code"] if c.startswith(du.replace("-", ""))
    )
    lot, lot_line = synth.LOT["lot"], synth.LOT["line"]
    t = synth.DRIFT["tester"]
    F = FACTS
    vd, vo = F["visual"]["du"], F["visual"]["others"]

    d111 = _defect_form(
        "DR-2026-111",
        f"出荷検査の外観の NG が {du} に多い",
        "2026-11-04",
        "対策の試験中",
        "軽微",
        "なし",
        "2026-11-03 17:00（日報の集計）",
        f"出荷検査 F1（工程番号 {PROCESS_NO['F1']}）",
        [
            ("機種・品目", (f"{du}（{du_codes}）", 2)),
            ("ライン", "全ライン"),
            ("ロット", "―（部品のロットによらない）"),
            ("製造番号", ("U01261102*****〜U04261103*****（11-02〜11-03 の全ライン）", 2)),
            ("発生数量", (f"{du}：{_pct(*vd)}。ほかの機種：{_pct(*vo)}（外観の初回 NG）", 2)),
        ],
        [
            sec("1. 現象"),
            p(
                f"出荷検査の「外観」の初回 NG が、機種 {du} に偏っている。品目・仕向けによらず起きている。重量とラベル照合には偏りがない。"
            ),
            p(
                f"NG の多くは塗装のむらの判定で、{du} の外観の点数の標準偏差は、ほかの機種の約2倍ある。再検査ではほとんどが OK になる。"
            ),
            sec("2. 応急処置"),
            table(
                [["2026-11-04", f"{du} の外観の NG 品は、目視で再確認してから出荷する", "品質保証課 遠矢"]],
                head=["日時", "処置", "担当"],
                widths=["14%", "66%", "20%"],
                cls="grid",
            ),
            sec("3. 原因（推定）"),
            kv(
                [
                    (
                        "発生の原因",
                        "小型のハウジングの曲面で照明の反射が強く出て、塗装のむらと見分けにくい（推定）",
                    ),
                    ("流出の原因", "流出はなし。NG は出荷検査で止まっている"),
                ],
                per_row=1,
                label_w="13%",
            ),
            sec("4. なぜなぜ分析"),
            _whys(
                [
                    (f"{du} だけ外観の NG が多いのはなぜ？", "点数のばらつきが大きい（標準偏差が約2倍）"),
                    ("点数がばらつくのはなぜ？", "曲面の部分で、照明の反射が画像に写る"),
                    ("反射が写るのはなぜ？", "照明の角度が全機種で同じ（QS-104「3. 機種ごとの注意」）"),
                ]
            ),
            sec("5. 恒久対策（予定）と有効性の確認"),
            p(
                f"{du} の撮影の条件（照明の角度）を試験で変え、点数のばらつきが他の機種と同じになるかを 11-10 までに確かめる。"
            ),
            sec("6. 処置と関連する文書"),
            kv(
                [
                    ("処置", checks(["使用可", "手直し", "返品", "廃棄", "再検査"], "再検査")),
                    ("関連する文書", "QS-104（出荷検査 検査規格書）"),
                ],
                per_row=1,
                label_w="13%",
            ),
        ],
        [("承認", "qa_mgr", "2026-11-04"), ("確認", "qa_lead", "2026-11-04"), ("作成", "qa", "2026-11-04")],
    )

    (tn5, tt5), (tn6, tt6) = F["torque_ng"]["2026-11-05"], F["torque_ng"]["2026-11-06"]
    f5, f6 = F["torque_final_ng"]["2026-11-05"], F["torque_final_ng"]["2026-11-06"]
    d113 = _defect_form(
        "DR-2026-113",
        "L02 の完成検査 E2 で出力軸トルクの NG が増えた",
        "2026-11-06",
        "調査中",
        "中程度",
        "調査中",
        "2026-11-05 10:30（E2 の職長から連絡）",
        f"完成検査 E2（工程番号 {PROCESS_NO['E2']}）",
        [
            ("機種・品目", "全機種"),
            ("ライン", "L02"),
            ("ロット", "―（部品のロットに偏りなし）"),
            ("製造番号", "U0226110500000〜U0226110600299"),
            (
                "発生数量",
                (
                    f"11-05：{_pct(tn5, tt5)}、11-06：{_pct(tn6, tt6)}（出力軸トルクの初回 NG）。再検査でも NG：11-05 {f5} 台、11-06 {f6} 台",
                    2,
                ),
            ),
        ],
        [
            sec("1. 現象"),
            p(
                "ライン L02 の完成検査（検査工程 E2）で「出力軸トルク」の初回 NG が増えた。11-04 までは 0 % だった。NG はどれも上限（262.0 N·m）を超えた側。"
            ),
            p(
                "同じライン L02 の E1・E3、ほかのラインの E2 では増えていない。製品の部品・機種には偏りがない。11-04 の午後から、測定値が少しずつ上がっている。"
            ),
            sec("2. 応急処置"),
            table(
                [
                    [
                        "2026-11-05 11:00",
                        "E2 で再検査でも NG の製品を、不良品の置き場に隔離した",
                        "製造課 L02",
                    ],
                    [
                        "2026-11-06 09:00",
                        "11-04 午後〜11-06 に E2 で OK と判定した製品を、出荷の前に止めた",
                        "品質保証課 遠矢",
                    ],
                ],
                head=["日時", "処置", "担当"],
                widths=["18%", "62%", "20%"],
                cls="grid",
            ),
            sec("3. 原因"),
            kv(
                [
                    (
                        "発生の原因",
                        "（調査中）製品の出力軸トルクが上がったのか、測り方がずれたのかを切り分ける",
                    ),
                    ("流出の原因", "（調査中）"),
                ],
                per_row=1,
                label_w="13%",
            ),
            sec("4. なぜなぜ分析"),
            _whys(
                [
                    (
                        "E2 の出力軸トルクの NG が増えたのはなぜ？",
                        "測定値が 11-04 の午後から上がっている（11-06 は平均が上限の近く）",
                    ),
                    (
                        "測定値が上がったのはなぜ？",
                        f"（調査中）E2 にはテスタが2台（{t}・E2-L02-T2）ある。テスタごとの内訳と、検査機の校正記録をこれから確かめる",
                    ),
                ]
            ),
            sec("5. 恒久対策と有効性の確認"),
            p(
                "（原因が分かってから決める）。まず、テスタごとに測定値の推移を比べ、基準トルクで E2 の2台を点検する。"
            ),
            sec("6. 処置と関連する文書"),
            kv(
                [
                    ("処置", checks(["使用可", "手直し", "返品", "廃棄", "再検査"], "再検査")),
                    ("関連する文書", "QS-103（完成検査 検査規格書）、CAL-2026-11（校正の台帳）"),
                ],
                per_row=1,
                label_w="13%",
            ),
        ],
        [("承認", None, None), ("確認", "qa_lead", "2026-11-06"), ("作成", "qa", "2026-11-06")],
    )

    (vl, vln), (vo2, von) = F["vibration"]["lot"], F["vibration"]["others"]
    lu = F["vibration"]["lot_units"]
    d8 = lambda k, title, content: [cell(k, "c lb"), cell(title, "lb"), content]  # noqa: E731
    d112 = "".join(
        [
            head(
                "不具合報告書（8D）",
                f"{lot_line} の完成検査で振動レベルがばらつく",
                [
                    ("承認", "qa_mgr", "2026-11-12"),
                    ("確認", "qa_lead", "2026-11-12"),
                    ("作成", "qa", "2026-11-12"),
                ],
            ),
            kv(
                [
                    ("報告書番号", "DR-2026-112"),
                    ("版", "rev2（2026-11-12 更新。rev1 は 2026-11-05）"),
                    ("状態", "D6 実施中"),
                    ("重要度", checks(["重大", "中程度", "軽微"], "中程度")),
                    ("ライン", lot_line),
                    ("ロット", f"ベアリング {lot}（部品番号 BR-2040、仕入れ先 S-07）"),
                    (
                        "製造番号",
                        (
                            f"U0326110300000〜U0326110400299 のうち {lot} を組んだもの（11-03：{lu['2026-11-03']} 台、11-04：{lu['2026-11-04']} 台）",
                            2,
                        ),
                    ),
                ],
                per_row=2,
                label_w="13%",
            ),
            table(
                [
                    d8(
                        "D0",
                        "準備",
                        "完成検査の振動レベルは規格の中の製品が多いが、ばらつきが増えたため、8D で進める",
                    ),
                    d8(
                        "D1",
                        "チーム",
                        "品質保証課 白砂（リーダー）・遠矢、製造課 千草、生産技術課 水城、購買課、仕入れ先 S-07",
                    ),
                    d8(
                        "D2",
                        "問題の記述",
                        f"{lot_line} の完成検査（E1・E2・E3）で、2026-11-03 から振動レベルが高めになり、ばらついた。"
                        f"{lot} を組んだユニットの測定 {vln} 件のうち初回 NG {vl} 件（{vl / vln * 100:.1f} %）。"
                        f"ほかのロットは {von:,} 件のうち {vo2} 件。{lot} の平均は約 1.6 dB 高く、標準偏差はほかの約 2.5 倍。"
                        "テスタ（T1・T2）によらない。",
                    ),
                    d8(
                        "D3",
                        "暫定処置",
                        f"11-05 に {lot} の残りを使用禁止にして隔離（4M-2026-031 を保留）。{lot} を組んだ製品は振動レベルを全数再確認",
                    ),
                    d8(
                        "D4",
                        "根本原因",
                        Raw(
                            "<td><b>発生：</b>仕入れ先の工場で設備を移し、新しい設備で作った最初のロットで、外輪の軌道面のうねりが大きかった（仕入れ先の回答、11-10）。<br>"
                            "<b>流出：</b>受入検査は寸法の抜取りだけで、振動は完成検査まで見ない。4M 変更の初品の確認は3台で、どれも規格の中（56.4〜66.3 dB）だったため、分布の変化に気づかなかった。</td>"
                        ),
                    ),
                    d8(
                        "D5",
                        "恒久対策",
                        "仕入れ先：新しい設備の仕上げの条件を直す。社内：4M 変更の初品の確認に「初日の分布（平均・標準偏差）を従来のロットと比べる」を足す",
                    ),
                    d8(
                        "D6",
                        "実施と有効性の確認",
                        "（実施中）対策後のロットを L03 で 300 台流し、平均と標準偏差が従来のロットと同じかを確かめる",
                    ),
                    d8(
                        "D7",
                        "再発防止",
                        "（予定）ほかのラインと、ほかの部品の 4M 変更の手順にも、分布の比較を入れる",
                    ),
                    d8("D8", "完了", "（未）"),
                ],
                head=["", "項目", "内容"],
                widths=["5%", "15%", "80%"],
                cls="grid d8",
            ),
            sec("処置と関連する文書"),
            kv(
                [
                    ("処置", checks(["使用可", "手直し", "返品", "廃棄", "再検査"], {"返品", "再検査"})),
                    ("関連する文書", "4M-2026-031（4M 変更連絡書）、QS-103（完成検査 検査規格書）"),
                ],
                per_row=1,
                label_w="13%",
            ),
        ]
    )

    docs = [
        Doc(
            "DR-2026-111",
            1,
            "defect",
            "du120s-visual-ng",
            f"出荷検査の外観の NG が {du} に多い",
            "2026-11-04",
            "様式 F-QA-07（rev4）",
            d111,
            refers=[du, "F1"],
        ),
        Doc(
            "DR-2026-112",
            2,
            "defect",
            "l03-vibration-lot",
            f"{lot_line} の完成検査で振動レベルがばらつく",
            "2026-11-12",
            "様式 F-QA-08（rev1）",
            d112,
            refers=[lot, lot_line],
        ),
        Doc(
            "DR-2026-113",
            1,
            "defect",
            "l02-e2-torque-ng",
            "L02 の完成検査 E2 で出力軸トルクの NG が増えた",
            "2026-11-06",
            "様式 F-QA-07（rev4）",
            d113,
            refers=[t, "L02", "E2"],
        ),
    ]
    return docs + [_change_doc()]


def _change_doc() -> Doc:
    lot, lot_line = synth.LOT["lot"], synth.LOT["line"]
    fa = FACTS["first_articles"]
    body = [
        head(
            "4M 変更連絡書",
            f"{lot_line} のベアリングのロットの切り替え",
            [("製造", "mfg", "2026-11-02"), ("品質", "qa_lead", "2026-11-02"), ("技術", "eng", "2026-11-02")],
        ),
        kv(
            [
                ("変更管理番号", "4M-2026-031"),
                ("提出日", "2026-11-02"),
                ("提出", f"製造課 {lot_line}"),
                ("状態", "保留（2026-11-05 追記）"),
                (
                    "4M の区分",
                    (
                        checks(
                            ["Man（人）", "Machine（設備）", "Material（材料・部品）", "Method（方法）"],
                            "Material（材料・部品）",
                        ),
                        2,
                    ),
                ),
                (
                    "期間",
                    (
                        Raw(
                            checks(["恒久", "一時"], "一時")
                            + "　2026-11-03 〜 2026-11-04（終了の予定日 2026-11-04）"
                        ),
                        2,
                    ),
                ),
                ("対象のライン", lot_line),
                ("部品", "ベアリング（部品番号 BR-2040、仕入れ先 S-07）"),
                ("対象のロット", lot),
                ("製造番号", "U0326110300000〜U0326110400299 のうち、対象のロットを組んだもの"),
            ],
            per_row=2,
            label_w="13%",
        ),
        sec("1. 変更の内容"),
        table(
            [
                [
                    "ベアリングのロット",
                    "仕入れ先の第1設備で作ったロット",
                    f"仕入れ先の第2設備（移設した設備）で作った最初のロット {lot}",
                ],
                [
                    "使い方",
                    "入荷した順に、全ラインで使う",
                    f"{lot_line} で優先して使う（2日で在庫の約半分を使う。組む割合は約4割）",
                ],
                ["図面・規格", "DW-DU-1000 改D", "変更なし（寸法は仕入れ先の成績書で規格の中）"],
            ],
            head=["項目", "変更の前", "変更の後"],
            widths=["18%", "36%", "46%"],
            cls="grid",
        ),
        sec("2. 変更の理由"),
        p(
            "仕入れ先 S-07 が設備を移し、第2設備のロットから納入が始まった。第1設備のロットの在庫が減ったため、新しいロットを使い始める。"
        ),
        sec("3. 影響の確認（初品）"),
        table(
            [
                [cell(s, "c")] + [cell(v, "r") for v in vs] + [cell("OK", "c"), cell("製造課 千草", "c")]
                for s, vs in fa.items()
            ],
            head=[
                "製造番号",
                "E1 振動（dB）",
                "E2 振動（dB）",
                "E3 振動（dB）",
                "判定（規格 56.0〜68.0）",
                "確認",
            ],
            widths=["22%", "13%", "13%", "13%", "21%", "18%"],
            cls="grid",
        ),
        p(
            f"2026-11-03 に {lot} を組んだ最初の3台を、完成検査の振動レベルで確かめた。3台とも規格の中だった。",
            "note",
        ),
        sec("4. 完了の判定"),
        kv(
            [
                ("判定", checks(["完了", "延長", "保留"], "保留")),
                (
                    "追記（11-05）",
                    f"完成検査の振動レベルのばらつきが増えた（DR-2026-112）。{lot} の使用を止めた。完了の判定は DR-2026-112 の D6 のあとに行う。",
                ),
                ("関連する文書", "DR-2026-112（不具合報告書）、QS-103（完成検査 検査規格書）"),
            ],
            per_row=1,
            label_w="13%",
        ),
    ]
    return Doc(
        "4M-2026-031",
        1,
        "change",
        "l03-bearing-lot",
        f"4M 変更連絡書 {lot_line} のベアリングのロット",
        "2026-11-02",
        "様式 F-MF-04（rev2）",
        "".join(body),
        refers=[lot, lot_line],
    )


def build_docs() -> list[Doc]:
    from factory_handson import docs_eng  # 工作図・QC工程表・工程 FMEA（付録の章）

    return _spec_docs() + _calibration_docs() + _defect_docs() + docs_eng.build()


# ---------------------------------------------------------------- HTML と PDF

_CSS = """
body { font-family: 'G', sans-serif; font-size: 8.6pt; line-height: 1.35; color: #000; margin: 0; }
p { margin: 2px 0; }
p.note { font-size: 7.4pt; margin: 1px 0; }
table { border-collapse: collapse; width: 100%; margin: 0 0 4px; table-layout: fixed; }
td, th { border: 0.6pt solid #000; padding: 2px 4px; vertical-align: middle; word-wrap: break-word; }
th { background: #d9d9d9; font-weight: bold; text-align: center; }
td.lb, .lbcol td:first-child { background: #f2f2f2; }
.c { text-align: center; } .r { text-align: right; } .sm { font-size: 7.6pt; } .muted { color: #777; }
td.hl { font-weight: bold; }
.dense td, .dense th { padding: 1px 3px; font-size: 7.4pt; white-space: nowrap; }
.sec { background: #ddebf7; font-weight: bold; border: 0.6pt solid #000; padding: 1px 5px; margin: 5px 0 2px; }
table.head { margin-bottom: 5px; } table.head > tbody > tr > td, table.head td.ttl, table.head td.ap { border: none; padding: 0; vertical-align: bottom; }
td.ttl .t1 { font-size: 16pt; font-weight: bold; letter-spacing: 0.15em; }
td.ttl .t2 { font-size: 10pt; margin-top: 2px; }
table.head td.ap { width: 60mm; }
table.appr { width: auto; margin: 0 0 0 auto; }
table.appr th { font-size: 7.4pt; padding: 1px; width: 19mm; }
table.appr td.seal { height: 15.5mm; text-align: center; padding: 0; }
.hist td { font-size: 7.6pt; padding: 0 4px; height: 7mm; }
.d8 td { font-size: 8.2pt; }
.form td { height: 9mm; }
.hand { font-family: 'H', cursive; color: #1d2b64; font-size: 11.5pt; }
td.memo { height: 12mm; }
.dense-wrap td, .dense-wrap th { padding: 1px 3px; font-size: 7.2pt; }
.fmea td, .fmea th { padding: 1px 2px; font-size: 6.9pt; line-height: 1.25; }
.hist2 td { font-size: 7.4pt; padding: 0 4px; }
td.apH { background: #f4b6b6; font-weight: bold; } td.apM { background: #fde9a9; } td.apL { background: #d5ecd4; }
"""


def render_html(d: Doc, font_dir: pathlib.Path | None = None) -> str:
    if d.sheet:
        return (
            f"<!DOCTYPE html><html lang='ja'><head><meta charset='utf-8'><title>{_e(d.title)}</title>"
            f"<style>{_font_css(font_dir)}@page {{ size: {d.sheet} landscape; margin: 0 }} body {{ margin: 0 }}"
            f" svg {{ display: block }}</style></head><body>{d.body}</body></html>"
        )
    size = "A4 landscape" if d.landscape else "A4"
    margin_box = "font-family:'G';font-size:7pt;color:#333"
    page = (
        f"@page {{ size: {size}; margin: 11mm 11mm 10mm 11mm;"
        f" @top-left {{ content: '{d.doc_no}  rev{d.rev}'; {margin_box} }}"
        f" @top-right {{ content: '社外秘'; font-family:'G'; font-weight:bold; font-size:8pt; color:#c00000 }}"
        f" @bottom-left {{ content: '{d.form}'; {margin_box} }}"
        f" @bottom-center {{ content: counter(page) ' / ' counter(pages); {margin_box} }}"
        f" @bottom-right {{ content: '{NOTICE}'; font-family:'G'; font-size:6pt; color:#666 }} }}"
    )
    return (
        f"<!DOCTYPE html><html lang='ja'><head><meta charset='utf-8'><title>{_e(d.title)}</title>"
        f"<style>{_font_css(font_dir)}{page}{_CSS}</style></head><body>{d.body}</body></html>"
    )


def _scan_effect(png: bytes, seed: int):
    """白い紙に印刷して手で記入し、スキャンした見た目にする（紙の色、影、少しの傾き、かすれ、ざらつき）。"""
    from PIL import Image, ImageFilter

    rng = np.random.default_rng(seed)
    im = np.asarray(Image.open(io.BytesIO(png)).convert("RGB")).astype(np.float32)
    h, w, _ = im.shape
    # かすれ：低い周波数の模様で、インクを少し薄くする
    low = rng.random((h // 40 + 2, w // 40 + 2)).astype(np.float32)
    mask = (
        np.asarray(
            Image.fromarray((low * 255).astype(np.uint8)).resize((w, h), Image.BICUBIC), dtype=np.float32
        )
        / 255
    )
    ink = 255 - im
    im = 255 - ink * (0.72 + 0.28 * mask[:, :, None])
    # 紙の色と、とじ側（左）と下の影
    paper = np.array([246, 243, 234], dtype=np.float32)
    im = im / 255 * paper
    x = np.linspace(0, 1, w, dtype=np.float32)
    y = np.linspace(0, 1, h, dtype=np.float32)
    shade = 1 - 0.16 * np.exp(-x / 0.035)[None, :] - 0.05 * (y[:, None] ** 3)
    im *= shade[:, :, None]
    # ざらつきと、小さな点のごみ
    im += rng.normal(0, 5.0, (h, w, 1)).astype(np.float32)
    for _ in range(40):
        cy, cx, r = rng.integers(0, h), rng.integers(0, w), rng.integers(1, 3)
        im[max(cy - r, 0) : cy + r, max(cx - r, 0) : cx + r] *= 0.55
    out = Image.fromarray(np.clip(im, 0, 255).astype(np.uint8))
    out = out.filter(ImageFilter.GaussianBlur(0.55))
    out = out.rotate(-0.8, resample=Image.BICUBIC, expand=False, fillcolor=(232, 229, 220))
    return out


def write_docs(
    out: str | pathlib.Path,
    html_dir: str | pathlib.Path = "build/docs_html",
    font_dir: str | pathlib.Path = "build/fonts",
) -> list[str]:
    """out（docs/pdf）の下に <種類>/<名前>.pdf を書き、書いたファイルの一覧を返す。"""
    import plutoprint  # docs の extra で入る

    out, html_dir = pathlib.Path(out), pathlib.Path(html_dir)
    fonts = fetch_fonts(font_dir)
    written = []
    for i, d in enumerate(build_docs()):
        src = html_dir / d.doc_type / f"{d.file_stem}.html"
        src.parent.mkdir(parents=True, exist_ok=True)
        src.write_text(render_html(d, fonts), encoding="utf-8")
        dst = out / d.path
        dst.parent.mkdir(parents=True, exist_ok=True)
        book = plutoprint.Book(plutoprint.PAGE_SIZE_A4)
        book.load_url(src.resolve().as_uri())
        book.set_metadata(plutoprint.PDF_METADATA_TITLE, d.title)
        if not d.scan:
            book.write_to_pdf(str(dst))
        else:
            dpi, pages = 150, []
            for k in range(book.get_page_count()):
                ps = book.get_page_size_at(k)
                canvas = plutoprint.ImageCanvas(int(ps.width * dpi / 72), int(ps.height * dpi / 72))
                canvas.clear_surface(1, 1, 1, 1)
                canvas.scale(dpi / 96, dpi / 96)  # render_page は CSS の px（96 dpi）で描く
                book.render_page(canvas, k)
                buf = io.BytesIO()
                canvas.write_to_png_stream(buf)
                pages.append(_scan_effect(buf.getvalue(), seed=1104 + i * 10 + k))
            pages[0].save(
                dst, "PDF", resolution=dpi, save_all=True, append_images=pages[1:], quality=72, title=d.title
            )
        written.append(d.path)
    return written
