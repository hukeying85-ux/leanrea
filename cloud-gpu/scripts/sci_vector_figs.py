#!/usr/bin/env python3
"""
sci_vector_figs.py — 高分综述风格的纯矢量示意图（SVG，可直接拖进 AI/Inkscape/PPT 改字改色）

Fig A  CNF 结构材料轮盘图：1:1 复刻用户给的综述轮盘（5 扇区 × 10 图标），全部图标手写矢量路径。
Fig B  纳米纤维素「从树到功能」多尺度示意（Chem. Rev./Nat. Rev. Mater. 常见的 TOC 横向层级图）。
Fig C  抗菌肽作用机制 4 联图（桶板 / 环孔 / 地毯 / 胞内靶点，Nat. Rev. Microbiol. 经典版式）。

只画示意，不编码任何实验数据。字体：Arial（无 Arial 时 Arimo，度量兼容）。
输出：<out>/FigA_*.svg|png, FigB_*.svg|png, FigC_*.svg|png（PNG 为 2x 预览）。
"""
from __future__ import annotations

import argparse
import math
from pathlib import Path

FONT = "Arial, Arimo, Helvetica, sans-serif"


# ----------------------------------------------------------------- geometry helpers
def P(cx, cy, r, deg):
    """polar → xy, deg 0 = 12 o'clock, clockwise."""
    a = math.radians(deg)
    return cx + r * math.sin(a), cy - r * math.cos(a)


def ring_sector(cx, cy, r0, r1, a0, a1):
    x0, y0 = P(cx, cy, r1, a0)
    x1, y1 = P(cx, cy, r1, a1)
    x2, y2 = P(cx, cy, r0, a1)
    x3, y3 = P(cx, cy, r0, a0)
    large = 1 if (a1 - a0) % 360 > 180 else 0
    return (f"M{x0:.2f},{y0:.2f} A{r1},{r1} 0 {large} 1 {x1:.2f},{y1:.2f} "
            f"L{x2:.2f},{y2:.2f} A{r0},{r0} 0 {large} 0 {x3:.2f},{y3:.2f} Z")


def text(x, y, s, size=28, weight=600, fill="#1F2933", anchor="middle", extra=""):
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-family="{FONT}" font-size="{size}" font-weight="{weight}" '
            f'fill="{fill}" text-anchor="{anchor}" dominant-baseline="central" {extra}>{s}</text>')


def svg_open(w, h, defs=""):
    return [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}">',
            f"<defs>{defs}</defs>"]


def lin(id_, c0, c1, x2="0", y2="1"):
    return (f'<linearGradient id="{id_}" x1="0" y1="0" x2="{x2}" y2="{y2}">'
            f'<stop offset="0" stop-color="{c0}"/><stop offset="1" stop-color="{c1}"/></linearGradient>')


def rad(id_, c0, c1, fx="0.35", fy="0.3"):
    return (f'<radialGradient id="{id_}" fx="{fx}" fy="{fy}" r="0.75">'
            f'<stop offset="0" stop-color="{c0}"/><stop offset="1" stop-color="{c1}"/></radialGradient>')


SHADOW = ('<filter id="sh" x="-20%" y="-20%" width="140%" height="140%">'
          '<feDropShadow dx="0" dy="6" stdDeviation="9" flood-color="#0B1B2B" flood-opacity="0.16"/></filter>'
          '<filter id="sh2" x="-20%" y="-20%" width="140%" height="140%">'
          '<feDropShadow dx="0" dy="3" stdDeviation="4" flood-color="#0B1B2B" flood-opacity="0.18"/></filter>')


# ================================================================= FIG A — CNF wheel
def icon_directional(x, y):  # porous foam squeezed by two arrows
    o = [f'<g transform="translate({x},{y})" filter="url(#sh2)">']
    o.append('<path d="M-74,-28 Q-80,-34 -60,-36 L60,-36 Q80,-34 74,-24 L78,24 Q80,36 60,36 L-60,36 Q-80,34 -76,24 Z" fill="url(#gSalmon)" stroke="#B8553F" stroke-width="2.5"/>')
    pores = [(-50, -18, 12, 8), (-22, -22, 9, 6), (8, -16, 14, 9), (40, -22, 10, 7), (58, 4, 8, 6), (-56, 12, 9, 7),
             (-26, 10, 14, 10), (10, 16, 10, 7), (36, 20, 13, 8), (-4, -2, 6, 5), (24, -2, 7, 5), (-40, -2, 6, 4)]
    for px, py, rx, ry in pores:
        o.append(f'<ellipse cx="{px}" cy="{py}" rx="{rx}" ry="{ry}" fill="#FFF4EE" stroke="#C9715A" stroke-width="1.4"/>')
    o.append('</g>')
    for s in (-1, 1):
        o.append(f'<path d="M{x},{y + s*80} l0,{-s*26} M{x-10},{y + s*64} L{x},{y + s*52} L{x+10},{y + s*64}" stroke="#8A96A3" stroke-width="7" fill="none" stroke-linecap="round" stroke-linejoin="round"/>')
    return "".join(o)


def icon_layers(x, y):
    o = [f'<g transform="translate({x},{y})">']
    for i, dy in enumerate((34, 8, -18)):
        o.append(f'<g transform="translate({i*6},{dy})" filter="url(#sh2)"><path d="M-80,6 L-20,-30 L84,-14 L24,22 Z" fill="url(#gSalmon)" stroke="#B8553F" stroke-width="2.2" stroke-linejoin="round"/>')
        for k in range(1, 7):
            t = k / 7
            o.append(f'<path d="M{-80 + 60*t:.1f},{6 - 36*t:.1f} L{24 + 60*t:.1f},{22 - 36*t:.1f}" stroke="#E9A08C" stroke-width="1.4"/>')
        o.append('</g>')
    o.append('</g>')
    return "".join(o)


def icon_nacre(x, y):  # brick-and-mortar
    o = [f'<g transform="translate({x},{y})" filter="url(#sh2)"><rect x="-92" y="-52" width="184" height="104" rx="8" fill="#EEF7EC" stroke="#7FB28A" stroke-width="2"/>']
    rows = 4
    for r in range(rows):
        off = 0 if r % 2 == 0 else 22
        yy = -46 + r * 25
        for c in range(-1, 4):
            xx = -92 + off + c * 46
            x0, x1 = max(-88, xx + 3), min(88, xx + 43)
            if x1 - x0 > 8:
                o.append(f'<rect x="{x0}" y="{yy}" width="{x1-x0}" height="19" rx="4" fill="url(#gGreen)" stroke="#5E9A6C" stroke-width="1.4"/>')
    o.append('</g>')
    return "".join(o)


def icon_slabs(x, y):  # isometric interface stack
    o = [f'<g transform="translate({x},{y})">']
    cols = [("#9AA8B6", "#C9D3DC", "#7F8E9D"), ("#B6C3CF", "#DDE5EC", "#93A3B2")] * 3
    for i in range(5):
        top, face, side = cols[i]
        dy = 34 - i * 16
        o.append(f'<path d="M-84,{dy} L-34,{dy-22} L88,{dy-22} L38,{dy} Z" fill="{face}" stroke="#6C7C8C" stroke-width="1.5"/>')
        o.append(f'<path d="M-84,{dy} L38,{dy} L38,{dy+12} L-84,{dy+12} Z" fill="{top}" stroke="#6C7C8C" stroke-width="1.5"/>')
        o.append(f'<path d="M38,{dy} L88,{dy-22} L88,{dy-10} L38,{dy+12} Z" fill="{side}" stroke="#6C7C8C" stroke-width="1.5"/>')
    o.append('</g>')
    return "".join(o)


def thermometer(x, y, fill, glow):
    return (f'<g transform="translate({x},{y})"><rect x="-11" y="-58" width="22" height="84" rx="11" fill="#fff" stroke="#55606C" stroke-width="3.5"/>'
            f'<circle cx="0" cy="38" r="20" fill="{fill}" stroke="#55606C" stroke-width="3.5"/>'
            f'<rect x="-5" y="-30" width="10" height="64" rx="5" fill="{fill}"/>'
            f'<circle cx="-6" cy="32" r="5" fill="{glow}" opacity="0.8"/></g>')


def icon_thermal(x, y):
    o = [thermometer(x - 46, y + 6, "#E8743B", "#FFD2B5"), thermometer(x + 54, y + 6, "#3B82C4", "#CFE6FA")]
    # sun
    sx, sy = x - 78, y - 50
    o.append(f'<circle cx="{sx}" cy="{sy}" r="11" fill="#F6A23C"/>')
    for k in range(8):
        a = k * 45
        x0, y0 = P(sx, sy, 16, a)
        x1, y1 = P(sx, sy, 24, a)
        o.append(f'<line x1="{x0:.1f}" y1="{y0:.1f}" x2="{x1:.1f}" y2="{y1:.1f}" stroke="#F6A23C" stroke-width="4" stroke-linecap="round"/>')
    # snowflake
    fx, fy = x + 92, y - 50
    for a in (0, 60, 120):
        x0, y0 = P(fx, fy, 18, a)
        x1, y1 = P(fx, fy, 18, a + 180)
        o.append(f'<line x1="{x0:.1f}" y1="{y0:.1f}" x2="{x1:.1f}" y2="{y1:.1f}" stroke="#3B82C4" stroke-width="4" stroke-linecap="round"/>')
    # double arrow
    o.append(f'<path d="M{x-22},{y-12} L{x+28},{y-12}" stroke="#55606C" stroke-width="3.5" stroke-dasharray="5 5"/>')
    o.append(f'<path d="M{x-16},{y-20} L{x-26},{y-12} L{x-16},{y-4} M{x+22},{y-20} L{x+32},{y-12} L{x+22},{y-4}" stroke="#55606C" stroke-width="3.5" fill="none" stroke-linejoin="round"/>')
    return "".join(o)


def icon_tough(x, y):
    o = []
    zig_l = "L-6,-44 L-20,-30 L-6,-16 L-20,-2 L-6,12 L-20,26 L-6,40 L-6,54"
    for s, dx in ((1, -14), (-1, 14)):
        pts = zig_l.replace("L", " L").split(" L")[1:]
        mirrored = []
        for ptxt in pts:
            px, py = map(float, ptxt.split(","))
            mirrored.append(f"L{px*s:.0f},{py:.0f}")
        d = f"M{-80*s},-54 L{-6*s},-54 " + " ".join(mirrored) + f" L{-80*s},54 Z"
        o.append(f'<g transform="translate({x+dx},{y})" filter="url(#sh2)"><path d="{d}" fill="url(#gSteel)" stroke="#5E6B78" stroke-width="3" stroke-linejoin="round"/>'
                 f'<path d="M{-62*s},-36 L{-30*s},-36" stroke="#fff" stroke-width="5" stroke-linecap="round" opacity="0.6"/></g>')
    return "".join(o)


def icon_gear(x, y):
    teeth = 14
    pts = []
    for i in range(teeth * 4):
        a = i * 360 / (teeth * 4)
        r = 66 if (i % 4) in (1, 2) else 52
        pts.append("%.1f,%.1f" % P(x, y, r, a))
    o = [f'<g filter="url(#sh2)"><polygon points="{" ".join(pts)}" fill="url(#gBlue)" stroke="#2F6DA8" stroke-width="3" stroke-linejoin="round"/></g>',
         f'<circle cx="{x}" cy="{y}" r="34" fill="#EAF3FC" stroke="#2F6DA8" stroke-width="3"/>',
         f'<circle cx="{x}" cy="{y}" r="16" fill="url(#gBlue)" stroke="#2F6DA8" stroke-width="2.5"/>']
    for k in range(6):
        cx_, cy_ = P(x, y, 25, k * 60 + 30)
        o.append(f'<circle cx="{cx_:.1f}" cy="{cy_:.1f}" r="4" fill="#2F6DA8"/>')
    return "".join(o)


def icon_device(x, y):
    o = [f'<g transform="translate({x},{y})" filter="url(#sh2)"><rect x="-44" y="-70" width="88" height="140" rx="16" fill="url(#gBlue)" stroke="#2F6DA8" stroke-width="3.5"/>'
         '<rect x="-34" y="-54" width="68" height="100" rx="6" fill="#F4F9FE" stroke="#2F6DA8" stroke-width="2"/>'
         '<circle cx="0" cy="58" r="6" fill="#F4F9FE" stroke="#2F6DA8" stroke-width="2"/>'
         '<circle cx="0" cy="12" r="5" fill="#2F6DA8"/>']
    for r in (16, 28, 40):
        o.append(f'<path d="M{-r*0.7:.1f},{12 - r*0.7:.1f} A{r},{r} 0 0 1 {r*0.7:.1f},{12 - r*0.7:.1f}" stroke="#2F6DA8" stroke-width="4" fill="none" stroke-linecap="round"/>')
    o.append('</g>')
    return "".join(o)


def icon_antenna(x, y):
    o = [f'<g transform="translate({x},{y})">',
         '<path d="M0,-30 L-34,64 M0,-30 L34,64 M-24,36 L24,36 M-14,8 L14,8 M-24,36 L14,8 M24,36 L-14,8" stroke="#3E4A56" stroke-width="5" fill="none" stroke-linecap="round" stroke-linejoin="round"/>',
         '<circle cx="0" cy="-36" r="10" fill="#E8743B" stroke="#3E4A56" stroke-width="3"/>']
    for r, op in ((26, 1), (44, 0.75), (62, 0.5)):
        for s in (-1, 1):
            o.append(f'<path d="M{s*r*0.55:.1f},{-36 - r*0.8:.1f} A{r},{r} 0 0 {1 if s>0 else 0} {s*r*0.55:.1f},{-36 + r*0.8:.1f}" stroke="#E8743B" stroke-width="5" fill="none" stroke-linecap="round" opacity="{op}"/>')
    o.append('</g>')
    return "".join(o)


def icon_barrier(x, y):
    o = [f'<g transform="translate({x},{y})" filter="url(#sh2)">']
    for r in range(3):
        off = 0 if r % 2 == 0 else 24
        for c in range(-1, 4):
            xx = -96 + off + c * 48
            x0, x1 = max(-96, xx), min(96, xx + 44)
            if x1 - x0 > 8:
                o.append(f'<rect x="{x0}" y="{-18 + r*24}" width="{x1-x0}" height="20" rx="3" fill="url(#gYellowB)" stroke="#9E8A4A" stroke-width="1.6"/>')
    o.append('</g>')
    # O2 molecule + blocked arrow
    o.append(f'<path d="M{x},{y-70} L{x},{y-30}" stroke="#3B82C4" stroke-width="7" stroke-linecap="round"/><path d="M{x-12},{y-40} L{x},{y-26} L{x+12},{y-40}" stroke="#3B82C4" stroke-width="7" fill="none" stroke-linecap="round" stroke-linejoin="round"/>')
    o.append(text(x - 46, y - 62, 'O<tspan font-size="16" dy="6">2</tspan>', size=26, weight=700, fill="#3B82C4"))
    o.append(f'<path d="M{x+30},{y-58} l18,18 m0,-18 l-18,18" stroke="#D64545" stroke-width="5" stroke-linecap="round"/>')
    return "".join(o)


def fig_a() -> str:
    W = H = 1600
    cx, cy = W / 2, H / 2 + 6
    R0, R1, R2 = 205, 395, 750
    defs = SHADOW + "".join([
        lin("gSalmon", "#F7B9A6", "#E07F63"), lin("gGreen", "#BFE3C2", "#86C394"), lin("gSteel", "#C8D1DA", "#8E9BA8"),
        lin("gBlue", "#9FC7EC", "#5B97D1"), lin("gYellowB", "#F8E7B0", "#E3C978"),
        rad("gHub", "#FFFFFF", "#EEF2F6", "0.4", "0.3"),
    ])
    o = svg_open(W, H, defs)
    o.append(f'<rect width="{W}" height="{H}" fill="#FFFFFF"/>')
    sectors = [  # (a0, a1, outer, inner, accent, label)
        (0, 72, "#E3F1DF", "#CFE7CA", "#3F8F4F", "Structural<tspan x='{x}' dy='34'>designs</tspan>"),
        (72, 144, "#E0EBF7", "#CBDDF1", "#2F6DA8", "Properties"),
        (144, 216, "#FBE3D6", "#F6CDB8", "#B8553F", "Applications"),
        (216, 288, "#FCF3D3", "#F7E6AE", "#9E7F22", "Functions"),
        (288, 360, "#F9E0DC", "#F2C6BF", "#B04A3E", "Hydrogel<tspan x='{x}' dy='34'>assembly</tspan>"),
    ]
    o.append(f'<circle cx="{cx}" cy="{cy}" r="{R2+14}" fill="#FFFFFF" stroke="#5F6B77" stroke-width="3"/>')
    for a0, a1, outer, inner, acc, lab in sectors:
        o.append(f'<path d="{ring_sector(cx, cy, R1, R2, a0, a1)}" fill="{outer}" stroke="#FFFFFF" stroke-width="7"/>')
        o.append(f'<path d="{ring_sector(cx, cy, R0, R1, a0, a1)}" fill="{inner}" stroke="#FFFFFF" stroke-width="7"/>')
    # thin outlines on rings (journal look)
    for r in (R1, R2):
        o.append(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="#6B7783" stroke-width="2"/>')
    for a0, *_ in sectors:
        x0, y0 = P(cx, cy, R0, a0)
        x1, y1 = P(cx, cy, R2, a0)
        o.append(f'<line x1="{x0:.1f}" y1="{y0:.1f}" x2="{x1:.1f}" y2="{y1:.1f}" stroke="#6B7783" stroke-width="2"/>')
    # inner ring labels
    for a0, a1, outer, inner, acc, lab in sectors:
        mx, my = P(cx, cy, (R0 + R1) / 2 + 6, (a0 + a1) / 2)
        two = "tspan" in lab
        yy = my - 17 if two else my
        o.append(text(mx, yy, lab.replace("{x}", f"{mx:.1f}"), size=31, weight=700, fill="#1F2933"))
    # hub
    o.append(f'<circle cx="{cx}" cy="{cy}" r="{R0}" fill="url(#gHub)" stroke="#5F6B77" stroke-width="3" filter="url(#sh)"/>')
    o.append(text(cx, cy - 56, "CNF-based", size=46, weight=800, fill="#14212E"))
    o.append(text(cx, cy, "structural", size=46, weight=800, fill="#14212E"))
    o.append(text(cx, cy + 56, "materials", size=46, weight=800, fill="#14212E"))
    # outer items: (angle, radius, icon, label)
    items = [
        (306, 585, icon_directional, "Directional deformation"),
        (342, 590, icon_layers, "Layer by layer"),
        (18, 590, icon_nacre, "Biomimetic structure"),
        (54, 585, icon_slabs, "Interface design"),
        (90, 585, icon_thermal, "Thermal shock"),
        (126, 585, icon_tough, "Toughness"),
        (162, 585, icon_device, "Equipment enclosure"),
        (198, 585, icon_gear, "Special-shaped part"),
        (234, 585, icon_antenna, "Wave absorbing"),
        (270, 585, icon_barrier, "Oxygen barrier"),
    ]
    # nicer ordering to match reference: top-left pair is Directional (upper) / Layer-by-layer (lower)
    items[0], items[1] = (338, 590, icon_directional, "Directional deformation"), (302, 588, icon_layers, "Layer by layer")
    for a, r, fn, lab in items:
        x, y = P(cx, cy, r, a)
        o.append(fn(x, y - 22))
        o.append(text(x, y + 82, lab, size=29, weight=500, fill="#1F2933"))
    o.append("</svg>")
    return "\n".join(o)


# ================================================================= FIG B — nanocellulose hierarchy
def fig_b() -> str:
    W, H = 2400, 1100
    defs = SHADOW + "".join([
        lin("bgB", "#F7FAF7", "#EEF4F8", "1", "1"), lin("trunk", "#8B5E3C", "#5E3B22", "1", "0"),
        rad("leaf", "#9ED48C", "#4E9A55"), lin("fib", "#E6D3A8", "#BE9A5C", "0", "1"),
        lin("cnf", "#F2E6C9", "#C9A86A", "0", "1"), lin("card", "#FFFFFF", "#F6F8FA"),
        lin("chev", "#2F6DA8", "#4FA3A5", "1", "0"),
    ])
    o = svg_open(W, H, defs)
    o.append(f'<rect width="{W}" height="{H}" fill="url(#bgB)"/>')
    o.append(text(W / 2, 64, "Nanocellulose: from the tree to engineered functions", size=46, weight=800, fill="#14212E"))
    o.append(text(W / 2, 112, "multiscale top-down liberation  ·  bottom-up hierarchical assembly", size=26, weight=400, fill="#5B6772"))
    stages = ["Tree", "Wood cell wall", "Microfibril bundle", "Cellulose nanofibril", "Assembled material"]
    scales = ["~10 m", "~10–50 μm", "~20–50 nm", "3–5 nm × μm", "mm – m"]
    xs = [250, 710, 1170, 1630, 2110]
    cyc = 520
    # scale bar ribbon
    o.append(f'<rect x="120" y="872" width="2160" height="16" rx="8" fill="url(#chev)" opacity="0.9"/>')
    for i, x in enumerate(xs):
        o.append(f'<g filter="url(#sh)"><rect x="{x-200}" y="{cyc-300}" width="400" height="560" rx="34" fill="url(#card)" stroke="#D5DEE6" stroke-width="2"/></g>')
        o.append(f'<circle cx="{x}" cy="880" r="20" fill="#fff" stroke="#2F6DA8" stroke-width="5"/>')
        o.append(text(x, 930, scales[i], size=27, weight=700, fill="#2F6DA8"))
        o.append(text(x, cyc + 222, stages[i], size=31, weight=700, fill="#1F2933"))
        if i < 4:
            ax = x + 212
            o.append(f'<path d="M{ax},{cyc-40} l32,40 l-32,40" stroke="#2F6DA8" stroke-width="10" fill="none" stroke-linecap="round" stroke-linejoin="round" opacity="0.85"/>')
    # 1 tree
    x = xs[0]
    o.append(f'<path d="M{x-22},{cyc+170} L{x-14},{cyc-10} L{x+14},{cyc-10} L{x+22},{cyc+170} Z" fill="url(#trunk)"/>')
    for dx, dy, r in ((0, -130, 110), (-90, -60, 80), (92, -64, 82), (-40, -190, 70), (52, -180, 74), (0, -40, 70)):
        o.append(f'<circle cx="{x+dx}" cy="{cyc+dy}" r="{r}" fill="url(#leaf)" opacity="0.95"/>')
    o.append(f'<ellipse cx="{x}" cy="{cyc+176}" rx="120" ry="14" fill="#000" opacity="0.08"/>')
    # 2 cell wall: hexagonal tracheids cross-section with layered wall
    x = xs[1]
    for row in range(-2, 3):
        for col in range(-2, 3):
            hx = x + col * 72 + (36 if row % 2 else 0)
            hy = cyc - 20 + row * 62
            if abs(hx - x) > 170 or abs(hy - cyc + 20) > 150:
                continue
            pts = " ".join("%.1f,%.1f" % P(hx, hy, 40, a) for a in range(0, 360, 60))
            pts2 = " ".join("%.1f,%.1f" % P(hx, hy, 27, a) for a in range(0, 360, 60))
            o.append(f'<polygon points="{pts}" fill="#C79B63" stroke="#8B5E3C" stroke-width="2.5"/>')
            o.append(f'<polygon points="{pts2}" fill="#FFF8EC" stroke="#B88A55" stroke-width="2"/>')
    o.append(f'<circle cx="{x+72}" cy="{cyc-20}" r="52" fill="none" stroke="#E8743B" stroke-width="5" stroke-dasharray="10 7"/>')
    # 3 microfibril bundle: helically wound fibrils
    x = xs[2]
    for k in range(8):
        y0 = cyc - 170 + k * 38
        d = f"M{x-150},{y0} C{x-60},{y0-40} {x+60},{y0+40} {x+150},{y0}"
        o.append(f'<path d="{d}" stroke="url(#fib)" stroke-width="26" fill="none" stroke-linecap="round"/>')
        o.append(f'<path d="{d}" stroke="#FFFFFF" stroke-width="4" fill="none" stroke-linecap="round" opacity="0.55" transform="translate(0,-7)"/>')
    o.append(f'<path d="M{x-170},{cyc+176} L{x+170},{cyc+176}" stroke="#7FA7C9" stroke-width="3" stroke-dasharray="6 6"/>')
    o.append(text(x, cyc + 150, "hemicellulose / lignin matrix", size=20, weight=400, fill="#5B6772"))
    # 4 CNF: chains + H-bond dashes
    x = xs[3]
    for k in range(5):
        y0 = cyc - 120 + k * 52
        o.append(f'<rect x="{x-160}" y="{y0}" width="320" height="30" rx="15" fill="url(#cnf)" stroke="#A88545" stroke-width="2"/>')
        for j in range(8):
            o.append(f'<circle cx="{x-140 + j*40}" cy="{y0+15}" r="7" fill="#fff" stroke="#A88545" stroke-width="2"/>')
            if k < 4:
                o.append(f'<line x1="{x-140 + j*40}" y1="{y0+32}" x2="{x-140 + j*40}" y2="{y0+50}" stroke="#2F6DA8" stroke-width="3" stroke-dasharray="3 4"/>')
    o.append(text(x, cyc + 160, "inter-chain H-bonding", size=20, weight=400, fill="#2F6DA8"))
    # 5 assembled material: plate + aerogel + film icons
    x = xs[4]
    o.append(f'<g filter="url(#sh2)"><path d="M{x-150},{cyc-90} L{x-60},{cyc-140} L{x+150},{cyc-140} L{x+60},{cyc-90} Z" fill="#E9D6AE" stroke="#8B6A3A" stroke-width="2.5"/>'
             f'<path d="M{x-150},{cyc-90} L{x+60},{cyc-90} L{x+60},{cyc-60} L{x-150},{cyc-60} Z" fill="#CDAE74" stroke="#8B6A3A" stroke-width="2.5"/>'
             f'<path d="M{x+60},{cyc-90} L{x+150},{cyc-140} L{x+150},{cyc-110} L{x+60},{cyc-60} Z" fill="#B8975C" stroke="#8B6A3A" stroke-width="2.5"/></g>')
    for k in range(5):
        o.append(f'<line x1="{x-140 + k*8}" y1="{cyc-66 - k*5}" x2="{x+56 + k*8}" y2="{cyc-66 - k*5}" stroke="#8B6A3A" stroke-width="1" opacity="0.4"/>')
    o.append(text(x, cyc - 20, "bulk structural plate", size=20, weight=400, fill="#5B6772"))
    # aerogel cube
    o.append(f'<g filter="url(#sh2)"><rect x="{x-150}" y="{cyc+20}" width="120" height="110" rx="14" fill="#EAF3FC" stroke="#2F6DA8" stroke-width="3"/></g>')
    for px, py in ((-128, 44), (-96, 62), (-64, 40), (-120, 96), (-84, 104), (-56, 80), (-104, 76)):
        o.append(f'<circle cx="{x+px}" cy="{cyc+py}" r="10" fill="#fff" stroke="#7FA7C9" stroke-width="2"/>')
    o.append(text(x - 90, cyc + 150, "aerogel", size=20, weight=400, fill="#5B6772"))
    # transparent film
    o.append(f'<g filter="url(#sh2)"><path d="M{x+10},{cyc+40} Q{x+80},{cyc+0} {x+150},{cyc+40} L{x+150},{cyc+120} Q{x+80},{cyc+80} {x+10},{cyc+120} Z" fill="#DFF2EE" stroke="#3E9A8C" stroke-width="3" opacity="0.95"/></g>')
    o.append(text(x + 80, cyc + 150, "optical film", size=20, weight=400, fill="#5B6772"))
    # bottom application chips
    apps = [("Aerospace", "#2F6DA8"), ("Electronics", "#7B5EA3"), ("Packaging", "#3E9A8C"), ("Biomedicine", "#D0574A"), ("Energy", "#E39A2D"), ("Construction", "#8B6A3A")]
    cw = 300
    x0 = W / 2 - (len(apps) * cw + (len(apps) - 1) * 30) / 2
    for i, (lab, col) in enumerate(apps):
        xx = x0 + i * (cw + 30)
        o.append(f'<rect x="{xx}" y="985" width="{cw}" height="70" rx="35" fill="{col}" opacity="0.12" stroke="{col}" stroke-width="2.5"/>')
        o.append(f'<circle cx="{xx+40}" cy="1020" r="14" fill="{col}"/>')
        o.append(text(xx + cw / 2 + 18, 1020, lab, size=28, weight=700, fill=col))
    o.append("</svg>")
    return "\n".join(o)


# ================================================================= FIG C — AMP mechanisms
def bilayer(o, x0, y0, w, holes=(), lipid_r=9, gap=22, head="#F2B24C", tail="#C9B58A"):
    n = int(w // gap)
    for k in range(n):
        x = x0 + k * gap + gap / 2
        if any(a <= x <= b for a, b in holes):
            continue
        for s, yy in ((1, y0), (-1, y0 + 120)):
            o.append(f'<path d="M{x-3},{yy + s*10} q-4,{s*20} 0,{s*44} M{x+3},{yy + s*10} q4,{s*20} 0,{s*44}" stroke="{tail}" stroke-width="3" fill="none" stroke-linecap="round"/>')
            o.append(f'<circle cx="{x}" cy="{yy}" r="{lipid_r}" fill="{head}" stroke="#B57A1E" stroke-width="1.5"/>')


def helix(o, x, y, length=120, ang=90, r=15):
    # amphipathic helix: cylinder with hydrophobic (orange) / cationic (blue) faces
    o.append(f'<g transform="translate({x},{y}) rotate({ang - 90})" filter="url(#sh2)">'
             f'<rect x="{-length/2}" y="{-r}" width="{length}" height="{2*r}" rx="{r}" fill="url(#hxBlue)" stroke="#1E4E86" stroke-width="2"/>'
             f'<rect x="{-length/2}" y="{-r}" width="{length}" height="{r}" rx="{r/1.4}" fill="url(#hxOrange)" stroke="none" opacity="0.95"/>'
             f'<path d="M{-length/2 + 10},{-r+3} L{length/2 - 10},{-r+3}" stroke="#fff" stroke-width="3" opacity="0.5" stroke-linecap="round"/></g>')


def fig_c() -> str:
    W, H = 2000, 1400
    defs = SHADOW + "".join([lin("hxBlue", "#6FA8DC", "#2E6DB4"), lin("hxOrange", "#F7B267", "#E8743B"),
                             lin("panelC", "#FFFFFF", "#F7F9FB"), lin("cyto", "#EEF6FB", "#DDEBF5")])
    o = svg_open(W, H, defs)
    o.append(f'<rect width="{W}" height="{H}" fill="#FFFFFF"/>')
    o.append(text(W / 2, 58, "Modes of action of cationic antimicrobial peptides", size=44, weight=800, fill="#14212E"))
    panels = [(60, 110, "a", "Barrel-stave pore"), (1020, 110, "b", "Toroidal pore"),
              (60, 740, "c", "Carpet model"), (1020, 740, "d", "Intracellular targeting")]
    pw, ph = 920, 590
    for px, py, tag, title in panels:
        o.append(f'<g filter="url(#sh)"><rect x="{px}" y="{py}" width="{pw}" height="{ph}" rx="28" fill="url(#panelC)" stroke="#D5DEE6" stroke-width="2"/></g>')
        o.append(f'<circle cx="{px+44}" cy="{py+44}" r="22" fill="#14212E"/>' + text(px + 44, py + 45, tag, size=26, weight=800, fill="#fff"))
        o.append(text(px + 80, py + 45, title, size=32, weight=700, fill="#14212E", anchor="start"))
        mb = py + (200 if tag == "d" else 290)
        o.append(f'<rect x="{px+30}" y="{mb+136}" width="{pw-60}" height="{py+ph-30-(mb+136)}" rx="18" fill="url(#cyto)"/>')
        o.append(text(px + pw - 50, py + ph - 52, "cytoplasm", size=22, weight=400, fill="#5B88A8", anchor="end"))
        o.append(text(px + pw - 50, py + 98, "extracellular", size=22, weight=400, fill="#8A96A3", anchor="end"))
    # a: barrel-stave
    px, py = panels[0][:2]
    by = py + 290
    bilayer(o, px + 40, by, pw - 80, holes=[(px + 400, px + 520)])
    for k, dx in enumerate((395, 432, 487, 524)):
        helix(o, px + dx, by + 60, length=150, ang=0, r=15)
    for k in range(4):
        helix(o, px + 170 + k * 160 if k < 2 else px + 620 + (k - 2) * 160, py + 170, length=110, ang=90 + (k * 17 - 25), r=13)
    o.append(f'<path d="M{px+460},{by-40} L{px+460},{by+170}" stroke="#2E6DB4" stroke-width="4" stroke-dasharray="8 8" opacity="0.6"/>')
    # b: toroidal (lipid heads bend into pore)
    px, py = panels[1][:2]
    by = py + 290
    bilayer(o, px + 40, by, pw - 80, holes=[(px + 380, px + 540)])
    for k in range(9):  # curved lipid lining
        t = k / 8
        ang = -90 + 180 * t
        for s, cx in ((-1, px + 400), (1, px + 520)):
            x = cx + s * 22 * math.cos(math.radians(ang))
            y = by + 60 + 60 * math.sin(math.radians(ang))
            o.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="9" fill="#F2B24C" stroke="#B57A1E" stroke-width="1.5"/>')
    for dx in (400, 520):
        helix(o, px + dx, by + 60, length=140, ang=0, r=13)
    for k in range(3):
        helix(o, px + 180 + k * 260, py + 175, length=110, ang=90 + (k - 1) * 20, r=13)
    # c: carpet → micellization
    px, py = panels[2][:2]
    by = py + 290
    bilayer(o, px + 40, by, pw - 80, holes=[(px + 600, px + 900)])
    for k in range(7):
        helix(o, px + 120 + k * 70, by - 36, length=64, ang=90, r=12)
    for (mx, my) in ((px + 700, by + 50), (px + 820, by + 10)):
        for a in range(0, 360, 30):
            x, y = P(mx, my, 38, a)
            o.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="8" fill="#F2B24C" stroke="#B57A1E" stroke-width="1.5"/>')
        helix(o, mx, my, length=46, ang=45, r=10)
    o.append(f'<path d="M{px+580},{by-70} C{px+620},{by-110} {px+660},{by-110} {px+690},{by-60}" stroke="#5B6772" stroke-width="4" fill="none" stroke-dasharray="8 6"/>')
    o.append(text(px + 760, by - 110, "detergent-like micelles", size=22, weight=400, fill="#5B6772"))
    # d: intracellular targets
    px, py = panels[3][:2]
    by = py + 200
    bilayer(o, px + 40, by, pw - 80, holes=[(px + 250, px + 300)])
    helix(o, px + 275, by + 60, length=60, ang=0, r=11)
    helix(o, px + 275, by - 50, length=70, ang=0, r=11)
    # DNA double helix
    dx0, dy0 = px + 420, py + 480
    for s in (0, 1):
        d = " ".join(f"{'M' if i == 0 else 'L'}{dx0 + i*6:.1f},{dy0 + 26*math.sin(i*0.32 + s*math.pi):.1f}" for i in range(60))
        o.append(f'<path d="{d}" stroke="{"#2E6DB4" if s else "#D0574A"}" stroke-width="6" fill="none" stroke-linecap="round"/>')
    for i in range(0, 60, 4):
        y1 = dy0 + 26 * math.sin(i * 0.32)
        y2 = dy0 + 26 * math.sin(i * 0.32 + math.pi)
        o.append(f'<line x1="{dx0+i*6}" y1="{y1:.1f}" x2="{dx0+i*6}" y2="{y2:.1f}" stroke="#8A96A3" stroke-width="2.5"/>')
    o.append(text(dx0 + 180, dy0 + 54, "DNA / RNA", size=22, weight=700, fill="#2E6DB4"))
    # ribosome
    rx, ry = px + 230, py + 470
    o.append(f'<ellipse cx="{rx}" cy="{ry-20}" rx="62" ry="36" fill="#B9A7DE" stroke="#6E54A3" stroke-width="2.5"/><ellipse cx="{rx}" cy="{ry+26}" rx="46" ry="26" fill="#8F78C7" stroke="#6E54A3" stroke-width="2.5"/>')
    o.append(text(rx, ry + 76, "ribosome", size=22, weight=700, fill="#6E54A3"))
    helix(o, rx + 70, ry - 70, length=50, ang=60, r=10)
    helix(o, dx0 + 60, dy0 - 66, length=50, ang=120, r=10)
    # legend
    lx, ly = 620, 1365
    o.append(f'<rect x="{lx}" y="{ly-16}" width="56" height="26" rx="13" fill="url(#hxOrange)"/>' + text(lx + 70, ly - 3, "hydrophobic face", size=24, weight=400, anchor="start"))
    o.append(f'<rect x="{lx+330}" y="{ly-16}" width="56" height="26" rx="13" fill="url(#hxBlue)"/>' + text(lx + 400, ly - 3, "cationic face", size=24, weight=400, anchor="start"))
    o.append(f'<circle cx="{lx+640}" cy="{ly-3}" r="12" fill="#F2B24C" stroke="#B57A1E"/>' + text(lx + 662, ly - 3, "phospholipid head", size=24, weight=400, anchor="start"))
    o.append("</svg>")
    return "\n".join(o)


def render(svg: str, out_png: Path, zoom: float = 2.0):
    try:
        import resvg_py  # type: ignore

        out_png.write_bytes(bytes(resvg_py.svg_to_bytes(svg_string=svg, zoom=zoom, background="#ffffff",
                                                        font_dirs=[str(Path.home() / ".fonts")])))
    except Exception as e:  # noqa: BLE001
        print("png render skipped:", e)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", required=True)
    a = ap.parse_args()
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    for name, fn in (("FigA_CNF结构材料轮盘_矢量复刻", fig_a), ("FigB_纳米纤维素多尺度层级图_矢量", fig_b),
                     ("FigC_抗菌肽作用机制四联图_矢量", fig_c)):
        s = fn()
        (out / f"{name}.svg").write_text(s, encoding="utf-8")
        render(s, out / f"{name}_预览.png")
        print("wrote", name)


if __name__ == "__main__":
    main()
