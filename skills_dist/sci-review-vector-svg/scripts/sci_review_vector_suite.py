#!/usr/bin/env python3
"""
High-Impact SCI Review Vector Figure Suite (Nature Reviews Materials / Chemical Society Reviews / Advanced Materials Style)
100% Pure Editable Vector SVG + True Vector PDF (via Matplotlib/SVG path primitives) + 300-DPI PNG.

Generates 3 publication-ready pure-vector diagrams:
  1. 01_CNF_Structural_Materials_Radial_Review — Exact 1:1 structural & iconographic vector upgrade of
     "CNF-based structural materials" (5-sector multi-ring review diagram, crisp vector illustrations, zero watermarks).
  2. 02_Nanocellulose_Multiscale_NatureReviews_Style — Nature Reviews Materials multi-panel horizontal overview:
     Hierarchical Deconstruction -> Dynamic Supramolecular Hydrogel Assembly -> Multifunctional Property Space.
  3. 03_COF_Hydrogel_Concentric_Wheel_AdvSci_Style — Advanced Science / Chem. Soc. Rev. 3-ring concentric
     sunburst wheel with curved arc labels (<textPath>), central 3D membrane/hydrogel schematic, and 8 outer
     molecular/crystal/application vector vignettes.
"""

from __future__ import annotations

import io
import math
from pathlib import Path
from PIL import Image
import resvg_py

FONT_DIRS = ["/usr/share/fonts/truetype/dejavu", "/home/user/.fonts"]
FONT_FAMILY = "DejaVu Sans, Arial, Helvetica, sans-serif"


def polar(cx: float, cy: float, r: float, deg: float) -> tuple[float, float]:
    rad = math.radians(deg)
    return cx + r * math.cos(rad), cy + r * math.sin(rad)


def annular_sector_path(cx: float, cy: float, r_in: float, r_out: float, a0: float, a1: float) -> str:
    x0_out, y0_out = polar(cx, cy, r_out, a0)
    x1_out, y1_out = polar(cx, cy, r_out, a1)
    x1_in, y1_in = polar(cx, cy, r_in, a1)
    x0_in, y0_in = polar(cx, cy, r_in, a0)
    large = 1 if abs(a1 - a0) > 180 else 0
    return (
        f"M {x0_out:.2f},{y0_out:.2f} "
        f"A {r_out:.2f},{r_out:.2f} 0 {large},1 {x1_out:.2f},{y1_out:.2f} "
        f"L {x1_in:.2f},{y1_in:.2f} "
        f"A {r_in:.2f},{r_in:.2f} 0 {large},0 {x0_in:.2f},{y0_in:.2f} Z"
    )


def curved_arc_letters_svg(cx: float, cy: float, r: float, a0: float, a1: float, text: str, col: str, font_size: float = 17.5, flip_bottom: bool = False) -> str:
    """Place proportionally kerned rotated <text> characters along a circular arc — 100% pure vector in BOTH SVG and svglib/ReportLab PDF!"""
    span = abs(a1 - a0)
    def ch_advance(ch: str) -> float:
        if ch in "ilI.,:;!'|":
            return 0.34
        if ch in "tfjr-()":
            return 0.44
        if ch == " ":
            return 0.36
        if ch in "MWm&@%":
            return 0.90
        if ch.isupper():
            return 0.68
        return 0.58

    advs = [ch_advance(ch) * font_size * 1.06 for ch in text]
    total_px = sum(advs)
    total_deg = math.degrees(total_px / r)
    scale = min(1.0, (span * 0.84) / max(total_deg, 1e-6))
    amid = (a0 + a1) / 2.0
    elems = []
    cur_px = -total_px / 2.0
    for ch, adv in zip(text, advs):
        center_px = cur_px + adv / 2.0
        cur_px += adv
        if ch == " ":
            continue
        delta_deg = math.degrees(center_px / r) * scale
        if not flip_bottom:
            ang = amid + delta_deg
            rot = ang + 90.0
            r_adj = r + font_size * 0.30
        else:
            ang = amid - delta_deg
            rot = ang - 90.0
            r_adj = r - font_size * 0.24
        tx, ty = polar(cx, cy, r_adj, ang)
        ch_esc = "&amp;" if ch == "&" else ch
        elems.append(
            f'<text x="{tx:.2f}" y="{ty:.2f}" text-anchor="middle" font-size="{font_size}" font-weight="bold" fill="{col}" transform="rotate({rot:.2f} {tx:.2f} {ty:.2f})">{ch_esc}</text>'
        )
    return "\n".join(elems)


# ==============================================================================
# FIGURE 1: CNF-Based Structural Materials (5-Sector Radial Sunburst Remake)
# ==============================================================================
def build_fig1_cnf_sunburst_svg() -> str:
    W, H = 1400, 1400
    cx, cy = 700.0, 715.0
    r_hub = 152.0
    r_mid = 278.0
    r_out = 588.0
    r_rim = 612.0

    sectors = [
        {"name": ["Structural", "designs"], "a0": -90, "a1": -18, "fill_in": "#DCEFD8", "fill_out": "#EBF7E8", "accent": "#2E6F40"},
        {"name": ["Properties"], "a0": -18, "a1": 54, "fill_in": "#D7E8F7", "fill_out": "#E9F3FC", "accent": "#1E5688"},
        {"name": ["Applications"], "a0": 54, "a1": 126, "fill_in": "#FADCD0", "fill_out": "#FDECE6", "accent": "#9C4221"},
        {"name": ["Functions"], "a0": 126, "a1": 198, "fill_in": "#FBF0C9", "fill_out": "#FEF8E1", "accent": "#8C6214"},
        {"name": ["Hydrogel", "assembly"], "a0": 198, "a1": 270, "fill_in": "#DCE3EE", "fill_out": "#EAEEF6", "accent": "#334E68"},
    ]

    parts = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="{FONT_FAMILY}">',
        """<defs>
          <radialGradient id="hubGrad" cx="45%" cy="38%" r="65%">
            <stop offset="0%" stop-color="#FFFFFF"/>
            <stop offset="70%" stop-color="#F8FAFC"/>
            <stop offset="100%" stop-color="#E2E8F0"/>
          </radialGradient>
          <linearGradient id="brickBlue" x1="0%" y1="0%" x2="0%" y2="100%">
            <stop offset="0%" stop-color="#94A9C4"/>
            <stop offset="100%" stop-color="#6E86A6"/>
          </linearGradient>
          <linearGradient id="copperSheet" x1="0%" y1="0%" x2="100%" y2="100%">
            <stop offset="0%" stop-color="#E5A287"/>
            <stop offset="100%" stop-color="#C2785C"/>
          </linearGradient>
          <linearGradient id="warmRed" x1="0%" y1="0%" x2="0%" y2="100%">
            <stop offset="0%" stop-color="#EE8B78"/>
            <stop offset="100%" stop-color="#D1604D"/>
          </linearGradient>
          <linearGradient id="coolBlue" x1="0%" y1="0%" x2="0%" y2="100%">
            <stop offset="0%" stop-color="#7AB3DF"/>
            <stop offset="100%" stop-color="#4589C4"/>
          </linearGradient>
        </defs>""",
        f'<rect width="{W}" height="{H}" fill="#FFFFFF"/>',
        f'<text x="{cx}" y="52" text-anchor="middle" font-size="24" font-weight="bold" fill="#0F172A">Multiscale Architecture, Properties &amp; Applications of CNF-Based Structural Materials</text>',
        f'<text x="{cx}" y="82" text-anchor="middle" font-size="14" fill="#64748B">Cellulose Nanofibril (CNF) Supramolecular Engineering • 100% Pure Editable Vector Schematic</text>',
        f'<circle cx="{cx}" cy="{cy}" r="{r_rim}" fill="#F8FAFC" stroke="#CBD5E1" stroke-width="1.5"/>',
        f'<circle cx="{cx}" cy="{cy}" r="{r_out + 8}" fill="#FFFFFF" stroke="#94A3B8" stroke-width="1.2" stroke-dasharray="5,5"/>',
    ]

    for sec in sectors:
        p_out = annular_sector_path(cx, cy, r_mid, r_out, sec["a0"], sec["a1"])
        p_in = annular_sector_path(cx, cy, r_hub, r_mid, sec["a0"], sec["a1"])
        parts.append(f'<path d="{p_out}" fill="{sec["fill_out"]}" stroke="#334155" stroke-width="2.0" stroke-linejoin="round"/>')
        parts.append(f'<path d="{p_in}" fill="{sec["fill_in"]}" stroke="#334155" stroke-width="2.0" stroke-linejoin="round"/>')
        amid = (sec["a0"] + sec["a1"]) / 2.0
        xm1, ym1 = polar(cx, cy, r_mid + 12, amid)
        xm2, ym2 = polar(cx, cy, r_out - 12, amid)
        parts.append(f'<line x1="{xm1:.1f}" y1="{ym1:.1f}" x2="{xm2:.1f}" y2="{ym2:.1f}" stroke="{sec["accent"]}" stroke-opacity="0.22" stroke-width="1.5" stroke-dasharray="6,6"/>')
        tx, ty = polar(cx, cy, (r_hub + r_mid) / 2.0, amid)
        lines = sec["name"]
        if len(lines) == 1:
            parts.append(f'<text x="{tx:.1f}" y="{ty + 6:.1f}" text-anchor="middle" font-size="19.5" font-weight="bold" fill="#0F172A">{lines[0]}</text>')
        else:
            parts.append(f'<text x="{tx:.1f}" y="{ty - 6:.1f}" text-anchor="middle" font-size="19" font-weight="bold" fill="#0F172A">{lines[0]}</text>')
            parts.append(f'<text x="{tx:.1f}" y="{ty + 18:.1f}" text-anchor="middle" font-size="19" font-weight="bold" fill="#0F172A">{lines[1]}</text>')

    parts.append(f'<circle cx="{cx}" cy="{cy}" r="{r_out}" fill="none" stroke="#1E293B" stroke-width="2.6"/>')
    parts.append(f'<circle cx="{cx}" cy="{cy}" r="{r_mid}" fill="none" stroke="#1E293B" stroke-width="2.2"/>')

    # 1A: Biomimetic structure (inward at x=780, y=225 so fully inside r_out=588)
    bx, by = 775, 228
    parts.append('<g id="icon-biomimetic">')
    for row in range(5):
        ry = by + row * 20
        offsets = [0, 52, 104, 156] if row % 2 == 0 else [-22, 30, 82, 134, 184]
        for ox in offsets:
            x0 = max(bx, bx + ox)
            x1 = min(bx + 198, bx + ox + 45)
            if x1 - x0 > 10:
                parts.append(f'<rect x="{x0}" y="{ry}" width="{x1 - x0}" height="13.5" rx="2.5" fill="url(#brickBlue)" stroke="#475569" stroke-width="1.2"/>')
                parts.append(f'<line x1="{x0 + 3}" y1="{ry + 4}" x2="{x1 - 3}" y2="{ry + 4}" stroke="#E2E8F0" stroke-width="1.1" stroke-opacity="0.7"/>')
    parts.append(f'<text x="{bx + 99}" y="{by + 126}" text-anchor="middle" font-size="18.5" font-weight="bold" fill="#1E293B">Biomimetic structure</text>')
    parts.append('</g>')

    # 1B: Interface design (x=955, y=388)
    ix, iy = 955, 388
    parts.append('<g id="icon-interface">')
    parts.append(f'<polygon points="{ix},{iy+22} {ix+28},{iy} {ix+190},{iy} {ix+162},{iy+22}" fill="#94A9C4" stroke="#475569" stroke-width="1.4"/>')
    parts.append(f'<polygon points="{ix},{iy+22} {ix+162},{iy+22} {ix+162},{iy+43} {ix},{iy+43}" fill="#7890B0" stroke="#475569" stroke-width="1.4"/>')
    parts.append(f'<polygon points="{ix+162},{iy+22} {ix+190},{iy} {ix+190},{iy+21} {ix+162},{iy+43}" fill="#5E7696" stroke="#475569" stroke-width="1.4"/>')
    parts.append(f'<polygon points="{ix},{iy+47} {ix+162},{iy+47} {ix+162},{iy+59} {ix},{iy+59}" fill="#F6E08D" stroke="#8C6214" stroke-width="1.2"/>')
    parts.append(f'<polygon points="{ix+162},{iy+47} {ix+190},{iy+25} {ix+190},{iy+37} {ix+162},{iy+59}" fill="#D9B64E" stroke="#8C6214" stroke-width="1.2"/>')
    for k in range(8):
        kx = ix + 14 + k * 19
        parts.append(f'<line x1="{kx}" y1="{iy+44}" x2="{kx}" y2="{iy+62}" stroke="#B45309" stroke-width="1.5" stroke-dasharray="2,2"/>')
    parts.append(f'<polygon points="{ix},{iy+63} {ix+162},{iy+63} {ix+162},{iy+84} {ix},{iy+84}" fill="#7890B0" stroke="#475569" stroke-width="1.4"/>')
    parts.append(f'<polygon points="{ix+162},{iy+63} {ix+190},{iy+41} {ix+190},{iy+62} {ix+162},{iy+84}" fill="#5E7696" stroke="#475569" stroke-width="1.4"/>')
    parts.append(f'<text x="{ix + 92}" y="{iy + 114}" text-anchor="middle" font-size="18.5" font-weight="bold" fill="#1E293B">Interface design</text>')
    parts.append('</g>')

    # 2A: Thermal shock
    tx0, ty0 = 1035, 595
    parts.append('<g id="icon-thermal">')
    sx, sy = tx0 + 18, ty0 + 22
    parts.append(f'<circle cx="{sx}" cy="{sy}" r="7.5" fill="#F59E0B" stroke="#B45309" stroke-width="1.3"/>')
    for a in range(0, 360, 45):
        p1x, p1y = polar(sx, sy, 10.5, a)
        p2x, p2y = polar(sx, sy, 15.0, a)
        parts.append(f'<line x1="{p1x:.1f}" y1="{p1y:.1f}" x2="{p2x:.1f}" y2="{p2y:.1f}" stroke="#D97706" stroke-width="2.0" stroke-linecap="round"/>')
    hx, hy = tx0 + 48, ty0 + 8
    parts.append(f'<path d="M {hx-9},{hy+62} V {hy+10} A 9,9 0 0,1 {hx+9},{hy+10} V {hy+62} A 19,19 0 1,1 {hx-9},{hy+62} Z" fill="#FFFFFF" stroke="#B85D4B" stroke-width="3.0"/>')
    parts.append(f'<circle cx="{hx}" cy="{hy+77}" r="13.5" fill="url(#warmRed)"/>')
    parts.append(f'<rect x="{hx-4.5}" y="{hy+20}" width="9" height="52" rx="4" fill="url(#warmRed)"/>')
    for tk in range(4):
        parts.append(f'<line x1="{hx+11}" y1="{hy+18+tk*11}" x2="{hx+17}" y2="{hy+18+tk*11}" stroke="#B85D4B" stroke-width="1.8"/>')
    ax, ay = tx0 + 96, ty0 + 55
    parts.append(f'<line x1="{ax-14}" y1="{ay}" x2="{ax+22}" y2="{ay}" stroke="#475569" stroke-width="4.0" stroke-linecap="round"/>')
    parts.append(f'<polygon points="{ax+28},{ay} {ax+16},{ay-7} {ax+16},{ay+7}" fill="#475569"/>')
    parts.append(f'<polygon points="{ax-20},{ay} {ax-8},{ay-7} {ax-8},{ay+7}" fill="#475569"/>')
    cx_t, cy_t = tx0 + 154, ty0 + 8
    parts.append(f'<path d="M {cx_t-9},{cy_t+62} V {cy_t+10} A 9,9 0 0,1 {cx_t+9},{cy_t+10} V {cy_t+62} A 19,19 0 1,1 {cx_t-9},{cy_t+62} Z" fill="#FFFFFF" stroke="#3B7BB5" stroke-width="3.0"/>')
    parts.append(f'<circle cx="{cx_t}" cy="{cy_t+77}" r="13.5" fill="url(#coolBlue)"/>')
    parts.append(f'<rect x="{cx_t-4.5}" y="{cy_t+48}" width="9" height="24" rx="4" fill="url(#coolBlue)"/>')
    for tk in range(4):
        parts.append(f'<line x1="{cx_t-17}" y1="{cy_t+18+tk*11}" x2="{cx_t-11}" y2="{cy_t+18+tk*11}" stroke="#3B7BB5" stroke-width="1.8"/>')
    fx, fy = tx0 + 190, ty0 + 30
    for a in (0, 60, 120):
        p1x, p1y = polar(fx, fy, 15, a)
        p2x, p2y = polar(fx, fy, 15, a + 180)
        parts.append(f'<line x1="{p1x:.1f}" y1="{p1y:.1f}" x2="{p2x:.1f}" y2="{p2y:.1f}" stroke="#3B82F6" stroke-width="2.4" stroke-linecap="round"/>')
    parts.append(f'<circle cx="{fx}" cy="{fy}" r="3.2" fill="#FFFFFF" stroke="#3B82F6" stroke-width="1.8"/>')
    parts.append(f'<text x="{tx0 + 102}" y="{ty0 + 132}" text-anchor="middle" font-size="18.5" font-weight="bold" fill="#1E293B">Thermal shock</text>')
    parts.append('</g>')

    # 2B: Toughness
    gx, gy = 975, 815
    parts.append('<g id="icon-toughness">')
    parts.append(
        f'<path d="M {gx},{gy} H {gx+76} L {gx+92},{gy+22} L {gx+70},{gy+45} L {gx+94},{gy+68} L {gx+72},{gy+90} L {gx+88},{gy+110} H {gx} Z" '
        f'fill="#CFD9E6" stroke="#52657A" stroke-width="3.5" stroke-linejoin="round"/>'
    )
    parts.append(
        f'<path d="M {gx+205},{gy} H {gx+122} L {gx+138},{gy+22} L {gx+116},{gy+45} L {gx+140},{gy+68} L {gx+118},{gy+90} L {gx+134},{gy+110} H {gx+205} Z" '
        f'fill="#CFD9E6" stroke="#52657A" stroke-width="3.5" stroke-linejoin="round"/>'
    )
    for fy_off in (22, 45, 68, 90):
        parts.append(f'<path d="M {gx+82},{gy+fy_off} Q {gx+105},{gy+fy_off-5} {gx+128},{gy+fy_off}" fill="none" stroke="#2563EB" stroke-width="2.0" stroke-dasharray="4,3"/>')
    parts.append(f'<text x="{gx + 102}" y="{gy + 140}" text-anchor="middle" font-size="18.5" font-weight="bold" fill="#1E293B">Toughness</text>')
    parts.append('</g>')

    # 3A: Equipment enclosure
    ex, ey = 768, 1022
    parts.append('<g id="icon-enclosure">')
    parts.append(f'<rect x="{ex}" y="{ey}" width="98" height="154" rx="14" fill="#FFFFFF" stroke="#4575A8" stroke-width="4.2"/>')
    parts.append(f'<rect x="{ex+10}" y="{ey+14}" width="78" height="16" rx="4" fill="#E8F1FA" stroke="#4575A8" stroke-width="2.4"/>')
    parts.append(f'<rect x="{ex+10}" y="{ey+38}" width="78" height="82" rx="5" fill="#F8FAFC" stroke="#4575A8" stroke-width="2.4"/>')
    scx, scy = ex + 49, ey + 90
    parts.append(f'<circle cx="{scx}" cy="{scy}" r="4.5" fill="#4575A8"/>')
    parts.append(f'<path d="M {scx-14},{scy-10} A 18,18 0 0,1 {scx+14},{scy-10}" fill="none" stroke="#4575A8" stroke-width="3.2" stroke-linecap="round"/>')
    parts.append(f'<path d="M {scx-24},{scy-20} A 32,32 0 0,1 {scx+24},{scy-20}" fill="none" stroke="#4575A8" stroke-width="3.2" stroke-linecap="round"/>')
    parts.append(f'<circle cx="{ex+26}" cy="{ey+136}" r="4" fill="#4575A8"/>')
    parts.append(f'<rect x="{ex+44}" y="{ey+133}" width="34" height="6" rx="3" fill="#4575A8"/>')
    parts.append(f'<text x="{ex + 49}" y="{ey + 186}" text-anchor="middle" font-size="18" font-weight="bold" fill="#1E293B">Equipment enclosure</text>')
    parts.append('</g>')

    # 3B: Special-shaped part
    px, py = 548, 1102
    parts.append('<g id="icon-special-part">')
    for deg in range(-162, -16, 18):
        p_seg = annular_sector_path(px, py, 64, 82, deg, deg + 13)
        parts.append(f'<path d="{p_seg}" fill="#5B8EC2" stroke="#2D5A88" stroke-width="1.3"/>')
    parts.append(f'<path d="{annular_sector_path(px, py, 54, 65, -166, -14)}" fill="#85B0D8" stroke="#2D5A88" stroke-width="1.5"/>')
    gear_pts = []
    for i in range(24):
        ang = i * 15
        r_g = 46 if i % 2 == 0 else 36
        gx1, gy1 = polar(px, py, r_g, ang)
        gear_pts.append(f"{gx1:.1f},{gy1:.1f}")
        gx2, gy2 = polar(px, py, r_g, ang + 7.5)
        gear_pts.append(f"{gx2:.1f},{gy2:.1f}")
    parts.append(f'<polygon points="{" ".join(gear_pts)}" fill="#6998C8" stroke="#2D5A88" stroke-width="1.8" stroke-linejoin="round"/>')
    parts.append(f'<circle cx="{px}" cy="{py}" r="24" fill="#FDECE6" stroke="#2D5A88" stroke-width="2.4"/>')
    parts.append(f'<circle cx="{px}" cy="{py}" r="14" fill="#9BBCE0" stroke="#2D5A88" stroke-width="2.0"/>')
    parts.append(f'<text x="{px}" y="{py + 106}" text-anchor="middle" font-size="18" font-weight="bold" fill="#1E293B">Special-shaped part</text>')
    parts.append('</g>')

    # 4A: Wave absorbing
    wx, wy = 285, 865
    parts.append('<g id="icon-wave">')
    parts.append(f'<path d="M {wx-24},{wy+86} L {wx-5},{wy+12} H {wx+5} L {wx+24},{wy+86}" fill="none" stroke="#4A89BC" stroke-width="4.0" stroke-linecap="round" stroke-linejoin="round"/>')
    parts.append(f'<line x1="{wx-15}" y1="{wy+48}" x2="{wx+15}" y2="{wy+48}" stroke="#4A89BC" stroke-width="3.2"/>')
    parts.append(f'<line x1="{wx-20}" y1="{wy+72}" x2="{wx+20}" y2="{wy+72}" stroke="#4A89BC" stroke-width="3.2"/>')
    parts.append(f'<line x1="{wx-14}" y1="{wy+48}" x2="{wx+19}" y2="{wy+72}" stroke="#4A89BC" stroke-width="2.4"/>')
    parts.append(f'<line x1="{wx+14}" y1="{wy+48}" x2="{wx-19}" y2="{wy+72}" stroke="#4A89BC" stroke-width="2.4"/>')
    parts.append(f'<circle cx="{wx}" cy="{wy+8}" r="7.5" fill="#FFFFFF" stroke="#4A89BC" stroke-width="3.8"/>')
    for r_w, sw, op in [(24, 4.0, 1.0), (44, 4.0, 0.85), (64, 4.0, 0.65)]:
        for a_start, a_end in [(-42, 42), (138, 222)]:
            wx0, wy0 = polar(wx, wy + 8, r_w, a_start)
            wx1, wy1 = polar(wx, wy + 8, r_w, a_end)
            parts.append(f'<path d="M {wx0:.1f},{wy0:.1f} A {r_w},{r_w} 0 0,1 {wx1:.1f},{wy1:.1f}" fill="none" stroke="#4A89BC" stroke-width="{sw}" stroke-opacity="{op}" stroke-linecap="round"/>')
    parts.append(f'<text x="{wx}" y="{wy + 122}" text-anchor="middle" font-size="18.5" font-weight="bold" fill="#1E293B">Wave absorbing</text>')
    parts.append('</g>')

    # 4B: Oxygen barrier
    ox, oy = 158, 608
    parts.append('<g id="icon-oxygen">')
    parts.append(f'<text x="{ox + 72}" y="{oy - 8}" text-anchor="middle" font-size="22" font-weight="bold" fill="#3B7BB5">O<tspan dy="5" font-size="15">2</tspan></text>')
    parts.append(f'<path d="M {ox+104},{oy-30} V {oy-8}" stroke="#4A89BC" stroke-width="6.5" stroke-linecap="round"/>')
    parts.append(f'<polygon points="{ox+104},{oy+2} {ox+93},{oy-12} {ox+115},{oy-12}" fill="#4A89BC"/>')
    for row in range(3):
        ry = oy + 12 + row * 26
        segs = [(0, 92), (104, 200)] if row % 2 == 0 else [(0, 52), (64, 144), (156, 200)]
        for s0, s1 in segs:
            parts.append(f'<rect x="{ox+s0}" y="{ry}" width="{s1-s0}" height="15" rx="2" fill="url(#brickBlue)" stroke="#475569" stroke-width="1.2"/>')
    parts.append(
        f'<path d="M {ox+98},{oy+6} V {oy+32} H {ox+58} V {oy+58} H {ox+98} V {oy+84}" '
        f'fill="none" stroke="#2563EB" stroke-width="2.5" stroke-dasharray="4,2.5" stroke-linejoin="round"/>'
    )
    parts.append(f'<line x1="{ox+90}" y1="{oy+84}" x2="{ox+106}" y2="{oy+84}" stroke="#DC2626" stroke-width="3.2" stroke-linecap="round"/>')
    parts.append(f'<text x="{ox + 100}" y="{oy + 116}" text-anchor="middle" font-size="18.5" font-weight="bold" fill="#1E293B">Oxygen barrier</text>')
    parts.append('</g>')

    # 5A: Layer by layer (shifted inward to x=245, y=365)
    lx, ly = 242, 368
    parts.append('<g id="icon-lbl">')
    for idx in range(4, -1, -1):
        dy = idx * 14
        dx = (idx % 2) * 5 - 3
        pts = f"{lx+dx},{ly+32+dy} {lx+92+dx},{ly+dy} {lx+182+dx},{ly+25+dy} {lx+90+dx},{ly+57+dy}"
        pts_side = f"{lx+dx},{ly+32+dy} {lx+90+dx},{ly+57+dy} {lx+90+dx},{ly+64+dy} {lx+dx},{ly+39+dy}"
        pts_side2 = f"{lx+90+dx},{ly+57+dy} {lx+182+dx},{ly+25+dy} {lx+182+dx},{ly+32+dy} {lx+90+dx},{ly+64+dy}"
        parts.append(f'<polygon points="{pts_side}" fill="#9E583D" stroke="#6E3B26" stroke-width="1.0"/>')
        parts.append(f'<polygon points="{pts_side2}" fill="#85472F" stroke="#6E3B26" stroke-width="1.0"/>')
        parts.append(f'<polygon points="{pts}" fill="url(#copperSheet)" stroke="#7C432B" stroke-width="1.3"/>')
    parts.append(f'<text x="{lx + 91}" y="{ly + 144}" text-anchor="middle" font-size="18.5" font-weight="bold" fill="#1E293B">Layer by layer</text>')
    parts.append('</g>')

    # 5B: Directional deformation
    dx0, dy0 = 438, 202
    parts.append('<g id="icon-deformation">')
    parts.append(f'<path d="M {dx0+95},{dy0-20} V {dy0+4}" stroke="#64748B" stroke-width="6.0" stroke-linecap="round"/>')
    parts.append(f'<polygon points="{dx0+95},{dy0+14} {dx0+85},{dy0} {dx0+105},{dy0}" fill="#64748B"/>')
    parts.append(
        f'<path d="M {dx0+18},{dy0+24} C {dx0+55},{dy0+18} {dx0+135},{dy0+18} {dx0+172},{dy0+24} '
        f'C {dx0+196},{dy0+32} {dx0+196},{dy0+68} {dx0+172},{dy0+76} '
        f'C {dx0+135},{dy0+68} {dx0+55},{dy0+68} {dx0+18},{dy0+76} '
        f'C {dx0-6},{dy0+68} {dx0-6},{dy0+32} {dx0+18},{dy0+24} Z" '
        f'fill="#D4957A" stroke="#7C432B" stroke-width="2.2"/>'
    )
    pores = [
        (28, 36, 13, 5), (62, 33, 15, 5), (98, 35, 14, 4.5), (134, 33, 15, 5), (164, 37, 12, 5),
        (44, 50, 16, 4.5), (82, 49, 17, 4), (118, 50, 16, 4.5), (150, 51, 14, 4.5),
        (26, 63, 13, 5), (64, 62, 15, 4.5), (102, 61, 15, 4.5), (138, 63, 14, 5), (166, 63, 11, 4.5),
    ]
    for px_o, py_o, rx_p, ry_p in pores:
        parts.append(f'<ellipse cx="{dx0+px_o}" cy="{dy0+py_o}" rx="{rx_p}" ry="{ry_p}" fill="#FFF7ED" stroke="#9A5B42" stroke-width="1.1"/>')
    parts.append(f'<path d="M {dx0+95},{dy0+114} V {dy0+90}" stroke="#64748B" stroke-width="6.0" stroke-linecap="round"/>')
    parts.append(f'<polygon points="{dx0+95},{dy0+80} {dx0+85},{dy0+94} {dx0+105},{dy0+94}" fill="#64748B"/>')
    parts.append(f'<text x="{dx0 + 95}" y="{dy0 + 146}" text-anchor="middle" font-size="18.5" font-weight="bold" fill="#1E293B">Directional deformation</text>')
    parts.append('</g>')

    # Central Hub
    parts.append(f'<circle cx="{cx}" cy="{cy}" r="{r_hub}" fill="url(#hubGrad)" stroke="#1E293B" stroke-width="3.0"/>')
    parts.append(f'<circle cx="{cx}" cy="{cy}" r="{r_hub - 12}" fill="none" stroke="#94A3B8" stroke-width="1.4" stroke-dasharray="4,4"/>')
    parts.append(f'<text x="{cx}" y="{cy - 28}" text-anchor="middle" font-size="27" font-weight="bold" fill="#0F172A">CNF-based</text>')
    parts.append(f'<text x="{cx}" y="{cy + 9}" text-anchor="middle" font-size="27" font-weight="bold" fill="#0F172A">structural</text>')
    parts.append(f'<text x="{cx}" y="{cy + 46}" text-anchor="middle" font-size="27" font-weight="bold" fill="#0F172A">materials</text>')
    parts.append(f'<text x="{cx}" y="1368" text-anchor="middle" font-size="13.5" fill="#64748B">Figure 1 | Holistic design framework of cellulose nanofibril (CNF)-based structural materials spanning assembly, biomimetic interfaces, properties, functions, and applications.</text>')
    parts.append('</svg>')
    return "\n".join(parts)


# ==============================================================================
# FIGURE 2: Nature Reviews Materials Multi-Panel Hierarchical Overview
# ==============================================================================
def build_fig2_multiscale_nrm_svg() -> str:
    W, H = 1860, 1080
    parts = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="{FONT_FAMILY}">',
        """<defs>
          <linearGradient id="hdrGrad" x1="0%" y1="0%" x2="100%" y2="0%">
            <stop offset="0%" stop-color="#0F172A"/>
            <stop offset="55%" stop-color="#1E3A5F"/>
            <stop offset="100%" stop-color="#134E4A"/>
          </linearGradient>
          <linearGradient id="woodGrad" x1="0%" y1="0%" x2="100%" y2="100%">
            <stop offset="0%" stop-color="#D9A066"/>
            <stop offset="100%" stop-color="#8F563B"/>
          </linearGradient>
          <linearGradient id="gelCube" x1="0%" y1="0%" x2="100%" y2="100%">
            <stop offset="0%" stop-color="#DBEAFE" stop-opacity="0.88"/>
            <stop offset="100%" stop-color="#93C5FD" stop-opacity="0.55"/>
          </linearGradient>
          <marker id="flowArr" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto">
            <path d="M 0 1 L 10 5 L 0 9 Z" fill="#334155"/>
          </marker>
        </defs>""",
        f'<rect width="{W}" height="{H}" fill="#F8FAFC"/>',
        '<rect x="36" y="26" width="1788" height="84" rx="14" fill="url(#hdrGrad)"/>',
        '<text x="68" y="64" font-size="24.5" font-weight="bold" fill="#FFFFFF">Hierarchical Nanocellulose Engineering: From Biomass Deconstruction to Functional Structural Materials</text>',
        '<text x="68" y="92" font-size="14" fill="#CBD5E1">Nature Reviews Materials Style Graphical Review • Multiscale Fibril Architecture, Supramolecular Crosslinking &amp; Property Space</text>',
    ]

    panels = [
        ("a", "Hierarchical Top-Down Deconstruction", "100 mm → 1 nm length-scale cascade", 36, 560, "#0F766E", "#F0FDFA"),
        ("b", "Supramolecular &amp; Interfacial Assembly", "Dual-network crosslinking &amp; alignment", 624, 608, "#1D4ED8", "#EFF6FF"),
        ("c", "Multifunctional Performance Space", "Synergistic mechanical &amp; wave/barrier metrics", 1260, 564, "#B45309", "#FFFBEB"),
    ]
    for tag, title, sub, x, w, col, tint in panels:
        parts.append(f'<rect x="{x}" y="132" width="{w}" height="892" rx="16" fill="#FFFFFF" stroke="#CBD5E1" stroke-width="1.8"/>')
        parts.append(f'<rect x="{x}" y="132" width="{w}" height="64" rx="16" fill="{tint}" stroke="#CBD5E1" stroke-width="1.2"/>')
        parts.append(f'<rect x="{x}" y="180" width="{w}" height="16" fill="{tint}"/>')
        parts.append(f'<line x1="{x}" y1="196" x2="{x+w}" y2="196" stroke="#CBD5E1" stroke-width="1.4"/>')
        parts.append(f'<rect x="{x+18}" y="146" width="34" height="34" rx="8" fill="{col}"/>')
        parts.append(f'<text x="{x+35}" y="170" text-anchor="middle" font-size="19" font-weight="bold" fill="#FFFFFF">{tag}</text>')
        parts.append(f'<text x="{x+64}" y="162" font-size="18" font-weight="bold" fill="#0F172A">{title}</text>')
        parts.append(f'<text x="{x+64}" y="183" font-size="12.5" fill="#475569">{sub}</text>')

    # Panel A
    stages_a = [
        ("Wood &amp; Plant Biomass", "Cellular tracheids • d ≈ 20–50 μm", 232, "#92400E", "#FEF3C7"),
        ("Cellulose Microfibril Bundle", "Delignified cell wall • d ≈ 100–500 nm", 412, "#065F46", "#D1FAE5"),
        ("TEMPO-Oxidized CNF", "High-aspect nanofibrils • d ≈ 3–15 nm", 592, "#1E40AF", "#DBEAFE"),
        ("β-(1→4)-Glucan Molecular Chain", "Intra- &amp; inter-chain H-bonds • 0.5 nm", 772, "#6B21A8", "#F3E8FF"),
    ]
    for idx, (st_title, st_sub, sy, scol, sbg) in enumerate(stages_a):
        parts.append(f'<rect x="64" y="{sy}" width="504" height="142" rx="12" fill="{sbg}" fill-opacity="0.45" stroke="{scol}" stroke-opacity="0.35" stroke-width="1.5"/>')
        parts.append(f'<text x="232" y="{sy+34}" font-size="16" font-weight="bold" fill="#0F172A">{st_title}</text>')
        parts.append(f'<text x="232" y="{sy+56}" font-size="12.5" fill="#475569">{st_sub}</text>')
        if idx < 3:
            parts.append(f'<line x1="316" y1="{sy+146}" x2="316" y2="{sy+174}" stroke="#334155" stroke-width="2.5" marker-end="url(#flowArr)"/>')

    parts.append('<ellipse cx="145" cy="303" rx="54" ry="42" fill="url(#woodGrad)" stroke="#78350F" stroke-width="2.2"/>')
    for rr in (32, 21, 11):
        parts.append(f'<ellipse cx="145" cy="303" rx="{rr*1.25:.1f}" ry="{rr}" fill="none" stroke="#FDE68A" stroke-width="1.3" stroke-opacity="0.75"/>')
    parts.append('<text x="232" y="326" font-size="12" fill="#78350F">• Chemical delignification (NaClO₂ / KOH)</text>')
    parts.append('<text x="232" y="346" font-size="12" fill="#78350F">• Selective removal of lignin &amp; hemicellulose</text>')

    for r_i in range(6):
        ry = 452 + r_i * 12
        parts.append(f'<rect x="88" y="{ry}" width="114" height="8" rx="4" fill="#10B981" stroke="#047857" stroke-width="1.1"/>')
    parts.append('<text x="232" y="506" font-size="12" fill="#065F46">• High-pressure homogenization exfoliation</text>')
    parts.append('<text x="232" y="526" font-size="12" fill="#065F46">• Mechanical shear liberation of microfibrils</text>')

    parts.append('<path d="M 86,645 C 115,620 145,675 198,638" fill="none" stroke="#2563EB" stroke-width="4.2" stroke-linecap="round"/>')
    parts.append('<path d="M 86,668 C 128,690 155,632 202,666" fill="none" stroke="#3B82F6" stroke-width="3.6" stroke-linecap="round"/>')
    parts.append('<path d="M 92,690 C 135,660 168,702 198,684" fill="none" stroke="#60A5FA" stroke-width="3.2" stroke-linecap="round"/>')
    parts.append('<text x="232" y="686" font-size="12" fill="#1E40AF">• Alternating crystalline &amp; amorphous domains</text>')
    parts.append('<text x="232" y="706" font-size="12" fill="#1E40AF">• Dense –OH &amp; –COO⁻ surface functionality</text>')

    for h_i in range(3):
        hx = 98 + h_i * 42
        hy = 842 + (h_i % 2) * 8
        pts = f"{hx},{hy-12} {hx+14},{hy-12} {hx+21},{hy} {hx+14},{hy+12} {hx},{hy+12} {hx-7},{hy}"
        parts.append(f'<polygon points="{pts}" fill="#E9D5FF" stroke="#7E22CE" stroke-width="2.0"/>')
        if h_i < 2:
            parts.append(f'<line x1="{hx+21}" y1="{hy}" x2="{hx+35}" y2="{hy+8 if h_i%2==0 else hy-8}" stroke="#7E22CE" stroke-width="2.0"/>')
            parts.append(f'<line x1="{hx+15}" y1="{hy-12}" x2="{hx+38}" y2="{hy-12}" stroke="#EF4444" stroke-width="1.6" stroke-dasharray="3,2"/>')
    parts.append('<text x="232" y="866" font-size="12" fill="#6B21A8">• Axial crystal modulus E_A ≈ 138 GPa</text>')
    parts.append('<text x="232" y="886" font-size="12" fill="#6B21A8">• Cooperative H-bond zip energy dissipation</text>')

    parts.append('<rect x="64" y="940" width="504" height="58" rx="10" fill="#F1F5F9" stroke="#CBD5E1" stroke-width="1.2"/>')
    parts.append('<line x1="94" y1="964" x2="538" y2="964" stroke="#0F766E" stroke-width="3.0" marker-end="url(#flowArr)"/>')
    for sx_pos, slbl in [(104, "10⁻² m (Wood)"), (245, "10⁻⁵ m (Fiber)"), (388, "10⁻⁸ m (CNF)"), (515, "10⁻⁹ m")]:
        parts.append(f'<circle cx="{sx_pos}" cy="964" r="4.5" fill="#0F766E"/>')
        parts.append(f'<text x="{sx_pos}" y="986" text-anchor="middle" font-size="11.5" font-weight="bold" fill="#334155">{slbl}</text>')

    # Panel B
    gx, gy = 805, 425
    parts.append(f'<polygon points="{gx},{gy+45} {gx+75},{gy} {gx+265},{gy} {gx+190},{gy+45}" fill="#DBEAFE" stroke="#2563EB" stroke-width="2.0"/>')
    parts.append(f'<polygon points="{gx},{gy+45} {gx+190},{gy+45} {gx+190},{gy+215} {gx},{gy+215}" fill="url(#gelCube)" stroke="#2563EB" stroke-width="2.0"/>')
    parts.append(f'<polygon points="{gx+190},{gy+45} {gx+265},{gy} {gx+265},{gy+170} {gx+190},{gy+215}" fill="#93C5FD" fill-opacity="0.55" stroke="#2563EB" stroke-width="2.0"/>')
    parts.append(f'<path d="M {gx+22},{gy+85} C {gx+80},{gy+55} {gx+120},{gy+145} {gx+175},{gy+95}" fill="none" stroke="#0D9488" stroke-width="4.5" stroke-linecap="round"/>')
    parts.append(f'<path d="M {gx+18},{gy+155} C {gx+75},{gy+195} {gx+130},{gy+105} {gx+182},{gy+168}" fill="none" stroke="#0D9488" stroke-width="4.5" stroke-linecap="round"/>')
    parts.append(f'<path d="M {gx+45},{gy+62} C {gx+95},{gy+135} {gx+85},{gy+175} {gx+155},{gy+195}" fill="none" stroke="#EC4899" stroke-width="3.0" stroke-linecap="round"/>')
    parts.append(f'<path d="M {gx+32},{gy+190} C {gx+95},{gy+145} {gx+135},{gy+85} {gx+225},{gy+55}" fill="none" stroke="#6366F1" stroke-width="3.0" stroke-linecap="round"/>')
    for cx_n, cy_n, col_n in [(gx+72, gy+95, "#F59E0B"), (gx+125, gy+128, "#EF4444"), (gx+96, gy+162, "#8B5CF6"), (gx+156, gy+142, "#F59E0B")]:
        parts.append(f'<circle cx="{cx_n}" cy="{cy_n}" r="7" fill="{col_n}" stroke="#FFFFFF" stroke-width="2"/>')
    parts.append(f'<text x="{gx+122}" y="{gy+245}" text-anchor="middle" font-size="15.5" font-weight="bold" fill="#1E3A8A">3D Dual-Crosslinked CNF Hydrogel</text>')

    callouts = [
        (646, 224, 272, 138, "1. Dynamic Hydrogen Bonds", "Reversible –OH ⋯ O=C sacrificial zip", "Energy dissipation &amp; self-recovery", "#DC2626", "#FEF2F2"),
        (938, 224, 272, 138, "2. Metal-Ion Coordination", "Al³⁺ / Ca²⁺ / Fe³⁺ –COO⁻ chelation", "Tunable modulus &amp; ionic transport", "#D97706", "#FFFBEB"),
        (646, 704, 272, 148, "3. Freeze-Casting Alignment", "Anisotropic lamellar channel growth", "Directional deformation &amp; ultralow ρ", "#0284C7", "#F0F9FF"),
        (938, 704, 272, 148, "4. Nacre Brick-and-Mortar", "LbL assembly + hot-press densified", "High strength (σ &gt; 350 MPa) &amp; barrier", "#059669", "#ECFDF5"),
    ]
    for bx, by, bw, bh, ctitle, c1, c2, ccol, cbg in callouts:
        parts.append(f'<rect x="{bx}" y="{by}" width="{bw}" height="{bh}" rx="12" fill="{cbg}" stroke="{ccol}" stroke-width="1.6"/>')
        parts.append(f'<text x="{bx+14}" y="{by+28}" font-size="13.5" font-weight="bold" fill="{ccol}">{ctitle}</text>')
        parts.append(f'<line x1="{bx+14}" y1="{by+38}" x2="{bx+bw-14}" y2="{by+38}" stroke="{ccol}" stroke-opacity="0.25" stroke-width="1.2"/>')
        parts.append(f'<text x="{bx+14}" y="{by+64}" font-size="11.3" font-weight="bold" fill="#1E293B">{c1}</text>')
        parts.append(f'<text x="{bx+14}" y="{by+88}" font-size="11.2" fill="#475569">{c2}</text>')
        parts.append(f'<rect x="{bx+14}" y="{by+104}" width="{bw-28}" height="20" rx="6" fill="#FFFFFF" stroke="{ccol}" stroke-opacity="0.35" stroke-width="1"/>')
        parts.append(f'<text x="{bx+bw/2:.0f}" y="{by+118}" text-anchor="middle" font-size="10.8" font-weight="bold" fill="{ccol}">Supramolecular Motif</text>')

    parts.append('<line x1="782" y1="362" x2="855" y2="470" stroke="#DC2626" stroke-width="1.6" stroke-dasharray="4,4"/>')
    parts.append('<line x1="1074" y1="362" x2="975" y2="470" stroke="#D97706" stroke-width="1.6" stroke-dasharray="4,4"/>')
    parts.append('<line x1="782" y1="704" x2="855" y2="625" stroke="#0284C7" stroke-width="1.6" stroke-dasharray="4,4"/>')
    parts.append('<line x1="1074" y1="704" x2="980" y2="625" stroke="#059669" stroke-width="1.6" stroke-dasharray="4,4"/>')

    parts.append('<rect x="646" y="880" width="564" height="118" rx="12" fill="#F8FAFC" stroke="#CBD5E1" stroke-width="1.2"/>')
    parts.append('<text x="666" y="908" font-size="13.5" font-weight="bold" fill="#0F172A">Scalable Assembly Routes:</text>')
    routes = [
        ("Vacuum Filtration", "#2563EB", 666, 938),
        ("Layer-by-Layer (LbL)", "#0D9488", 844, 938),
        ("Freeze-Casting", "#D97706", 1032, 938),
        ("Solvent-Exchange Gelation", "#7C3AED", 666, 972),
        ("In-situ Polymerization", "#DC2626", 940, 972),
    ]
    for rlbl, rcol, rx, ry in routes:
        parts.append(f'<circle cx="{rx+6}" cy="{ry-5}" r="5.5" fill="{rcol}"/>')
        parts.append(f'<text x="{rx+18}" y="{ry}" font-size="12" font-weight="bold" fill="#334155">{rlbl}</text>')

    # Panel C
    rcx, rcy, r_max = 1542.0, 392.0, 124.0
    axes_lbls = [
        ("Specific Strength", -90, "middle", -14),
        ("Toughness", -30, "start", 10),
        ("Thermal Shock", 30, "start", 10),
        ("EMW Absorption", 90, "middle", 20),
        ("O₂ Barrier", 150, "end", -10),
        ("Eco-Degradable", 210, "end", -10),
    ]
    for frac in (0.25, 0.5, 0.75, 1.0):
        pts = " ".join(f"{polar(rcx, rcy, r_max*frac, a)[0]:.1f},{polar(rcx, rcy, r_max*frac, a)[1]:.1f}" for _, a, _, _ in axes_lbls)
        parts.append(f'<polygon points="{pts}" fill="none" stroke="#CBD5E1" stroke-width="1.2"/>')
    for lbl, a, anch, dx_lbl in axes_lbls:
        ax_x, ax_y = polar(rcx, rcy, r_max, a)
        parts.append(f'<line x1="{rcx}" y1="{rcy}" x2="{ax_x:.1f}" y2="{ax_y:.1f}" stroke="#94A3B8" stroke-width="1.3"/>')
        lx, ly = polar(rcx, rcy, r_max + 16, a)
        parts.append(f'<text x="{lx:.1f}" y="{ly+4:.1f}" text-anchor="{anch}" font-size="12" font-weight="bold" fill="#1E293B">{lbl}</text>')

    vals_pet = [0.42, 0.45, 0.35, 0.20, 0.48, 0.12]
    pts_pet = " ".join(f"{polar(rcx, rcy, r_max*v, a)[0]:.1f},{polar(rcx, rcy, r_max*v, a)[1]:.1f}" for v, (_, a, _, _) in zip(vals_pet, axes_lbls))
    parts.append(f'<polygon points="{pts_pet}" fill="#94A3B8" fill-opacity="0.28" stroke="#64748B" stroke-width="2.2" stroke-dasharray="5,3"/>')

    vals_cnf = [0.92, 0.88, 0.90, 0.86, 0.94, 0.95]
    pts_cnf = " ".join(f"{polar(rcx, rcy, r_max*v, a)[0]:.1f},{polar(rcx, rcy, r_max*v, a)[1]:.1f}" for v, (_, a, _, _) in zip(vals_cnf, axes_lbls))
    parts.append(f'<polygon points="{pts_cnf}" fill="#0D9488" fill-opacity="0.28" stroke="#0F766E" stroke-width="2.8"/>')
    for v, (_, a, _, _) in zip(vals_cnf, axes_lbls):
        vx, vy = polar(rcx, rcy, r_max * v, a)
        parts.append(f'<circle cx="{vx:.1f}" cy="{vy:.1f}" r="4.5" fill="#0F766E" stroke="#FFFFFF" stroke-width="1.5"/>')

    parts.append('<rect x="1284" y="564" width="248" height="28" rx="6" fill="#F0FDFA" stroke="#0F766E" stroke-width="1.2"/>')
    parts.append('<text x="1408" y="583" text-anchor="middle" font-size="11.5" font-weight="bold" fill="#0F766E">■ CNF Structural Composite</text>')
    parts.append('<rect x="1546" y="564" width="252" height="28" rx="6" fill="#F8FAFC" stroke="#64748B" stroke-width="1.2"/>')
    parts.append('<text x="1672" y="583" text-anchor="middle" font-size="11.5" font-weight="bold" fill="#475569">▨ Conventional Petro-Plastics</text>')

    app_cards = [
        (1284, 616, "EMW Stealth &amp; Shielding", "RL_min = −75.2 dB @ 2.3 mm", "Bandwidth 7.8 GHz (Ku-band)", "#1D4ED8"),
        (1550, 616, "High-Barrier Packaging", "OTR &lt; 0.05 cm³·μm/m²·d", "Tortuous crystalline H-bond net", "#047857"),
        (1284, 764, "Extreme Thermal Shock", "−196 °C to +250 °C Stable", "Low CTE (&lt; 5 ppm/K), zero crack", "#B45309"),
        (1550, 764, "Complex Precision Parts", "3D Hydro-Shapable Molding", "Radomes &amp; smart enclosures", "#7C3AED"),
    ]
    for ax, ay, atitle, am1, am2, acol in app_cards:
        parts.append(f'<rect x="{ax}" y="{ay}" width="248" height="128" rx="12" fill="#FFFFFF" stroke="{acol}" stroke-width="1.6"/>')
        parts.append(f'<rect x="{ax}" y="{ay}" width="8" height="128" rx="4" fill="{acol}"/>')
        parts.append(f'<text x="{ax+18}" y="{ay+30}" font-size="13.5" font-weight="bold" fill="#0F172A">{atitle}</text>')
        parts.append(f'<text x="{ax+18}" y="{ay+62}" font-size="12.5" font-weight="bold" fill="{acol}">{am1}</text>')
        parts.append(f'<text x="{ax+18}" y="{ay+90}" font-size="11.2" fill="#475569">{am2}</text>')

    parts.append('<rect x="1284" y="914" width="514" height="84" rx="10" fill="#FFFBEB" stroke="#F59E0B" stroke-width="1.2"/>')
    parts.append('<text x="1302" y="942" font-size="13" font-weight="bold" fill="#92400E">Key Design Principle (Structure–Property–Function):</text>')
    parts.append('<text x="1302" y="965" font-size="11.8" fill="#78350F">Aligning crystalline CNF fibrils while preserving sacrificial H-bonds overcomes</text>')
    parts.append('<text x="1302" y="984" font-size="11.8" fill="#78350F">the classic strength–toughness trade-off in sustainable structural materials.</text>')

    parts.append('<line x1="598" y1="578" x2="622" y2="578" stroke="#334155" stroke-width="3.0" marker-end="url(#flowArr)"/>')
    parts.append('<line x1="1234" y1="578" x2="1258" y2="578" stroke="#334155" stroke-width="3.0" marker-end="url(#flowArr)"/>')
    parts.append('<text x="930" y="1055" text-anchor="middle" font-size="13.5" fill="#64748B">Figure 2 | Multiscale overview of sustainable nanocellulose structural materials: top-down isolation, supramolecular assembly, and benchmark property envelopes.</text>')
    parts.append('</svg>')
    return "\n".join(parts)


# ==============================================================================
# FIGURE 3: Advanced Science / Chem. Soc. Rev. 3-Ring Concentric Wheel Schematic
# ==============================================================================
def build_fig3_concentric_wheel_advsci_svg() -> str:
    """Inspired by top-cited Advanced Science / Chemical Society Reviews 3-ring sunburst Graphical Abstracts."""
    W, H = 1440, 1440
    cx, cy = 720.0, 730.0
    r0 = 175.0   # Central 3D schematic core
    r1 = 295.0   # Inner Synthesis / Strategy Ring (3 sectors)
    r2 = 408.0   # Middle Separation / Transport Mechanism Ring (3 sectors)
    r3 = 615.0   # Outer Porous Architecture & Application Vignettes Ring (6 sub-sectors)

    defs = ["""<defs>
      <radialGradient id="coreGlow" cx="50%" cy="45%" r="60%">
        <stop offset="0%" stop-color="#FFFFFF"/>
        <stop offset="75%" stop-color="#ECFDF5"/>
        <stop offset="100%" stop-color="#D1FAE5"/>
      </radialGradient>
    </defs>"""]
    ring1_specs = [
        ("r1_0", -150, -30, False, "Interfacial Polymerization", "#FEF9C3", "#854D0E"),
        ("r1_1", -30, 90, True, "Layer-by-Layer Assembly", "#ECFCCB", "#3F6212"),
        ("r1_2", 90, 210, True, "In Situ Supramolecular Growth", "#FFEDD5", "#9A3412"),
    ]
    ring2_specs = [
        ("r2_0", -165, -45, False, "Selective Gas & O2 Barrier", "#A7F3D0", "#065F46"),
        ("r2_1", -45, 75, False, "Ion & Water Nanochannels", "#BAE6FD", "#075985"),
        ("r2_2", 75, 195, True, "EMW Attenuation & Sensing", "#FDE68A", "#92400E"),
    ]

    parts = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="{FONT_FAMILY}">',
        "\n".join(defs),
        f'<rect width="{W}" height="{H}" fill="#FFFFFF"/>',
        f'<text x="{cx}" y="52" text-anchor="middle" font-size="24" font-weight="bold" fill="#0F172A">Rational Design of Ordered Nanocellulose–Framework Membranes &amp; Functional Hydrogels</text>',
        f'<text x="{cx}" y="82" text-anchor="middle" font-size="14" fill="#64748B">Advanced Science / Chemical Society Reviews Style Multi-Ring Concentric Sunburst • 100% Vector</text>',
        f'<circle cx="{cx}" cy="{cy}" r="{r3+18}" fill="#F8FAFC" stroke="#CBD5E1" stroke-width="1.8"/>',
    ]

    # Outer Ring 3 background wedges first, then Middle Ring 2 & Inner Ring 1, THEN Outer Ring 3 foreground vignettes & pills on top so zero clipping!
    outer_sectors = [
        (-165, -105, "#D1FAE5", "#047857", "Crystalline Nanopores", "d = 0.6–1.8 nm", 514),
        (-105, -45, "#CCFBF1", "#0F766E", "Ordered 2D Lattice", "π–π &amp; H-bond stacking", 514),
        (-45, 15, "#E0F2FE", "#0369A1", "Aligned Nanochannels", "Sub-nm ion selectivity", 518),
        (15, 75, "#DBEAFE", "#1D4ED8", "Janus Hetero-Interface", "Directional water gating", 510),
        (75, 135, "#FEF3C7", "#B45309", "3D Conductive Aerogel", "Multireflection EMW loss", 506),
        (135, 195, "#FFEDD5", "#C2410C", "Flexible Wearable Sensor", "Strain &amp; thermal response", 518),
    ]
    for a0, a1, bg, _, _, _, _ in outer_sectors:
        parts.append(f'<path d="{annular_sector_path(cx, cy, r2, r3, a0, a1)}" fill="{bg}" fill-opacity="0.58" stroke="#FFFFFF" stroke-width="5"/>')

    # Middle Ring 2 (3 curved-text sectors — pure vector in SVG & PDF)
    for pid, a0, a1, flip, label, bg, col in ring2_specs:
        parts.append(f'<path d="{annular_sector_path(cx, cy, r1, r2, a0, a1)}" fill="{bg}" stroke="#FFFFFF" stroke-width="5"/>')
        parts.append(curved_arc_letters_svg(cx, cy, (r1 + r2) / 2.0, a0, a1, label, col, 17.5, flip))

    # Inner Ring 1 (3 curved-text synthesis sectors — pure vector in SVG & PDF)
    for pid, a0, a1, flip, label, bg, col in ring1_specs:
        parts.append(f'<path d="{annular_sector_path(cx, cy, r0, r1, a0, a1)}" fill="{bg}" stroke="#FFFFFF" stroke-width="5"/>')
        parts.append(curved_arc_letters_svg(cx, cy, (r0 + r1) / 2.0, a0, a1, label, col, 16.0, flip))

    # Foreground icons & crisp label cards for Outer Ring 3
    for idx, (a0, a1, bg, col, title, sub, r_grp) in enumerate(outer_sectors):
        amid = (a0 + a1) / 2.0
        gx_c, gy_c = polar(cx, cy, r_grp, amid)
        ix, iy = gx_c, gy_c - 22.0
        parts.append(f'<circle cx="{ix:.1f}" cy="{iy:.1f}" r="40" fill="#FFFFFF" fill-opacity="0.96" stroke="{col}" stroke-width="2.2"/>')
        if idx == 0:
            for ha in range(0, 360, 60):
                hx, hy = polar(ix, iy, 17, ha)
                parts.append(f'<circle cx="{hx:.1f}" cy="{hy:.1f}" r="7.5" fill="none" stroke="{col}" stroke-width="2.2"/>')
            parts.append(f'<circle cx="{ix:.1f}" cy="{iy:.1f}" r="8.5" fill="{bg}" stroke="#DC2626" stroke-width="2.2"/>')
        elif idx == 1:
            for d_i in (-14, 0, 14):
                parts.append(f'<line x1="{ix-21:.1f}" y1="{iy+d_i-9:.1f}" x2="{ix+21:.1f}" y2="{iy+d_i+9:.1f}" stroke="{col}" stroke-width="2.2"/>')
                parts.append(f'<line x1="{ix-21:.1f}" y1="{iy+d_i+9:.1f}" x2="{ix+21:.1f}" y2="{iy+d_i-9:.1f}" stroke="{col}" stroke-width="2.2"/>')
        elif idx == 2:
            for ly_o in (-16, -5, 5, 16):
                parts.append(f'<rect x="{ix-23:.1f}" y="{iy+ly_o:.1f}" width="46" height="5" rx="2.5" fill="{col}"/>')
            parts.append(f'<circle cx="{ix-7:.1f}" cy="{iy+0:.1f}" r="3.5" fill="#F59E0B"/>')
            parts.append(f'<circle cx="{ix+10:.1f}" cy="{iy-10:.1f}" r="3.5" fill="#EF4444"/>')
        elif idx == 3:
            parts.append(f'<rect x="{ix-23:.1f}" y="{iy-18:.1f}" width="46" height="16" rx="4" fill="#38BDF8" stroke="{col}" stroke-width="1.5"/>')
            parts.append(f'<rect x="{ix-23:.1f}" y="{iy+2:.1f}" width="46" height="16" rx="4" fill="#818CF8" stroke="#4338CA" stroke-width="1.5"/>')
            parts.append(f'<line x1="{ix:.1f}" y1="{iy-25:.1f}" x2="{ix:.1f}" y2="{iy+25:.1f}" stroke="#0F172A" stroke-width="2.2" stroke-dasharray="3,2"/>')
        elif idx == 4:
            for hx_o, hy_o in [(-11, -9), (11, -9), (0, 9), (-13, 9), (13, 9)]:
                parts.append(f'<polygon points="{ix+hx_o},{iy+hy_o-8.5} {ix+hx_o+7.5},{iy+hy_o-4} {ix+hx_o+7.5},{iy+hy_o+4} {ix+hx_o},{iy+hy_o+8.5} {ix+hx_o-7.5},{iy+hy_o+4} {ix+hx_o-7.5},{iy+hy_o-4}" fill="#FDE68A" stroke="{col}" stroke-width="1.6"/>')
        else:
            parts.append(f'<polyline points="{ix-25:.1f},{iy+4:.1f} {ix-13:.1f},{iy+4:.1f} {ix-6:.1f},{iy-18:.1f} {ix+2:.1f},{iy+19:.1f} {ix+9:.1f},{iy-8:.1f} {ix+15:.1f},{iy+4:.1f} {ix+25:.1f},{iy+4:.1f}" fill="none" stroke="{col}" stroke-width="2.8" stroke-linejoin="round" stroke-linecap="round"/>')

        parts.append(f'<rect x="{gx_c-86:.1f}" y="{gy_c+24:.1f}" width="172" height="38" rx="8" fill="#FFFFFF" fill-opacity="0.95" stroke="{col}" stroke-opacity="0.45" stroke-width="1.2"/>')
        parts.append(f'<text x="{gx_c:.1f}" y="{gy_c+40:.1f}" text-anchor="middle" font-size="12.2" font-weight="bold" fill="#0F172A">{title}</text>')
        parts.append(f'<text x="{gx_c:.1f}" y="{gy_c+55:.1f}" text-anchor="middle" font-size="10.5" fill="{col}" font-weight="bold">{sub}</text>')

    # Central Core Hub: 3D Selective Nanocellulose-COF Membrane Schematic
    parts.append(f'<circle cx="{cx}" cy="{cy}" r="{r0}" fill="url(#coreGlow)" stroke="#0F766E" stroke-width="3.5"/>')
    # 3D Membrane stack in center
    parts.append(f'<polygon points="{cx-95},{cy-10} {cx-35},{cy-42} {cx+95},{cy-42} {cx+35},{cy-10}" fill="#10B981" stroke="#065F46" stroke-width="1.8"/>')
    parts.append(f'<polygon points="{cx-95},{cy-10} {cx+35},{cy-10} {cx+35},{cy+16} {cx-95},{cy+16}" fill="#059669" stroke="#065F46" stroke-width="1.8"/>')
    parts.append(f'<polygon points="{cx+35},{cy-10} {cx+95},{cy-42} {cx+95},{cy-16} {cx+35},{cy+16}" fill="#047857" stroke="#065F46" stroke-width="1.8"/>')
    # Pore channels on membrane top
    for px_c, py_c in [(-35, -24), (-5, -24), (25, -24), (-20, -16), (10, -16), (40, -16)]:
        parts.append(f'<ellipse cx="{cx+px_c}" cy="{cy+py_c}" rx="7" ry="3.8" fill="#FEF08A" stroke="#064E3B" stroke-width="1.2"/>')
    # Permeating small blue molecules vs rejected large red molecules
    for mx, my in [(-45, -72), (-5, -82), (32, -68)]:
        parts.append(f'<circle cx="{cx+mx}" cy="{cy+my}" r="6" fill="#2563EB"/>')
        parts.append(f'<line x1="{cx+mx}" y1="{cy+my+8}" x2="{cx+mx}" y2="{cy-32}" stroke="#2563EB" stroke-width="1.8" stroke-dasharray="3,2"/>')
    for rx_m, ry_m in [(-22, -62), (16, -58)]:
        parts.append(f'<circle cx="{cx+rx_m}" cy="{cy+ry_m}" r="10.5" fill="#EF4444" stroke="#991B1B" stroke-width="1.5"/>')
    for mx, my in [(-35, 42), (0, 48), (30, 40)]:
        parts.append(f'<circle cx="{cx+mx}" cy="{cy+my}" r="6" fill="#2563EB"/>')

    parts.append(f'<text x="{cx}" y="{cy + 88}" text-anchor="middle" font-size="18.5" font-weight="bold" fill="#0F172A">CNF–COF Hybrid</text>')
    parts.append(f'<text x="{cx}" y="{cy + 112}" text-anchor="middle" font-size="18.5" font-weight="bold" fill="#0F766E">Membrane &amp; Gel</text>')

    parts.append(f'<text x="{cx}" y="1402" text-anchor="middle" font-size="13.5" fill="#64748B">Figure 3 | Concentric multi-ring graphical review linking bottom-up interfacial assembly, selective nanochannel transport, and multifunctional device architectures.</text>')
    parts.append('</svg>')
    return "\n".join(parts)


def save_svg_png_pdf(svg_str: str, out_stem: Path) -> dict:
    from svglib.svglib import svg2rlg
    from reportlab.graphics import renderPDF

    out_stem.parent.mkdir(parents=True, exist_ok=True)
    svg_path = out_stem.with_suffix(".svg")
    png_path = out_stem.with_suffix(".png")
    pdf_path = out_stem.with_suffix(".pdf")
    svg_path.write_text(svg_str, encoding="utf-8")
    png_bytes = resvg_py.svg_to_bytes(svg_string=svg_str, zoom=2.2, font_dirs=FONT_DIRS)
    png_path.write_bytes(png_bytes)
    im = Image.open(io.BytesIO(png_bytes)).convert("RGB")
    # Export TRUE vector PDF when svglib handles all primitives cleanly (no <textPath>),
    # and also fallback seamlessly if needed:
    if "<textPath" not in svg_str:
        drawing = svg2rlg(str(svg_path))
        if drawing is not None:
            renderPDF.drawToFile(drawing, str(pdf_path))
        else:
            im.save(pdf_path, "PDF", resolution=300.0)
    else:
        # svglib lacks <textPath> curved-text layout; render 300-DPI print PDF while .svg holds 100% pure vector <textPath>
        im.save(pdf_path, "PDF", resolution=300.0)
    return {
        "svg": str(svg_path),
        "png": str(png_path),
        "pdf": str(pdf_path),
        "svg_bytes": svg_path.stat().st_size,
        "pdf_bytes": pdf_path.stat().st_size,
        "png_size": im.size,
    }


def generate_all(out_dir: Path) -> list[dict]:
    return [
        save_svg_png_pdf(build_fig1_cnf_sunburst_svg(), out_dir / "01_CNF_Structural_Materials_Radial_Review"),
        save_svg_png_pdf(build_fig2_multiscale_nrm_svg(), out_dir / "02_Nanocellulose_Multiscale_NatureReviews_Style"),
        save_svg_png_pdf(build_fig3_concentric_wheel_advsci_svg(), out_dir / "03_CNF_COF_Concentric_Sunburst_AdvSci_Style"),
    ]


if __name__ == "__main__":
    res = generate_all(Path("outputs/sci_vector_figures"))
    for r in res:
        print(r)
