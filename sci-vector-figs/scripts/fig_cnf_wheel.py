#!/usr/bin/env python3
"""FigA — CNF-based structural materials radial wheel (BioRender style re-draw of a high-impact review TOC figure).

Hub: fibril network + title.  Inner ring: 5 categories on curved text paths.  Outer ring: 10 soft-3D icons on white badges.
Pure SVG; every icon is hand-written vector paths (editable in Illustrator / Inkscape / PowerPoint).
"""
from __future__ import annotations

import argparse
import math
from pathlib import Path

from brkit import C, INK, TXT, P, Svg, shade, tint

W = H = 1700
CX, CY = W / 2, H / 2
R0, R1, R2 = 215, 365, 790

SECTORS = [  # a0, a1, colour, label
    (0, 72, C["green"], "Structural designs"),
    (72, 144, C["blue"], "Properties"),
    (144, 216, C["orange"], "Applications"),
    (216, 288, C["yellow"], "Functions"),
    (288, 360, C["coral"], "Hydrogel assembly"),
]


def ring_sector(r0, r1, a0, a1):
    x0, y0 = P(CX, CY, r1, a0)
    x1, y1 = P(CX, CY, r1, a1)
    x2, y2 = P(CX, CY, r0, a1)
    x3, y3 = P(CX, CY, r0, a0)
    lg = 1 if (a1 - a0) % 360 > 180 else 0
    return f"M{x0:.1f},{y0:.1f} A{r1},{r1} 0 {lg} 1 {x1:.1f},{y1:.1f} L{x2:.1f},{y2:.1f} A{r0},{r0} 0 {lg} 0 {x3:.1f},{y3:.1f} Z"


# ----------------------------------------------------------------- icons (centred at 0,0, fit in r≈78)
def ic_directional(s: Svg):
    col = C["coral"]
    o = [f'<path d="M-62,-26 Q-64,-34 -50,-34 L50,-34 Q64,-34 62,-24 L64,24 Q64,34 50,34 L-50,34 Q-64,34 -62,24 Z" '
         f'fill="{s.soft(col, (0.3, 0.2), .55, .15)}" stroke="{shade(col, .25)}" stroke-width="2"/>']
    for px, py, rx, ry in [(-40, -14, 10, 7), (-14, -18, 8, 5), (12, -12, 12, 8), (40, -18, 8, 6), (-44, 12, 8, 6),
                           (-18, 10, 12, 8), (12, 16, 8, 6), (38, 14, 11, 7)]:
        o.append(f'<ellipse cx="{px}" cy="{py}" rx="{rx}" ry="{ry}" fill="{tint(col, .85)}" stroke="{shade(col, .15)}" stroke-width="1.2"/>')
    for sgn in (-1, 1):
        o.append(f'<path d="M0,{sgn*72} L0,{sgn*46}" stroke="{C["slate"]}" stroke-width="7" stroke-linecap="round"/>'
                 f'<path d="M-11,{sgn*54} L0,{sgn*42} L11,{sgn*54}" stroke="{C["slate"]}" stroke-width="7" fill="none" '
                 f'stroke-linecap="round" stroke-linejoin="round"/>')
    return "".join(o)


def iso_sheet(s, y, col, w=64, d=26, t=8):
    top = f"M{-w},{y} L0,{y-d} L{w},{y} L0,{y+d} Z"
    side = f"M{-w},{y} L0,{y+d} L0,{y+d+t} L{-w},{y+t} Z M{w},{y} L0,{y+d} L0,{y+d+t} L{w},{y+t} Z"
    return (f'<path d="{side}" fill="{shade(col, .2)}"/>'
            f'<path d="{top}" fill="{s.lin(tint(col, .5), col, vertical=False)}" stroke="{shade(col, .25)}" stroke-width="1.5"/>')


def ic_layers(s):
    return "".join(iso_sheet(s, y, c) for y, c in ((32, shade(C["coral"], .05)), (4, C["coral"]), (-24, tint(C["coral"], .2))))


def ic_nacre(s):
    col = C["green"]
    o = [f'<rect x="-70" y="-50" width="140" height="100" rx="12" fill="{tint(col, .8)}" stroke="{shade(col, .2)}" stroke-width="2"/>']
    for r in range(4):
        off = 0 if r % 2 == 0 else -16
        for k in range(5):
            x = -64 + off + k * 32
            if x < -66 or x + 28 > 66:
                continue
            o.append(f'<rect x="{x}" y="{-44 + r*23}" width="28" height="17" rx="4" fill="{s.soft(col, (0.3, 0.2), .5, .15)}" '
                     f'stroke="{shade(col, .3)}" stroke-width="1.2"/>')
    return "".join(o)


def ic_slabs(s):
    col = C["sky"]
    o = []
    for i, y in enumerate((34, 18, 2, -14, -30)):
        c = col if i % 2 == 0 else C["slate"]
        o.append(iso_sheet(s, y, c, 62, 22, 6))
    return "".join(o)


def thermo(s, x, col):
    return (f'<rect x="{x-11}" y="-60" width="22" height="84" rx="11" fill="#FFFFFF" stroke="{C["slate"]}" stroke-width="3"/>'
            f'<rect x="{x-5}" y="-34" width="10" height="58" rx="5" fill="{col}"/>'
            f'<circle cx="{x}" cy="38" r="20" fill="{s.soft(col)}" stroke="{shade(col, .3)}" stroke-width="2"/>')


def ic_thermal(s):
    o = [thermo(s, -30, C["red"]), thermo(s, 34, C["blue"])]
    o.append(f'<circle cx="-62" cy="-50" r="11" fill="{s.soft(C["yellow"])}"/>')
    for a in range(0, 360, 45):
        x0, y0 = P(-62, -50, 15, a)
        x1, y1 = P(-62, -50, 22, a)
        o.append(f'<line x1="{x0:.1f}" y1="{y0:.1f}" x2="{x1:.1f}" y2="{y1:.1f}" stroke="{C["yellow"]}" stroke-width="3" stroke-linecap="round"/>')
    for a in (0, 60, 120):
        x0, y0 = P(68, -50, 16, a)
        x1, y1 = P(68, -50, 16, a + 180)
        o.append(f'<line x1="{x0:.1f}" y1="{y0:.1f}" x2="{x1:.1f}" y2="{y1:.1f}" stroke="{C["sky"]}" stroke-width="4" stroke-linecap="round"/>')
    o.append(f'<path d="M-10,-6 L14,-6" stroke="{C["slate"]}" stroke-width="3" stroke-dasharray="4 4"/>')
    return "".join(o)


def ic_tough(s):
    col = C["slate"]
    o = []
    for sx in (-1, 1):
        x0 = 6 * sx
        d = (f"M{x0},-52 L{sx*66},-52 L{sx*66},52 L{x0},52 L{x0 - sx*8},34 L{x0 + sx*6},16 L{x0 - sx*8},-2 L{x0 + sx*6},-20 Z")
        o.append(f'<path d="{d}" fill="{s.soft(tint(col, .25), (0.3, 0.2), .6, .15)}" stroke="{shade(col, .25)}" stroke-width="2"/>')
    for y in (-34, -10, 14, 38):  # bridging nanofibrils
        o.append(f'<path d="M-16,{y} Q0,{y-8} 16,{y}" stroke="{C["sand"]}" stroke-width="4" fill="none" stroke-linecap="round"/>')
    return "".join(o)


def ic_device(s):
    col = C["blue"]
    return (f'<rect x="-40" y="-66" width="80" height="132" rx="14" fill="{s.soft(col, (0.3, 0.2), .45, .2)}" stroke="{shade(col, .3)}" stroke-width="2"/>'
            f'<rect x="-31" y="-52" width="62" height="96" rx="6" fill="{tint(col, .88)}"/>'
            f'<circle cx="0" cy="55" r="5" fill="#FFFFFF"/>'
            + "".join(f'<path d="M{-r},{8 - r*0.25:.1f} Q0,{8 - r*1.1:.1f} {r},{8 - r*0.25:.1f}" stroke="{col}" stroke-width="4.5" fill="none" stroke-linecap="round"/>'
                      for r in (10, 20, 30)) + f'<circle cx="0" cy="12" r="4.5" fill="{col}"/>')


def ic_gear(s):
    col = C["blue"]
    pts = []
    for i in range(20):
        a = i * 18
        r = 62 if i % 2 == 0 else 48
        for da in (-5, 5):
            pts.append(P(0, 0, r, a + da))
    d = "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in pts) + " Z"
    o = [f'<path d="{d}" fill="{s.soft(col, (0.35, 0.3), .5, .2)}" stroke="{shade(col, .3)}" stroke-width="2" stroke-linejoin="round"/>',
         f'<circle r="28" fill="{tint(col, .85)}" stroke="{shade(col, .2)}" stroke-width="2"/>',
         f'<circle r="12" fill="{s.soft(col)}"/>']
    for a in range(0, 360, 60):
        x, y = P(0, 0, 21, a)
        o.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.2" fill="{col}"/>')
    return "".join(o)


def ic_antenna(s):
    col = C["slate"]
    o = [f'<path d="M-26,62 L0,-30 L26,62 M-16,26 L16,26 M-20,44 L20,44 M-12,8 L12,8 M-16,26 L20,44 M16,26 L-20,44" stroke="{shade(col, .35)}" '
         f'stroke-width="5" fill="none" stroke-linecap="round" stroke-linejoin="round"/>',
         f'<circle cx="0" cy="-34" r="10" fill="{s.soft(C["orange"])}"/>']
    for i, r in enumerate((24, 40, 56)):
        for sgn in (-1, 1):
            o.append(f'<path d="M{sgn*r*0.55:.1f},{-34 - r*0.8:.1f} Q{sgn*r:.1f},-34 {sgn*r*0.55:.1f},{-34 + r*0.8:.1f}" stroke="{C["orange"]}" '
                     f'stroke-opacity="{1 - i*0.25}" stroke-width="5" fill="none" stroke-linecap="round"/>')
    return "".join(o)


def ic_barrier(s):
    col = C["sand"]
    o = []
    for r in range(3):
        off = 0 if r % 2 == 0 else -18
        for k in range(5):
            x = -70 + off + k * 36
            if x < -72 or x + 32 > 72:
                continue
            o.append(f'<rect x="{x}" y="{4 + r*20}" width="32" height="16" rx="4" fill="{s.soft(col, (0.3, 0.2), .5, .2)}" '
                     f'stroke="{shade(col, .35)}" stroke-width="1.2"/>')
    sl = C["slate"]
    o.append(f'<path d="M-46,-66 L-24,-6 L0,-52" stroke="{sl}" stroke-width="3.5" fill="none" stroke-dasharray="6 5" stroke-linecap="round" stroke-linejoin="round"/>'
             f'<path d="M-9,-49 L2,-56 L4,-43" stroke="{sl}" stroke-width="3.5" fill="none" stroke-linecap="round" stroke-linejoin="round"/>')
    for x, y in ((-54, -72), (22, -62)):  # O2 molecules
        o.append(f'<circle cx="{x-7}" cy="{y}" r="9" fill="{s.soft(C["red"])}"/><circle cx="{x+7}" cy="{y}" r="9" fill="{s.soft(C["red"])}"/>')
    o.append(f'<path d="M44,-24 l14,-14 M44,-38 l14,14" stroke="{C["red"]}" stroke-width="5" stroke-linecap="round"/>')
    o.append(f'<text x="50" y="-70" font-family="Arial" font-size="20" font-weight="700" fill="{shade(C["red"], .2)}" text-anchor="middle">O'
             f'<tspan font-size="13" dy="5">2</tspan></text>')
    return "".join(o)


ITEMS = [  # angle, icon, label, sector colour
    (342, ic_directional, "Directional deformation", C["coral"]),
    (306, ic_layers, "Layer by layer", C["coral"]),
    (18, ic_nacre, "Biomimetic structure", C["green"]),
    (54, ic_slabs, "Interface design", C["green"]),
    (90, ic_thermal, "Thermal shock", C["blue"]),
    (126, ic_tough, "Toughness", C["blue"]),
    (162, ic_device, "Equipment enclosure", C["orange"]),
    (198, ic_gear, "Special-shaped part", C["orange"]),
    (234, ic_antenna, "Wave absorbing", C["yellow"]),
    (270, ic_barrier, "Oxygen barrier", C["yellow"]),
]


def fig_a() -> Svg:
    s = Svg(W, H)
    # outer + inner rings
    for a0, a1, col, lab in SECTORS:
        s.add(f'<path d="{ring_sector(R1, R2, a0, a1)}" fill="{s.lin(tint(col, .9), tint(col, .78))}" stroke="#FFFFFF" stroke-width="10"/>')
        s.add(f'<path d="{ring_sector(R0, R1, a0, a1)}" fill="{s.soft(col, (0.5, 0.5), .25, .12)}" stroke="#FFFFFF" stroke-width="10"/>')
    # curved category labels (bottom half reversed so text is upright)
    for a0, a1, col, lab in SECTORS:
        mid = (a0 + a1) / 2
        bottom = 100 < mid < 260
        rm = (R0 + R1) / 2 + (-12 if bottom else 12)
        pid = s.uid("arc")
        if not bottom:
            x0, y0 = P(CX, CY, rm, a0 + 2)
            x1, y1 = P(CX, CY, rm, a1 - 2)
            d = f"M{x0:.1f},{y0:.1f} A{rm},{rm} 0 0 1 {x1:.1f},{y1:.1f}"
        else:
            x0, y0 = P(CX, CY, rm, a1 - 2)
            x1, y1 = P(CX, CY, rm, a0 + 2)
            d = f"M{x0:.1f},{y0:.1f} A{rm},{rm} 0 0 0 {x1:.1f},{y1:.1f}"
        s._defs[pid] = f'<path id="{pid}" d="{d}"/>'
        s.add(f'<text font-family="Arial, Helvetica, Arimo, sans-serif" font-size="31" font-weight="700" fill="#FFFFFF" '
              f'dominant-baseline="central" letter-spacing="0.5"><textPath href="#{pid}" startOffset="50%" text-anchor="middle">{lab}</textPath></text>')
    # hub with CNF network
    s.add(f'<circle cx="{CX}" cy="{CY}" r="{R0 - 8}" fill="#FFFFFF" filter="url(#soft_sh)"/>')
    s.add(f'<circle cx="{CX}" cy="{CY}" r="{R0 - 20}" fill="none" stroke="{tint(C["sand"], .2)}" stroke-width="3" stroke-dasharray="2 9" stroke-linecap="round"/>')
    for (x0, y0, x1, y1) in ((-120, -92, 110, -132), (-100, -150, 80, -76), (-60, -168, 30, -70), (30, -170, -40, -72), (-130, -120, 130, -104)):
        s.fibril(CX + x0 * 0.62, CY + y0 * 0.62 - 20, CX + x1 * 0.62, CY + y1 * 0.62 - 20, 7, "sand")
    s.lines(CX, CY + 40, ["CNF-based", "structural materials"], 38, 700, INK, lh=1.15)
    s.text(CX, CY + 118, "cellulose nanofibrils", 21, 400, shade(C["sand"], .45), italic=True)
    # outer items
    for a, fn, lab, col in ITEMS:
        x, y = P(CX, CY, 585, a)
        s.add(f'<circle cx="{x:.1f}" cy="{y - 18:.1f}" r="92" fill="#FFFFFF" stroke="{tint(col, .45)}" stroke-width="3" filter="url(#soft_sh)"/>')
        s.add(f'<g transform="translate({x:.1f},{y - 18:.1f})">{fn(s)}</g>')
        s.text(x, y + 104, lab, 27, 600, TXT)
    return s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", default="out")
    a = ap.parse_args()
    print("wrote", fig_a().save(Path(a.out_dir) / "FigA_CNF结构材料轮盘_BioRender风"))


if __name__ == "__main__":
    main()
