#!/usr/bin/env python3
"""brkit.py — BioRender-style vector kit (pure SVG, zero deps; resvg-py only for the PNG preview).

What makes a figure read as "BioRender" (and what this kit enforces):
  * soft 3-D objects: every filled shape uses a radial gradient  highlight(tint) -> base -> rim(shade); no black outlines,
    the outline is a darker version of the object's own hue (stroke = shade(base, .25), 1.5–2.5 px);
  * a fixed, saturated-pastel palette (blue / teal / coral / purple / yellow / green / pink / slate);
  * biology drawn as objects, not icons: lipid bilayers with round heads + paired wavy tails, capsule bacteria with flagella,
    amphipathic helices with charge marks, DNA with coloured base pairs, two-subunit ribosomes;
  * context + zoom: a whole cell on the left, a magnifier circle and two tangent lines to an inset;
  * typography: Arial/Helvetica, panel letter lowercase bold (no circle badge), regular-weight dark-slate labels,
    thin leader lines with a dot at the target;
  * panels: white, 1.5 px #E2E8F0 rounded border, no drop shadow (only very subtle ones under floating objects).

Usage
    from brkit import Svg, C, tint, shade
    s = Svg(1200, 800); s.bacterium(300, 400, 360, 150, 20); s.save("out/fig")   # -> fig.svg + fig.png
"""
from __future__ import annotations

import math
from pathlib import Path

FONT = "Arial, Helvetica, Arimo, 'Liberation Sans', sans-serif"
INK = "#1E293B"       # titles
TXT = "#334155"       # labels
MUTED = "#64748B"     # secondary labels
LINE = "#E2E8F0"      # panel borders

# BioRender-like palette (base tones)
C = {
    "blue": "#4F8EDC", "sky": "#7CC4EE", "teal": "#2FB3A3", "green": "#6CC07A", "lime": "#B5D96B",
    "yellow": "#F5C450", "orange": "#F39A4A", "coral": "#EF7B6B", "red": "#E25B5B", "pink": "#EE8DBB",
    "purple": "#8B7BD8", "lavender": "#B9AEEB", "slate": "#7B8794", "brown": "#B07A4E", "sand": "#E7CF9E",
    "membrane_head": "#F4A7A0", "membrane_tail": "#E9D9B8", "cyto": "#EEF4FB",
}


# ----------------------------------------------------------------- colour helpers
def _rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _hex(rgb):
    return "#%02X%02X%02X" % tuple(max(0, min(255, int(round(v)))) for v in rgb)


def tint(h, t):
    """mix with white (t=0 -> same, 1 -> white)"""
    return _hex([v + (255 - v) * t for v in _rgb(h)])


def shade(h, t):
    """mix with black"""
    return _hex([v * (1 - t) for v in _rgb(h)])


def P(cx, cy, r, deg):
    """polar -> xy; 0 deg = 12 o'clock, clockwise"""
    a = math.radians(deg)
    return cx + r * math.sin(a), cy - r * math.cos(a)


def esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


# ----------------------------------------------------------------- builder
class Svg:
    def __init__(self, W, H, bg="#FFFFFF"):
        self.W, self.H = W, H
        self._defs: dict[str, str] = {}
        self.body: list[str] = []
        self._uid = 0
        if bg:
            self.body.append(f'<rect width="{W}" height="{H}" fill="{bg}"/>')
        self._defs["soft_sh"] = ('<filter id="soft_sh" x="-30%" y="-30%" width="160%" height="160%">'
                                 '<feDropShadow dx="0" dy="3" stdDeviation="5" flood-color="#0F172A" flood-opacity="0.10"/></filter>')

    # ---------- infrastructure
    def uid(self, p="u"):
        self._uid += 1
        return f"{p}{self._uid}"

    def add(self, *parts):
        self.body.extend(parts)
        return self

    def soft(self, base, hl=(0.38, 0.30), light=0.55, rim=0.18):
        """radial 'BioRender 3-D' gradient for a base colour -> 'url(#id)'"""
        key = f"soft_{base.lstrip('#')}_{int(light*100)}_{int(rim*100)}_{int(hl[0]*100)}{int(hl[1]*100)}"
        if key not in self._defs:
            self._defs[key] = (f'<radialGradient id="{key}" cx="{hl[0]}" cy="{hl[1]}" r="0.85" fx="{hl[0]}" fy="{hl[1]}">'
                               f'<stop offset="0" stop-color="{tint(base, light)}"/>'
                               f'<stop offset="0.55" stop-color="{base}"/>'
                               f'<stop offset="1" stop-color="{shade(base, rim)}"/></radialGradient>')
        return f"url(#{key})"

    def lin(self, c0, c1, vertical=True):
        key = f"lin_{c0.lstrip('#')}_{c1.lstrip('#')}_{int(vertical)}"
        if key not in self._defs:
            x2, y2 = ("0", "1") if vertical else ("1", "0")
            self._defs[key] = (f'<linearGradient id="{key}" x1="0" y1="0" x2="{x2}" y2="{y2}">'
                               f'<stop offset="0" stop-color="{c0}"/><stop offset="1" stop-color="{c1}"/></linearGradient>')
        return f"url(#{key})"

    def cyl(self, base):
        """across-the-axis gradient for capsules / cylinders (light band near the top)"""
        key = f"cyl_{base.lstrip('#')}"
        if key not in self._defs:
            self._defs[key] = (f'<linearGradient id="{key}" x1="0" y1="0" x2="0" y2="1">'
                               f'<stop offset="0" stop-color="{tint(base, .25)}"/><stop offset="0.28" stop-color="{tint(base, .55)}"/>'
                               f'<stop offset="0.62" stop-color="{base}"/><stop offset="1" stop-color="{shade(base, .22)}"/></linearGradient>')
        return f"url(#{key})"

    def svg(self) -> str:
        return "\n".join([f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.W} {self.H}" width="{self.W}" height="{self.H}">',
                          "<defs>" + "".join(self._defs.values()) + "</defs>", *self.body, "</svg>"])

    def save(self, stem, png_zoom=1.5):
        stem = Path(stem)
        stem.parent.mkdir(parents=True, exist_ok=True)
        s = self.svg()
        stem.with_suffix(".svg").write_text(s, encoding="utf-8")
        render_png(s, stem.parent / (stem.name + "_预览.png"), png_zoom)
        return stem.with_suffix(".svg")

    # ---------- typography
    def text(self, x, y, s, size=24, weight=400, fill=TXT, anchor="middle", italic=False, extra=""):
        st = ' font-style="italic"' if italic else ""
        self.body.append(f'<text x="{x:.1f}" y="{y:.1f}" font-family="{FONT}" font-size="{size}" font-weight="{weight}"{st} '
                         f'fill="{fill}" text-anchor="{anchor}" dominant-baseline="central" {extra}>{s}</text>')
        return self

    def lines(self, x, y, rows, size=24, weight=400, fill=TXT, anchor="middle", lh=1.22):
        y0 = y - (len(rows) - 1) * size * lh / 2
        for i, r in enumerate(rows):
            self.text(x, y0 + i * size * lh, r, size, weight, fill, anchor)
        return self

    def title(self, x, y, s, sub=None, size=44):
        self.text(x, y, s, size, 700, INK)
        if sub:
            self.text(x, y + size * 0.95, sub, round(size * 0.52), 400, MUTED)
        return self

    def leader(self, x0, y0, x1, y1, label, size=22, side=None, color=MUTED):
        """thin leader line, dot on the object (x0,y0), label placed beyond (x1,y1) — away from the line"""
        self.add(f'<path d="M{x0:.1f},{y0:.1f} L{x1:.1f},{y1:.1f}" stroke="{color}" stroke-width="1.6" fill="none"/>',
                 f'<circle cx="{x0:.1f}" cy="{y0:.1f}" r="3.6" fill="{color}"/>')
        side = "start" if x1 >= x0 else "end"
        dx = 8 if side == "start" else -8
        self.text(x1 + dx, y1, label, size, 400, TXT, anchor=side)
        return self

    def pill(self, x, y, s, color, size=22, pad=16, fill_t=0.82, weight=700):
        w = len(s) * size * 0.56 + 2 * pad
        h = size * 1.7
        self.add(f'<rect x="{x - w/2:.1f}" y="{y - h/2:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{h/2:.1f}" '
                 f'fill="{tint(color, fill_t)}" stroke="{tint(color, .35)}" stroke-width="1.5"/>')
        self.text(x, y + 1, s, size, weight, shade(color, .45))
        return self

    # ---------- layout
    def panel(self, x, y, w, h, letter=None, title=None, fill="#FFFFFF", r=18, title_size=28):
        self.add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}" stroke="{LINE}" stroke-width="1.6"/>')
        if letter:
            self.text(x + 26, y + 36, letter, title_size + 4, 700, INK, anchor="start")
        if title:
            self.text(x + (60 if letter else 26), y + 37, title, title_size, 700, INK, anchor="start")
        return self

    def arrow(self, d, color="#94A3B8", width=7, dash=None, head=True):
        da = f' stroke-dasharray="{dash}"' if dash else ""
        mid = "ah_" + color.lstrip("#")
        if mid not in self._defs:
            self._defs[mid] = (f'<marker id="{mid}" viewBox="0 0 10 10" refX="6" refY="5" markerWidth="4.2" markerHeight="4.2" '
                               f'orient="auto"><path d="M0,0 L10,5 L0,10 L2.6,5 Z" fill="{color}"/></marker>')
        mk = f' marker-end="url(#{mid})"' if head else ""
        self.add(f'<path d="{d}" stroke="{color}" stroke-width="{width}" fill="none" stroke-linecap="round" '
                 f'stroke-linejoin="round"{da}{mk}/>')
        return self

    def block_arrow(self, x, y, length, color, angle=0, thick=34, head=56):
        """fat BioRender process arrow (filled, soft gradient), pointing along `angle` (0 = right)"""
        L = length
        pts = [(0, -thick / 2), (L - head, -thick / 2), (L - head, -thick / 2 - 14), (L, 0),
               (L - head, thick / 2 + 14), (L - head, thick / 2), (0, thick / 2)]
        d = "M" + " L".join(f"{px:.1f},{py:.1f}" for px, py in pts) + " Z"
        self.add(f'<path transform="translate({x},{y}) rotate({angle})" d="{d}" fill="{self.lin(tint(color, .35), color, vertical=False)}" '
                 f'stroke="{shade(color, .15)}" stroke-width="1.5" stroke-linejoin="round"/>')
        return self

    def zoom(self, sx, sy, sr, tx, ty, tr, color="#94A3B8"):
        """magnifier: small circle on the source, two tangent lines, big inset circle (draw inset content after this)"""
        dx, dy = tx - sx, ty - sy
        d = math.hypot(dx, dy)
        a = math.atan2(dy, dx)
        b = math.asin(max(-1, min(1, (tr - sr) / d)))
        for s in (-1, 1):
            t = a + s * (math.pi / 2 + b)
            x0, y0 = sx + sr * math.cos(t), sy + sr * math.sin(t)
            x1, y1 = tx + tr * math.cos(t), ty + tr * math.sin(t)
            self.add(f'<line x1="{x0:.1f}" y1="{y0:.1f}" x2="{x1:.1f}" y2="{y1:.1f}" stroke="{color}" stroke-width="2" stroke-dasharray="7 6"/>')
        self.add(f'<circle cx="{sx}" cy="{sy}" r="{sr}" fill="none" stroke="{color}" stroke-width="2.5"/>')
        self.add(f'<circle cx="{tx}" cy="{ty}" r="{tr}" fill="#FFFFFF" stroke="{color}" stroke-width="2.5"/>')
        cid = self.uid("clip")
        self._defs[cid] = f'<clipPath id="{cid}"><circle cx="{tx}" cy="{ty}" r="{tr - 2}"/></clipPath>'
        return cid  # wrap inset drawing in <g clip-path="url(#cid)">

    # ---------- biology primitives
    def lipid(self, x, y, nx, ny, length=46, head="membrane_head", tail="membrane_tail", r=None):
        """one phospholipid: head at (x,y), two wavy tails pointing along unit normal (nx,ny)"""
        hc = C.get(head, head)
        tc = C.get(tail, tail)
        r = r or length * 0.21
        px, py = -ny, nx  # tangent
        o = []
        for s in (-1, 1):
            bx, by = x + px * s * r * 0.45 + nx * r * 0.6, y + py * s * r * 0.45 + ny * r * 0.6
            pts = []
            for i in range(7):
                t = i / 6
                w = math.sin(t * math.pi * 2) * r * 0.22 * s
                pts.append((bx + nx * t * (length - r) + px * w, by + ny * t * (length - r) + py * w))
            o.append("M" + " L".join(f"{a:.1f},{b:.1f}" for a, b in pts))
        self.add(f'<path d="{" ".join(o)}" stroke="{shade(tc, .18)}" stroke-width="{max(2.2, r*0.34):.1f}" fill="none" stroke-linecap="round"/>')
        self.add(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r:.1f}" fill="{self.soft(hc)}" stroke="{shade(hc, .25)}" stroke-width="1.3"/>')
        return self

    def bilayer(self, path_fn, t0=0.0, t1=1.0, spacing=24, thick=110, holes=(), head="membrane_head", tail="membrane_tail",
                n_samples=600, charge=None):
        """lipid bilayer along a parametric curve path_fn(t)->(x,y), t in [0,1]. holes: list of (ta, tb) to leave empty.
        charge='-' draws small negative-charge marks on the outer leaflet (bacterial membrane)."""
        ts = [t0 + (t1 - t0) * i / n_samples for i in range(n_samples + 1)]
        pts = [path_fn(t) for t in ts]
        acc = [0.0]
        for i in range(1, len(pts)):
            acc.append(acc[-1] + math.dist(pts[i - 1], pts[i]))
        total = acc[-1]
        n = int(total // spacing)
        L = thick / 2
        j = 0
        for k in range(n + 1):
            target = k * spacing + (total - n * spacing) / 2
            while j < len(acc) - 2 and acc[j + 1] < target:
                j += 1
            t = ts[j]
            if any(a <= t <= b for a, b in holes):
                continue
            x, y = pts[j]
            x2, y2 = pts[min(j + 1, len(pts) - 1)]
            tx, ty = x2 - x, y2 - y
            nrm = math.hypot(tx, ty) or 1
            nx, ny = -ty / nrm, tx / nrm  # left normal
            self.lipid(x + nx * L, y + ny * L, -nx, -ny, L - 2, head, tail)
            self.lipid(x - nx * L, y - ny * L, nx, ny, L - 2, head, tail)
            if charge and k % 3 == 1:
                self.charge(x + nx * (L + 26), y + ny * (L + 26), charge, 10)
        return self

    def charge(self, x, y, sign="+", r=11, color=None):
        col = color or (C["blue"] if sign == "+" else C["red"])
        self.add(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="{tint(col, .82)}" stroke="{col}" stroke-width="1.6"/>')
        w = r * 0.55
        d = f"M{x-w:.1f},{y:.1f} L{x+w:.1f},{y:.1f}" + (f" M{x:.1f},{y-w:.1f} L{x:.1f},{y+w:.1f}" if sign == "+" else "")
        self.add(f'<path d="{d}" stroke="{col}" stroke-width="2.4" stroke-linecap="round"/>')
        return self

    def helix(self, x, y, length=120, angle=0, r=15, hydro="orange", cat="blue", plus=True):
        """amphipathic alpha-helix as a BioRender capsule: cationic face (blue, '+') / hydrophobic face (orange) + helical turns"""
        hc, cc = C.get(hydro, hydro), C.get(cat, cat)
        L = length
        g = [f'<g transform="translate({x:.1f},{y:.1f}) rotate({angle})">']
        cid = self.uid("hx")
        self._defs[cid] = f'<clipPath id="{cid}"><rect x="{-L/2}" y="{-r}" width="{L}" height="{2*r}" rx="{r}"/></clipPath>'
        g.append(f'<g clip-path="url(#{cid})">')
        g.append(f'<rect x="{-L/2}" y="{-r}" width="{L}" height="{r}" fill="{self.cyl(cc)}"/>')
        g.append(f'<rect x="{-L/2}" y="0" width="{L}" height="{r}" fill="{self.lin(hc, shade(hc, .2))}"/>')
        step = r * 1.25
        k = -L / 2 + step * 0.4
        while k < L / 2 + r:
            g.append(f'<path d="M{k - r*0.55:.1f},{-r} Q{k + r*0.15:.1f},0 {k - r*0.55:.1f},{r}" stroke="#FFFFFF" stroke-opacity="0.45" '
                     f'stroke-width="{r*0.22:.1f}" fill="none"/>')
            k += step
        g.append("</g>")
        g.append(f'<rect x="{-L/2}" y="{-r}" width="{L}" height="{2*r}" rx="{r}" fill="none" stroke="{shade(cc, .3)}" stroke-width="1.4"/>')
        if plus and L > 3 * r:
            for px in (-L / 4, L / 4) if L > 90 else (0,):
                g.append(f'<path d="M{px - r*0.32:.1f},{-r*0.5:.1f} h{r*0.64:.1f} M{px:.1f},{-r*0.82:.1f} v{r*0.64:.1f}" '
                         f'stroke="#FFFFFF" stroke-width="{max(2, r*0.17):.1f}" stroke-linecap="round"/>')
        g.append("</g>")
        self.add("".join(g))
        return self

    def bacterium(self, x, y, L=360, W=150, angle=0, color="teal", flagella=True, nucleoid=True):
        col = C.get(color, color)
        g = [f'<g transform="translate({x},{y}) rotate({angle})">']
        if flagella:
            for s, yy in ((1, -W * 0.18), (1, W * 0.2), (-1, 0)):
                x0 = s * L / 2
                d = f"M{x0:.1f},{yy:.1f} " + " ".join(
                    f"Q{x0 + s * (i * 46 + 23):.1f},{yy + (18 if i % 2 else -18):.1f} {x0 + s * (i + 1) * 46:.1f},{yy:.1f}" for i in range(3))
                g.append(f'<path d="{d}" stroke="{shade(col, .3)}" stroke-width="3.2" fill="none" stroke-linecap="round"/>')
        g.append(f'<rect x="{-L/2}" y="{-W/2}" width="{L}" height="{W}" rx="{W/2}" fill="{self.soft(col, (0.35, 0.25), .6, .2)}" '
                 f'stroke="{shade(col, .28)}" stroke-width="3"/>')
        g.append(f'<rect x="{-L/2 + 10}" y="{-W/2 + 10}" width="{L - 20}" height="{W - 20}" rx="{W/2 - 10}" fill="none" '
                 f'stroke="{tint(col, .55)}" stroke-width="3"/>')
        if nucleoid:
            pts = [(-L * 0.28 + i * L * 0.04, (math.sin(i * 1.3) * W * 0.16)) for i in range(15)]
            d = "M" + " L".join(f"{a:.1f},{b:.1f}" for a, b in pts)
            g.append(f'<path d="{d}" stroke="{shade(col, .38)}" stroke-width="3" fill="none" stroke-linejoin="round" opacity="0.55"/>')
            for i, (a, b) in enumerate(((L * 0.22, -W * 0.12), (L * 0.3, W * 0.12), (-L * 0.34, W * 0.18))):
                g.append(f'<circle cx="{a:.1f}" cy="{b:.1f}" r="{W*0.05:.1f}" fill="{shade(col, .3)}" opacity="0.45"/>')
        g.append("</g>")
        self.add("".join(g))
        return self

    def dna(self, x, y, length=360, amp=26, angle=0, c1="blue", c2="coral"):
        a, b = C.get(c1, c1), C.get(c2, c2)
        g = [f'<g transform="translate({x},{y}) rotate({angle})">']
        n = int(length / 5)
        for i in range(0, n, 4):
            xx = i * 5
            y1 = amp * math.sin(i * 0.11 * 2.2)
            y2 = amp * math.sin(i * 0.11 * 2.2 + math.pi)
            col = [C["yellow"], C["green"], C["purple"], C["sky"]][(i // 4) % 4]
            g.append(f'<line x1="{xx}" y1="{y1:.1f}" x2="{xx}" y2="{y2:.1f}" stroke="{col}" stroke-width="4.5" stroke-linecap="round"/>')
        for s, col in ((0, a), (math.pi, b)):
            d = "M" + " L".join(f"{i*5},{amp*math.sin(i*0.11*2.2 + s):.1f}" for i in range(n))
            g.append(f'<path d="{d}" stroke="{shade(col, .2)}" stroke-width="9" fill="none" stroke-linecap="round"/>')
            g.append(f'<path d="{d}" stroke="{tint(col, .25)}" stroke-width="4" fill="none" stroke-linecap="round"/>')
        g.append("</g>")
        self.add("".join(g))
        return self

    def ribosome(self, x, y, s=1.0, color="purple"):
        col = C.get(color, color)
        self.add(f'<ellipse cx="{x}" cy="{y - 22*s}" rx="{64*s}" ry="{38*s}" fill="{self.soft(tint(col, .25))}" stroke="{shade(col, .2)}" stroke-width="2"/>',
                 f'<ellipse cx="{x + 4*s}" cy="{y + 26*s}" rx="{48*s}" ry="{27*s}" fill="{self.soft(col)}" stroke="{shade(col, .3)}" stroke-width="2"/>')
        return self

    def nanoparticle(self, x, y, r=22, color="yellow"):
        col = C.get(color, color)
        self.add(f'<circle cx="{x}" cy="{y}" r="{r}" fill="{self.soft(col, (0.35, 0.3), .7, .25)}" stroke="{shade(col, .3)}" stroke-width="1.6"/>')
        return self

    def fibril(self, x0, y0, x1, y1, w=10, color="sand"):
        col = C.get(color, color)
        self.add(f'<path d="M{x0:.1f},{y0:.1f} L{x1:.1f},{y1:.1f}" stroke="{shade(col, .25)}" stroke-width="{w + 3}" stroke-linecap="round"/>',
                 f'<path d="M{x0:.1f},{y0:.1f} L{x1:.1f},{y1:.1f}" stroke="{col}" stroke-width="{w}" stroke-linecap="round"/>',
                 f'<path d="M{x0:.1f},{y0:.1f} L{x1:.1f},{y1:.1f}" stroke="{tint(col, .6)}" stroke-width="{w*0.3:.1f}" stroke-linecap="round" '
                 f'transform="translate(0,{-w*0.2:.1f})"/>')
        return self


def render_png(svg: str, out_png: Path, zoom: float = 1.5):
    try:
        import resvg_py  # type: ignore

        out_png.write_bytes(bytes(resvg_py.svg_to_bytes(svg_string=svg, zoom=zoom, background="#ffffff",
                                                        font_dirs=[str(Path.home() / ".fonts"), "/usr/share/fonts"])))
    except Exception as e:  # noqa: BLE001
        print("png preview skipped (pip install resvg-py):", e)
