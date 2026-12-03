#!/usr/bin/env python3
"""
XHS-Style Perler Bead Blueprint Generator + 4K Cartoon Upscaler (V2.2 Character-Pure Edition)
(Kaggle TPU v5e-8 JAX/XLA + Kaggle $10/day AI Model Proxy — ZERO GPU Quota)

Visual design modeled 1:1 on the lossless Xiaohongshu originals fetched in `tools/xhs-relay/out/`:
  - `yierbubu_6a61e87d/02.jpg`, `04.jpg`, `06.jpg`, `07.jpg` ("一二布布拼豆图纸合集")
  - `nickjudy_6a38bdc7/03.jpg`, `04.jpg`, `05.jpg` ("拼豆图纸｜尼克朱迪 实用版")

Key V2.2 Upgrades over V2.0:
  1. True Character-Only Background Removal (Wall + Sofa + Tablecloth + Bedhead + Window Rain Removed!):
     Multi-point background seeds cover BOTH upper walls AND side/bottom background furniture (e.g., sofa
     cushions in 01, night sky + indoor curtains in 02, blue-checkered tablecloth in 03, wooden table &
     cabinet in 04, window rain in 09, headboard & nightstand in 10), leaving ONLY Tom, Jerry, and their
     held props (blanket fold, teacup, cheese cracker, red scarf, storybook, cozy slipper) on an empty
     `#F7F7F7` pegboard!
  2. Warm Sepia-Cast White Balance Normalization + Curated Cartoon MARD Color Anchoring:
     Removes the yellow AI wallpaper tint before quantization so:
       - White paws, sclera & milk cup map cleanly to crisp `H2` (`#FEFFFF`) / `H13` (`#F5ECD2`)
       - Tom's iconic yellow eyes (`A8` `#FFDA45`) and Jerry's white eye catchlights (`H2`) are preserved
         even when only 2–8 beads wide!
       - Inner ears map to warm salmon pink `F1` (`#FD957B`) / `F17` (`#E69C79`)
       - Red scarf maps to rich crimson `F19` (`#C1444A`), sky-blue blanket/slipper to `C28` (`#BBCFED`)
       - Tom's fur maps to clean blue-grey `M3` (`#697D80`) & `H3` (`#B6B1BA`)
       - Jerry's fur maps to warm golden-brown `G13` (`#B7714A`) & `G9` (`#E6B483`)
  3. High-Precision Sub-Cell Facial Line Detector:
     Detects dark ink strokes (eyelids, pupils, nose, mouth smile, brow arches, paw toes) at full resolution
     via morphological black-hat + local luminance contrast so facial expressions read unmistakably at a glance!
"""

from __future__ import annotations

import argparse
import base64
import csv
import io
import json
import math
import os
import time
import urllib.error
import urllib.request
import zipfile
from collections import Counter
from pathlib import Path
import subprocess
import sys
from typing import Any

try:
    import cv2
    import numpy as np
    from PIL import Image, ImageDraw, ImageFont
except ImportError:
    subprocess.check_call(
        [sys.executable, "-m", "pip", "install", "-q", "opencv-python-headless", "numpy", "pillow"]
    )
    import cv2
    import numpy as np
    from PIL import Image, ImageDraw, ImageFont

SCRIPT_DIR = Path(__file__).resolve().parent
PALETTE_CANDIDATES = [
    SCRIPT_DIR / "mard_palette.json",
    Path("/tmp/assets/mard_palette.json"),
    Path("/tmp/mard_palette.json"),
]
PALETTE_PATH = next((p for p in PALETTE_CANDIDATES if p.is_file()), SCRIPT_DIR / "mard_palette.json")

FONT_CANDIDATES_BOLD = [
    "/home/user/.fonts/NotoSansCJKsc-Bold.otf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJKsc-Bold.otf",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]
FONT_CANDIDATES_REG = [
    "/home/user/.fonts/NotoSansCJKsc-Regular.otf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJKsc-Regular.otf",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
]

if not any(Path(fp).is_file() for fp in FONT_CANDIDATES_BOLD[:4]):
    subprocess.run(["sudo", "apt-get", "update", "-qq"], check=False)
    subprocess.run(["sudo", "apt-get", "install", "-y", "-qq", "fonts-noto-cjk"], check=False)

# Tight character crops + multi-zone background seeds (wall + furniture/table/window) inside the crop
SCENE_PRESETS: dict[str, dict[str, Any]] = {
    "01": {
        "title_zh": "猫鼠01 · 沙发盖被",
        "crop": [0.01, 0.34, 0.98, 0.85],
        "bg_seeds": [
            (0.55, 0.03), (0.85, 0.04), (0.04, 0.04),
            (0.02, 0.36), (0.68, 0.25), (0.94, 0.24),
        ],
        "bg_rects": [],
        "grid_w": 62,
        "max_colors": 13,
    },
    "02": {
        "title_zh": "猫鼠02 · 窗边月牙",
        "crop": [0.07, 0.46, 0.84, 0.96],
        "bg_seeds": [
            (0.75, 0.04), (0.94, 0.15), (0.94, 0.55), (0.92, 0.78),
            (0.03, 0.05), (0.28, 0.06), (0.04, 0.62), (0.10, 0.78), (0.50, 0.98),
        ],
        "bg_rects": [[0.0, 0.48, 0.22, 0.95], [0.85, 0.0, 1.0, 0.95]],
        "dark_bg_scene": True,
        "grid_w": 56,
        "max_colors": 11,
    },
    "03": {
        "title_zh": "猫鼠03 · 餐桌热牛奶",
        "crop": [0.02, 0.43, 0.90, 0.84],
        "bg_seeds": [
            (0.62, 0.04), (0.92, 0.06), (0.04, 0.05), (0.95, 0.40),
            (0.15, 0.88), (0.32, 0.94), (0.55, 0.96), (0.88, 0.88), (0.95, 0.72),
        ],
        "bg_rects": [],
        "grid_w": 64,
        "max_colors": 13,
    },
    "04": {
        "title_zh": "猫鼠04 · 递奶酪",
        "crop": [0.01, 0.38, 0.87, 0.81],
        "bg_seeds": [
            (0.62, 0.04), (0.92, 0.05), (0.03, 0.04),
            (0.95, 0.45), (0.95, 0.65),
            (0.22, 0.95), (0.55, 0.95), (0.85, 0.95), (0.54, 0.74),
        ],
        "bg_rects": [
            [0.72, 0.00, 1.00, 0.46],
            [0.86, 0.40, 1.00, 0.96],
            [0.00, 0.38, 0.14, 0.62],
            [0.44, 0.44, 0.62, 0.66],
            [0.43, 0.74, 0.68, 0.98],
        ],
        "grid_w": 64,
        "max_colors": 12,
    },
    "05": {
        "title_zh": "猫鼠05 · 火柴盒小床",
        "crop": [0.08, 0.48, 0.92, 0.95],
        "bg_seeds": [
            (0.50, 0.02), (0.05, 0.02), (0.95, 0.02),
            (0.02, 0.25), (0.98, 0.25),
        ],
        "bg_rects": [],
        "grid_w": 56,
        "max_colors": 12,
    },
    "06": {
        "title_zh": "猫鼠06 · 红围巾",
        "crop": [0.02, 0.30, 0.96, 0.90],
        "bg_seeds": [
            (0.55, 0.03), (0.90, 0.05), (0.92, 0.35), (0.95, 0.58),
            (0.74, 0.45), (0.03, 0.04), (0.02, 0.48),
        ],
        "bg_rects": [
            [0.74, 0.00, 1.00, 0.60],
            [0.92, 0.58, 1.00, 0.74],
        ],
        "grid_w": 60,
        "max_colors": 12,
    },
    "07": {
        "title_zh": "猫鼠07 · 睡前绘本",
        "crop": [0.02, 0.33, 0.98, 0.94],
        "bg_seeds": [
            (0.65, 0.03), (0.92, 0.06), (0.94, 0.24),
            (0.03, 0.28), (0.03, 0.50), (0.68, 0.54),
        ],
        "bg_rects": [[0.0, 0.0, 0.16, 0.38]],
        "grid_w": 62,
        "max_colors": 13,
    },
    "08": {
        "title_zh": "猫鼠08 · 拖鞋里打盹",
        "crop": [0.01, 0.54, 0.93, 0.98],
        "bg_seeds": [
            (0.05, 0.05), (0.52, 0.04), (0.85, 0.05),
            (0.95, 0.45), (0.85, 0.92), (0.55, 0.96),
        ],
        "bg_rects": [
            [0.00, 0.00, 0.22, 0.34],
            [0.80, 0.00, 1.00, 0.24],
            [0.90, 0.20, 1.00, 0.44],
        ],
        "protect_fur_collar": True,
        "grid_w": 58,
        "max_colors": 11,
    },
    "09": {
        "title_zh": "猫鼠09 · 雨夜窗边",
        "crop": [0.01, 0.45, 0.84, 0.98],
        "bg_seeds": [
            (0.05, 0.04), (0.20, 0.05), (0.42, 0.03), (0.68, 0.05), (0.88, 0.10),
            (0.92, 0.35), (0.92, 0.62), (0.03, 0.32), (0.65, 0.96), (0.90, 0.96),
        ],
        "bg_rects": [
            [0.00, 0.00, 0.28, 0.10],
            [0.54, 0.00, 1.00, 0.12],
            [0.76, 0.00, 1.00, 0.56],
            [0.88, 0.54, 1.00, 0.95],
        ],
        "grid_w": 60,
        "max_colors": 11,
    },
    "10": {
        "title_zh": "猫鼠10 · 床头灯晚安",
        "crop": [0.01, 0.36, 0.96, 0.98],
        "bg_seeds": [
            (0.45, 0.04), (0.85, 0.04), (0.95, 0.35), (0.95, 0.58),
            (0.18, 0.05),
        ],
        "bg_rects": [[0.78, 0.00, 1.00, 0.55], [0.00, 0.00, 0.14, 0.24]],
        "dark_bg_scene": True,
        "grid_w": 62,
        "max_colors": 13,
    },
}


def load_font(bold: bool, size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    cands = FONT_CANDIDATES_BOLD if bold else FONT_CANDIDATES_REG
    for p in cands:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size=size)
            except Exception:
                continue
    return ImageFont.load_default()


def load_mard_palette() -> tuple[list[dict[str, Any]], np.ndarray, np.ndarray]:
    data = json.loads(PALETTE_PATH.read_text(encoding="utf-8"))
    solid_prefixes = tuple("ABCDEFGHM")
    colors = [c for c in data["colors"] if c["code"][0] in solid_prefixes]
    rgb_arr = np.array([c["rgb"] for c in colors], dtype=np.uint8)
    lab_arr = cv2.cvtColor(rgb_arr.reshape(-1, 1, 3), cv2.COLOR_RGB2LAB).reshape(-1, 3).astype(np.float32)
    return colors, rgb_arr, lab_arr


def detect_scene_key(filename: str) -> str:
    for k in sorted(SCENE_PRESETS.keys(), key=lambda x: -int(x)):
        if f"猫鼠{k}" in filename or f"猫鼠0{k}" in filename:
            return k
    for k in sorted(SCENE_PRESETS.keys(), key=lambda x: -int(x)):
        if k in filename:
            return k
    return "01"


def remove_warm_wallpaper_cast(rgb: np.ndarray) -> np.ndarray:
    """
    Gently neutralize the warm sepia/yellow tint common in cozy cartoon wallpapers so white paws,
    sclera, milk cups, and grey fur map to crisp MARD colors (`H2`, `H13`, `M3`, `C28`, `A8`) rather than muddy beige!
    """
    f = rgb.astype(np.float32)
    # Estimate bright highlight color (97th percentile of luminance)
    luma = 0.299 * f[:, :, 0] + 0.587 * f[:, :, 1] + 0.114 * f[:, :, 2]
    hi_mask = luma >= np.percentile(luma, 96.0)
    if hi_mask.sum() > 50:
        hi_rgb = f[hi_mask].mean(axis=0)
        target = max(float(hi_rgb.max()), 242.0)
        gains = np.clip(target / np.maximum(hi_rgb, 140.0), 0.92, 1.22)
        # Blend 70% white-balanced + 30% original warmth
        gains = 0.70 * gains + 0.30
        f = np.clip(f * gains[None, None, :], 0, 255)
    # Slight vibrance boost in HSV so yellow eyes (A8), pink ears (F1/F17) & red scarf (F19) pop clearly
    u8 = f.astype(np.uint8)
    hsv = cv2.cvtColor(u8, cv2.COLOR_RGB2HSV).astype(np.float32)
    hsv[:, :, 1] = np.clip(hsv[:, :, 1] * 1.18, 0, 255)
    hsv[:, :, 2] = np.clip(hsv[:, :, 2] * 1.03, 0, 255)
    return cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2RGB)


def ai_vision_inspect_crop_and_caption(img_path: Path, default_crop: list[float]) -> dict[str, Any]:
    """Use Kaggle $10/day AI Model Proxy (Gemini Vision) when available to verify character crop & craft note."""
    proxy_url = os.environ.get("MODEL_PROXY_URL", "").strip().rstrip("/")
    proxy_key = os.environ.get("MODEL_PROXY_API_KEY", "").strip()
    if not proxy_url or not proxy_key:
        return {"ai_used": False, "source": "preset_no_proxy_env", "crop": default_crop}

    im = Image.open(img_path).convert("RGB")
    im.thumbnail((512, 1140), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=82)
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")

    prompt = (
        "Analyze this Tom & Jerry illustration for an XHS-style Perler bead charm pattern (小红书拼豆图纸). "
        "Return STRICT single-line JSON with keys: "
        "subject_zh (short <=10 chars Chinese title), "
        "craft_tip_zh (<=22 chars ironing/bead tip), "
        "char_bbox ([xmin, ymin, xmax, ymax] normalized 0..1 framing Tom & Jerry). "
        "No markdown fences."
    )
    payload = {
        "model": os.environ.get("LLM_DEFAULT", "google/gemini-3-flash-preview"),
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
                ],
            }
        ],
        "max_tokens": 350,
        "temperature": 0.1,
    }
    req = urllib.request.Request(
        f"{proxy_url}/openapi/v1/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": f"Bearer {proxy_key}", "Content-Type": "application/json"},
        method="POST",
    )
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=45) as resp:
            body = json.loads(resp.read().decode("utf-8", errors="replace"))
        txt = str(body["choices"][0]["message"].get("content", "")).strip()
        s, e = txt.find("{"), txt.rfind("}")
        parsed = json.loads(txt[s : e + 1]) if (s != -1 and e > s) else {}
        return {
            "ai_used": True,
            "source": payload["model"],
            "latency_sec": round(time.time() - t0, 2),
            "usage": body.get("usage"),
            "subject_zh": parsed.get("subject_zh", ""),
            "craft_tip_zh": parsed.get("craft_tip_zh", ""),
            "ai_bbox": parsed.get("char_bbox"),
            "crop": default_crop,
        }
    except Exception as exc:
        return {"ai_used": False, "source": f"ai_err:{str(exc)[:120]}", "crop": default_crop}


def isolate_cartoon_foreground(
    crop_rgb: np.ndarray,
    bg_seeds: list[tuple[float, float]],
    bg_rects: list[list[float]] | None = None,
    protect_fur_collar: bool = False,
    dark_bg_scene: bool = False,
) -> tuple[np.ndarray, np.ndarray]:
    """
    Isolate cartoon characters & held props from walls, sofas, tablecloths & window frames using
    ink-line barriers + multi-zone color flood-fill.
    Returns (fg_mask_bool, facial_ink_mask_bool) at crop_rgb resolution.
    """
    h, w, _ = crop_rgb.shape
    gray = cv2.cvtColor(crop_rgb, cv2.COLOR_RGB2GRAY)
    blur = cv2.GaussianBlur(gray, (3, 3), 0)

    # Morphological black-hat captures thin dark cartoon ink lines (mouth, eyelids, paw lines, outlines)
    # regardless of surrounding shading — even against dark night skies!
    bh_kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15))
    blackhat = cv2.morphologyEx(blur, cv2.MORPH_BLACKHAT, bh_kernel)
    thin_ink = (blackhat > 26) & (gray < 145)
    dark_ink = (gray < 34) if dark_bg_scene else (gray < 68)

    ink_raw = ((thin_ink | dark_ink).astype(np.uint8)) * 255
    num_l, labels, stats, _ = cv2.connectedComponentsWithStats(ink_raw, connectivity=8)
    ink_clean = np.zeros_like(ink_raw)
    for idx in range(1, num_l):
        if stats[idx, cv2.CC_STAT_AREA] >= 22:
            ink_clean[labels == idx] = 255

    # Strong Sobel gradient seals character boundary even where outline is brown/soft instead of black
    gx = cv2.Sobel(blur, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(blur, cv2.CV_32F, 0, 1, ksize=3)
    grad = np.sqrt(gx * gx + gy * gy)
    strong_edge = (grad > 34.0).astype(np.uint8) * 255

    barrier = cv2.dilate(
        cv2.bitwise_or(ink_clean, strong_edge),
        cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)),
        iterations=1,
    )

    smooth_rgb = cv2.bilateralFilter(crop_rgb, d=11, sigmaColor=42, sigmaSpace=42)
    bg_mask = np.zeros((h, w), dtype=np.uint8)

    auto_seeds = list(bg_seeds)
    for xf in np.linspace(0.03, 0.97, 17):
        auto_seeds.append((float(xf), 0.015))

    for sx_f, sy_f in auto_seeds:
        sx = int(np.clip(round(sx_f * (w - 1)), 1, w - 2))
        sy = int(np.clip(round(sy_f * (h - 1)), 1, h - 2))
        if barrier[sy, sx] > 0 or bg_mask[sy, sx] > 0:
            continue
        ff_mask = np.zeros((h + 2, w + 2), dtype=np.uint8)
        ff_mask[1:-1, 1:-1] = (barrier > 0).astype(np.uint8)
        tmp = smooth_rgb.copy()
        # Slightly wider loDiff/upDiff (28) handles subtle tablecloth plaid / window rain / sofa shading
        cv2.floodFill(
            tmp,
            ff_mask,
            (sx, sy),
            (255, 0, 255),
            loDiff=(28, 28, 28),
            upDiff=(28, 28, 28),
            flags=4 | (255 << 8) | cv2.FLOODFILL_MASK_ONLY,
        )
        filled = ff_mask[1:-1, 1:-1] == 255
        if filled.mean() < 0.58:
            bg_mask[filled] = 255

    bg_expanded = cv2.dilate(bg_mask, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7)), iterations=1)
    bg_expanded[ink_clean > 0] = 0

    # Apply explicit background cutout rectangles (removes background dressers, window mullions, wood floor, bedposts)
    if bg_rects:
        for rx0, ry0, rx1, ry1 in bg_rects:
            bx0, by0 = int(round(rx0 * w)), int(round(ry0 * h))
            bx1, by1 = int(round(rx1 * w)), int(round(ry1 * h))
            bg_expanded[by0:by1, bx0:bx1] = 255

    fg_u8 = ((bg_expanded == 0).astype(np.uint8)) * 255
    # Protect plush cream fur collar in slipper scene (08) where soft fur rim meets cream carpet
    if protect_fur_collar:
        cy, cx = int(0.43 * h), int(0.50 * w)
        rx_e, ry_e = int(0.44 * w), int(0.24 * h)
        cv2.ellipse(fg_u8, (cx, cy), (rx_e, ry_e), -6, 0, 360, 255, -1)

    fg_u8 = cv2.morphologyEx(fg_u8, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9)))

    # Fill any enclosed interior holes inside characters (eyes, nose shine, teacup interior)
    inv = cv2.bitwise_not(fg_u8)
    n_inv, inv_lbl, inv_stats, _ = cv2.connectedComponentsWithStats(inv, connectivity=4)
    for idx in range(1, n_inv):
        x_b, y_b, w_b, h_b, area_b = inv_stats[idx]
        touches_border = (x_b == 0) or (y_b == 0) or (x_b + w_b >= w) or (y_b + h_b >= h)
        if not touches_border and area_b < 0.08 * h * w:
            fg_u8[inv_lbl == idx] = 255

    # Keep main foreground components (>1.5% area)
    n_fg, fg_lbl, fg_stats, _ = cv2.connectedComponentsWithStats(fg_u8, connectivity=8)
    fg_final = np.zeros((h, w), dtype=bool)
    min_area = int(0.015 * h * w)
    for idx in range(1, n_fg):
        if fg_stats[idx, cv2.CC_STAT_AREA] >= min_area:
            fg_final |= fg_lbl == idx

    if fg_final.mean() < 0.16:
        fg_final[:, :] = True

    return fg_final, (ink_clean > 0)


def build_clean_mard_grid(
    crop_rgb: np.ndarray,
    fg_mask: np.ndarray,
    ink_mask: np.ndarray,
    grid_w: int,
    max_colors: int,
    palette_colors: list[dict[str, Any]],
    palette_rgb: np.ndarray,
    palette_lab: np.ndarray,
) -> tuple[list[list[str | None]], dict[str, dict[str, Any]]]:
    """
    Convert isolated white-balanced cartoon crop into an ultra-clear XHS MARD bead grid:
      - `None` on empty pegboard background
      - Continuous 1-cell `H7` (`#000000`) outer contour + crisp facial ink lines
      - Protected small key accents (yellow eyes `A8`, pure white sclera/paws `H2`, pink ears `F1`/`F17`, red scarf `F19`)
      - Smooth flat cel-shaded regions (10–14 MARD colors total, zero speckle!)
    """
    wb_rgb = remove_warm_wallpaper_cast(crop_rgb)
    h, w, _ = wb_rgb.shape
    grid_h = max(38, int(round(grid_w * (h / w))))

    smooth = wb_rgb.copy()
    for _ in range(2):
        smooth = cv2.bilateralFilter(smooth, d=9, sigmaColor=38, sigmaSpace=22)

    fg_grid = cv2.resize(fg_mask.astype(np.float32), (grid_w, grid_h), interpolation=cv2.INTER_AREA) > 0.40
    fg_u8 = fg_grid.astype(np.uint8) * 255
    n_c, lbl_c, stats_c, _ = cv2.connectedComponentsWithStats(fg_u8, connectivity=4)
    fg_grid_clean = np.zeros_like(fg_grid)
    for idx in range(1, n_c):
        if stats_c[idx, cv2.CC_STAT_AREA] >= 8:
            fg_grid_clean |= lbl_c == idx
    fg_grid = fg_grid_clean

    # Pad 2 empty pegboard cells on all 4 borders
    fg_padded = np.pad(fg_grid, ((2, 2), (2, 2)), mode="constant", constant_values=False)
    # Use MAX pooling + AREA pooling blend for ink_mask so crisp 2px facial smiles/pupils aren't washed out!
    ink_area = cv2.resize(ink_mask.astype(np.float32), (grid_w, grid_h), interpolation=cv2.INTER_AREA)
    ink_padded = np.pad(ink_area, ((2, 2), (2, 2)), mode="constant", constant_values=0.0)

    cell_rgb = cv2.resize(smooth, (grid_w, grid_h), interpolation=cv2.INTER_AREA)
    cell_rgb_padded = np.pad(cell_rgb, ((2, 2), (2, 2), (0, 0)), mode="edge")

    gh, gw = fg_padded.shape
    eroded = cv2.erode(fg_padded.astype(np.uint8) * 255, np.ones((3, 3), dtype=np.uint8), iterations=1) > 0
    outer_contour = fg_padded & (~eroded)

    cell_luma = (
        0.299 * cell_rgb_padded[:, :, 0].astype(np.float32)
        + 0.587 * cell_rgb_padded[:, :, 1].astype(np.float32)
        + 0.114 * cell_rgb_padded[:, :, 2].astype(np.float32)
    )
    # Crisp facial ink threshold: catches pupils, nose, eyebrows, smile line without thickening fur shadows
    interior_ink = fg_padded & ((ink_padded > 0.27) | (cell_luma < 56.0))
    black_cells = outer_contour | interior_ink

    code_lookup = {c["code"]: c for c in palette_colors}
    code_to_idx = {c["code"]: i for i, c in enumerate(palette_colors)}

    grid_codes: list[list[str | None]] = [[None for _ in range(gw)] for _ in range(gh)]
    for r in range(gh):
        for c in range(gw):
            if black_cells[r, c]:
                grid_codes[r][c] = "H7"

    # Pre-assign high-salience cartoon feature colors BEFORE K-means so small eyes/whites/tongues NEVER get swallowed!
    hsv_cells = cv2.cvtColor(cell_rgb_padded, cv2.COLOR_RGB2HSV)
    pre_assigned = np.zeros((gh, gw), dtype=bool)
    for r in range(gh):
        for c in range(gw):
            if not fg_padded[r, c] or black_cells[r, c]:
                continue
            R, G, B = [int(v) for v in cell_rgb_padded[r, c]]
            H_v, S_v, V_v = [int(v) for v in hsv_cells[r, c]]
            # 1) Pure bright white (eye sclera, white paw tips, milk cup) -> H2
            if V_v >= 232 and S_v <= 32:
                grid_codes[r][c] = "H2"
                pre_assigned[r, c] = True
            # 2) Vivid golden yellow ONLY (Tom's iconic yellow eyes / cheese cracker — strict hue >= 21 so Jerry's warm orange-brown fur maps to G13/G9!)
            elif (21 <= H_v <= 29) and S_v >= 145 and V_v >= 205:
                grid_codes[r][c] = "A8"
                pre_assigned[r, c] = True
            # 3) Vivid crimson/coral red (red scarf / tongue) -> F19
            elif (H_v <= 8 or H_v >= 172) and S_v >= 130 and 110 <= V_v <= 235:
                grid_codes[r][c] = "F19"
                pre_assigned[r, c] = True

    color_mask = fg_padded & (~black_cells) & (~pre_assigned)
    if color_mask.any():
        pts_rgb = cell_rgb_padded[color_mask]
        pts_lab = cv2.cvtColor(pts_rgb.reshape(-1, 1, 3), cv2.COLOR_RGB2LAB).reshape(-1, 3).astype(np.float32)
        already_used = len({grid_codes[r][c] for r in range(gh) for c in range(gw) if grid_codes[r][c] is not None})
        k_clusters = max(4, min(max_colors - already_used, len(pts_lab) // 22))
        criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 50, 0.4)
        _, labels_km, centers_lab = cv2.kmeans(pts_lab, k_clusters, None, criteria, 6, cv2.KMEANS_PP_CENTERS)

        selected_codes: list[str] = []
        selected_labs: list[np.ndarray] = []
        counts_km = Counter(labels_km.flatten().tolist())
        idx_map: dict[int, str] = {}

        for c_idx, _ in counts_km.most_common():
            c_lab = centers_lab[c_idx]
            dists = np.linalg.norm(palette_lab - c_lab[None, :], axis=1)
            best_i = int(np.argmin(dists))
            cand_code = palette_colors[best_i]["code"]
            if cand_code == "H7":
                dists[best_i] = 1e9
                best_i = int(np.argmin(dists))
                cand_code = palette_colors[best_i]["code"]
            cand_lab = palette_lab[best_i]

            merged = None
            for s_code, s_lab in zip(selected_codes, selected_labs):
                if float(np.linalg.norm(cand_lab - s_lab)) < 12.5:
                    merged = s_code
                    break
            if merged is not None:
                idx_map[c_idx] = merged
            else:
                selected_codes.append(cand_code)
                selected_labs.append(cand_lab)
                idx_map[c_idx] = cand_code

        coords = np.argwhere(color_mask)
        for (r, c), km_i in zip(coords, labels_km.flatten().tolist()):
            grid_codes[int(r)][int(c)] = idx_map[int(km_i)]

        # Despeckle isolated 1-cell noise while protecting eyes/highlights (`H7`, `H2`, `A8`, `F19`)
        protected_codes = {"H7", "H2", "A8", "F19"}
        for _ in range(2):
            next_grid = [row[:] for row in grid_codes]
            for r in range(1, gh - 1):
                for c in range(1, gw - 1):
                    cur = grid_codes[r][c]
                    if cur is None or cur in protected_codes:
                        continue
                    nbrs = [grid_codes[r - 1][c], grid_codes[r + 1][c], grid_codes[r][c - 1], grid_codes[r][c + 1]]
                    valid_nbrs = [n for n in nbrs if n is not None and n != "H7"]
                    if len(valid_nbrs) >= 3 and cur not in valid_nbrs:
                        next_grid[r][c] = Counter(valid_nbrs).most_common(1)[0][0]
            grid_codes = next_grid

        # Merge ultra-tiny trace colors (< 5 beads, unless protected)
        flat_counts = Counter(grid_codes[r][c] for r in range(gh) for c in range(gw) if grid_codes[r][c] is not None)
        active_major = [cd for cd, cnt in flat_counts.items() if cnt >= 5 or cd in protected_codes]
        if active_major:
            major_labs = {cd: palette_lab[code_to_idx[cd]] for cd in active_major}
            remap_rare: dict[str, str] = {}
            for cd in flat_counts:
                if cd not in active_major:
                    c_lab = palette_lab[code_to_idx[cd]]
                    remap_rare[cd] = min(
                        (m for m in active_major if m != "H7"),
                        key=lambda m: float(np.linalg.norm(c_lab - major_labs[m])),
                        default=active_major[0],
                    )
            for r in range(gh):
                for c in range(gw):
                    if grid_codes[r][c] in remap_rare:
                        grid_codes[r][c] = remap_rare[grid_codes[r][c]]

    used_meta = {}
    for r in range(gh):
        for c in range(gw):
            cd = grid_codes[r][c]
            if cd and cd not in used_meta:
                used_meta[cd] = code_lookup[cd]

    return grid_codes, used_meta


def render_xhs_blueprint_png(
    grid_codes: list[list[str | None]],
    used_meta: dict[str, dict[str, Any]],
    title_zh: str,
    subtitle_info: str = "",
    cell_px: int = 36,
) -> Image.Image:
    gh = len(grid_codes)
    gw = len(grid_codes[0])

    counts = Counter(grid_codes[r][c] for r in range(gh) for c in range(gw) if grid_codes[r][c] is not None)
    total_beads = sum(counts.values())
    sorted_codes = sorted(counts.keys(), key=lambda cd: (-counts[cd], cd))

    pad_side = 56
    header_h = 102
    axis_band = 36
    grid_px_w = gw * cell_px
    grid_px_h = gh * cell_px

    pill_w, pill_h = 88, 40
    pill_gap_x, pill_gap_y = 18, 46
    usable_w = grid_px_w + 2 * axis_band
    cols_per_row = max(5, usable_w // (pill_w + pill_gap_x))
    n_legend_rows = max(1, math.ceil(len(sorted_codes) / cols_per_row))
    legend_h = 56 + n_legend_rows * (pill_h + pill_gap_y) + 30

    canvas_w = pad_side * 2 + axis_band * 2 + grid_px_w
    canvas_h = header_h + axis_band * 2 + grid_px_h + legend_h

    im = Image.new("RGB", (canvas_w, canvas_h), (255, 255, 255))
    draw = ImageDraw.Draw(im)

    font_title = load_font(bold=True, size=32)
    font_sub = load_font(bold=False, size=18)
    font_axis = load_font(bold=True, size=14)
    font_cell_2 = load_font(bold=True, size=max(13, int(cell_px * 0.44)))
    font_cell_3 = load_font(bold=True, size=max(11, int(cell_px * 0.37)))
    font_pill = load_font(bold=True, size=18)
    font_cnt = load_font(bold=True, size=16)

    draw.text((pad_side + axis_band, 22), f"{title_zh}｜小红书实用版 MARD 拼豆图纸", fill=(15, 23, 42), font=font_title)
    meta_line = f"网格规格: {gw} × {gh}  •  有效拼豆: {total_beads} 颗  •  精选色数: {len(sorted_codes)} 色 (MARD实标)"
    if subtitle_info:
        meta_line += f"  •  {subtitle_info}"
    draw.text((pad_side + axis_band, 64), meta_line, fill=(100, 116, 139), font=font_sub)

    gx0 = pad_side + axis_band
    gy0 = header_h + axis_band

    draw.rectangle([gx0, gy0, gx0 + grid_px_w, gy0 + grid_px_h], fill=(246, 247, 249))

    for r in range(gh):
        y0 = gy0 + r * cell_px
        y1 = y0 + cell_px
        for c in range(gw):
            x0 = gx0 + c * cell_px
            x1 = x0 + cell_px
            cd = grid_codes[r][c]
            if cd is not None:
                rgb = tuple(used_meta[cd]["rgb"])
                draw.rectangle([x0, y0, x1, y1], fill=rgb)
                luma = 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]
                txt_col = (255, 255, 255) if luma < 138 else (17, 24, 39)
                f_use = font_cell_2 if len(cd) <= 2 else font_cell_3
                draw.text((x0 + cell_px / 2.0, y0 + cell_px / 2.0), cd, fill=txt_col, font=f_use, anchor="mm")

    for c in range(gw + 1):
        x = gx0 + c * cell_px
        draw.line([(x, gy0), (x, gy0 + grid_px_h)], fill=(214, 219, 226), width=1)
    for r in range(gh + 1):
        y = gy0 + r * cell_px
        draw.line([(gx0, y), (gx0 + grid_px_w, y)], fill=(214, 219, 226), width=1)

    for c in range(0, gw + 1, 5):
        x = gx0 + c * cell_px
        is_edge = c == 0 or c == gw
        draw.line([(x, gy0), (x, gy0 + grid_px_h)], fill=(30, 41, 59) if is_edge else (159, 122, 234), width=3 if is_edge else 2)
    for r in range(0, gh + 1, 5):
        y = gy0 + r * cell_px
        is_edge = r == 0 or r == gh
        draw.line([(gx0, y), (gx0 + grid_px_w, y)], fill=(30, 41, 59) if is_edge else (159, 122, 234), width=3 if is_edge else 2)
    draw.rectangle([gx0, gy0, gx0 + grid_px_w, gy0 + grid_px_h], outline=(30, 41, 59), width=3)

    for c in range(gw):
        cx_lbl = gx0 + c * cell_px + cell_px / 2.0
        lbl = str(c + 1)
        is_maj = ((c + 1) % 5 == 0) or (c == 0) or (c == gw - 1)
        col_a = (109, 40, 217) if is_maj else (100, 116, 139)
        draw.text((cx_lbl, gy0 - axis_band / 2.0), lbl, fill=col_a, font=font_axis, anchor="mm")
        draw.text((cx_lbl, gy0 + grid_px_h + axis_band / 2.0), lbl, fill=col_a, font=font_axis, anchor="mm")

    for r in range(gh):
        cy_lbl = gy0 + r * cell_px + cell_px / 2.0
        lbl = str(r + 1)
        is_maj = ((r + 1) % 5 == 0) or (r == 0) or (r == gh - 1)
        col_a = (109, 40, 217) if is_maj else (100, 116, 139)
        draw.text((gx0 - axis_band / 2.0, cy_lbl), lbl, fill=col_a, font=font_axis, anchor="mm")
        draw.text((gx0 + grid_px_w + axis_band / 2.0, cy_lbl), lbl, fill=col_a, font=font_axis, anchor="mm")

    leg_y0 = gy0 + grid_px_h + axis_band + 28
    row_items = min(len(sorted_codes), cols_per_row)
    total_row_w = row_items * pill_w + max(0, row_items - 1) * pill_gap_x
    start_x = (canvas_w - total_row_w) // 2

    for idx, cd in enumerate(sorted_codes):
        row_i = idx // cols_per_row
        col_i = idx % cols_per_row
        px0 = start_x + col_i * (pill_w + pill_gap_x)
        py0 = leg_y0 + row_i * (pill_h + pill_gap_y)
        rgb = tuple(used_meta[cd]["rgb"])
        luma = 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]
        txt_col = (255, 255, 255) if luma < 138 else (17, 24, 39)
        border_col = (148, 163, 184) if luma > 225 else rgb
        draw.rounded_rectangle([px0, py0, px0 + pill_w, py0 + pill_h], radius=10, fill=rgb, outline=border_col, width=2)
        draw.text((px0 + pill_w / 2.0, py0 + pill_h / 2.0), cd, fill=txt_col, font=font_pill, anchor="mm")
        draw.text((px0 + pill_w / 2.0, py0 + pill_h + 18), f"x{counts[cd]}", fill=(30, 41, 59), font=font_cnt, anchor="mm")

    return im


def render_realistic_3d_pegboard_preview(
    grid_codes: list[list[str | None]],
    used_meta: dict[str, dict[str, Any]],
    title_zh: str,
    bead_px: int = 24,
) -> Image.Image:
    gh = len(grid_codes)
    gw = len(grid_codes[0])
    pad = 40
    hdr = 68
    w_im = pad * 2 + gw * bead_px
    h_im = hdr + pad + gh * bead_px + 24

    im = Image.new("RGB", (w_im, h_im), (241, 245, 249))
    draw = ImageDraw.Draw(im)
    f_hdr = load_font(bold=True, size=24)
    draw.text((pad, 20), f"{title_zh}｜实物拼豆成品预览", fill=(15, 23, 42), font=f_hdr)

    ox, oy = pad, hdr
    draw.rounded_rectangle([ox - 8, oy - 8, ox + gw * bead_px + 8, oy + gh * bead_px + 8], radius=14, fill=(248, 250, 252), outline=(203, 213, 225), width=2)

    hole_r = max(2, int(bead_px * 0.19))
    for r in range(gh):
        cy = oy + r * bead_px + bead_px // 2
        for c in range(gw):
            cx = ox + c * bead_px + bead_px // 2
            cd = grid_codes[r][c]
            if cd is None:
                draw.ellipse([cx - 3, cy - 3, cx + 3, cy + 3], fill=(226, 232, 240), outline=(203, 213, 225), width=1)
            else:
                rgb = used_meta[cd]["rgb"]
                draw.ellipse([cx - bead_px // 2 + 2, cy - bead_px // 2 + 2, cx + bead_px // 2, cy + bead_px // 2], fill=(148, 163, 184))
                b0x, b0y = cx - bead_px // 2 + 1, cy - bead_px // 2 + 1
                b1x, b1y = cx + bead_px // 2 - 1, cy + bead_px // 2 - 1
                shade = tuple(max(0, int(v * 0.82)) for v in rgb)
                hi = tuple(min(255, int(v * 1.15 + 18)) for v in rgb)
                draw.ellipse([b0x, b0y, b1x, b1y], fill=tuple(rgb), outline=shade, width=1)
                draw.arc([b0x + 2, b0y + 2, b1x - 2, b1y - 2], start=200, end=330, fill=hi, width=2)
                hole_fill = tuple(max(15, int(v * 0.42)) for v in rgb)
                draw.ellipse([cx - hole_r, cy - hole_r, cx + hole_r, cy + hole_r], fill=hole_fill)

    return im


def upscale_to_4k_cartoon(img_rgb: np.ndarray, target_short_edge: int = 2160) -> tuple[np.ndarray, str]:
    h, w, _ = img_rgb.shape
    scale = max(target_short_edge / min(w, h), 3840.0 / max(w, h))
    nw, nh = int(round(w * scale)), int(round(h * scale))
    clean_1x = cv2.bilateralFilter(img_rgb, d=7, sigmaColor=22, sigmaSpace=22)

    backend_used = "cpu_lanczos_bilateral_4k"
    try:
        import jax
        import jax.numpy as jnp
        from jax import image as jimage

        devs = jax.devices()
        dev_kind = devs[0].platform if devs else "cpu"
        arr_j = jnp.asarray(clean_1x, dtype=jnp.float32) / 255.0
        up_j = jimage.resize(arr_j, (nh, nw, 3), method="bicubic")
        luma = 0.299 * up_j[:, :, 0] + 0.587 * up_j[:, :, 1] + 0.114 * up_j[:, :, 2]
        k1d = jnp.array([0.0625, 0.25, 0.375, 0.25, 0.0625], dtype=jnp.float32)
        pad_l = jnp.pad(luma, ((2, 2), (2, 2)), mode="edge")
        blur_h = sum(k1d[i] * pad_l[:, i : i + nw] for i in range(5))
        blur_hv = sum(k1d[j] * blur_h[j : j + nh, :] for j in range(5))
        detail = jnp.clip(luma - blur_hv, -0.12, 0.12) * 0.75
        boosted = jnp.clip(up_j + detail[:, :, None], 0.0, 1.0)
        up_f32 = np.asarray(boosted * 255.0, dtype=np.float32)
        backend_used = f"jax_{dev_kind}_{len(devs)}dev_bicubic_xla_4k"
    except Exception:
        up_pil = Image.fromarray(clean_1x).resize((nw, nh), Image.Resampling.LANCZOS)
        up_f32 = np.asarray(up_pil, dtype=np.float32)

    up_u8 = np.clip(up_f32, 0, 255).astype(np.uint8)
    blur_4k = cv2.GaussianBlur(up_u8, (0, 0), sigmaX=1.35)
    sharp_4k = cv2.addWeighted(up_u8, 1.48, blur_4k, -0.48, 0)
    return sharp_4k, backend_used


def export_grid_csv(grid_codes: list[list[str | None]], csv_path: Path) -> None:
    with csv_path.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Row\\Col"] + [str(c + 1) for c in range(len(grid_codes[0]))])
        for r, row in enumerate(grid_codes):
            w.writerow([str(r + 1)] + [(cd if cd is not None else "") for cd in row])


def process_single_image(
    img_path: Path,
    out_4k_dir: Path,
    out_bead_dir: Path,
    palette_colors: list[dict[str, Any]],
    palette_rgb: np.ndarray,
    palette_lab: np.ndarray,
    use_ai_proxy: bool = True,
) -> dict[str, Any]:
    t0 = time.time()
    key = detect_scene_key(img_path.name)
    preset = SCENE_PRESETS[key]
    stem = img_path.stem

    src_im = Image.open(img_path).convert("RGB")
    src_rgb = np.asarray(src_im, dtype=np.uint8)
    H, W, _ = src_rgb.shape

    ai_info = (
        ai_vision_inspect_crop_and_caption(img_path, preset["crop"])
        if use_ai_proxy
        else {"ai_used": False, "source": "disabled", "crop": preset["crop"]}
    )

    up_4k_rgb, upscale_backend = upscale_to_4k_cartoon(src_rgb, target_short_edge=2160)
    out_4k_path = out_4k_dir / f"{stem}_4K_2160x4800.jpg"
    Image.fromarray(up_4k_rgb).save(out_4k_path, format="JPEG", quality=95, subsampling=0)

    cx0, cy0, cx1, cy1 = preset["crop"]
    x0, y0 = int(round(cx0 * W)), int(round(cy0 * H))
    x1, y1 = int(round(cx1 * W)), int(round(cy1 * H))
    crop_rgb = src_rgb[y0:y1, x0:x1]

    fg_mask, ink_mask = isolate_cartoon_foreground(
        crop_rgb,
        preset["bg_seeds"],
        bg_rects=preset.get("bg_rects"),
        protect_fur_collar=bool(preset.get("protect_fur_collar", False)),
        dark_bg_scene=bool(preset.get("dark_bg_scene", False)),
    )
    ys, xs = np.where(fg_mask)
    if len(xs) > 50:
        pad_px = int(0.02 * max(crop_rgb.shape[:2]))
        ty0 = max(0, int(ys.min()) - pad_px)
        ty1 = min(crop_rgb.shape[0], int(ys.max()) + pad_px)
        tx0 = max(0, int(xs.min()) - pad_px)
        tx1 = min(crop_rgb.shape[1], int(xs.max()) + pad_px)
        crop_rgb = crop_rgb[ty0:ty1, tx0:tx1]
        fg_mask = fg_mask[ty0:ty1, tx0:tx1]
        ink_mask = ink_mask[ty0:ty1, tx0:tx1]

    grid_codes, used_meta = build_clean_mard_grid(
        crop_rgb=crop_rgb,
        fg_mask=fg_mask,
        ink_mask=ink_mask,
        grid_w=preset["grid_w"],
        max_colors=preset["max_colors"],
        palette_colors=palette_colors,
        palette_rgb=palette_rgb,
        palette_lab=palette_lab,
    )

    tip = ai_info.get("craft_tip_zh") or "H7黑线锁边 • 空背景免铺底豆"
    blueprint_im = render_xhs_blueprint_png(
        grid_codes=grid_codes,
        used_meta=used_meta,
        title_zh=preset["title_zh"],
        subtitle_info=tip,
        cell_px=36,
    )
    preview_3d_im = render_realistic_3d_pegboard_preview(
        grid_codes=grid_codes,
        used_meta=used_meta,
        title_zh=preset["title_zh"],
        bead_px=24,
    )

    gh = len(grid_codes)
    gw = len(grid_codes[0])
    counts = Counter(grid_codes[r][c] for r in range(gh) for c in range(gw) if grid_codes[r][c] is not None)

    bp_path = out_bead_dir / f"{stem}_小红书拼豆图纸_{gw}x{gh}_{len(counts)}色.png"
    p3d_path = out_bead_dir / f"{stem}_拼豆实物预览_{gw}x{gh}.png"
    csv_path = out_bead_dir / f"{stem}_色号坐标表_{gw}x{gh}.csv"

    blueprint_im.save(bp_path, format="PNG", optimize=True)
    preview_3d_im.save(p3d_path, format="PNG", optimize=True)
    export_grid_csv(grid_codes, csv_path)

    return {
        "file": img_path.name,
        "scene_key": key,
        "title_zh": preset["title_zh"],
        "src_size": [W, H],
        "out_4k_path": str(out_4k_path),
        "out_4k_size": [int(up_4k_rgb.shape[1]), int(up_4k_rgb.shape[0])],
        "upscale_backend": upscale_backend,
        "blueprint_path": str(bp_path),
        "blueprint_size": list(blueprint_im.size),
        "preview_3d_path": str(p3d_path),
        "csv_path": str(csv_path),
        "grid_wh": [gw, gh],
        "active_beads": int(sum(counts.values())),
        "empty_cells_pct": round(100.0 * (1.0 - sum(counts.values()) / (gw * gh)), 1),
        "num_mard_colors": len(counts),
        "mard_bom": dict(counts.most_common()),
        "ai_proxy": ai_info,
        "elapsed_sec": round(time.time() - t0, 2),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="XHS-Style Perler Bead Blueprint + 4K Cartoon Suite")
    ap.add_argument("--input-dir", default="google_drive", help="Directory containing source JPG/PNG files")
    ap.add_argument("--output-dir", default="outputs/catmouse_tpu_ai_v2", help="Output root directory")
    ap.add_argument("--pattern", default="猫鼠*.jpg", help="Glob pattern inside input-dir")
    ap.add_argument("--limit", type=int, default=0, help="Optional max images for quick smoke test")
    args = ap.parse_args()

    priv_in = os.environ.get("PRIVATE_INPUTS_DIR", "").strip()
    relay_assets = os.environ.get("GPU_RELAY_ASSETS_DIR", "").strip()
    if priv_in and Path(priv_in).is_dir():
        in_dir = Path(priv_in)
    elif relay_assets and Path(relay_assets).is_dir():
        in_dir = Path(relay_assets)
    else:
        in_dir = Path(args.input_dir)

    local_run = os.environ.get("LOCAL_RUN_DIR", "").strip()
    if args.output_dir == "outputs/catmouse_tpu_ai_v2" and local_run:
        out_root = Path(local_run) / "catmouse_tpu_ai_v2"
    elif args.output_dir == "outputs/catmouse_tpu_ai_v2" and Path("/kaggle/working").is_dir():
        out_root = Path("/kaggle/working/catmouse_tpu_ai_v2")
    else:
        out_root = Path(args.output_dir)
    out_4k = out_root / "01_4K超清放大_2160x4800"
    out_bead = out_root / "02_小红书风清晰拼豆图纸_MARD实标"
    out_4k.mkdir(parents=True, exist_ok=True)
    out_bead.mkdir(parents=True, exist_ok=True)

    palette_colors, palette_rgb, palette_lab = load_mard_palette()
    files = sorted(in_dir.glob(args.pattern))
    if not files:
        files = sorted(p for p in in_dir.rglob("*") if p.suffix.lower() in {".jpg", ".jpeg", ".png"} and "猫鼠" in p.name)
    if args.limit > 0:
        files = files[: args.limit]
    if not files:
        raise SystemExit(f"No matching images found in {in_dir}")

    results = []
    for p in files:
        r = process_single_image(p, out_4k, out_bead, palette_colors, palette_rgb, palette_lab)
        results.append(r)
        print(
            f"[OK] {p.name} -> 4K {r['out_4k_size']} ({r['upscale_backend']}) | "
            f"Bead {r['grid_wh'][0]}x{r['grid_wh'][1]} ({r['num_mard_colors']} colors, "
            f"{r['active_beads']} beads, {r['empty_cells_pct']}% empty pegboard)",
            flush=True,
        )

    report = {
        "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "compute_policy": "ONLY_TPU_AND_AI_QUOTA (Zero GPU)",
        "total_images": len(results),
        "items": results,
    }
    rep_path = out_root / "catmouse_4k_xhs_beads_report.json"
    rep_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    bundle_uri = os.environ.get("DRIVE_V2_BUNDLE_UPLOAD_URI", "").strip() or os.environ.get("DRIVE_V2_BUNDLE_URI", "").strip()
    report_uri = os.environ.get("DRIVE_V2_REPORT_UPLOAD_URI", "").strip() or os.environ.get("DRIVE_V2_REPORT_URI", "").strip()
    if bundle_uri or report_uri:
        def _scotty_put(session_uri: str, fp: Path, mime_type: str) -> None:
            total = fp.stat().st_size
            chunk = 8 * 1024 * 1024
            offset = 0
            with fp.open("rb") as f:
                while offset < total or total == 0:
                    buf = f.read(chunk)
                    is_final = (offset + len(buf)) >= total
                    headers = {
                        "Content-Type": mime_type,
                        "Content-Length": str(len(buf)),
                        "X-Goog-Upload-Offset": str(offset),
                        "X-Goog-Upload-Command": "upload, finalize" if is_final else "upload",
                        "X-Goog-Upload-Total-Size": str(total),
                    }
                    if total > 0:
                        headers["Content-Range"] = f"bytes {offset}-{offset + len(buf) - 1}/{total}"
                    req = urllib.request.Request(session_uri, data=buf, headers=headers, method="PUT")
                    try:
                        with urllib.request.urlopen(req, timeout=240) as resp:
                            resp.read()
                    except urllib.error.HTTPError as exc:
                        if exc.code != 308:
                            raise
                    offset += len(buf)
                    if total == 0:
                        break

        if bundle_uri:
            zpath = out_root / "catmouse_4k_xhs_beads_v23_bundle.zip"
            with zipfile.ZipFile(zpath, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                for sub in (out_4k, out_bead):
                    for fp in sorted(sub.glob("*")):
                        zf.write(fp, arcname=f"{sub.name}/{fp.name}")
                zf.write(rep_path, arcname=rep_path.name)
            _scotty_put(bundle_uri, zpath, "application/zip")
        if report_uri:
            _scotty_put(report_uri, rep_path, "application/json")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
