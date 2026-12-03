#!/usr/bin/env python3
"""FigB — Nanocellulose: from the tree to engineered materials (BioRender-style multiscale zoom chain, pure SVG).

tree -> wood cell wall -> microfibril bundle -> cellulose nanofibrils / H-bonded chains -> assembled materials,
each stage in a circle, linked by magnifier call-outs; scale pills; top-down / bottom-up process arrows.
"""
from __future__ import annotations

import argparse
import math
from pathlib import Path

from brkit import C, INK, MUTED, TXT, Svg, shade, tint

W, H = 2600, 1070
CY, R = 455, 190
XS = [260, 770, 1280, 1790]


def tree(s: Svg, x, y):
    s.add(f'<ellipse cx="{x}" cy="{y+150}" rx="150" ry="22" fill="{tint(C["green"], .75)}"/>')
    s.add(f'<path d="M{x-22},{y+150} L{x-14},{y-10} L{x+14},{y-10} L{x+22},{y+150} Z" fill="{s.lin(shade(C["brown"], .05), shade(C["brown"], .3), vertical=False)}"/>')
    s.add(f'<path d="M{x-6},{y+20} L{x-50},{y-30} M{x+6},{y+40} L{x+52},{y-16}" stroke="{shade(C["brown"], .2)}" stroke-width="10" stroke-linecap="round"/>')
    for cx, cy, r in ((0, -70, 70), (-62, -28, 54), (62, -28, 54), (-34, -112, 48), (38, -110, 50), (0, -18, 52)):
        s.add(f'<circle cx="{x+cx}" cy="{y+cy}" r="{r}" fill="{s.soft(C["green"], (0.35, 0.3), .45, .18)}"/>')


def wood_cells(s: Svg, x, y):
    s.add(f'<rect x="{x-R}" y="{y-R}" width="{2*R}" height="{2*R}" fill="{tint(C["sand"], .2)}"/>')
    r = 46
    for row in range(-5, 6):
        for col in range(-5, 6):
            cx = x + col * r * 1.55 + (r * 0.78 if row % 2 else 0)
            cy = y + row * r * 1.34
            pts = [(cx + r * 0.78 * math.cos(math.radians(60 * k + 30)), cy + r * 0.78 * math.sin(math.radians(60 * k + 30))) for k in range(6)]
            d = "M" + " L".join(f"{a:.1f},{b:.1f}" for a, b in pts) + " Z"
            s.add(f'<path d="{d}" fill="{s.soft("#FFF8EA", (0.4, 0.35), .3, .06)}" stroke="{shade(C["sand"], .25)}" stroke-width="7" stroke-linejoin="round"/>')


def bundle(s: Svg, x, y):
    s.add(f'<rect x="{x-R}" y="{y-R}" width="{2*R}" height="{2*R}" fill="{tint(C["green"], .82)}"/>')
    for k in range(-14, 15):
        off = k * 22
        x0, y0 = x - 260 + off * 0.5, y + 260 + off * 0.9
        s.fibril(x0, y0 - 0, x0 + 400, y0 - 520, 13, "sand")
    for k in range(-4, 5):  # hemicellulose / lignin matrix strands
        yy = y + k * 46
        d = f"M{x-R},{yy} " + " ".join(f"Q{x - R + 40*i + 20},{yy + (14 if i % 2 else -14)} {x - R + 40*(i+1)},{yy}" for i in range(10))
        s.add(f'<path d="{d}" stroke="{C["green"]}" stroke-opacity="0.55" stroke-width="3" fill="none"/>')


def glucan(s: Svg, x0, y0, n=5, w=44):
    for i in range(n):
        cx = x0 + i * w * 1.18
        cy = y0 + (6 if i % 2 else -6)
        pts = [(cx + w / 2 * math.cos(math.radians(60 * k)), cy + w / 2.6 * math.sin(math.radians(60 * k))) for k in range(6)]
        d = "M" + " L".join(f"{a:.1f},{b:.1f}" for a, b in pts) + " Z"
        s.add(f'<path d="{d}" fill="{s.soft(tint(C["sand"], .1))}" stroke="{shade(C["sand"], .45)}" stroke-width="2.5"/>')
        s.add(f'<circle cx="{cx + w/2 + w*0.09:.1f}" cy="{cy:.1f}" r="5" fill="{s.soft(C["red"])}"/>')  # glycosidic O


def cnf(s: Svg, x, y):
    s.add(f'<rect x="{x-R}" y="{y-R}" width="{2*R}" height="{2*R}" fill="#FFFFFF"/>')
    for k, dy in enumerate((-110, -40, 30, 100)):
        glucan(s, x - 150, y + dy, 6, 46)
    for dy in (-75, -5, 65):
        for i in range(6):
            xx = x - 150 + i * 54 + 14
            s.add(f'<line x1="{xx}" y1="{y + dy - 14}" x2="{xx}" y2="{y + dy + 14}" stroke="{C["blue"]}" stroke-width="2.6" stroke-dasharray="4 4"/>')


def materials(s: Svg, x, y):
    w, h = 380, 470
    s.panel(x - w / 2, y - h / 2 + 20, w, h, fill=tint(C["sky"], .93), r=28)
    # bulk plate (isometric)
    px, py = x, y - 120
    top = f"M{px-110},{py} L{px},{py-46} L{px+110},{py} L{px},{py+46} Z"
    s.add(f'<path d="M{px-110},{py} L{px},{py+46} L{px},{py+76} L{px-110},{py+30} Z" fill="{shade(C["sand"], .3)}"/>'
          f'<path d="M{px+110},{py} L{px},{py+46} L{px},{py+76} L{px+110},{py+30} Z" fill="{shade(C["sand"], .18)}"/>'
          f'<path d="{top}" fill="{s.lin(tint(C["sand"], .45), C["sand"], vertical=False)}" stroke="{shade(C["sand"], .3)}" stroke-width="1.5"/>')
    s.text(px, py + 104, "bulk structural plate", 20, 400, TXT)
    # aerogel
    ax, ay = x - 90, y + 110
    s.add(f'<rect x="{ax-58}" y="{ay-58}" width="116" height="116" rx="18" fill="{s.soft("#FFFFFF", (0.3, 0.25), 0, .08)}" stroke="{tint(C["slate"], .4)}" stroke-width="2"/>')
    for (dx, dy, r) in ((-28, -26, 12), (12, -30, 9), (30, 4, 13), (-20, 10, 10), (4, 30, 12), (-34, 34, 7), (26, 34, 7), (0, 0, 6)):
        s.add(f'<circle cx="{ax+dx}" cy="{ay+dy}" r="{r}" fill="{tint(C["sky"], .7)}" stroke="{tint(C["slate"], .35)}" stroke-width="1.5"/>')
    s.text(ax, ay + 88, "aerogel", 20, 400, TXT)
    # transparent film
    fx, fy = x + 90, y + 110
    s.add(f'<path d="M{fx-56},{fy-40} Q{fx},{fy-70} {fx+56},{fy-40} L{fx+56},{fy+50} Q{fx},{fy+20} {fx-56},{fy+50} Z" '
          f'fill="{tint(C["sky"], .55)}" fill-opacity="0.75" stroke="{C["sky"]}" stroke-width="2"/>'
          f'<path d="M{fx-38},{fy-30} Q{fx-6},{fy-46} {fx+24},{fy-36}" stroke="#FFFFFF" stroke-width="6" stroke-linecap="round" opacity="0.8"/>')
    s.text(fx, fy + 88, "optical film", 20, 400, TXT)


def fig_b() -> Svg:
    s = Svg(W, H)
    s.title(W / 2, 62, "Nanocellulose: from the tree to engineered materials",
            "multiscale top-down liberation of cellulose nanofibrils and bottom-up hierarchical assembly")
    stages = [("Tree", "~10 m", C["green"]), ("Wood cell wall", "10–50 μm", C["brown"]),
              ("Microfibril bundle", "20–50 nm", C["teal"]), ("Cellulose chains", "3–5 nm × μm", C["blue"]),
              ("Assembled materials", "mm – m", C["purple"])]
    # stage 1 (plain circle)
    s.add(f'<circle cx="{XS[0]}" cy="{CY}" r="{R}" fill="{tint(C["sky"], .88)}" stroke="#CBD5E1" stroke-width="2.5"/>')
    cid0 = s.uid("clip")
    s._defs[cid0] = f'<clipPath id="{cid0}"><circle cx="{XS[0]}" cy="{CY}" r="{R-2}"/></clipPath>'
    s.add(f'<g clip-path="url(#{cid0})">')
    tree(s, XS[0], CY + 22)
    s.add("</g>")
    sources = [(XS[0] + 8, CY + 70, 22), (XS[1] + 40, CY - 30, 30), (XS[2] + 20, CY + 10, 30)]
    drawers = [wood_cells, bundle, cnf]
    for i, fn in enumerate(drawers):
        sx, sy, sr = sources[i]
        cid = s.zoom(sx, sy, sr, XS[i + 1], CY, R, color="#94A3B8")
        s.add(f'<g clip-path="url(#{cid})">')
        fn(s, XS[i + 1], CY)
        s.add("</g>")
        s.add(f'<circle cx="{XS[i+1]}" cy="{CY}" r="{R}" fill="none" stroke="#CBD5E1" stroke-width="2.5"/>')
    # source marker for the last zoom (drawn on top of stage 3 content)
    s.add(f'<circle cx="{sources[2][0]}" cy="{sources[2][1]}" r="{sources[2][2]}" fill="none" stroke="#94A3B8" stroke-width="2.5"/>')
    # stage 5
    s.block_arrow(XS[3] + R + 26, CY, 120, C["purple"], thick=26, head=40)
    materials(s, 2340, CY - 20)
    # labels + scale pills
    for i, (name, scale, col) in enumerate(stages):
        x = XS[i] if i < 4 else 2340
        yy = CY + R + 52 if i < 4 else CY + 290
        s.text(x, yy, name, 28, 700, INK)
        s.pill(x, yy + 48, scale, col, 20)
    # callout notes
    s.text(XS[2], CY - R - 34, "hemicellulose / lignin matrix", 20, 400, MUTED)
    s.text(XS[3], CY - R - 34, "β-1,4-glucan chains · inter-chain H-bonds", 20, 400, MUTED)
    # process arrows
    y1, y2 = 890, 975
    s.add(f'<path d="M120,{y1-18} L2380,{y1-18} L2380,{y1-34} L2460,{y1} L2380,{y1+34} L2380,{y1+18} L120,{y1+18} Z" '
          f'fill="{s.lin(tint(C["green"], .35), C["blue"], vertical=False)}"/>')
    s.text(1290, y1, "Top-down liberation  ·  mechanical fibrillation / TEMPO oxidation / enzymatic pretreatment", 22, 700, "#FFFFFF")
    s.add(f'<path d="M2460,{y2-18} L220,{y2-18} L220,{y2-34} L140,{y2} L220,{y2+34} L220,{y2+18} L2460,{y2+18} Z" '
          f'fill="{s.lin(tint(C["purple"], .35), C["purple"], vertical=False)}" opacity="0.92"/>')
    s.text(1290, y2, "Bottom-up assembly  ·  hydrogel / layer-by-layer / directional densification → structural materials", 22, 700, "#FFFFFF")
    return s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", default="out")
    a = ap.parse_args()
    print("wrote", fig_b().save(Path(a.out_dir) / "FigB_纳米纤维素多尺度层级_BioRender风"))


if __name__ == "__main__":
    main()
