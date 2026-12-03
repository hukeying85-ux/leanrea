#!/usr/bin/env python3
"""FigC — Modes of action of cationic antimicrobial peptides (BioRender style, pure SVG).

a  context: bacterium with an anionic envelope, AMPs attracted electrostatically; magnifier -> interfacial binding
b  barrel-stave pore     c  toroidal pore     d  carpet / detergent-like micellization     e  intracellular targets
Schematic only — no experimental data are encoded.
"""
from __future__ import annotations

import argparse
import math
from pathlib import Path

from brkit import C, INK, MUTED, TXT, Svg, shade, tint

W, H = 2400, 1580


def membrane_panel(s: Svg, x, y, w, h, letter, title, mem_y_off=330, holes=(), thick=118, spacing=26):
    s.panel(x, y, w, h, letter, title)
    my = y + mem_y_off
    # cytoplasm wash under the membrane (rounded bottom like the panel)
    wy = my + thick / 2 - 14
    s.add(f'<path d="M{x+1},{wy} L{x+w-1},{wy} L{x+w-1},{y+h-18} Q{x+w-1},{y+h-1} {x+w-19},{y+h-1} '
          f'L{x+19},{y+h-1} Q{x+1},{y+h-1} {x+1},{y+h-18} Z" fill="{s.lin(tint(C["sky"], .86), tint(C["sky"], .74))}"/>')
    s.text(x + w - 24, y + 84, "Extracellular", 20, 400, MUTED, anchor="end")
    s.text(x + w - 24, y + h - 28, "Cytoplasm", 20, 400, shade(C["sky"], .45), anchor="end")
    x0, x1 = x + 24, x + w - 24
    s.bilayer(lambda t: (x0 + (x1 - x0) * t, my), holes=[((a - x0) / (x1 - x0), (b - x0) / (x1 - x0)) for a, b in holes],
              thick=thick, spacing=spacing)
    return my


def fig_c() -> Svg:
    s = Svg(W, H, bg="#FFFFFF")
    s.title(W / 2, 56, "Modes of action of cationic antimicrobial peptides",
            "electrostatic targeting of anionic bacterial envelopes  →  membrane disruption or intracellular inhibition")

    # ------------------------------------------------------------ a: context + zoom
    ax, ay, aw, ah = 40, 150, 720, 1390
    s.panel(ax, ay, aw, ah, "a", "Electrostatic attraction")
    bx, by = ax + 290, ay + 420
    s.bacterium(bx, by, L=400, W=190, angle=90, color="teal", flagella=False)
    s.text(ax + 60, ay + 92, "Gram-negative bacterium", 22, 700, shade(C["teal"], .35), anchor="start")
    # anionic envelope marks
    for k in range(16):
        t = k / 16 * 2 * math.pi
        # capsule outline approx: rounded rectangle 210 x 470 vertical
        rx, ry = 95 + 26, 200 + 26
        px = bx + rx * math.cos(t) * (1 if abs(math.cos(t)) > .2 else 1)
        py = by + max(-ry, min(ry, (ry + 10) * math.sin(t) * 1.15))
        if abs(math.sin(t)) > .85:
            px = bx + (rx - 30) * math.cos(t)
        s.charge(px, py, "-", 10)
    # peptides drifting in
    for (hx, hy, ang) in ((ax + 560, ay + 210, 30), (ax + 600, ay + 360, -15), (ax + 590, ay + 520, 20),
                          (ax + 560, ay + 680, -35), (ax + 120, ay + 150, 70)):
        s.helix(hx, hy, 92, ang, 13)
    for yy in (ay + 300, ay + 470, ay + 620):
        s.arrow(f"M{ax+530},{yy} Q{ax+490},{yy+10} {ax+455},{yy+18}", C["blue"], 4, head=True)
    # magnifier to the envelope
    sx, sy = bx + 98, by + 120
    cid = s.zoom(sx, sy, 40, ax + aw / 2, ay + 925, 255)
    cx, cy, R = ax + aw / 2, ay + 925, 255
    s.add(f'<g clip-path="url(#{cid})">')
    s.add(f'<rect x="{cx-R}" y="{cy+85}" width="{2*R}" height="{R}" fill="{tint(C["sky"], .8)}"/>')
    s.bilayer(lambda t: (cx - R + 2 * R * t, cy + 40), thick=118, spacing=28)
    for k in range(5):
        s.charge(cx - R + 60 + k * 100, cy - 52, "-", 11)
    s.helix(cx - 95, cy - 30, 140, 0, 18)
    s.helix(cx + 105, cy - 34, 140, 0, 18)
    s.helix(cx + 10, cy - 160, 120, -25, 17)
    s.add("</g>")
    s.text(cx, cy + R + 30, "interfacial binding", 22, 700, INK)
    s.text(cx, cy + R + 60, "cationic face → anionic LPS / phospholipid heads", 19, 400, MUTED)
    # legend
    lx, ly = ax + 60, ay + ah - 44
    s.helix(lx + 40, ly - 60, 80, 0, 13, plus=True)
    s.text(lx + 100, ly - 60, "amphipathic AMP", 20, 400, TXT, anchor="start")
    s.add(f'<rect x="{lx+330}" y="{ly-72}" width="40" height="12" rx="6" fill="{C["blue"]}"/>'
          f'<rect x="{lx+330}" y="{ly-58}" width="40" height="12" rx="6" fill="{C["orange"]}"/>')
    s.text(lx + 380, ly - 72, "cationic face (+)", 18, 400, TXT, anchor="start")
    s.text(lx + 380, ly - 50, "hydrophobic face", 18, 400, TXT, anchor="start")
    s.lipid(lx + 40, ly - 6, 0, 1, 40)
    s.text(lx + 100, ly + 10, "phospholipid", 20, 400, TXT, anchor="start")
    s.charge(lx + 350, ly + 10, "-", 11)
    s.text(lx + 372, ly + 10, "anionic charge", 18, 400, TXT, anchor="start")

    # ------------------------------------------------------------ right grid
    gx, gy, pw, ph, gap = 800, 150, 760, 675, 40
    pos = [(gx, gy), (gx + pw + gap, gy), (gx, gy + ph + gap), (gx + pw + gap, gy + ph + gap)]

    # b barrel-stave
    x, y = pos[0]
    c0 = x + pw / 2
    my = membrane_panel(s, x, y, pw, ph, "b", "Barrel-stave pore", holes=[(c0 - 70, c0 + 70)])
    for dx in (-52, -18, 18, 52):
        s.helix(c0 + dx, my, 150, 90, 15)
    for hx, ang in ((x + 150, 18), (x + 290, -12), (x + 520, 10), (x + 650, -20)):
        s.helix(hx, y + 170, 100, ang, 13)
    for k in range(5):
        s.add(f'<circle cx="{c0 - 20 + (k % 2) * 40}" cy="{my + 120 + k*34}" r="7" fill="{s.soft(C["yellow"])}" stroke="{shade(C["yellow"], .3)}"/>')
    s.arrow(f"M{c0},{my-40} L{c0},{my+260}", tint(C["blue"], .2), 5, dash="10 9")
    s.leader(c0 + 30, my + 190, c0 + 90, my + 210, "ion / ATP leakage", 20)
    s.leader(c0 - 60, my - 66, x + 250, my - 112, "helices line the pore", 20)

    # c toroidal
    x, y = pos[1]
    c0 = x + pw / 2
    my = membrane_panel(s, x, y, pw, ph, "c", "Toroidal pore", holes=[(c0 - 92, c0 + 92)])
    for side in (-1, 1):  # lipid heads bend continuously into the pore
        for k in range(8):
            a = -90 + 180 * k / 7
            px = c0 + side * (80 - 26 * math.cos(math.radians(a)))
            py = my + 56 * math.sin(math.radians(a))
            nx = side * math.cos(math.radians(a))
            ny = 0
            s.lipid(px, py, nx, ny, 30)
    for dx in (-44, 44):
        s.helix(c0 + dx, my, 140, 90 + (8 if dx > 0 else -8), 15)
    for hx, ang in ((x + 140, 14), (x + 300, -18), (x + 560, 20)):
        s.helix(hx, y + 170, 100, ang, 13)
    s.leader(c0 + 82, my - 56, c0 + 130, my - 118, "lipid heads line the pore", 20)
    s.arrow(f"M{c0},{my-40} L{c0},{my+260}", tint(C["blue"], .2), 5, dash="10 9")

    # d carpet
    x, y = pos[2]
    my = membrane_panel(s, x, y, pw, ph, "d", "Carpet model / micellization", holes=[(x + 470, x + pw - 24)])
    for k in range(6):
        s.helix(x + 80 + k * 66, my - 84, 60, 0, 12)
    for (mx, mmy) in ((x + 560, my + 30), (x + 670, my - 70), (x + 640, my + 150)):
        for a in range(0, 360, 30):
            px, py = mx + 44 * math.sin(math.radians(a)), mmy - 44 * math.cos(math.radians(a))
            s.lipid(px, py, -math.sin(math.radians(a)), math.cos(math.radians(a)), 28)
        s.helix(mx, mmy, 34, 45, 9, plus=False)
    s.arrow(f"M{x+420},{my-150} C{x+480},{my-210} {x+540},{my-200} {x+580},{my-130}", "#94A3B8", 5)
    s.text(x + 520, y + 120, "detergent-like micelles", 20, 400, MUTED)
    s.leader(x + 146, my - 98, x + 120, y + 140, "peptide carpet", 20)

    # e intracellular
    x, y = pos[3]
    c0 = x + 200
    my = membrane_panel(s, x, y, pw, ph, "e", "Intracellular targets", mem_y_off=240, holes=[(c0 - 26, c0 + 26)])
    s.helix(c0, my - 120, 80, 90, 13)
    s.helix(c0, my, 110, 90, 13)
    s.arrow(f"M{c0+40},{my-160} L{c0+40},{my+110}", "#94A3B8", 4, dash="8 7")
    s.text(c0 + 60, my - 150, "translocation", 20, 400, MUTED, anchor="start")
    s.ribosome(x + 150, y + 500, 0.9)
    s.helix(x + 222, y + 432, 56, -30, 10, plus=False)
    s.text(x + 150, y + 580, "protein synthesis", 20, 700, shade(C["purple"], .35))
    s.dna(x + 300, y + 560, 300, 24)
    s.helix(x + 420, y + 505, 56, 30, 10, plus=False)
    s.text(x + 450, y + 615, "DNA / RNA synthesis", 20, 700, shade(C["blue"], .3))
    ex, ey = x + 600, y + 400
    s.add(f'<path d="M{ex-50},{ey} C{ex-60},{ey-50} {ex+10},{ey-70} {ex+40},{ey-40} C{ex+80},{ey-20} {ex+70},{ey+40} {ex+20},{ey+46} '
          f'C{ex-20},{ey+52} {ex-44},{ey+36} {ex-50},{ey} Z" fill="{s.soft(C["green"])}" stroke="{shade(C["green"], .3)}" stroke-width="2"/>')
    s.helix(ex - 70, ey - 40, 50, 60, 9, plus=False)
    s.text(ex + 10, ey + 78, "enzymes / chaperones", 20, 700, shade(C["green"], .4))
    return s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", default="out")
    a = ap.parse_args()
    p = fig_c().save(Path(a.out_dir) / "FigC_抗菌肽作用机制_BioRender风")
    print("wrote", p)


if __name__ == "__main__":
    main()
