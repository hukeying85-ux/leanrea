#!/usr/bin/env python3
"""
amp_elements_biorender.py — pure-graphics (NO TEXT) BioRender-style review figure.

Three soft-gradient panels connected by arrows:
  A) data curation / sequence space  (database cylinders, amino-acid chain)
  B) AI/ML screening                 (chip with embedded network, candidate helices, funnel)
  C) mechanism & validation          (bacterial cross-section, barrel-stave pore,
                                     carpet membrane thinning, RBC, test tubes)

Honesty: purely illustrative schematic. It encodes no measured data. Any metrics
live in the companion JSON report (C4), which also carries the synthetic-data scope note.

Outputs: SVG (vector), PDF, PNG (300 dpi) into --out-dir.
"""
import argparse, math, os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
from matplotlib.patches import (FancyBboxPatch, FancyArrowPatch, Ellipse, Circle,
                                Polygon, PathPatch, Wedge, Rectangle, Arc)
from matplotlib.path import Path
from matplotlib.colors import LinearSegmentedColormap, to_rgba
import numpy as np

C = dict(deep="#0F4C5C", teal="#16697A", teal2="#489FB5", aqua="#A9D6E5",
         coral="#E3645F", coral2="#F08080", sand="#E9A03B", sand2="#F4C95D",
         green="#2A9D8F", green2="#8FD3C7", purple="#7B5EA3", purple2="#B9A7DE",
         ink="#20323C", panel="#FFFFFF", edge="#C9D6DC")

def bg_gradient(ax):
    # pure-vector background: solid wash + large low-alpha vector blobs (no embedded bitmap)
    ax.add_patch(Rectangle((0, 0), 16, 9, fc="#F5F6EE", ec="none", zorder=0))
    ax.add_patch(Circle((2.6, 8.6), 3.1, fc="#E9F0EC", ec="none", zorder=0.1))
    ax.add_patch(Circle((13.6, 0.2), 3.3, fc="#EDF0F4", ec="none", zorder=0.1))

def soft_blob(ax, cx, cy, r, color, alpha=0.10, z=0.5):
    ax.add_patch(Circle((cx, cy), r, color=color, alpha=alpha, lw=0, zorder=z))

def panel(ax, x, y, w, h, accent, z=1):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.06,rounding_size=0.32",
                                fc=C["panel"], ec=accent, lw=2.6, alpha=0.97, zorder=z))
    ax.add_patch(FancyBboxPatch((x+0.16, y+h-0.34), w-0.32, 0.16,
                                boxstyle="round,pad=0.02,rounding_size=0.08",
                                fc=accent, ec="none", alpha=0.16, zorder=z+0.1))

def arrow(ax, x1, x2, y=4.5):
    ax.add_patch(FancyArrowPatch((x1, y), (x2, y), arrowstyle="-|>", mutation_scale=34,
                                 lw=3.2, color=C["deep"], alpha=0.85, zorder=6))

def amino_chain(ax, x0, y0, n, amp, color_set, seed=0, scale=0.16, z=4, arrow_end=False):
    rng = np.random.default_rng(seed)
    xs = np.linspace(x0, x0 + n * scale * 1.28, n)
    ys = y0 + amp * np.sin(np.linspace(0, 3.1 * np.pi, n))
    ax.plot(xs, ys, color=C["ink"], lw=1.4, alpha=0.55, zorder=z-0.1)
    for i, (x, y) in enumerate(zip(xs, ys)):
        col = color_set[rng.integers(len(color_set))]
        ax.add_patch(Circle((x, y), scale * 0.62, fc=col, ec="white", lw=1.5, zorder=z))
        ax.add_patch(Circle((x - scale * 0.2, y + scale * 0.2), scale * 0.2,
                            fc="white", alpha=0.75, lw=0, zorder=z + 0.1))
    return xs[-1], ys[-1]

AA_SET = ["#E3645F", "#E9A03B", "#2A9D8F", "#489FB5", "#7B5EA3", "#F4C95D", "#8FD3C7"]

def helix(ax, cx, cy, length=1.5, r=0.30, color=C["teal"], angle=0, z=5, segments=7):
    t = np.linspace(0, 1, 80)
    xs = (t - 0.5) * length
    ys = r * np.sin(t * segments * np.pi)
    th = math.radians(angle)
    R = np.array([[math.cos(th), -math.sin(th)], [math.sin(th), math.cos(th)]])
    pts = R @ np.vstack([xs, ys])
    ax.plot(cx + pts[0], cy + pts[1], color=color, lw=3.0, zorder=z)
    for i in range(segments + 1):
        tt = i / segments
        px = (tt - 0.5) * length
        py = r * np.sin(tt * segments * np.pi)
        p = R @ np.array([px, py])
        ax.add_patch(Circle((cx + p[0], cy + p[1]), 0.055, fc="white", ec=color, lw=1.6, zorder=z + 0.1))
    # side-chain ticks
    for i in range(segments):
        tt = (i + 0.5) / segments
        px = (tt - 0.5) * length
        py = r * np.sin(tt * segments * np.pi)
        nvec = R @ np.array([0, math.cos(tt * segments * np.pi)])
        p0 = R @ np.array([px, py])
        p1 = p0 + 0.34 * nvec * (1 if py >= 0 else -1)
        ax.plot([cx + p0[0], cx + p1[0]], [cy + p0[1], cy + p1[1]],
                color=color, lw=1.6, alpha=0.8, zorder=z)

def database(ax, cx, cy, w, h, color, z=4):
    eh = 0.30
    ax.add_patch(Ellipse((cx, cy + h / 2), w, eh * 2, fc=color, ec="white", lw=1.6, zorder=z))
    ax.add_patch(Rectangle((cx - w / 2, cy - h / 2), w, h, fc=color, ec="none", alpha=0.82, zorder=z - 0.1))
    ax.add_patch(Ellipse((cx, cy - h / 2), w, eh * 2, fc=color, ec="white", lw=1.6, alpha=0.82, zorder=z))
    for i, yy in enumerate([cy + h * 0.16, cy - h * 0.16]):
        ax.plot([cx - w * 0.32, cx + w * 0.32], [yy, yy], color="white", lw=2.0, alpha=0.85, zorder=z + 0.1)

def chip(ax, cx, cy, size=2.1, z=4):
    s = size
    ax.add_patch(FancyBboxPatch((cx - s/2, cy - s/2), s, s,
                 boxstyle="round,pad=0.03,rounding_size=0.16",
                 fc="#123B4F", ec="#0B2A3A", lw=2.2, zorder=z))
    ax.add_patch(FancyBboxPatch((cx - s/2 + 0.22, cy - s/2 + 0.22), s - 0.44, s - 0.44,
                 boxstyle="round,pad=0.02,rounding_size=0.12",
                 fc="#1B4B63", ec="none", zorder=z + 0.1))
    # pins
    pin_len, pin_w = 0.24, 0.075
    n = 6
    for side, (dx, dy, ang) in enumerate([(1, 0, 0), (-1, 0, 0), (0, 1, 90), (0, -1, 90)]):
        for i in range(n):
            t = (i - (n - 1) / 2) * (s * 0.8 / (n - 1))
            if side < 2:
                px, py = cx + dx * (s / 2), cy + t
                ax.add_patch(Rectangle((px - (pin_len if side == 0 else 0), py - pin_w / 2),
                                       pin_len, pin_w, angle=0, fc="#C7D3DA", ec="none", zorder=z - 0.1))
            else:
                px, py = cx + t, cy + dy * (s / 2)
                ax.add_patch(Rectangle((px - pin_w / 2, py - (pin_len if side == 2 else 0)),
                                       pin_w, pin_len, fc="#C7D3DA", ec="none", zorder=z - 0.1))
    # mini network inside chip
    layer_x = [cx - s*0.26, cx, cx + s*0.26]
    layer_y = [[cy - s*0.22, cy, cy + s*0.22],
               [cy - s*0.28, cy - s*0.093, cy + s*0.093, cy + s*0.28],
               [cy - s*0.16, cy, cy + s*0.16]]
    for li in range(2):
        for y1 in layer_y[li]:
            for y2 in layer_y[li + 1]:
                ax.plot([layer_x[li], layer_x[li + 1]], [y1, y2], color="#7FD4C1",
                        lw=1.1, alpha=0.65, zorder=z + 0.2)
    for li, ys in enumerate(layer_y):
        for y in ys:
            ax.add_patch(Circle((layer_x[li], y), 0.085, fc="#8FD3C7" if li else "#F4C95D",
                                ec="white", lw=1.0, zorder=z + 0.3))

def funnel(ax, cx, cy, w=1.35, h=1.0, z=4):
    v = [(cx - w/2, cy + h/2), (cx + w/2, cy + h/2), (cx + w*0.16, cy - h*0.12),
         (cx + w*0.16, cy - h/2), (cx - w*0.16, cy - h/2), (cx - w*0.16, cy - h*0.12)]
    ax.add_patch(Polygon(v, closed=True, fc=C["sand"], ec="white", lw=2.0, alpha=0.95, zorder=z))
    ax.add_patch(Polygon([(cx - w/2, cy + h/2), (cx + w/2, cy + h/2), (cx + w*0.36, cy + h*0.16), (cx - w*0.36, cy + h*0.16)],
                         closed=True, fc="#F4C95D", ec="white", lw=1.6, zorder=z + 0.1))

def star(ax, x, y, r=0.17, color=C["sand2"], z=6):
    angs = np.linspace(0, 2 * np.pi, 11)[:-1] + np.pi / 2
    rr = np.where(np.arange(10) % 2 == 0, r, r * 0.45)
    pts = np.column_stack([x + rr * np.cos(angs), y + rr * np.sin(angs)])
    ax.add_patch(Polygon(pts, closed=True, fc=color, ec="white", lw=1.3, zorder=z))

def check_dot(ax, x, y, r=0.20, color=C["green"], z=6):
    ax.add_patch(Circle((x, y), r, fc=color, ec="white", lw=1.8, zorder=z))
    ax.plot([x - r*0.45, x - r*0.1, x + r*0.5], [y, y - r*0.35, y + r*0.4],
            color="white", lw=2.2, solid_capstyle="round", zorder=z + 0.1)

def bacterium(ax, cx, cy, w=2.6, h=1.45, z=4):
    # outer capsule
    ax.add_patch(Ellipse((cx, cy), w + 0.62, h + 0.62, fc="#F6E7C1", ec="#E3C878",
                         lw=1.6, alpha=0.75, zorder=z))
    # outer membrane / inner membrane (double ring)
    ax.add_patch(Ellipse((cx, cy), w, h, fc="#FBE3D3", ec=C["coral"], lw=3.0, zorder=z + 0.1))
    ax.add_patch(Ellipse((cx, cy), w - 0.55, h - 0.55, fc="#FDF3E7", ec=C["sand"], lw=2.4, zorder=z + 0.2))
    ax.add_patch(Ellipse((cx, cy), w - 1.1, h - 1.1, fc="#EBF4F6", ec=C["teal"], lw=2.6, zorder=z + 0.3))
    # peptidoglycan cross-links between inner rings
    for ang in np.linspace(0, 2 * np.pi, 10, endpoint=False):
        a, b = ang - 0.13, ang + 0.13
        for sgn in (1, -1):
            x1 = cx + (w/2 - 0.02) * math.cos(a); y1 = cy + (h/2 - 0.02) * math.sin(a)
            x2 = cx + (w/2 - 0.53) * math.cos(a + 0.15 * sgn); y2 = cy + (h/2 - 0.53) * math.sin(a + 0.15 * sgn)
            ax.plot([x1, x2], [y1, y2], color=C["coral"], lw=1.3, alpha=0.4, zorder=z + 0.25)
    # nucleoid: loose DNA squiggle
    t = np.linspace(0, 4 * np.pi, 160)
    dx = cx * 0 + (w * 0.26) * np.cos(t) * np.sin(t / 2 + 0.6)
    dy = (h * 0.22) * np.sin(t * 1.35) - 0.06
    ax.plot(cx + dx, cy + dy, color=C["purple"], lw=2.6, alpha=0.85, zorder=z + 0.4)
    # ribosome dots
    rng = np.random.default_rng(7)
    for _ in range(16):
        px, py = cx + rng.uniform(-w*0.3, w*0.3), cy + rng.uniform(-h*0.22, h*0.22)
        if (px - cx) ** 2 / (w*0.36) ** 2 + (py - cy) ** 2 / (h*0.27) ** 2 < 1:
            ax.add_patch(Circle((px, py), 0.062, fc=C["teal2"], ec="white", lw=0.7, alpha=0.9, zorder=z + 0.4))
    # pili / fimbriae around capsule
    for ang in np.linspace(0, 2 * np.pi, 30, endpoint=False):
        x0 = cx + (w/2 + 0.26) * math.cos(ang); y0 = cy + (h/2 + 0.26) * math.sin(ang)
        x1 = cx + (w/2 + 0.42) * math.cos(ang); y1 = cy + (h/2 + 0.42) * math.sin(ang)
        ax.plot([x0, x1], [y0, y1], color="#D9A05B", lw=1.2, alpha=0.6, zorder=z - 0.05)

def barrel_stave_pore(ax, cx, cy, z=6):
    # 8 helices standing perpendicular to the membrane, ring-shaped pore
    n = 8
    R = 0.34
    for i in range(n):
        ang = i * 2 * np.pi / n + np.pi / 8
        px, py = cx + R * math.cos(ang), cy + R * math.sin(ang) * 0.5
        body_h = 0.66
        ax.add_patch(FancyBboxPatch((px - 0.075, py - body_h / 2), 0.15, body_h,
                     boxstyle="round,pad=0.01,rounding_size=0.075",
                     fc=C["purple"] if i % 2 else C["purple2"], ec="white", lw=1.0,
                     alpha=0.96, zorder=z))
        for k in range(3):
            yy = py - body_h/2 + (k + 0.5) * body_h / 3
            ax.plot([px - 0.042, px + 0.042], [yy, yy], color="white", lw=1.1, alpha=0.9, zorder=z + 0.1)
    ax.add_patch(Ellipse((cx, cy), R * 0.95, R * 0.5, fc="#FFFFFF", ec=C["purple"],
                         lw=1.4, alpha=0.92, zorder=z + 0.2))

def carpet_peptides(ax, cx, cy, z=6):
    # a fan of helices lying flat on membrane = carpet model
    for i, ang in enumerate([-38, -18, 2, 22, 42]):
        helix(ax, cx + i * 0.46 - 0.92, cy, length=0.62, r=0.085,
              color=C["green"], angle=ang, z=z, segments=4)

def red_blood_cell(ax, cx, cy, r=0.34, broken=False, z=5):
    ax.add_patch(Circle((cx, cy), r, fc="#D64550", ec="white", lw=2.0, zorder=z))
    ax.add_patch(Circle((cx, cy), r * 0.45, fc="#F2A1A6", ec="none", zorder=z + 0.1))
    if broken:
        crack = [(cx - r*0.15, cy + r*0.95), (cx + r*0.05, cy + r*0.4), (cx - r*0.25, cy + r*0.02),
                 (cx + r*0.12, cy - r*0.4), (cx - r*0.05, cy - r*0.9)]
        ax.plot([p[0] for p in crack], [p[1] for p in crack], color="white", lw=2.4, zorder=z + 0.2)

def test_tube(ax, cx, cy, h=1.15, w=0.40, fill=C["aqua"], bubbles=3, z=5, tilt=0):
    body = FancyBboxPatch((cx - w/2, cy - h/2), w, h,
                          boxstyle="round,pad=0.01,rounding_size=0.19",
                          fc="#FFFFFF", ec=C["edge"], lw=2.2, alpha=0.9, zorder=z)
    ax.add_patch(body)
    fh = h * 0.52
    ax.add_patch(FancyBboxPatch((cx - w/2 + 0.035, cy - h/2 + 0.035), w - 0.07, fh,
                 boxstyle="round,pad=0.01,rounding_size=0.15",
                 fc=fill, ec="none", alpha=0.85, zorder=z + 0.1))
    ax.add_patch(Rectangle((cx - w/2 - 0.05, cy + h/2 - 0.02), w + 0.1, 0.075,
                           fc=C["edge"], ec="none", zorder=z + 0.1))
    rng = np.random.default_rng(11)
    for _ in range(bubbles):
        ax.add_patch(Circle((cx + rng.uniform(-w*0.22, w*0.22), cy - h/2 + 0.18 + rng.uniform(0, fh*0.6)),
                            0.035, fc="white", alpha=0.8, lw=0, zorder=z + 0.2))

def petri(ax, cx, cy, r=0.62, z=5, colonies=7):
    ax.add_patch(Circle((cx, cy), r, fc="#FFFFFF", ec=C["edge"], lw=2.2, zorder=z))
    ax.add_patch(Circle((cx, cy), r * 0.78, fc="#FBF3E4", ec="none", zorder=z + 0.1))
    rng = np.random.default_rng(5)
    for _ in range(colonies):
        ang, rr = rng.uniform(0, 2*np.pi), rng.uniform(0.1, r*0.62)
        ax.add_patch(Circle((cx + rr*math.cos(ang), cy + rr*math.sin(ang)), 0.075,
                            fc=C["sand2"], ec="#D9A05B", lw=1.0, zorder=z + 0.2))

def magnifier(ax, cx, cy, r=0.5, z=5):
    ax.add_patch(Circle((cx, cy), r, fc="#DDF0F5", ec=C["teal"], lw=3.0, alpha=0.55, zorder=z))
    ax.add_patch(Circle((cx, cy), r, fc="none", ec=C["teal"], lw=3.0, zorder=z + 0.1))
    ax.plot([cx + r*0.72, cx + r*1.35], [cy - r*0.72, cy - r*1.35],
            color=C["deep"], lw=5.2, solid_capstyle="round", zorder=z + 0.1)

def hairpin(ax, cx, cy, scale=1.0, z=4):
    t = np.linspace(0, 1, 60)
    xs = (t - 0.5) * 1.6 * scale
    ys = 0.55 * scale * np.sin(t * 2 * np.pi)
    ax.plot(cx + xs, cy + ys, color=C["teal2"], lw=2.2, zorder=z)
    for tt in np.linspace(0.06, 0.94, 9):
        px = (tt - 0.5) * 1.6 * scale
        py = 0.55 * scale * np.sin(tt * 2 * np.pi)
        ax.plot([cx + px, cx + px], [cy + py - 0.12, cy + py + 0.12],
                color=C["teal"], lw=1.6, alpha=0.85, zorder=z + 0.1)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", default=".")
    args = ap.parse_args()
    os.makedirs(args.out_dir, exist_ok=True)

    fig = plt.figure(figsize=(16, 9), dpi=300)
    ax = fig.add_axes([0, 0, 1, 1]); ax.set_xlim(0, 16); ax.set_ylim(0, 9); ax.axis("off")

    bg_gradient(ax)
    # ambient blobs
    for cx, cy, r, col in [(1.1, 8.4, 1.7, C["aqua"]), (15.0, 8.6, 1.9, C["purple2"]),
                           (0.7, 0.7, 1.5, C["sand2"]), (15.4, 0.6, 1.6, C["green2"])]:
        soft_blob(ax, cx, cy, r, col, 0.22)

    # ---------- panels ----------
    panel(ax, 0.55, 1.15, 4.35, 6.7, C["teal"])     # A
    panel(ax, 5.85, 1.15, 4.35, 6.7, C["sand"])     # B
    panel(ax, 11.15, 1.15, 4.35, 6.7, C["coral"])   # C
    arrow(ax, 4.98, 5.77); arrow(ax, 10.28, 11.07)

    # ================= PANEL A : data curation =================
    # three database cylinders
    database(ax, 1.55, 6.55, 1.15, 0.85, C["teal"])
    database(ax, 2.95, 6.55, 1.15, 0.85, C["purple"])
    database(ax, 2.25, 5.35, 1.15, 0.85, C["green"])
    # check marks on two DBs (curated)
    check_dot(ax, 2.08, 6.95, 0.17, C["green"]); check_dot(ax, 3.48, 6.95, 0.17, C["green"])
    # amino-acid sequences drifting out, joining one chain
    amino_chain(ax, 1.0, 4.15, 7, 0.30, AA_SET, seed=1, scale=0.155)
    amino_chain(ax, 1.05, 3.15, 9, 0.26, AA_SET, seed=2, scale=0.135)
    amino_chain(ax, 1.15, 2.15, 6, 0.24, AA_SET, seed=3, scale=0.15)
    # a folded helix motif + hairpin (candidate folds)
    helix(ax, 2.35, 1.62, length=1.9, r=0.20, color=C["teal"], angle=0, segments=6)
    # magnifier over sequence space
    magnifier(ax, 4.0, 4.35, 0.42)

    # ================= PANEL B : AI screening =================
    chip(ax, 8.0, 5.6, size=2.15)
    # candidates entering from the left side of panel
    amino_chain(ax, 6.15, 4.15, 5, 0.2, AA_SET, seed=4, scale=0.135)
    # funnel below chip
    funnel(ax, 8.0, 3.15, w=1.3, h=1.05)
    # three candidate helices dropping out of funnel; one is starred (hit)
    helix(ax, 7.15, 1.95, length=0.85, r=0.13, color=C["purple"], angle=78, segments=4)
    helix(ax, 8.0, 1.9,  length=0.95, r=0.14, color=C["teal"],   angle=82, segments=4)
    helix(ax, 8.85, 1.95, length=0.85, r=0.13, color=C["green"],  angle=74, segments=4)
    star(ax, 8.0, 1.28, 0.16)
    # down-arrow chip -> funnel
    ax.add_patch(FancyArrowPatch((8.0, 4.42), (8.0, 3.78), arrowstyle="-|>",
                 mutation_scale=26, lw=2.6, color=C["deep"], alpha=0.8, zorder=6))
    # tiny sparkles around chip (model "thinking")
    for sx, sy, sr in [(6.35, 6.75, 0.09), (9.7, 6.55, 0.08), (9.85, 4.6, 0.07), (6.2, 5.1, 0.075)]:
        star(ax, sx, sy, sr, C["sand2"], z=5)

    # ================= PANEL C : mechanism & assays =================
    # bacterium centre-left of panel
    bacterium(ax, 12.35, 5.55, w=2.55, h=1.35, z=4)
    # barrel-stave pore on top hemisphere
    barrel_stave_pore(ax, 12.35, 6.22)
    # carpet-model helices lying along membrane bottom
    carpet_peptides(ax, 12.35, 4.33)
    # red blood cells: intact vs lysed (hemolysis concept)
    red_blood_cell(ax, 11.55, 2.75, broken=False)
    red_blood_cell(ax, 12.5, 2.75, broken=True)
    red_blood_cell(ax, 13.45, 2.75, broken=False)
    # test tubes: blue assay liquid & red hemolysis liquid
    test_tube(ax, 14.55, 2.35, h=1.35, w=0.42, fill=C["aqua"], bubbles=4)
    test_tube(ax, 15.25, 2.35, h=1.35, w=0.42, fill=C["coral2"], bubbles=2)
    # petri dish above tubes (MIC plate concept)
    petri(ax, 14.9, 4.35, r=0.55, colonies=6)
    # small helix with plus-charge dots approaching bacterium (cationic AMP)
    helix(ax, 12.35, 7.62, length=1.45, r=0.14, color=C["purple"], angle=0, segments=5)
    for px in [11.75, 12.35, 12.95]:
        ax.add_patch(Circle((px, 7.28), 0.055, fc="#FF8FA3", ec="white", lw=0.8, zorder=6))

    # corner molecule doodles (outside panels)
    for cx, cy in [(0.32, 8.55), (15.65, 8.6)]:
        for k, (dx, dy) in enumerate([(0, 0), (0.18, 0.1), (0.09, 0.28)]):
            ax.add_patch(Circle((cx + dx, cy + dy), 0.05, fc=C["ink"], alpha=0.5, zorder=3))
        ax.plot([cx, cx + 0.18, cx + 0.09, cx], [cy, cy + 0.1, cy + 0.28, cy],
                color=C["ink"], lw=1.1, alpha=0.45, zorder=3)

    fig.savefig(os.path.join(args.out_dir, "C1_CPU_机器学习筛选抗菌肽_综述图.svg"),
                bbox_inches=None, pad_inches=0, metadata={"Creator": "leanrea amp_elements_biorender.py"})
    fig.savefig(os.path.join(args.out_dir, "C1_CPU_机器学习筛选抗菌肽_综述图.png"),
                dpi=300, bbox_inches=None, pad_inches=0)
    fig.savefig(os.path.join(args.out_dir, "C1_CPU_机器学习筛选抗菌肽_综述图.pdf"),
                bbox_inches=None, pad_inches=0, metadata={"Creator": "leanrea amp_elements_biorender.py"})
    plt.close(fig)
    print("saved to", args.out_dir)

if __name__ == "__main__":
    main()
