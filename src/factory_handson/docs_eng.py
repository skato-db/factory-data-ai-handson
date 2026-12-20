"""付録の章で読む技術の文書：工作図（2枚）、QC工程表、工程 FMEA。すべて教材用の架空の文書。

- 番号は docs.py と同じ：図面番号（docs.DRAWING）、工程番号（docs.PROCESS_NO）、
  特殊特性の記号と測定器の管理番号（docs.INSTR）、校正の台帳（CAL-2026-11）。
- 文書をまたぐ仕掛け：組立図 DW-DU-1000 改D と検査規格書 QS-102 rev2 は「隙間」の上限が 0.340 mm。
  QC工程表 QC-DU-01 rev3 は改C のまま 0.350 mm で、検査項目マスタと同じ（どちらも ECN-2026-027 を反映していない）。
  FMEA PF-DU-01 には「QC工程表とマスタに反映する」処置が未完了で残っている。
- 図面は JIS B 0001:2019 に倣う（表題欄は右下、第三角法、線の太さは細線・太線・極太線＝1:2:4）。
  FreeCAD は使わず、SVG を HTML に埋めて plutoprint で PDF にする。
"""

from __future__ import annotations

import html

from factory_handson import docs, synth
from factory_handson.docs import Doc, Raw, cell, head, kv, p, table

_e = html.escape

# ---------------------------------------------------------------- 番号

ECN = "ECN-2026-027"
ASSY_DWG, ASSY_REV = "DW-DU-1000", "D"
SPACER_DWG, SPACER_REV = "DW-DU-1040", "B"
QC_NO, QC_REV = "QC-DU-01", 3
FMEA_NO, FMEA_REV = "PF-DU-01", 4
#: QC工程表が引いている組立図の改訂（ECN-2026-027 の前のまま）
QC_DRAWING_REV = "C"
GAP_OLD, GAP_NEW = "0.350", "0.340"
#: 組立図の部品欄 (品番, 品名, 部品番号, 材質, 個数)
PARTS = [
    ("1", "ハウジング", "DW-DU-1010 改C", "ADC12", "1"),
    ("2", "出力軸", "DW-DU-1020 改B", "S45C", "1"),
    ("3", "ベアリング", "BR-2040（購入品、仕入れ先 S-07）", "―", "1"),
    ("4", "スペーサ", f"{SPACER_DWG} 改{SPACER_REV}", "S45C", "1"),
    ("5", "カバー", "DW-DU-1050 改A", "ADC12", "1"),
    ("6", "ボルト M6×20", "購入品", "SCM435", "6"),
]

# ---------------------------------------------------------------- 図面（SVG、単位 mm。A3 横 420×297）

W_THIN, W_THICK, W_EXTRA = 0.175, 0.35, 0.7  # 細線・太線・極太線（1:2:4）
RED = "#cf2a27"


def _ln(x1, y1, x2, y2, w=W_THICK, dash: str | None = None) -> str:
    d = f" stroke-dasharray='{dash}'" if dash else ""
    return (
        f"<line x1='{x1:.2f}' y1='{y1:.2f}' x2='{x2:.2f}' y2='{y2:.2f}' stroke='#000' stroke-width='{w}'{d}/>"
    )


def _rect(x, y, w, h, sw=W_THICK, fill="none") -> str:
    return f"<rect x='{x}' y='{y}' width='{w}' height='{h}' fill='{fill}' stroke='#000' stroke-width='{sw}'/>"


def _tx(x, y, s, size=3.2, anchor="start", weight="normal", color="#000", font="G") -> str:
    return (
        f"<text x='{x:.2f}' y='{y:.2f}' font-family='{font}' font-size='{size}' font-weight='{weight}' "
        f"fill='{color}' text-anchor='{anchor}'>{_e(s)}</text>"
    )


def _center(x1, y1, x2, y2) -> str:
    return _ln(x1, y1, x2, y2, W_THIN, "8 1.2 1 1.2")  # 一点鎖線（細線）


def _hatch(x0, y0, x1, y1, step=2.0, flip=False) -> str:
    """長方形の中に 45° のハッチング（細線）を引く。"""
    out = []
    w, h = x1 - x0, y1 - y0
    c = -h
    while c < w:
        # 直線 x = x0 + c + t, y = y1 - t（flip なら y = y0 + t）
        t0, t1 = max(0, -c), min(h, w - c)
        if t1 > t0:
            ya, yb = (y0 + t0, y0 + t1) if flip else (y1 - t0, y1 - t1)
            out.append(_ln(x0 + c + t0, ya, x0 + c + t1, yb, W_THIN))
        c += step
    return "".join(out)


def _arrow(x, y, dx, dy, size=2.2) -> str:
    """(x, y) を先にした塗りつぶしの矢印。dx, dy は向き（単位ベクトル）。"""
    px, py = -dy, dx
    a = (x - dx * size + px * size * 0.3, y - dy * size + py * size * 0.3)
    b = (x - dx * size - px * size * 0.3, y - dy * size - py * size * 0.3)
    return f"<polygon points='{x:.2f},{y:.2f} {a[0]:.2f},{a[1]:.2f} {b[0]:.2f},{b[1]:.2f}' fill='#000'/>"


def _dim_h(x1, x2, y, ext_from: float, label: str, size=3.2) -> str:
    """水平の寸法（寸法補助線は ext_from の y から）。"""
    out = [_ln(x1, ext_from, x1, y - 1.5 if y < ext_from else y + 1.5, W_THIN)]
    out.append(_ln(x2, ext_from, x2, y - 1.5 if y < ext_from else y + 1.5, W_THIN))
    out += [_ln(x1, y, x2, y, W_THIN), _arrow(x1, y, -1, 0), _arrow(x2, y, 1, 0)]
    out.append(_tx((x1 + x2) / 2, y - 1.2, label, size, "middle"))
    return "".join(out)


def _dim_v(x, y1, y2, ext_from: float, label: str, size=3.2) -> str:
    out = [_ln(ext_from, y1, x - 1.5, y1, W_THIN), _ln(ext_from, y2, x - 1.5, y2, W_THIN)]
    out += [_ln(x, y1, x, y2, W_THIN), _arrow(x, y1, 0, -1), _arrow(x, y2, 0, 1)]
    my = (y1 + y2) / 2
    out.append(
        f"<text x='{x - 1.2:.2f}' y='{my:.2f}' font-family='G' font-size='{size}' text-anchor='middle' "
        f"transform='rotate(-90 {x - 1.2:.2f} {my:.2f})'>{_e(label)}</text>"
    )
    return "".join(out)


def _balloon(x, y, n, tx, ty) -> str:
    return (
        _ln(tx, ty, x, y, W_THIN)
        + f"<circle cx='{tx:.2f}' cy='{ty:.2f}' r='0.7' fill='#000'/>"
        + f"<circle cx='{x}' cy='{y}' r='4' fill='#fff' stroke='#000' stroke-width='{W_THIN}'/>"
        + _tx(x, y + 1.2, n, 3.4, "middle")
    )


def _stamp(x, y, role: str, date: str) -> str:
    dept, name = docs.PEOPLE[role]
    r = 6.0
    t = f"<g transform='rotate(-6 {x} {y})' opacity='0.88'>"
    t += f"<circle cx='{x}' cy='{y}' r='{r}' fill='none' stroke='{RED}' stroke-width='0.5'/>"
    t += f"<line x1='{x - r + 0.6}' y1='{y - 1.6}' x2='{x + r - 0.6}' y2='{y - 1.6}' stroke='{RED}' stroke-width='0.3'/>"
    t += f"<line x1='{x - r + 0.6}' y1='{y + 1.6}' x2='{x + r - 0.6}' y2='{y + 1.6}' stroke='{RED}' stroke-width='0.3'/>"
    t += _tx(x, y - 2.4, dept, 2.0, "middle", color=RED, font="M")
    t += _tx(x, y + 0.8, date[2:].replace("-", "."), 1.9, "middle", color=RED)
    t += _tx(x, y + 4.4, name, 2.4, "middle", color=RED, font="M")
    return t + "</g>"


def _third_angle(x, y) -> str:
    """第三角法の記号（左に側面の円、右に正面の台形）。"""
    return (
        f"<circle cx='{x}' cy='{y}' r='3' fill='none' stroke='#000' stroke-width='{W_THIN}'/>"
        f"<circle cx='{x}' cy='{y}' r='1.5' fill='none' stroke='#000' stroke-width='{W_THIN}'/>"
        f"<polygon points='{x + 6},{y - 1.5} {x + 12},{y - 3} {x + 12},{y + 3} {x + 6},{y + 1.5}' fill='none' "
        f"stroke='#000' stroke-width='{W_THIN}'/>"
    )


def _sheet(
    no: str, rev: str, name: str, material: str, scale: str, revs: list[tuple[str, str, str]], body: str
) -> str:
    """A3 横の図面の枠・表題欄（右下）・改訂欄（右上）。"""
    o = [_rect(10, 10, 400, 277, W_EXTRA)]  # 輪郭線（極太線）
    for x in range(10, 411, 50):  # 中心マーク代わりの区域の目盛り
        o.append(_ln(x, 10, x, 6, W_THIN))
    # 表題欄 x 250〜410、y 237〜287
    x0, y0 = 250, 237
    o.append(_rect(x0, y0, 160, 50, W_THICK))
    for y in (247, 257, 267, 277):
        o.append(_ln(x0, y, 410, y, W_THIN))
    for x in (270, 330, 350):
        o.append(_ln(x, 247, x, 287, W_THIN))
    o.append(_tx(x0 + 2, y0 + 7, name, 5, weight="bold"))
    o.append(_tx(408, y0 + 7, "社外秘", 3.4, "end", "bold", "#c00000"))
    cells = [
        (257, "図面番号", f"{no}", "改訂", f"改{rev}"),
        (267, "材質", material, "尺度", scale),
        (277, "普通公差", "JIS B 0405-m", "投影法", ""),
        (287, "単位", "mm", "様式", "F-EN-02（rev1）"),
    ]
    for y, l1, v1, l2, v2 in cells:
        o += [
            _tx(x0 + 2, y - 3.3, l1, 2.6),
            _tx(272, y - 3.0, v1, 3.6),
            _tx(332, y - 3.3, l2, 2.6),
            _tx(352, y - 3.0, v2, 3.6),
        ]
    o.append(_third_angle(356, 272))
    # 承認の欄（表題欄の左）
    o.append(_rect(196, 237, 54, 50, W_THICK))
    for i, (lab, role, day) in enumerate(
        [("承認", "qa_mgr", revs[-1][1]), ("検図", "eng", revs[-1][1]), ("作成", "eng", revs[-1][1])]
    ):
        x = 196 + i * 18
        o += [_ln(x, 237, x, 287, W_THIN), _tx(x + 9, 242, lab, 2.6, "middle")]
        if lab == "作成":
            o.append(_tx(x + 9, 258, docs.PEOPLE["eng"][1], 4.5, "middle", font="M"))
            o.append(_tx(x + 9, 266, revs[-1][1], 2.2, "middle"))
        else:
            o.append(_stamp(x + 9, 260, role, day))
    o.append(_ln(196, 244, 250, 244, W_THIN))
    # 改訂欄（右上）
    ry = 14
    o.append(_rect(270, ry, 136, 6 + 6 * len(revs), W_THICK))
    o += [
        _tx(272, ry + 4.3, "記号", 2.6),
        _tx(284, ry + 4.3, "日付", 2.6),
        _tx(306, ry + 4.3, "改訂の内容", 2.6),
        _tx(404, ry + 4.3, "承認", 2.6, "end"),
    ]
    for i, (r, d, t) in enumerate(revs):
        y = ry + 6 + 6 * i
        o += [
            _ln(270, y, 406, y, W_THIN),
            _tx(273, y + 4.3, f"改{r}", 2.8),
            _tx(284, y + 4.3, d, 2.6),
            _tx(306, y + 4.3, t, 2.4),
        ]
        o.append(_tx(404, y + 4.3, docs.PEOPLE["qa_mgr"][1], 2.6, "end", font="M", color=RED))
    o.append(_tx(14, 284, docs.NOTICE, 2.4, color="#555"))
    return (
        "<svg xmlns='http://www.w3.org/2000/svg' width='420mm' height='297mm' viewBox='0 0 420 297'>"
        + "".join(o)
        + body
        + "</svg>"
    )


def _gdt(x, y, sym: str, tol: str, datum: str | None = None) -> str:
    """幾何公差の記入枠（記号は線で描く）。sym は 'parallel' か 'flat'。"""
    w1, w2, w3, h = 7, 14, 7 if datum else 0, 6
    o = [_rect(x, y, w1 + w2 + w3, h, W_THIN), _ln(x + w1, y, x + w1, y + h, W_THIN)]
    if datum:
        o.append(_ln(x + w1 + w2, y, x + w1 + w2, y + h, W_THIN))
        o.append(_tx(x + w1 + w2 + w3 / 2, y + 4.4, datum, 3.4, "middle"))
    if sym == "parallel":
        o += [
            _ln(x + 2.2, y + 4.8, x + 3.8, y + 1.2, W_THIN),
            _ln(x + 3.4, y + 4.8, x + 5.0, y + 1.2, W_THIN),
        ]
    else:  # flat（平面度：平行四辺形）
        o.append(
            f"<polygon points='{x + 1.4},{y + 4.4} {x + 2.8},{y + 1.6} {x + 5.8},{y + 1.6} {x + 4.4},{y + 4.4}' "
            f"fill='none' stroke='#000' stroke-width='{W_THIN}'/>"
        )
    o.append(_tx(x + w1 + w2 / 2, y + 4.4, tol, 3.4, "middle"))
    return "".join(o)


def _roughness(x, y, label: str) -> str:
    return (
        _ln(x - 2, y - 3, x, y, W_THIN)
        + _ln(x, y, x + 4, y - 7, W_THIN)
        + _ln(x + 4, y - 7, x + 12, y - 7, W_THIN)
        + _tx(x + 5, y - 8, label, 2.8)
    )


def assembly_svg() -> str:
    """組立図 DW-DU-1000 改D（出力軸まわりの断面。尺度 1:1、隙間は誇張して示す）。"""
    lim = {r[0]: r for r in docs.spec_limits()["asm"]}
    gap = lim["隙間"]
    cy = 130  # 軸の中心
    o = [_center(30, cy, 245, cy)]
    # 出力軸（断面にしない）
    o += [
        _rect(40, cy - 12, 200, 24),
        _ln(232, cy - 12, 236, cy - 8, W_THICK),
        _ln(232, cy + 12, 236, cy + 8, W_THICK),
    ]
    # ハウジング（上下の断面。ベアリングの座の段つき）
    for top in (True, False):
        s = -1 if top else 1
        y_out, y_bore, y_seat = cy + s * 60, cy + s * 14, cy + s * 26
        ya, yb = sorted((y_out, y_bore))
        o += [_rect(60, ya, 60, yb - ya), _hatch(60, ya, 120, yb)]
        ya2, yb2 = sorted((y_out, y_seat))
        o += [_rect(120, ya2, 30, yb2 - ya2), _hatch(120, ya2, 150, yb2)]
        # ベアリング（外輪・内輪・玉）
        yo, yi = sorted((cy + s * 26, cy + s * 12))
        o += [_rect(125, yo, 20, yi - yo), _ln(125, (yo + yi) / 2, 145, (yo + yi) / 2, W_THIN)]
        o.append(
            f"<circle cx='135' cy='{(yo + yi) / 2}' r='4.2' fill='#fff' stroke='#000' stroke-width='{W_THICK}'/>"
        )
        # スペーサ（厚さ 4。逆向きのハッチング）
        ys, ye = sorted((cy + s * 24, cy + s * 12))
        o += [_rect(145, ys, 4, ye - ys), _hatch(145, ys, 149, ye, 1.2, flip=True)]
        # カバー（隙間を誇張して 3 mm あける）
        yc0, yc1 = sorted((cy + s * 60, cy + s * 13))
        o += [_rect(152, yc0, 22, yc1 - yc0), _hatch(152, yc0, 174, yc1, 2.0, flip=True)]
        # ボルト（中心線と六角の頭）
        yb_ = cy + s * 48
        o += [_center(150, yb_, 182, yb_), _rect(174, yb_ - 4, 6, 8)]
    # 隙間の寸法（スペーサとカバーの間）
    o.append(_dim_h(149, 152, 64, 106, ""))
    o.append(_ln(150.5, 64, 168, 50, W_THIN) + _ln(168, 50, 232, 50, W_THIN))
    o.append(_tx(169, 48.5, f"軸方向の隙間 {gap[2]}〜{gap[3]} ◇（改{ASSY_REV}）", 3.6, weight="bold"))
    o.append(_tx(169, 54.5, "※ 隙間は誇張して示す", 2.6, color="#333"))
    # 締付トルクの指示
    tq = lim["締付トルク"]
    o.append(_ln(177, cy + 48, 182, cy + 84, W_THIN) + _ln(182, cy + 84, 245, cy + 84, W_THIN))
    o.append(_tx(183, cy + 82.5, f"6 か所 締付トルク {tq[2]}〜{tq[3]} N·m ◇", 3.2))
    # 部品の番号
    o += [
        _balloon(80, 55, "1", 85, 80),
        _balloon(60, 160, "2", 70, 138),
        _balloon(118, 200, "3", 133, 150),
        _balloon(148, 205, "4", 147, 150),
        _balloon(200, 75, "5", 168, 85),
        _balloon(205, 192, "6", 180, 180),
    ]
    # 注記
    notes = [
        "注記",
        f"1. 軸方向の隙間は {gap[2]}〜{gap[3]} mm（◇ 重要特性）。組立検査 A1・A2（{docs.PROCESS_NO['A1']}・{docs.PROCESS_NO['A2']}）で全数を測る（QS-102）。",
        f"2. 隙間はスペーサ（品番 4、{SPACER_DWG} 改{SPACER_REV}）の厚さで決まる。",
        "3. ベアリング（品番 3）は購入品。ロットを変えるときは 4M 変更連絡書で知らせる。",
        "4. ◇ の特性は QC工程表と工程 FMEA で管理する。",
    ]
    for i, n in enumerate(notes):
        o.append(_tx(20, 222 + i * 5.2, n, 3.0 if i else 3.4, weight="bold" if i == 0 else "normal"))
    # 部品欄（表題欄の上）
    py = 190
    o.append(_rect(250, py, 160, 7 + 6 * len(PARTS), W_THICK))
    cols = [(252, "品番"), (264, "品名"), (292, "部品番号"), (365, "材質"), (408, "個数")]
    for x, t in cols:
        o.append(_tx(x, py + 4.8, t, 2.8, "end" if t == "個数" else "start", "bold"))
    for i, row in enumerate(PARTS):
        y = py + 7 + 6 * i
        o.append(_ln(250, y, 410, y, W_THIN))
        for (x, t), v in zip(cols, row, strict=True):
            o.append(_tx(x, y + 4.4, v, 2.8, "end" if t == "個数" else "start"))
    o.append(_ln(250, 237 - 0.01, 410, 237 - 0.01, W_THICK))
    revs = [
        ("A", "2024-02-05", "初版"),
        ("B", "2024-09-12", "ボルトを M5 から M6 に変えた"),
        ("C", "2025-06-10", "スペーサの部品番号を DW-DU-1040 にした"),
        ("D", "2026-10-01", f"軸方向の隙間の上限 {GAP_OLD}→{GAP_NEW}（{ECN}）。スペーサ 改B"),
    ]
    return _sheet(
        ASSY_DWG,
        ASSY_REV,
        "駆動ユニット 組立図（出力軸まわり）",
        "―（部品欄による）",
        "1:1",
        revs,
        "".join(o),
    )


def spacer_svg() -> str:
    """部品図 DW-DU-1040 改B スペーサ（尺度 2:1）。"""
    k = 2.0  # 尺度 2:1
    cx, cy = 110, 140
    ro, ri = 26 * k, 15 * k
    o = [
        _center(cx - ro - 8, cy, cx + ro + 8, cy),
        _center(cx, cy - ro - 8, cx, cy + ro + 8),
        f"<circle cx='{cx}' cy='{cy}' r='{ro}' fill='none' stroke='#000' stroke-width='{W_THICK}'/>",
        f"<circle cx='{cx}' cy='{cy}' r='{ri}' fill='none' stroke='#000' stroke-width='{W_THICK}'/>",
        f"<circle cx='{cx}' cy='{cy}' r='{ri + 0.6}' fill='none' stroke='#000' stroke-width='{W_THIN}'/>",
    ]
    # 正面図の直径（引出し線で）
    o.append(_ln(cx + ro * 0.707, cy - ro * 0.707, cx + ro * 0.707 + 18, cy - ro * 0.707 - 14, W_THIN))
    o.append(_arrow(cx + ro * 0.707, cy - ro * 0.707, -0.62, 0.78))
    o.append(_tx(cx + ro * 0.707 + 18, cy - ro * 0.707 - 15, "⌀52.0 ±0.1", 3.6))
    o.append(_ln(cx - ri * 0.707, cy + ri * 0.707, cx - ri * 0.707 - 40, cy + ri * 0.707 + 36, W_THIN))
    o.append(_arrow(cx - ri * 0.707, cy + ri * 0.707, 0.74, -0.67))
    o.append(_tx(cx - ri * 0.707 - 40, cy + ri * 0.707 + 39, "⌀30.0 +0.1 / 0", 3.6))
    o.append(_tx(cx, cy + ro + 30, "正面図", 3.4, "middle"))
    # 右側面図（断面 A-A）。厚さ 4 mm → 8 mm
    x0, t = 205, 4 * k
    o += [_rect(x0, cy - ro, t, ro - ri), _hatch(x0, cy - ro, x0 + t, cy - ri, 1.6)]
    o += [_rect(x0, cy + ri, t, ro - ri), _hatch(x0, cy + ri, x0 + t, cy + ro, 1.6)]
    o += [
        _ln(x0, cy - ri, x0 + t, cy - ri),
        _ln(x0, cy + ri, x0 + t, cy + ri),
        _center(x0 - 8, cy, x0 + t + 8, cy),
    ]
    o.append(_tx(x0 + t / 2, cy - ro - 14, "断面 A-A", 3.4, "middle"))
    # 厚さの寸法（重要特性）
    o.append(_dim_h(x0, x0 + t, cy - ro - 7, cy - ro, ""))
    o.append(_ln(x0 + t, cy - ro - 7, x0 + t + 22, cy - ro - 7, W_THIN))
    o.append(_tx(x0 + t + 2, cy - ro - 8.5, "4.000 ±0.010 ◇", 3.8, weight="bold"))
    # 外径・内径の寸法（側面図の左）
    o.append(_dim_v(x0 - 16, cy - ro, cy + ro, x0, "⌀52.0"))
    o.append(_dim_v(x0 - 8, cy - ri, cy + ri, x0, "⌀30.0"))
    # 幾何公差（平行度：B 面をデータム A に対して。平面度：A 面）
    yd = cy + ro + 9  # データム A：左の面（x0）の延長線に付ける
    o.append(_ln(x0, cy + ro + 1, x0, cy + ro + 14, W_THIN))
    o.append(f"<polygon points='{x0},{yd - 2} {x0},{yd + 2} {x0 - 3},{yd}' fill='#000'/>")
    o.append(
        _ln(x0 - 3, yd, x0 - 8, yd, W_THIN)
        + _rect(x0 - 14, yd - 3, 6, 6, W_THIN)
        + _tx(x0 - 11, yd + 1.3, "A", 3.6, "middle")
    )
    o.append(
        _ln(x0 + t, cy + ro, x0 + t, cy + ro + 10, W_THIN)
        + _ln(x0 + t, cy + ro + 10, x0 + t + 14, cy + ro + 10, W_THIN)
    )
    o.append(_gdt(x0 + t + 14, cy + ro + 7, "parallel", "0.005", "A"))
    o.append(_gdt(x0 + t + 14, cy + ro + 15, "flat", "0.003"))
    o.append(_roughness(x0 + t + 2, cy - ri - 4, "Ra 0.8"))
    o.append(
        _ln(cx - 6, cy - ro - 22, cx - 6, cy - ro - 16, W_THICK)
        + _ln(cx - 6, cy + ro + 16, cx - 6, cy + ro + 22, W_THICK)
    )
    o.append(_tx(cx - 9, cy - ro - 17, "A", 3.6) + _tx(cx - 9, cy + ro + 21, "A", 3.6))
    notes = [
        "注記",
        "1. 指示のない角の面取りは C0.3。",
        "2. 焼入れ焼戻し 40〜45 HRC。",
        f"3. 厚さ（◇ 重要特性）は組立図 {ASSY_DWG} 改{ASSY_REV} の軸方向の隙間 0.250〜{GAP_NEW} mm を決める。",
        "4. 受入では1ロット5個の厚さを測る（マイクロメーター MC-RCV-02）。",
    ]
    for i, n in enumerate(notes):
        o.append(_tx(20, 230 + i * 5.2, n, 3.0 if i else 3.4, weight="bold" if i == 0 else "normal"))
    revs = [
        ("A", "2025-06-10", "初版（厚さ 4.000 ±0.020）"),
        ("B", "2026-10-01", f"厚さの公差 ±0.020→±0.010（{ECN}、組立図 改{ASSY_REV}）"),
    ]
    return _sheet(SPACER_DWG, SPACER_REV, "スペーサ", "S45C", "2:1", revs, "".join(o))


# ---------------------------------------------------------------- QC工程表

#: 検査の種類 → (工程の名前, 設備)
_PROC_LABEL = {"sub": "サブユニット検査", "asm": "組立検査", "eol": "完成検査", "out": "出荷検査"}


def _master_limits() -> dict[tuple[str, str], tuple[str, str]]:
    """検査項目マスタの上下限（番号を除いた項目名ごと）。QC工程表はマスタと同じ値（改C のまま）。"""
    m = synth.master_frame(synth.Config())
    m = m.assign(base=m["item_name"].str.replace(r"\d+$", "", regex=True)).drop_duplicates(
        ["inspection_type", "base"]
    )
    return {(r.inspection_type, r.base): (r.lower_limit, r.upper_limit) for r in m.itertuples()}


def control_rows() -> list[dict]:
    """QC工程表の行。op は工程番号、sc は特殊特性の記号、inst は測定器の管理番号（の決まり）。"""
    lim = _master_limits()
    rows = [
        dict(
            op="OP00",
            name="受入検査",
            equip="受入検査台",
            product="ベアリング BR-2040 の寸法（内径・外径・幅）",
            process="",
            sc="◇",
            spec="仕入れ先の図面と成績書による",
            inst="MC-RCV-01（マイクロメーター）",
            freq="1ロット5個",
            record="受入の記録",
            react="ロットを保留し、購買課に連絡。ロットを変えるときは 4M 変更連絡書で初品3台を確かめる",
        ),
        dict(
            op="OP00",
            name="受入検査",
            equip="受入検査台",
            product="スペーサの厚さ",
            process="",
            sc="◇",
            spec="4.000 ±0.020 mm",
            inst="MC-RCV-02（マイクロメーター）",
            freq="1ロット5個",
            record="受入の記録",
            react="ロットを保留し、購買課に連絡",
        ),
    ]
    for pc, proc in synth.PROCS.items():
        sts = proc.stations
        ops = docs.PROCESS_NO[sts[0]] + ("" if len(sts) == 1 else f"〜{docs.PROCESS_NO[sts[-1]]}")
        for no, (name, unit, *_r) in enumerate(docs.spec_limits()[pc]):
            sc, sym, inst, _m = docs.INSTR[name]
            lo, hi = lim[(pc, name)]
            rows.append(
                dict(
                    op=ops,
                    name=f"{_PROC_LABEL[pc]}（{'・'.join(sts)}）",
                    equip=f"テスタ {sts[0][0]}□-L□□-T1/T2",
                    product=f"{name}（{sts[0]}-{no:03d} ほか）",
                    process="",
                    sc=sc,
                    spec=f"{lo}〜{hi} {unit}",
                    inst=f"{sym}-L□□-{sts[0][0]}□-n",
                    freq="全数",
                    record="検査システム（自動）",
                    react="再検査（最大2回）。NG なら隔離し職長に連絡",
                )
            )
        if pc == "eol":
            rows += [
                dict(
                    op=ops,
                    name="完成検査（E1・E2・E3）",
                    equip="テスタ E□-L□□-T1/T2",
                    product="",
                    process="トルク検出器の温度補償",
                    sc="",
                    spec="ON（QS-103）",
                    inst="ET-L□□-E□-n（設定の画面）",
                    freq="始業時",
                    record="始業点検表",
                    react="OFF なら生産を止めて ON に戻し、その間の製品を再検査",
                ),
                dict(
                    op=docs.PROCESS_NO["E3"],
                    name="完成検査（E3）",
                    equip="テスタ E3-L□□-T1/T2",
                    product="",
                    process="絶縁抵抗の印加電圧",
                    sc="◆",
                    spec="DC 500 V（QS-103）",
                    inst="ET-L□□-E3-n（設定の画面）",
                    freq="始業時",
                    record="始業点検表",
                    react="違えば生産を止めて直し、その間の製品を再検査",
                ),
                dict(
                    op=ops,
                    name="完成検査（E1・E2・E3）",
                    equip="テスタ E□-L□□-T1/T2",
                    product="",
                    process="テスタの校正",
                    sc="",
                    spec="6 か月ごと、各校正点で ±1 %",
                    inst="STD-TQ-01・STD-IR-01（標準器）",
                    freq="6 か月ごと",
                    record="校正の台帳 CAL-2026-11",
                    react="不合格なら使用を止め、前回の校正からの製品を評価",
                ),
            ]
    return rows


def _control_doc() -> Doc:
    rows = control_rows()
    body = [
        head(
            "Q C 工 程 表",
            "駆動ユニット DU シリーズ 組立・検査（量産）",
            [("承認", "qa_mgr", "2026-09-01"), ("確認", "eng", "2026-09-01"), ("作成", "qa", "2026-09-01")],
        ),
        kv(
            [
                ("管理番号", QC_NO),
                ("版", f"rev{QC_REV}"),
                ("制定日", "2025-04-01"),
                ("改訂日", "2026-09-01"),
                ("品名", ("駆動ユニット DU シリーズ（全機種・全品目）", 2)),
                ("図面番号", (f"{ASSY_DWG} 改{QC_DRAWING_REV}（駆動ユニット組立図）", 2)),
                ("段階", "量産"),
                ("ライン", "全ライン"),
                ("関連文書", (f"QS-101〜104、{FMEA_NO}（工程 FMEA）、CAL-2026-11", 2)),
            ],
            per_row=4,
            label_w="7%",
        ),
        table(
            [
                [
                    cell(r["op"], "c sm"),
                    cell(r["name"], "sm"),
                    cell(r["equip"], "sm"),
                    cell(r["product"], "sm"),
                    cell(r["process"], "sm"),
                    cell(r["sc"], "c"),
                    cell(r["spec"], "sm"),
                    cell(r["inst"], "sm"),
                    cell(r["freq"], "c sm"),
                    cell(r["record"], "sm"),
                    cell(r["react"], "sm"),
                ]
                for r in rows
            ],
            head=[
                "工程 No.",
                "工程名",
                "設備・テスタ",
                "管理項目（製品特性）",
                "管理項目（工程特性）",
                "特殊特性",
                "規格",
                "測定器（管理番号）",
                "頻度・数",
                "記録",
                "異常時の処置",
            ],
            widths=["6%", "10%", "9%", "13%", "9%", "4%", "9%", "12%", "5%", "8%", "15%"],
            cls="grid dense-wrap",
        ),
        p(
            f"・特殊特性：{docs.SC_LEGEND}。管理番号の □□ はライン、□ は検査工程、n はテスタの台（1＝T1、2＝T2）。",
            "note",
        ),
        p(
            f"・改訂の履歴：rev1（2025-04-01）制定。rev2（2025-06-15）スペーサの受入検査を足した（{ASSY_DWG} 改C）。"
            "rev3（2026-09-01）完成検査に、温度補償と印加電圧の始業点検を足した。",
            "note",
        ),
    ]
    return Doc(
        QC_NO,
        QC_REV,
        "qc-plan",
        "control-plan",
        "QC工程表 駆動ユニット DU シリーズ",
        "2026-09-01",
        "様式 F-QA-03（rev2）",
        "".join(body),
        landscape=True,
        refers=["E2", "E3", "A1", "A2"],
    )


# ---------------------------------------------------------------- 工程 FMEA（AIAG-VDA に倣う。RPN ではなく AP）


def action_priority(s: int, o: int, d: int) -> str:
    """AIAG-VDA の工程 FMEA の処置の優先度（AP）。H／M／L。"""
    di = 0 if d >= 7 else 1 if d >= 5 else 2 if d >= 2 else 3  # D 7-10, 5-6, 2-4, 1
    if o == 1 or s == 1:
        return "L"
    if s >= 9:
        table_ = {8: "HHHH", 6: "HHHH", 4: "HHHM", 2: "HMLL"}
    elif s >= 7:
        table_ = {8: "HHHH", 6: "HHHM", 4: "HMMM", 2: "MMLL"}
    elif s >= 4:
        table_ = {8: "HHMM", 6: "MMML", 4: "MLLL", 2: "LLLL"}
    else:
        table_ = {8: "MMLL", 6: "LLLL", 4: "LLLL", 2: "LLLL"}
    band = 8 if o >= 8 else 6 if o >= 6 else 4 if o >= 4 else 2
    return table_[band][di]


#: FMEA の行。review は不具合報告書を受けて見直した行（DR の番号）
FMEA_ROWS = [
    dict(
        op="OP00",
        func="受入検査：ベアリング BR-2040 の品質を確かめる",
        sc="",
        mode="軌道面のうねりが大きいベアリングを受け入れる",
        effect="振動・異音（完成検査の振動レベルが高くばらつく。顧客の不満）",
        s=6,
        cause="仕入れ先の設備・工程の変更（4M）",
        prev="4M 変更連絡書で、初品3台の振動レベルを確かめる",
        o=6,
        det="完成検査の振動レベル（全数。ただし規格の中の分布の変化は見ない）",
        d=5,
        action="4M の初品の確認に、初日の分布（平均・標準偏差）を従来のロットと比べることを足す。受入で振動の抜取り検査を足す",
        owner="品質保証課 白砂／2026-11-30",
        after=(6, 3, 3),
        review="DR-2026-112",
    ),
    dict(
        op="OP20・OP30",
        func="組立：スペーサを入れ、軸方向の隙間を決める",
        sc="◇",
        mode="軸方向の隙間が大きい",
        effect="異音、ベアリングの早期摩耗",
        s=7,
        cause="スペーサの厚さのばらつき",
        prev=f"スペーサの厚さ 4.000 ±0.010（{SPACER_DWG} 改{SPACER_REV}）",
        o=3,
        det=f"変位計で全数（組立図 {ASSY_DWG} 改{ASSY_REV}：0.250〜{GAP_NEW} mm）",
        d=3,
        action=f"{ECN}（改{ASSY_REV}）の隙間の上限 {GAP_NEW} を、QC工程表 {QC_NO} と検査項目マスタに反映する（未完了）",
        owner="生産技術課 水城／2026-10-31",
        after=None,
        review="",
    ),
    dict(
        op="OP20・OP30",
        func="組立：ボルト6本を締める",
        sc="◇",
        mode="締付トルクが足りない",
        effect="ボルトの緩み、油漏れ",
        s=8,
        cause="ナットランナーの設定の誤り",
        prev="ナットランナーの設定をパスワードで固定",
        o=2,
        det="ナットランナーが全数のトルクを監視",
        d=2,
        action="（なし）",
        owner="",
        after=None,
        review="",
    ),
    dict(
        op="OP40〜OP60",
        func="完成検査：出力軸トルクを正しく測る",
        sc="◇",
        mode="テスタの測定値がずれる（校正のずれ）",
        effect="良品を NG にする（再検査・停止）。ずれの向きによっては NG を見逃す",
        s=7,
        cause="トルク検出器の経年変化",
        prev="6 か月ごとの校正（校正の台帳 CAL-2026-11）",
        o=3,
        det="始業時に基準の製品（マスターワーク）を流す",
        d=5,
        action="（なし）",
        owner="",
        after=None,
        review="",
    ),
    dict(
        op="OP40〜OP60",
        func="完成検査：出力軸トルクを正しく測る",
        sc="◇",
        mode="校正のあと、温度補償を ON に戻し忘れる",
        effect="測定値が少しずつずれる。良品を NG にする、または NG を見逃す",
        s=7,
        cause="校正の間は温度補償を切る決まりで、戻したかの確認を記入に頼っている",
        prev="作業記録票（様式 F-CAL-03）の確認の欄に、作業者と別の人が記入する",
        o=4,
        det="仕組みによる検出なし（日報の NG 率で気づく）",
        d=8,
        action="生産に戻す前に、テスタが温度補償の状態を表示して止める仕組みを検討する",
        owner="検査技術係 灯野／2026-12-15",
        after=None,
        review="",
    ),
    dict(
        op="OP60",
        func="完成検査 E3：絶縁抵抗を正しく測る",
        sc="◆",
        mode="印加電圧の設定が違い、絶縁抵抗を低く測る",
        effect="保安の項目の判定が誤る。良品を NG にする",
        s=9,
        cause="校正のあと、印加電圧の設定を戻さない",
        prev="QS-103 で DC 500 V と決めている",
        o=4,
        det="校正の台帳 CAL-2026-11 に印加電圧を記録（照合の決まりはない）",
        d=6,
        action="台帳の印加電圧と QS-103 を、月に1回照合する",
        owner="検査技術係 風見／2026-12-20",
        after=None,
        review="",
    ),
    dict(
        op="OP70",
        func="出荷検査：外観を画像で判定する",
        sc="",
        mode="塗装のむらを NG と判定しすぎる（小型の曲面の反射）",
        effect="再検査の手間、直行率の低下",
        s=4,
        cause="撮影の条件が全機種で同じ",
        prev="（なし）",
        o=7,
        det="再検査で目視",
        d=3,
        action="DU-120S の照明の角度を変える（試験中）",
        owner="品質保証課 遠矢／2026-11-10",
        after=(4, 3, 3),
        review="DR-2026-111",
    ),
]


def _fmea_doc() -> Doc:
    rows = []
    for i, r in enumerate(FMEA_ROWS, 1):
        ap = action_priority(r["s"], r["o"], r["d"])
        aft = r["after"]
        aft_cells = (
            [cell(v, "c") for v in aft] + [cell(action_priority(*aft), "c")] if aft else [cell("", "c")] * 4
        )
        mark = f"★ {r['review']} を受けて見直した" if r["review"] else ""
        rows.append(
            [
                cell(i, "c"),
                Raw(f"<td class='sm'>{_e(r['op'])}<br>{_e(r['func'])} {_e(r['sc'])}</td>"),
                cell(r["mode"], "sm"),
                cell(r["effect"], "sm"),
                cell(r["s"], "c"),
                cell(r["cause"], "sm"),
                cell(r["prev"], "sm"),
                cell(r["o"], "c"),
                cell(r["det"], "sm"),
                cell(r["d"], "c"),
                cell(ap, "c ap" + ap),
                Raw(
                    f"<td class='sm'>{_e(r['action'])}<br><b>{_e(r['owner'])}</b>{'<br>' + _e(mark) if mark else ''}</td>"
                ),
                *aft_cells,
            ]
        )
    body = [
        head(
            "工程 FMEA",
            "駆動ユニット DU シリーズ 組立・検査（AIAG-VDA の様式に倣う）",
            [
                ("承認", "qa_mgr", "2026-11-14"),
                ("確認", "qa_lead", "2026-11-14"),
                ("作成", "eng", "2026-11-14"),
            ],
        ),
        kv(
            [
                ("FMEA 番号", FMEA_NO),
                ("版", f"rev{FMEA_REV}"),
                ("開始日", "2025-03-10"),
                ("改訂日", "2026-11-14"),
                ("対象", ("駆動ユニット DU シリーズの受入・組立・検査（OP00〜OP70）", 2)),
                ("責任", "生産技術課 水城"),
                ("機密", "社外秘"),
                ("チーム", ("生産技術課 水城、品質保証課 白砂・遠矢、検査技術係 灯野・風見、製造課 千草", 2)),
                (
                    "関連文書",
                    (f"{QC_NO}、{ASSY_DWG} 改{ASSY_REV}、{SPACER_DWG} 改{SPACER_REV}、QS-101〜104", 2),
                ),
            ],
            per_row=4,
            label_w="7%",
        ),
        table(
            rows,
            head=[
                "No.",
                "工程 No.・機能",
                "故障モード",
                "影響",
                "S",
                "原因",
                "予防の管理",
                "O",
                "検出の管理",
                "D",
                "AP",
                "処置と担当・期日",
                "処置後 S",
                "O",
                "D",
                "AP",
            ],
            widths=[
                "3%",
                "11%",
                "9%",
                "10%",
                "3%",
                "10%",
                "11%",
                "3%",
                "11%",
                "3%",
                "3%",
                "14%",
                "3%",
                "2%",
                "2%",
                "2%",
            ],
            cls="grid fmea",
        ),
        p(
            "・S＝影響の重大さ、O＝原因の起こりやすさ、D＝検出の難しさ（どれも 1〜10）。AP（処置の優先度）は AIAG-VDA の表で S・O・D から決める（H＝必ず処置、M＝処置を検討、L＝必要に応じて）。改訂の履歴：rev3（2026-09-01）No.5・6 を足した。rev4（2026-11-14）不具合報告書 DR-2026-111・DR-2026-112 を受けて No.1・7 を見直した。",
            "note",
        ),
        p(f"・特殊特性：{docs.SC_LEGEND}。", "note"),
    ]
    return Doc(
        FMEA_NO,
        FMEA_REV,
        "fmea",
        "process-fmea",
        "工程 FMEA 駆動ユニット DU シリーズ",
        "2026-11-14",
        "様式 F-EN-05（rev1）",
        "".join(body),
        landscape=True,
        refers=["E3", "A1", "A2", "F1", "DU-120S"],
    )


def build() -> list[Doc]:
    drawings = [
        Doc(
            ASSY_DWG,
            ASSY_REV,
            "drawing",
            "drive-unit-assembly",
            "組立図 駆動ユニット（出力軸まわり）",
            "2026-10-01",
            "",
            assembly_svg(),
            landscape=True,
            sheet="A3",
            refers=["A1", "A2"],
        ),
        Doc(
            SPACER_DWG,
            SPACER_REV,
            "drawing",
            "spacer",
            "部品図 スペーサ",
            "2026-10-01",
            "",
            spacer_svg(),
            landscape=True,
            sheet="A3",
        ),
    ]
    return drawings + [_control_doc(), _fmea_doc()]
