#!/usr/bin/env python3
"""
beads_pattern.py — 图片 → 小红书风格「拼豆图纸」(MARD 221 色号)

输出（每张图）:
  <name>_拼豆图纸.svg   矢量图纸：逐格色号 + 5/10 格辅助线 + 中心线 + 四边坐标 + 色号用量表
  <name>_拼豆图纸.png   上面 SVG 的 2x 位图（手机直接看）
  <name>_成品预览.png   熨烫后效果预览（圆豆 + 中心孔）
  <name>_色号表.csv     行×列色号矩阵（空格 = 不放豆）
  <name>_用量.json      色号 → 颗数、尺寸、来源裁切框

算法（确定性，可在 Kaggle TPU VM 上跑；装了 jax 时最近色匹配走 TPU）:
  1. 按 spec 的裁切框取主体（人物头像/半身），不是整张壁纸硬缩 —— 旧版 72 列整图量化看不清的根因。
  2. 背景剔除：Sobel 边缘 + 黑描边做隔断，和裁切框上沿/上半侧边相连的平滑大区域判为背景，空格不放豆。
  3. 主体 Lab k-means(K≈22) → 映射到 MARD 221 最近色号 → 每格取像素「众数」而不是平均（平涂动画不糊色）。
  4. 黑描边保护：格内描边像素占比超阈值即记为描边色，保证五官/轮廓一格不丢。
  5. 清理孤立单豆、合并 <3 颗的稀有色，控制在 ~14–22 色，好买好拼。

色卡数据: cloud-gpu/assets/mard221_palette.json（来自 HansBug/pindou-color-data, MIT）。
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
from collections import Counter
from pathlib import Path
from xml.sax.saxutils import escape

import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy import ndimage

HERE = Path(__file__).resolve().parent
PALETTE_JSON = Path(os.environ.get("BEADS_PALETTE_JSON", "")) if os.environ.get("BEADS_PALETTE_JSON") else (
    HERE.parent / "assets" / "mard221_palette.json")

# ----------------------------------------------------------------- optional TPU backend
try:  # jax on Kaggle TPU VM; silently fall back to numpy elsewhere
    import jax
    import jax.numpy as jnp

    _JAX_DEVICES = [d.platform for d in jax.devices()]
    USE_JAX = any(p in ("tpu", "gpu") for p in _JAX_DEVICES)
except Exception:  # noqa: BLE001
    USE_JAX = False
    _JAX_DEVICES = ["cpu"]


def backend_name() -> str:
    return f"jax[{','.join(sorted(set(_JAX_DEVICES)))}]" if USE_JAX else "numpy-cpu"


def nearest_idx(x: np.ndarray, centers: np.ndarray, chunk: int = 1 << 18) -> np.ndarray:
    """argmin_j ||x_i - c_j||^2, chunked; uses jax (TPU) when available."""
    out = np.empty(len(x), dtype=np.int32)
    c = centers.astype(np.float32)
    if USE_JAX:
        cj = jnp.asarray(c)
        cc = (cj * cj).sum(-1)

        @jax.jit
        def f(b):
            d = cc[None, :] - 2.0 * b @ cj.T
            return jnp.argmin(d, axis=1)

        for s in range(0, len(x), chunk):
            b = x[s : s + chunk].astype(np.float32)
            pad = chunk - len(b)
            if pad:
                b = np.concatenate([b, np.zeros((pad, b.shape[1]), np.float32)])
            out[s : s + chunk] = np.asarray(f(jnp.asarray(b)))[: chunk - pad if pad else chunk]
        return out
    cc = (c * c).sum(-1)
    for s in range(0, len(x), chunk):
        b = x[s : s + chunk].astype(np.float32)
        d = cc[None, :] - 2.0 * b @ c.T
        out[s : s + chunk] = d.argmin(1)
    return out


# ----------------------------------------------------------------- colour science
def srgb_to_lab(rgb: np.ndarray) -> np.ndarray:
    a = rgb.astype(np.float32) / 255.0
    a = np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)
    m = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]], np.float32)
    xyz = a @ m.T / np.array([0.95047, 1.0, 1.08883], np.float32)
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    L = 116 * f[..., 1] - 16
    A = 500 * (f[..., 0] - f[..., 1])
    B = 200 * (f[..., 1] - f[..., 2])
    return np.stack([L, A, B], -1)


def hex2rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return tuple(int(h[i : i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def load_palette(path: Path = PALETTE_JSON):
    d = json.loads(path.read_text(encoding="utf-8"))
    codes = [c["code"] for c in d["colors"]]
    rgb = np.array([hex2rgb(c["hex"]) for c in d["colors"]], np.float32)
    return codes, rgb, srgb_to_lab(rgb)


def kmeans(x: np.ndarray, k: int, iters: int = 18, seed: int = 0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    # k-means++ init
    c = [x[rng.integers(len(x))]]
    for _ in range(1, k):
        d = np.min(((x[:, None, :] - np.array(c)[None]) ** 2).sum(-1), 1)
        c.append(x[rng.choice(len(x), p=d / d.sum())])
    c = np.array(c, np.float32)
    for _ in range(iters):
        lab = nearest_idx(x, c)
        for j in range(k):
            m = lab == j
            if m.any():
                c[j] = x[m].mean(0)
    return c


# ----------------------------------------------------------------- segmentation
def background_mask(rgb: np.ndarray, lab: np.ndarray, top_frac: float = 0.45, de_bg: float = 16.0) -> np.ndarray:
    """Background = smooth region, colour-close to the crop's top strip, connected to the top/upper sides.

    Two guards against leaking into the characters (the v3 failure on 06/07/10):
      * colour gate: a pixel can only be background if it looks like the top-strip palette (k=5 Lab centres);
      * barrier: Sobel edges + dark outlines, dilated x2 so 3-4 px gaps in the ink line are closed.
    Interior holes are filled afterwards, so a cream muzzle enclosed by outline never disappears.
    """
    L = lab[..., 0]
    h, w = L.shape
    g = np.hypot(ndimage.sobel(L, 1), ndimage.sobel(L, 0))
    barrier = ndimage.binary_dilation((g > 26) | (L < 32), iterations=2)
    strip = lab[: max(4, int(h * 0.04))].reshape(-1, 3)
    centers = kmeans(strip[:: max(1, len(strip) // 6000)], 5, iters=10)
    d = np.sqrt(((lab.reshape(-1, 1, 3) - centers[None]) ** 2).sum(-1)).min(1).reshape(h, w)
    cand = (~barrier) & (d < de_bg)
    comp, n = ndimage.label(cand)
    lim = int(h * top_frac)
    seeds = set(np.unique(comp[0, :])) | set(np.unique(comp[:lim, 0])) | set(np.unique(comp[:lim, -1]))
    seeds.discard(0)
    bg = np.isin(comp, list(seeds)) if seeds else np.zeros_like(cand)
    if bg.any():  # soft halo: eat the anti-aliased rim but never the ink line itself
        close = d < de_bg * 0.8
        for _ in range(3):
            bg |= ndimage.binary_dilation(bg) & close & ~(L < 32)
    fg = ndimage.binary_fill_holes(~bg)
    fg = ndimage.binary_opening(fg, iterations=2)
    lab_fg, nf = ndimage.label(fg)
    if nf > 1:
        sizes = ndimage.sum(fg, lab_fg, index=np.arange(1, nf + 1))
        keep = [i + 1 for i, sz in enumerate(sizes) if sz >= 0.03 * h * w]
        fg = np.isin(lab_fg, keep)
    return ~fg


def refine_grabcut(rgb: np.ndarray, init_bg: np.ndarray, hints: dict | None = None, iters: int = 6) -> np.ndarray:
    """GrabCut refinement (OpenCV) for busy scenes (sofa / pillow / dark night window next to the character).

    Seeds: colour-mask background -> probable BG; a thin strip on the `bg_sides` borders -> sure BG;
    spec hints `fg_rects` / `bg_rects` ([x0,y0,x1,y1] as 0-1 fractions of the crop) -> sure FG / BG.
    Falls back to the colour mask when cv2 is unavailable.
    """
    try:
        import cv2
    except Exception:  # noqa: BLE001
        return init_bg
    hints = hints or {}
    h, w = init_bg.shape
    m = np.full((h, w), cv2.GC_PR_FGD, np.uint8)
    m[init_bg] = cv2.GC_PR_BGD
    b = max(2, int(min(h, w) * 0.012))
    sides = hints.get("bg_sides", "tlr")
    if "t" in sides:
        m[:b] = cv2.GC_BGD
    if "l" in sides:
        m[:, :b] = cv2.GC_BGD
    if "r" in sides:
        m[:, -b:] = cv2.GC_BGD
    if "b" in sides:
        m[-b:] = cv2.GC_BGD

    def rect(r):
        x0, y0, x1, y1 = r
        return slice(int(y0 * h), max(int(y0 * h) + 1, int(y1 * h))), slice(int(x0 * w), max(int(x0 * w) + 1, int(x1 * w)))

    if hints.get("fg_poly"):
        # hand-traced silhouette (0-1 fractions): outside = sure BG, a shrunk copy = sure FG
        poly_m = np.zeros((h, w), np.uint8)
        for poly in hints["fg_poly"]:
            pts = np.array([[x * w, y * h] for x, y in poly], np.int32)
            cv2.fillPoly(poly_m, [pts], 1)
        m[poly_m == 0] = cv2.GC_BGD
        core = ndimage.binary_erosion(poly_m > 0, iterations=max(2, int(min(h, w) * 0.04)))
        m[core] = cv2.GC_FGD
    for r in hints.get("bg_rects", []):
        m[rect(r)] = cv2.GC_BGD
    for r in hints.get("fg_rects", []):
        m[rect(r)] = cv2.GC_FGD
    cv2.setRNGSeed(0)
    bgd, fgd = np.zeros((1, 65), np.float64), np.zeros((1, 65), np.float64)
    cv2.grabCut(np.ascontiguousarray(rgb[..., ::-1]), m, None, bgd, fgd, iters, cv2.GC_INIT_WITH_MASK)
    fg = (m == cv2.GC_FGD) | (m == cv2.GC_PR_FGD)
    fg = ndimage.binary_opening(fg, iterations=2)
    fg = ndimage.binary_fill_holes(fg)
    lab_fg, nf = ndimage.label(fg)
    if nf > 1:
        sizes = ndimage.sum(fg, lab_fg, index=np.arange(1, nf + 1))
        keep = [i + 1 for i, sz in enumerate(sizes) if sz >= max(0.04 * h * w, 0.25 * sizes.max())]
        fg = np.isin(lab_fg, keep)
    return ~fg


# ----------------------------------------------------------------- grid build
def build_grid(img: Image.Image, cols: int, k: int, codes, pal_lab, cell_px: int = 12,
               remove_bg: bool = True, outline_thr: float = 0.13, min_count: int = 4, merge_de: float = 6.0,
               bg_hints: dict | None = None):
    w, h = img.size
    rows = max(1, round(cols * h / w))
    work = np.asarray(img.convert("RGB").resize((cols * cell_px, rows * cell_px), Image.LANCZOS))
    lab = srgb_to_lab(work)
    bg = background_mask(work, lab) if remove_bg else np.zeros(lab.shape[:2], bool)
    if remove_bg and (bg_hints or {}).get("grabcut", False):
        bg = refine_grabcut(work, bg, bg_hints)
    if bg.mean() > 0.8 or bg.mean() < 0.02:
        bg[:] = False if bg.mean() > 0.8 else bg
    wb = float((bg_hints or {}).get("wb", 0.0))
    if wb > 0:  # neutral white balance: pull near-grey foreground pixels back to a*=b*=0 (dim / tinted lamp light)
        a_, b_ = lab[..., 1], lab[..., 2]
        neutral = (~bg) & (np.hypot(a_, b_) < 22) & (lab[..., 0] > 35)
        if neutral.sum() > 200:
            lab = lab.copy()
            lab[..., 1] -= wb * float(a_[neutral].mean())
            lab[..., 2] -= wb * float(b_[neutral].mean())
    fgpix = lab[~bg].reshape(-1, 3)
    rng = np.random.default_rng(1)
    sample = fgpix[rng.choice(len(fgpix), size=min(len(fgpix), 30000), replace=False)]
    centers = kmeans(sample, k)
    pidx = nearest_idx(centers, pal_lab)
    sel = sorted(set(int(i) for i in pidx))
    sel_lab = pal_lab[sel]
    plab = nearest_idx(lab.reshape(-1, 3), sel_lab).reshape(lab.shape[:2])
    # darkest selected colour = outline colour (force a true dark if none)
    dark_pal = int(np.argmin(pal_lab[:, 0] + 0.0 * pal_lab[:, 1]))
    dark_candidates = [codes.index(c) for c in ("H7", "H6", "H5", "H16") if c in codes]
    outline_code = dark_candidates[1] if len(dark_candidates) > 1 else dark_pal  # H6 #2C2C2C reads softer than pure black
    is_line = lab[..., 0] < 28

    grid = np.full((rows, cols), -1, np.int32)
    for r in range(rows):
        for c in range(cols):
            ys, xs = slice(r * cell_px, (r + 1) * cell_px), slice(c * cell_px, (c + 1) * cell_px)
            cb = bg[ys, xs]
            if cb.mean() > 0.5:
                continue
            m = ~cb
            if is_line[ys, xs][m].mean() > outline_thr:
                grid[r, c] = outline_code
                continue
            vals = plab[ys, xs][m]
            grid[r, c] = sel[int(np.bincount(vals, minlength=len(sel)).argmax())]

    grid = despeckle_outline(grid, outline_code)
    grid = merge_close(grid, pal_lab, merge_de, keep=(outline_code,))
    grid = cleanup(grid, outline_code)
    grid = merge_rare(grid, pal_lab, min_count)
    return grid, bg, outline_code


def assign_distinct(centers: np.ndarray, counts: np.ndarray, pal_lab: np.ndarray, w_l: float = 1.4,
                    same_de: float = 9.0, min_sep: float = 12.0, n_cand: int = 8):
    """Cluster centre -> MARD code, keeping visually different source colours on visually different beads.

    Plain nearest-colour maps Jerry's salmon ear (228,129,88) to F18 and his brown head to G19 — two oranges
    only ΔE 8.7 apart, so the ear vanishes. Here: lightness-weighted nearest first, then repair every pair of
    far-apart clusters whose codes sit closer than `min_sep` by moving whichever cluster is cheaper to its next
    candidate (cost weighted by bead count)."""
    wv = np.array([w_l, 1.0, 1.0])
    n = len(centers)
    D = np.sqrt((((pal_lab[None] - centers[:, None]) * wv) ** 2).sum(-1))  # (n, P)
    # neutral source (Tom's slate grey in night scenes) must not land on muddy purples/browns (M12, E23)
    c_src = np.hypot(centers[:, 1], centers[:, 2])[:, None]
    c_pal = np.hypot(pal_lab[:, 1], pal_lab[:, 2])[None]
    D = D + 1.5 * np.clip(c_pal - c_src - 3.0, 0, None) * (c_src < 12)
    cand = np.argsort(D, 1)[:, :n_cand]
    pos = np.zeros(n, int)
    src = np.linalg.norm(centers[:, None] - centers[None], axis=-1)
    for _ in range(4 * n * n_cand):
        codes_ = cand[np.arange(n), pos]
        bad = None
        for i in range(n):
            for j in range(i + 1, n):
                if src[i, j] > same_de and (codes_[i] == codes_[j] or np.linalg.norm(pal_lab[codes_[i]] - pal_lab[codes_[j]]) < min_sep):
                    bad = (i, j)
                    break
            if bad:
                break
        if bad is None:
            break
        best = None
        for i in bad:
            if pos[i] + 1 < n_cand:
                inc = (D[i, cand[i, pos[i] + 1]] - D[i, cand[i, pos[i]]]) * np.sqrt(counts[i] + 1)
                if best is None or inc < best[0]:
                    best = (inc, i)
        if best is None:
            break
        pos[best[1]] += 1
    return cand[np.arange(n), pos]


def thin_cells(mask: np.ndarray, protect: np.ndarray) -> np.ndarray:
    """Zhang-Suen thinning on the bead grid: 2-cell-thick inner lines -> 1 cell (protected cells never removed)."""
    m = np.pad(mask.astype(np.uint8), 1)
    pr = np.pad(protect, 1)
    changed = True
    while changed:
        changed = False
        for step in (0, 1):
            P = [np.roll(np.roll(m, -dy, 0), -dx, 1) for dy, dx in
                 ((-1, 0), (-1, 1), (0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1))]
            B = sum(P)
            seq = P + [P[0]]
            A = sum(((seq[i] == 0) & (seq[i + 1] == 1)).astype(int) for i in range(8))
            if step == 0:
                c1, c2 = P[0] * P[2] * P[4], P[2] * P[4] * P[6]
            else:
                c1, c2 = P[0] * P[2] * P[6], P[0] * P[4] * P[6]
            rem = (m == 1) & (B >= 2) & (B <= 6) & (A == 1) & (c1 == 0) & (c2 == 0) & ~pr
            if rem.any():
                m[rem] = 0
                changed = True
    return m[1:-1, 1:-1].astype(bool)


# ----------------------------------------------------------------- pixel-art builder (小红书 图纸 style)
def build_grid_pixel(img: Image.Image, cols: int, k: int, codes, pal_lab, cell_px: int = 14,
                     bg_hints: dict | None = None, outline_thr: float = 0.14, merge_de: float = 7.0,
                     min_count: int = 5, line_L: float = 46.0):
    """小红书拼豆图纸风：小格数、平涂色块、连续 1 格描边、无孤立杂点。

    与 build_grid 的区别（v5 被评「不清楚」的根因）：
      * 先 mean-shift 平涂（去掉阴影渐变），颜色在「格子级」聚类而不是像素级 → 没有斑驳噪点；
      * 剪影外圈强制描边（前景格只要挨着背景就是描边色）→ 轮廓连续闭合；
      * 众数滤波 + 合并近色(ΔE<10) + 合并稀有色(<6 颗) → 6–10 个大色块。
    """
    import cv2

    hints = bg_hints or {}
    w, h = img.size
    rows = max(1, round(cols * h / w))
    cell_px = max(cell_px, int(round(w / cols)))  # ~source resolution, so stroke widths are measured in source px
    src_px = cell_px / (w / cols)  # work px per source px
    work = np.asarray(img.convert("RGB").resize((cols * cell_px, rows * cell_px), Image.LANCZOS))
    lab = srgb_to_lab(work)
    bg = background_mask(work, lab)
    if hints.get("fg_poly") and hints.get("poly_exact"):
        import cv2 as _cv2
        pm = np.zeros(bg.shape, np.uint8)
        for poly in hints["fg_poly"]:
            _cv2.fillPoly(pm, [np.array([[x * pm.shape[1], y * pm.shape[0]] for x, y in poly], np.int32)], 1)
        bg = pm == 0
    elif hints.get("grabcut", False):
        bg = refine_grabcut(work, bg, hints)
    if bg.mean() > 0.85:
        bg[:] = False
    flat = cv2.pyrMeanShiftFiltering(np.ascontiguousarray(work[..., ::-1]), sp=int(hints.get("sp", cell_px)),
                                     sr=int(hints.get("sr", 20)))[..., ::-1]
    flab = srgb_to_lab(np.ascontiguousarray(flat))
    lift = float(hints.get("lift", 0.0))
    if lift > 0:  # night scenes: brighten fur shadows so they don't read as black ink
        flab = flab.copy()
        flab[..., 0] = flab[..., 0] + lift * (1 - flab[..., 0] / 100.0)
    wb = float(hints.get("wb", 0.0))
    if wb > 0:
        a_, b_ = flab[..., 1], flab[..., 2]
        neutral = (~bg) & (np.hypot(a_, b_) < 22) & (flab[..., 0] > 35)
        if neutral.sum() > 200:
            flab = flab.copy()
            flab[..., 1] -= wb * float(a_[neutral].mean())
            flab[..., 2] -= wb * float(b_[neutral].mean())
    # ink = near-black, or clearly darker than its blurred surroundings (NOT the mean-shift image: mean-shift keeps
    # thick black strokes black, so 'darker than flat' silently dropped every real outline)
    Lw = lab[..., 0]
    Lblur = ndimage.gaussian_filter(Lw, sigma=max(3.0, 4.0 * src_px * 2))
    line = (Lw < float(hints.get("ink_L", 27))) | ((Lw < float(hints.get("line_L", line_L))) & (Lw < Lblur - 12))
    # strokes thinner than ~1/4 cell (whiskers, fur hatching) are dropped; pupils / nose / brows survive
    # cartoon outlines are 5-7 source px wide, whiskers / fur hatching 2-3 px -> open with ~4 source px
    op = max(2, int(round(float(hints.get("stroke_px", 4.0)) * src_px)))
    ink = ndimage.binary_opening(line, structure=np.ones((op, op), bool))
    dark = ndimage.binary_opening(lab[..., 0] < 28, structure=np.ones((op, op), bool))

    fg = np.zeros((rows, cols), bool)
    is_out = np.zeros((rows, cols), bool)
    feature = np.zeros((rows, cols), bool)
    cell_lab = np.zeros((rows, cols, 3))
    for r in range(rows):
        for c in range(cols):
            ys, xs = slice(r * cell_px, (r + 1) * cell_px), slice(c * cell_px, (c + 1) * cell_px)
            m = ~bg[ys, xs]
            if m.mean() <= 0.5:
                continue
            fg[r, c] = True
            ln = ink[ys, xs] & m
            if ln.sum() / m.sum() > float(hints.get("outline_thr", outline_thr)):
                is_out[r, c] = True
            if dark[ys, xs][m].mean() > float(hints.get("feature_thr", 0.22)):
                feature[r, c] = True
            body = m & ~line[ys, xs]
            px = flab[ys, xs][body] if body.sum() >= 3 else flab[ys, xs][m]
            cell_lab[r, c] = np.median(px, axis=0)
    # keep the main figure only; fill pin-holes
    fg = ndimage.binary_fill_holes(fg)
    lbl, n = ndimage.label(fg)
    if n > 1:
        sz = ndimage.sum(fg, lbl, index=np.arange(1, n + 1))
        fg = np.isin(lbl, [i + 1 for i, s_ in enumerate(sz) if s_ >= max(12, 0.08 * sz.max())])
    # silhouette ring -> outline (4-neighbour)
    pad = np.pad(fg, 1)
    ring = fg & ~(pad[:-2, 1:-1] & pad[2:, 1:-1] & pad[1:-1, :-2] & pad[1:-1, 2:])
    inner = is_out & fg & ~ring
    if hints.get("thin", True):
        inner = thin_cells(inner, protect=feature | ring)
    is_out = (inner | ring | feature) & fg
    # colour clustering at cell level
    body = fg & ~is_out
    X = cell_lab[body]
    kk = int(hints.get("k", k))
    centers = kmeans(X, min(kk, max(2, len(X) // 4)), iters=25)
    lab_c = nearest_idx(X, centers)
    pidx = assign_distinct(centers, np.bincount(lab_c, minlength=len(centers)), pal_lab)
    dark_candidates = [codes.index(c) for c in ("H7", "H6", "H5") if c in codes]
    outline_code = dark_candidates[1] if len(dark_candidates) > 1 else int(np.argmin(pal_lab[:, 0]))
    grid = np.full((rows, cols), -1, np.int32)
    grid[body] = pidx[lab_c]
    grid[is_out] = outline_code
    # majority filter on body cells (never touches outline / background)
    for _ in range(3):
        g2 = grid.copy()
        for r in range(rows):
            for c in range(cols):
                v = grid[r, c]
                if v < 0 or v == outline_code:
                    continue
                nb = [grid[rr, cc] for rr in range(max(0, r - 1), min(rows, r + 2)) for cc in range(max(0, c - 1), min(cols, c + 2))
                      if (rr, cc) != (r, c) and grid[rr, cc] >= 0 and grid[rr, cc] != outline_code]
                if not nb:
                    continue
                same = sum(1 for x in nb if x == v)
                if same <= 1:
                    g2[r, c] = Counter(nb).most_common(1)[0][0]
        grid = g2
    # inner-line specks: an outline cell inside the body with <=1 outline neighbours becomes body colour
    g2 = grid.copy()
    for r in range(rows):
        for c in range(cols):
            if grid[r, c] != outline_code or ring[r, c] or feature[r, c]:
                continue
            nb = [grid[rr, cc] for rr in range(max(0, r - 1), min(rows, r + 2)) for cc in range(max(0, c - 1), min(cols, c + 2)) if (rr, cc) != (r, c)]
            if sum(1 for x in nb if x == outline_code) == 0:
                others = [x for x in nb if x >= 0 and x != outline_code]
                if others:
                    g2[r, c] = Counter(others).most_common(1)[0][0]
    grid = g2
    if hints.get("merge_de"):
        grid = merge_close(grid, pal_lab, float(hints["merge_de"]), keep=(outline_code,))
    grid = merge_rare(grid, pal_lab, int(hints.get("min_count", min_count)))
    return grid, ~np.repeat(np.repeat(fg, cell_px, 0), cell_px, 1), outline_code


def despeckle_outline(grid: np.ndarray, outline_code: int) -> np.ndarray:
    """Drop outline beads with no outline neighbour (whisker / noise specks)."""
    g = grid.copy()
    R, C = g.shape
    for r in range(R):
        for c in range(C):
            if g[r, c] != outline_code:
                continue
            nb = [grid[rr, cc] for rr in range(max(0, r - 1), min(R, r + 2)) for cc in range(max(0, c - 1), min(C, c + 2)) if (rr, cc) != (r, c)]
            if outline_code not in nb:
                others = [x for x in nb if x != outline_code]
                g[r, c] = Counter(others).most_common(1)[0][0] if others else -1
    return g


def merge_close(grid: np.ndarray, pal_lab: np.ndarray, de: float, keep=()) -> np.ndarray:
    """Greedy merge of palette colours closer than `de` (CIE76) — less colour noise, fewer bags to buy."""
    g = grid.copy()
    while True:
        cnt = Counter(int(v) for v in g.ravel() if v >= 0)
        ks = sorted(cnt, key=lambda k: -cnt[k])
        best = None
        for i, a in enumerate(ks):
            for b in ks[i + 1:]:
                d = float(np.linalg.norm(pal_lab[a] - pal_lab[b]))
                if d < de and (best is None or d < best[0]):
                    best = (d, a, b)
        if best is None:
            return g
        _, a, b = best
        if b in keep and a not in keep:
            a, b = b, a
        g[g == b] = a


def cleanup(grid: np.ndarray, outline_code: int, passes: int = 2) -> np.ndarray:
    g = grid.copy()
    R, C = g.shape
    for _ in range(passes):
        n = g.copy()
        for r in range(R):
            for c in range(C):
                v = g[r, c]
                nb = [g[rr, cc] for rr in range(max(0, r - 1), min(R, r + 2)) for cc in range(max(0, c - 1), min(C, c + 2)) if (rr, cc) != (r, c)]
                four = [g[rr, cc] for rr, cc in ((r - 1, c), (r + 1, c), (r, c - 1), (r, c + 1)) if 0 <= rr < R and 0 <= cc < C]
                if v == -1:
                    filled = [x for x in four if x != -1]
                    if len(filled) == 4:  # pin-hole inside the figure
                        n[r, c] = Counter(filled).most_common(1)[0][0]
                    continue
                if v == outline_code:
                    continue
                if v not in four:
                    cnt = Counter(nb).most_common(1)[0][0]
                    n[r, c] = cnt
        g = n
    return g


def merge_rare(grid: np.ndarray, pal_lab: np.ndarray, min_count: int) -> np.ndarray:
    g = grid.copy()
    while True:
        cnt = Counter(int(v) for v in g.ravel() if v >= 0)
        rare = [k for k, v in cnt.items() if v < min_count]
        if not rare or len(cnt) <= 2:
            return g
        keep = [k for k in cnt if k not in rare]
        for k in rare:
            d = np.linalg.norm(pal_lab[keep] - pal_lab[k], axis=1)
            g[g == k] = keep[int(d.argmin())]


# ----------------------------------------------------------------- render: pattern sheet (SVG)
def lum(rgb) -> float:
    r, g, b = [x / 255 for x in rgb]
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def render_svg(grid, codes, pal_rgb, title: str, subtitle: str, thumb_paths: dict[str, str] | None = None,
               cell: int = 30, bead_mm: float = 2.6) -> str:
    R, C = grid.shape
    used = Counter(int(v) for v in grid.ravel() if v >= 0)
    order = sorted(used, key=lambda k: (-used[k], codes[k]))
    total = sum(used.values())
    M = 56  # margin for axis labels
    gx0, gy0 = M + 24, 250
    gw, gh = C * cell, R * cell
    chip_w, chip_h, chip_gap = 118, 64, 12
    per_row = max(1, (gw + 2 * M - 48) // (chip_w + chip_gap))
    legend_rows = math.ceil(len(order) / per_row)
    W = gw + 2 * (M + 24)
    H = gy0 + gh + M + 90 + legend_rows * (chip_h + chip_gap + 26) + 90

    o: list[str] = []
    o.append(f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 {W} {H}" width="{W}" height="{H}">')
    o.append('<style>text{font-family:"Noto Sans SC","Arimo","PingFang SC","Microsoft YaHei",Arial,sans-serif}'
             '.c{font-family:"Arimo",Arial,sans-serif;font-weight:700;text-anchor:middle;dominant-baseline:central}'
             '.ax{font-family:"Arimo",Arial,sans-serif;font-size:12px;fill:#8a8f98;text-anchor:middle;dominant-baseline:central}'
             '.ax5{fill:#1f2937;font-weight:700}</style>')
    o.append(f'<rect width="{W}" height="{H}" fill="#FFFDF8"/>')
    # header band
    o.append(f'<rect x="0" y="0" width="{W}" height="200" fill="#FFF3E6"/>')
    o.append(f'<text x="{M}" y="78" font-size="46" font-weight="800" fill="#3B2A1E">{escape(title)}</text>')
    o.append(f'<text x="{M}" y="128" font-size="22" fill="#7A5C45">{escape(subtitle)}</text>')
    cm_w, cm_h = C * bead_mm / 10, R * bead_mm / 10
    o.append(f'<text x="{M}" y="166" font-size="20" fill="#9A7B62">{C} × {R} 格 · 共 {total:,} 颗 · {len(order)} 色 · MARD 色号 · {bead_mm}mm 小豆成品 ≈ {cm_w:.1f} × {cm_h:.1f} cm</text>')
    if thumb_paths:
        tx = W - M
        for label, href in thumb_paths.items():
            tw = 150
            tx -= tw
            o.append(f'<rect x="{tx-4}" y="22" width="{tw+8}" height="166" rx="10" fill="#fff" stroke="#E8D5C0"/>')
            o.append(f'<image x="{tx}" y="26" width="{tw}" height="136" preserveAspectRatio="xMidYMid meet" xlink:href="{escape(href)}"/>')
            o.append(f'<text x="{tx+tw/2}" y="178" font-size="15" text-anchor="middle" fill="#7A5C45">{escape(label)}</text>')
            tx -= 18

    # cells
    o.append('<g id="cells">')
    for r in range(R):
        for c in range(C):
            v = int(grid[r, c])
            x, y = gx0 + c * cell, gy0 + r * cell
            if v < 0:
                continue
            rgb = tuple(int(t) for t in pal_rgb[v])
            o.append(f'<rect x="{x}" y="{y}" width="{cell}" height="{cell}" fill="#{rgb[0]:02X}{rgb[1]:02X}{rgb[2]:02X}"/>')
    o.append('</g><g id="codes">')
    fs = cell * 0.36 if max(len(codes[k]) for k in order) <= 2 else cell * 0.33
    for r in range(R):
        for c in range(C):
            v = int(grid[r, c])
            if v < 0:
                continue
            rgb = pal_rgb[v]
            col = "#FFFFFF" if lum(rgb) < 0.42 else "#2A2A2A"
            o.append(f'<text class="c" x="{gx0 + c*cell + cell/2:.1f}" y="{gy0 + r*cell + cell/2 + 0.5:.1f}" font-size="{fs:.1f}" fill="{col}">{codes[v]}</text>')
    o.append('</g>')
    # grid lines
    o.append('<g id="grid" shape-rendering="crispEdges">')
    for i in range(C + 1):
        x = gx0 + i * cell
        sw, st = (2.2, "#2F2F2F") if i % 10 == 0 else ((1.3, "#7C7C7C") if i % 5 == 0 else (0.6, "#CFCFCF"))
        o.append(f'<line x1="{x}" y1="{gy0}" x2="{x}" y2="{gy0+gh}" stroke="{st}" stroke-width="{sw}"/>')
    for j in range(R + 1):
        y = gy0 + j * cell
        sw, st = (2.2, "#2F2F2F") if j % 10 == 0 else ((1.3, "#7C7C7C") if j % 5 == 0 else (0.6, "#CFCFCF"))
        o.append(f'<line x1="{gx0}" y1="{y}" x2="{gx0+gw}" y2="{y}" stroke="{st}" stroke-width="{sw}"/>')
    o.append(f'<rect x="{gx0}" y="{gy0}" width="{gw}" height="{gh}" fill="none" stroke="#2F2F2F" stroke-width="2.6"/>')
    # centre lines
    cxl, cyl = gx0 + (C // 2) * cell, gy0 + (R // 2) * cell
    o.append(f'<line x1="{cxl}" y1="{gy0-14}" x2="{cxl}" y2="{gy0+gh+14}" stroke="#E5484D" stroke-width="1.6" stroke-dasharray="7 5"/>')
    o.append(f'<line x1="{gx0-14}" y1="{cyl}" x2="{gx0+gw+14}" y2="{cyl}" stroke="#E5484D" stroke-width="1.6" stroke-dasharray="7 5"/>')
    o.append('</g>')
    # axis numbers on four sides
    o.append('<g id="axes">')
    for i in range(C):
        cls = "ax ax5" if (i + 1) % 5 == 0 else "ax"
        x = gx0 + i * cell + cell / 2
        o.append(f'<text class="{cls}" x="{x}" y="{gy0-16}">{i+1}</text><text class="{cls}" x="{x}" y="{gy0+gh+16}">{i+1}</text>')
    for j in range(R):
        cls = "ax ax5" if (j + 1) % 5 == 0 else "ax"
        y = gy0 + j * cell + cell / 2
        o.append(f'<text class="{cls}" x="{gx0-22}" y="{y}">{j+1}</text><text class="{cls}" x="{gx0+gw+22}" y="{y}">{j+1}</text>')
    o.append('</g>')
    # legend
    ly = gy0 + gh + M + 30
    o.append(f'<text x="{M}" y="{ly}" font-size="26" font-weight="800" fill="#3B2A1E">色号用量（MARD 221）</text>')
    o.append(f'<text x="{W-M}" y="{ly}" font-size="18" text-anchor="end" fill="#9A7B62">建议每色多备 10% · 合计 {total:,} 颗</text>')
    ly += 26
    for n, k in enumerate(order):
        rr, cc = divmod(n, per_row)
        x = M + cc * (chip_w + chip_gap)
        y = ly + rr * (chip_h + chip_gap + 26)
        rgb = pal_rgb[k]
        hexc = f"#{int(rgb[0]):02X}{int(rgb[1]):02X}{int(rgb[2]):02X}"
        tc = "#FFFFFF" if lum(rgb) < 0.42 else "#2A2A2A"
        o.append(f'<rect x="{x}" y="{y}" width="{chip_w}" height="{chip_h}" rx="12" fill="{hexc}" stroke="#D9C9B8" stroke-width="1.2"/>')
        o.append(f'<text class="c" x="{x+chip_w/2}" y="{y+chip_h/2}" font-size="24" fill="{tc}">{codes[k]}</text>')
        o.append(f'<text x="{x+chip_w/2}" y="{y+chip_h+20}" font-size="17" text-anchor="middle" fill="#5B4636">{used[k]} 颗</text>')
    fy = H - 36
    o.append(f'<text x="{W/2}" y="{fy}" font-size="15" text-anchor="middle" fill="#B39A84">红色虚线 = 中心线 · 粗线每 10 格 · 细粗线每 5 格 · 空白格不放豆 · 仅供个人手作交流</text>')
    o.append('</svg>')
    return "\n".join(o)


# ----------------------------------------------------------------- render: fused-bead preview
def render_preview(grid, pal_rgb, bead: int = 22, bg=(255, 253, 248)) -> Image.Image:
    R, C = grid.shape
    S = 3  # supersample
    b = bead * S
    im = Image.new("RGB", (C * b + 2 * b, R * b + 2 * b), bg)
    d = ImageDraw.Draw(im)
    for r in range(R):
        for c in range(C):
            v = int(grid[r, c])
            if v < 0:
                continue
            x, y = b + c * b, b + r * b
            rgb = tuple(int(t) for t in pal_rgb[v])
            dark = tuple(max(0, int(t * 0.82)) for t in rgb)
            hi = tuple(min(255, int(t + (255 - t) * 0.35)) for t in rgb)
            # fused bead: rounded square-ish circle, inner hole, small highlight
            d.rounded_rectangle([x + 0.06 * b, y + 0.06 * b, x + 0.94 * b, y + 0.94 * b], radius=0.34 * b, fill=dark)
            d.rounded_rectangle([x + 0.08 * b, y + 0.06 * b, x + 0.92 * b, y + 0.88 * b], radius=0.32 * b, fill=rgb)
            d.ellipse([x + 0.36 * b, y + 0.34 * b, x + 0.64 * b, y + 0.62 * b], fill=dark)
            d.ellipse([x + 0.22 * b, y + 0.16 * b, x + 0.38 * b, y + 0.28 * b], fill=hi)
    return im.resize((im.width // S, im.height // S), Image.LANCZOS)


def svg_to_png(svg: str, out: Path, zoom: float = 2.0, resources_dir: str | None = None) -> bool:
    try:
        import resvg_py  # type: ignore

        data = resvg_py.svg_to_bytes(svg_string=svg, zoom=zoom, resources_dir=resources_dir,
                                     font_dirs=[str(Path.home() / ".fonts")])
        out.write_bytes(bytes(data))
        return True
    except Exception as e:  # noqa: BLE001
        print(f"[png] resvg unavailable/failed: {e}")
        return False


# ----------------------------------------------------------------- driver
def process(src: Path, out_dir: Path, item: dict, codes, pal_rgb, pal_lab, cols: int, k: int):
    name = item.get("name") or src.stem
    title = item.get("title") or f"拼豆图纸｜{name}"
    img = Image.open(src).convert("RGB")
    box = item.get("crop")
    crop = img.crop(tuple(box)) if box else img
    if item.get("style", "photo") == "pixel":
        grid, bg, outline_code = build_grid_pixel(crop, item.get("cols", cols), item.get("k", 9), codes, pal_lab,
                                                  bg_hints=item.get("bg"))
    else:
        grid, bg, outline_code = build_grid(crop, item.get("cols", cols), item.get("k", k), codes, pal_lab,
                                            remove_bg=item.get("remove_bg", True), bg_hints=item.get("bg"))
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = out_dir / name
    prev = render_preview(grid, pal_rgb)
    prev_path = Path(f"{stem}_成品预览.png")
    prev.save(prev_path, optimize=True)
    thumb = crop.copy()
    thumb.thumbnail((600, 600))
    thumb_path = Path(f"{stem}_原图裁切.jpg")
    thumb.save(thumb_path, quality=90)
    def data_uri(img: Image.Image) -> str:  # self-contained SVG: thumbnails embedded, no sidecar files needed
        import base64
        import io

        t = img.convert("RGB").copy()
        t.thumbnail((300, 300))
        buf = io.BytesIO()
        t.save(buf, "JPEG", quality=85)
        return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()

    svg = render_svg(grid, codes, pal_rgb, title, item.get("subtitle", "原图 → 主体裁切 → 去背景 → MARD 色号量化"),
                     thumb_paths={"成品预览": data_uri(prev), "原图": data_uri(crop)})
    svg_path = Path(f"{stem}_拼豆图纸.svg")
    svg_path.write_text(svg, encoding="utf-8")
    svg_to_png(svg, Path(f"{stem}_拼豆图纸.png"), zoom=2.0, resources_dir=str(out_dir))
    with open(f"{stem}_色号表.csv", "w", newline="", encoding="utf-8-sig") as f:
        wr = csv.writer(f)
        wr.writerow(["行\\列"] + [str(i + 1) for i in range(grid.shape[1])])
        for r in range(grid.shape[0]):
            wr.writerow([r + 1] + [codes[v] if v >= 0 else "" for v in grid[r]])
    used = Counter(codes[int(v)] for v in grid.ravel() if v >= 0)
    meta = {"name": name, "source": src.name, "crop": box, "cols": int(grid.shape[1]), "rows": int(grid.shape[0]),
            "total_beads": int(sum(used.values())), "colors": len(used), "usage": dict(used.most_common()),
            "outline_code": codes[outline_code], "backend": backend_name(), "palette": "MARD 221"}
    Path(f"{stem}_用量.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[beads] {name}: {meta['cols']}x{meta['rows']} beads={meta['total_beads']} colors={meta['colors']} backend={meta['backend']}", flush=True)
    return meta


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", required=True, help="JSON: {items:[{file,name,title,crop:[x0,y0,x1,y1],cols}]}")
    ap.add_argument("--src-dir", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--cols", type=int, default=58)
    ap.add_argument("--k", type=int, default=20)
    ap.add_argument("--only", default="")
    a = ap.parse_args()
    codes, pal_rgb, pal_lab = load_palette()
    spec = json.loads(Path(a.spec).read_text(encoding="utf-8"))
    metas = []
    for it in spec["items"]:
        if a.only and a.only not in it["file"]:
            continue
        metas.append(process(Path(a.src_dir) / it["file"], Path(a.out_dir), it, codes, pal_rgb, pal_lab, a.cols, a.k))
    Path(a.out_dir, "beads_summary.json").write_text(json.dumps(metas, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
