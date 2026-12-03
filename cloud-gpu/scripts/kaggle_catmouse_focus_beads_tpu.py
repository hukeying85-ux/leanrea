#!/usr/bin/env python3
"""Strict TPU-only catmouse batch: 4K long-edge upscale + AI-guided bead-chart alternatives.

Processing policy:
- Verifies a real JAX TPU backend and uses TPU for all resize/quantization arrays. No CPU/GPU fallback.
- Uses one Gemini-3-Flash vision call to suggest face-pair and duo crops for photo 01 only.
- Creates 10 deterministic 3840px-long-edge Lanczos outputs (interpolation, not generative restoration).
- Creates three craft-chart alternatives from a focused crop (not the full complex wallpaper).
- Uploads one ZIP via the short-lived Drive upload session supplied by the relay.

The only external inputs are the ten images in the user's Drive source folder and the attached
MIT-licensed 221-color MARD palette JSON. This script never enables Kaggle GPU credits.
"""
from __future__ import annotations

import base64
import csv
import hashlib
import io
import json
import math
import os
import re
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFont

SOURCE_IMAGES = [
    ("01", "猫鼠01-沙发盖被.jpg", "17UkQBKP7BPeJgDhb-pwGkAbE1pmTY38r"),
    ("02", "猫鼠02-窗边月牙.jpg", "1qCR8jHJdNccs9ATcMRPjnMJvF5UEgzto"),
    ("03", "猫鼠03-餐桌热牛奶.jpg", "1wYqUN3O3H6BYxNri78G_MvXimMW1A_KU"),
    ("04", "猫鼠04-递奶酪.jpg", "1-Axvj910Fha_pOSGf9p24JJM3f5K8Obj"),
    ("05", "猫鼠05-火柴盒小床.jpg", "1ygKp8C6D_eHaIRnjGPQLEqnuiISEmMGD"),
    ("06", "猫鼠06-红围巾.jpg", "17d1XhusrZy7Tj8SElcmlzqv-aSE1XKg1"),
    ("07", "猫鼠07-睡前绘本.jpg", "1YKwALwM5Fh9EGIRML2j6fQ0hT9pIym5r"),
    ("08", "猫鼠08-拖鞋里打盹.jpg", "1HeVmuchhNPk087QH0b6wH5-QyeRl71yB"),
    ("09", "猫鼠09-雨夜窗边.jpg", "1h_krReP5XaylCm6kYrUgPoab3vjdDJ5z"),
    ("10", "猫鼠10-床头灯晚安.jpg", "1WRNTMbkg92khZl4OpsCVfvO7h1CewBnE"),
]
TARGET_LONG_EDGE = 3840
PALETTE_PATH = Path(os.environ.get("GPU_RELAY_ASSETS_DIR", "/tmp/assets")) / "mard_palette.json"
WORK = Path("/kaggle/working") if Path("/kaggle/working").exists() else Path(os.environ.get("LOCAL_RUN_DIR", "/tmp")) / "catmouse_focus_tpu"
OUT = WORK / "catmouse_focus_outputs"
BUNDLE = WORK / "catmouse_4k_and_bead_variants_2026-12-03.zip"
BUNDLE_URI_ENV = "DRIVE_CATMOUSE_BUNDLE_UPLOAD_URI"
CHUNK_SIZE = 256 * 1024  # Google Drive resumable-upload chunk granularity
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124 Safari/537.36"

FALLBACK_ROIS = {
    # Normalized x0,y0,x1,y1; source 01 is 1440x3200. Both faces and the interaction stay in frame.
    "duo_box": [0.015, 0.355, 0.985, 0.905],
    "face_box": [0.025, 0.375, 0.975, 0.805],
}
VARIANTS = [
    {"id": "V1", "name": "Face-pair close-up", "roi": "face_box", "scale": 1.08,
     "grid_width": 64, "max_colors": 40, "contrast": 1.04,
     "intent_zh": "双人表情近景；将网格集中给脸部和轮廓。"},
    {"id": "V2", "name": "Cozy duo scene", "roi": "duo_box", "scale": 1.08,
     "grid_width": 56, "max_colors": 48, "contrast": 1.02,
     "intent_zh": "保留两位角色及互动；比全壁纸少掉大片空背景。"},
    {"id": "V3", "name": "Bold mini icon", "roi": "face_box", "scale": 0.88,
     "grid_width": 48, "max_colors": 24, "contrast": 1.12,
     "intent_zh": "较小豆数与较少颜色；测试简化后是否仍清楚可辨。"},
]


def log(message: str) -> None:
    print(message, flush=True)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def download_drive_file(file_id: str) -> bytes:
    urls = (
        f"https://drive.usercontent.google.com/download?id={file_id}&export=download",
        f"https://drive.google.com/uc?export=download&id={file_id}",
        f"https://drive.google.com/uc?export=download&confirm=t&id={file_id}",
    )
    last_error: Exception | None = None
    for url in urls:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=240) as response:
                data = response.read()
            if len(data) > 1024 and data[:2] != b"<!":
                return data
            last_error = RuntimeError("Drive returned a non-image response")
        except Exception as exc:  # noqa: BLE001
            last_error = exc
    raise RuntimeError(f"Could not download Drive input {file_id}: {last_error}")


def get_tpu() -> tuple[Any, Any, dict[str, Any]]:
    try:
        import jax
        import jax.numpy as jnp
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(f"JAX import failed; CPU fallback is prohibited: {type(exc).__name__}: {exc}") from exc
    try:
        devices = jax.devices("tpu")
        backend = jax.default_backend()
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(f"TPU discovery failed; CPU fallback is prohibited: {type(exc).__name__}: {exc}") from exc
    if backend.lower() != "tpu" or not devices:
        raise RuntimeError(f"STRICT TPU ASSERTION FAILED: backend={backend!r}, devices={devices!r}")
    device = devices[0]
    # A small synchronized operation is an explicit hardware smoke test before touching source images.
    smoke = jax.device_put(jnp.arange(256, dtype=jnp.float32), device)
    smoke_result = jnp.square(smoke).sum()
    smoke_result.block_until_ready()
    info = {
        "backend": backend,
        "device_count": len(devices),
        "devices": [str(d) for d in devices],
        "device_kind": str(getattr(device, "device_kind", "unknown")),
        "smoke_test": float(smoke_result),
        "gpu_enabled": False,
    }
    log(f"[TPU verified] {json.dumps(info, ensure_ascii=False)}")
    return jax, jnp, {"device": device, "info": info}


def _unsharp_kernel(jnp: Any) -> Any:
    base = jnp.asarray([[1, 2, 1], [2, 4, 2], [1, 2, 1]], dtype=jnp.float32) / 16.0
    kernel = jnp.zeros((3, 3, 3, 3), dtype=jnp.float32)
    for channel in range(3):
        kernel = kernel.at[:, :, channel, channel].set(base)
    return kernel


def tpu_resize_rgb(image: Image.Image, width: int, height: int, jax: Any, jnp: Any, device: Any,
                   *, contrast: float = 1.0, sharpen: float = 0.0) -> np.ndarray:
    """Resize and adjust RGB data on a verified TPU; return uint8 only for file encoding."""
    from jax import lax

    src = np.asarray(image.convert("RGB"), dtype=np.float32) / 255.0
    x = jax.device_put(jnp.asarray(src), device)
    resized = jax.image.resize(x, (height, width, 3), method="lanczos3", antialias=True)
    if contrast != 1.0:
        resized = jnp.clip((resized - 0.5) * contrast + 0.5, 0.0, 1.0)
    if sharpen:
        kernel = _unsharp_kernel(jnp)
        blurred = lax.conv_general_dilated(
            resized[None, ...], kernel, window_strides=(1, 1), padding="SAME",
            dimension_numbers=("NHWC", "HWIO", "NHWC"),
        )[0]
        resized = jnp.clip(resized + sharpen * (resized - blurred), 0.0, 1.0)
    resized.block_until_ready()
    return np.asarray(jax.device_get(resized * 255.0), dtype=np.uint8)


def normalized_box(value: Any, fallback: list[float]) -> list[float]:
    if isinstance(value, dict):
        try:
            parts = [value[k] for k in ("x0", "y0", "x1", "y1")]
        except KeyError:
            return fallback.copy()
    elif isinstance(value, (list, tuple)) and len(value) >= 4:
        parts = list(value[:4])
    else:
        return fallback.copy()
    try:
        coords = [float(x) for x in parts]
    except (TypeError, ValueError):
        return fallback.copy()
    if max(coords) > 1.0:
        coords = [x / 100.0 for x in coords]
    x0, y0, x1, y1 = [min(1.0, max(0.0, x)) for x in coords]
    if (x1 - x0) < 0.12 or (y1 - y0) < 0.12:
        return fallback.copy()
    return [x0, y0, x1, y1]


def _response_text(body: dict[str, Any]) -> str:
    choices = body.get("choices") or []
    if not choices:
        return ""
    text = choices[0].get("message", {}).get("content", "")
    if isinstance(text, list):
        text = "\n".join(str(p.get("text", "")) if isinstance(p, dict) else str(p) for p in text)
    return str(text).strip()


def ai_select_rois(image_bytes: bytes) -> tuple[dict[str, list[float]], dict[str, Any]]:
    proxy = os.environ.get("MODEL_PROXY_URL", "").strip().rstrip("/")
    key = os.environ.get("MODEL_PROXY_API_KEY", "").strip()
    if not proxy or not key:
        return {k: v.copy() for k, v in FALLBACK_ROIS.items()}, {
            "used": False, "reason": "MODEL_PROXY_URL/API_KEY missing; used documented crop fallback", "model": None,
        }
    prompt = (
        "Inspect this original Tom and Jerry bedtime illustration for a practical Perler-bead chart. "
        "Return STRICT JSON only, no markdown, with keys duo_box, face_box, note. "
        "Each box is [x0,y0,x1,y1] normalized to 0..1 in the ORIGINAL image, origin top-left. "
        "duo_box must include both characters and their interaction while excluding large empty background. "
        "face_box must show both characters' faces / expressions together, not one character alone. "
        "Keep all coordinates inside the image and leave a small safety margin; do not invent or repaint content. "
        "Use the largest useful crop that still makes the pair the obvious focal point."
    )
    payload = {
        "model": "google/gemini-3-flash-preview",
        "messages": [{"role": "user", "content": [
            {"type": "text", "text": prompt},
            {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(image_bytes).decode("ascii")}},
        ]}],
        "max_tokens": 500,
        "temperature": 0.1,
    }
    req = urllib.request.Request(
        f"{proxy}/openapi/v1/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        method="POST",
    )
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=120) as response:
            body = json.loads(response.read().decode("utf-8", errors="replace"))
        text = _response_text(body)
        cleaned = re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", text, flags=re.I)
        parsed: Any = None
        try:
            parsed = json.loads(cleaned)
        except json.JSONDecodeError:
            match = re.search(r"\{[\s\S]*\}", cleaned)
            if match:
                parsed = json.loads(match.group(0))
        if not isinstance(parsed, dict):
            raise ValueError("model response did not contain a JSON object")
        boxes = {
            "duo_box": normalized_box(parsed.get("duo_box"), FALLBACK_ROIS["duo_box"]),
            "face_box": normalized_box(parsed.get("face_box"), FALLBACK_ROIS["face_box"]),
        }
        # A pair crop must be wide enough to plausibly include both characters.
        if (boxes["duo_box"][2] - boxes["duo_box"][0] < 0.35
                or boxes["face_box"][2] - boxes["face_box"][0] < 0.35):
            raise ValueError("AI crop box is too narrow for the requested two-character composition")
        return boxes, {
            "used": True,
            "model": "google/gemini-3-flash-preview",
            "seconds": round(time.time() - t0, 2),
            "usage": body.get("usage"),
            "duo_box_normalized": boxes["duo_box"],
            "face_box_normalized": boxes["face_box"],
            "note": str(parsed.get("note", ""))[:400],
        }
    except Exception as exc:  # noqa: BLE001
        return {k: v.copy() for k, v in FALLBACK_ROIS.items()}, {
            "used": False,
            "model": "google/gemini-3-flash-preview",
            "error": f"{type(exc).__name__}: {exc}"[:500],
            "fallback": {k: v.copy() for k, v in FALLBACK_ROIS.items()},
        }


def scaled_pixel_box(box: list[float], scale: float, width: int, height: int) -> tuple[int, int, int, int]:
    x0, y0, x1, y1 = box
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    bw, bh = (x1 - x0) * scale, (y1 - y0) * scale
    bw, bh = min(1.0, bw), min(1.0, bh)
    nx0, nx1 = cx - bw / 2, cx + bw / 2
    ny0, ny1 = cy - bh / 2, cy + bh / 2
    if nx0 < 0:
        nx1 -= nx0
        nx0 = 0
    if nx1 > 1:
        nx0 -= nx1 - 1
        nx1 = 1
    if ny0 < 0:
        ny1 -= ny0
        ny0 = 0
    if ny1 > 1:
        ny0 -= ny1 - 1
        ny1 = 1
    px0 = max(0, min(width - 1, int(math.floor(nx0 * width))))
    py0 = max(0, min(height - 1, int(math.floor(ny0 * height))))
    px1 = max(px0 + 1, min(width, int(math.ceil(nx1 * width))))
    py1 = max(py0 + 1, min(height, int(math.ceil(ny1 * height))))
    return px0, py0, px1, py1


def load_palette() -> list[dict[str, Any]]:
    if not PALETTE_PATH.is_file():
        raise FileNotFoundError(f"Missing attached palette file: {PALETTE_PATH}")
    data = json.loads(PALETTE_PATH.read_text(encoding="utf-8"))
    colors = data.get("colors") or []
    if len(colors) < 100:
        raise ValueError(f"Expected MARD 221-color palette, received {len(colors)} entries")
    return colors


def quantize_on_tpu(sample: np.ndarray, palette: list[dict[str, Any]], max_colors: int,
                    contrast: float, jax: Any, jnp: Any, device: Any) -> tuple[np.ndarray, list[dict[str, Any]]]:
    """Map a TPU-resized sample to a frequency-selected subset of official MARD colors."""
    rgb = jax.device_put(jnp.asarray(sample, dtype=jnp.float32) * contrast + (0.5 * (1 - contrast)), device)
    rgb = jnp.clip(rgb, 0.0, 1.0) * 255.0
    palette_rgb = np.asarray([c["rgb"] for c in palette], dtype=np.float32)
    all_rgb = jax.device_put(jnp.asarray(palette_rgb), device)
    flat = rgb.reshape((-1, 3))
    all_dist = jnp.sum(jnp.square(flat[:, None, :] - all_rgb[None, :, :]), axis=2)
    nearest_all = jnp.argmin(all_dist, axis=1)
    nearest_host = np.asarray(jax.device_get(nearest_all), dtype=np.int32)
    counts = np.bincount(nearest_host, minlength=len(palette))

    # Preserve a few high-contrast landmarks (ink, fur, warm brown and cream), then fill by frequency.
    anchors = [(25, 28, 36), (104, 119, 140), (151, 82, 32), (237, 171, 119), (244, 184, 41)]
    anchor_idx: list[int] = []
    for target in anchors:
        d = np.sum((palette_rgb - np.asarray(target, dtype=np.float32)) ** 2, axis=1)
        anchor_idx.append(int(np.argmin(d)))
    chosen: list[int] = []
    for idx in anchor_idx:
        if idx not in chosen:
            chosen.append(idx)
    for idx in np.argsort(counts)[::-1].tolist():
        idx = int(idx)
        if counts[idx] and idx not in chosen:
            chosen.append(idx)
        if len(chosen) >= max_colors:
            break
    chosen = chosen[:max_colors]
    selected = [palette[i] for i in chosen]
    sel_rgb = jax.device_put(jnp.asarray([c["rgb"] for c in selected], dtype=jnp.float32), device)
    selected_dist = jnp.sum(jnp.square(flat[:, None, :] - sel_rgb[None, :, :]), axis=2)
    mapped = jnp.argmin(selected_dist, axis=1).reshape(rgb.shape[:2])
    mapped.block_until_ready()
    return np.asarray(jax.device_get(mapped), dtype=np.uint16), selected


def load_font(size: int) -> ImageFont.ImageFont:
    candidates = (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf",
    )
    for path in candidates:
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            pass
    return ImageFont.load_default()


def render_chart(indices: np.ndarray, selected: list[dict[str, Any]], path: Path,
                 variant: dict[str, Any], counts: dict[str, int], cell: int = 16) -> None:
    rows, cols = indices.shape
    margin_left, grid_top, legend_width = 58, 126, 270
    grid_width, grid_height = cols * cell, rows * cell
    grid_x = margin_left
    legend_x = grid_x + grid_width + 38
    legend_rows = max(1, len(counts))
    canvas_h = max(grid_top + grid_height + 70, 178 + legend_rows * 22)
    canvas_w = legend_x + legend_width + 28
    canvas = Image.new("RGB", (canvas_w, canvas_h), (250, 250, 248))
    d = ImageDraw.Draw(canvas)
    title_font, body_font, small_font = load_font(23), load_font(14), load_font(11)
    d.text((grid_x, 24), f"{variant['id']}  |  {variant['name']}", fill=(31, 52, 61), font=title_font)
    d.text((grid_x, 58), f"{cols} x {rows} beads  |  {cols * rows:,} total  |  MARD reference palette", fill=(90, 109, 117), font=body_font)
    d.text((grid_x, 82), "Every circle is one bead. Grid coordinates are marked every 10 rows / columns.", fill=(113, 129, 134), font=small_font)

    # board cells: high-contrast outlines and one highlight dot per bead
    d.rectangle((grid_x - 1, grid_top - 1, grid_x + grid_width, grid_top + grid_height), fill=(255, 255, 255), outline=(152, 166, 170), width=2)
    swatches = [tuple(int(v) for v in c["rgb"]) for c in selected]
    for r in range(rows):
        for c in range(cols):
            color = swatches[int(indices[r, c])]
            x0, y0 = grid_x + c * cell, grid_top + r * cell
            d.ellipse((x0 + 1, y0 + 1, x0 + cell - 2, y0 + cell - 2), fill=color, outline=(156, 169, 174), width=1)
            d.ellipse((x0 + 4, y0 + 4, x0 + 7, y0 + 7), fill=(255, 255, 255))
    for c in range(0, cols + 1, 10):
        x = grid_x + c * cell
        d.line((x, grid_top, x, grid_top + grid_height), fill=(99, 120, 128), width=2)
        if c < cols:
            d.text((x + 2, grid_top - 20), str(c + 1), fill=(74, 92, 99), font=small_font)
    for r in range(0, rows + 1, 10):
        y = grid_top + r * cell
        d.line((grid_x, y, grid_x + grid_width, y), fill=(99, 120, 128), width=2)
        if r < rows:
            d.text((grid_x - 34, y + 1), str(r + 1), fill=(74, 92, 99), font=small_font)

    d.text((legend_x, 30), "COLOR KEY", fill=(31, 52, 61), font=body_font)
    d.text((legend_x, 55), f"{len(counts)} colors in this chart", fill=(90, 109, 117), font=small_font)
    ordered = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
    for i, (code, count) in enumerate(ordered):
        y = 92 + i * 22
        color_idx = next(j for j, item in enumerate(selected) if item["code"] == code)
        d.ellipse((legend_x, y, legend_x + 16, y + 16), fill=swatches[color_idx], outline=(145, 158, 164), width=1)
        d.text((legend_x + 24, y + 1), code, fill=(41, 60, 67), font=small_font)
        d.text((legend_x + 102, y + 1), f"{count:,}", fill=(71, 91, 98), font=small_font)
    d.text((grid_x, grid_top + grid_height + 26), "MARD is a color reference; match the physical bead palette before purchase.", fill=(105, 120, 125), font=small_font)
    path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(path, format="PNG", optimize=True)


def write_grid_csv(path: Path, indices: np.ndarray, selected: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["row_1based", "col_1based", "mard_code", "hex"])
        for r in range(indices.shape[0]):
            for c in range(indices.shape[1]):
                item = selected[int(indices[r, c])]
                writer.writerow([r + 1, c + 1, item["code"], item["hex"]])


def write_counts_csv(path: Path, counts_by_variant: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["variant", "grid_width", "grid_height", "total_beads", "mard_code", "hex", "count"])
        writer.writeheader()
        for record in counts_by_variant:
            for row in record["colors"]:
                writer.writerow({k: record[k] for k in ("variant", "grid_width", "grid_height", "total_beads")} | row)


def render_comparison(patterns: list[dict[str, Any]], path: Path) -> None:
    tile_w, tile_h, pad = 430, 520, 16
    canvas = Image.new("RGB", (pad + len(patterns) * (tile_w + pad), tile_h + 2 * pad), (241, 244, 242))
    d = ImageDraw.Draw(canvas)
    title_font, body_font = load_font(19), load_font(13)
    for i, item in enumerate(patterns):
        x0, y0 = pad + i * (tile_w + pad), pad
        d.rounded_rectangle((x0, y0, x0 + tile_w, y0 + tile_h), radius=18, fill=(255, 255, 255), outline=(216, 225, 224), width=2)
        grid = item["indices"]
        colors = [tuple(int(v) for v in c["rgb"]) for c in item["selected"]]
        bead_cell = max(3, min(8, int(min((tile_w - 50) / grid.shape[1], (tile_h - 118) / grid.shape[0]))))
        thumb = Image.new("RGB", (grid.shape[1] * bead_cell, grid.shape[0] * bead_cell), (255, 255, 255))
        thumb_draw = ImageDraw.Draw(thumb)
        for row in range(grid.shape[0]):
            for col in range(grid.shape[1]):
                x, y = col * bead_cell, row * bead_cell
                thumb_draw.ellipse((x + 1, y + 1, x + bead_cell - 2, y + bead_cell - 2),
                                   fill=colors[int(grid[row, col])], outline=(151, 166, 171), width=1)
        for col in range(0, grid.shape[1] + 1, 10):
            x = col * bead_cell
            thumb_draw.line((x, 0, x, grid.shape[0] * bead_cell), fill=(92, 113, 120), width=1)
        for row in range(0, grid.shape[0] + 1, 10):
            y = row * bead_cell
            thumb_draw.line((0, y, grid.shape[1] * bead_cell, y), fill=(92, 113, 120), width=1)
        tx, ty = x0 + (tile_w - thumb.width) // 2, y0 + 18
        canvas.paste(thumb, (tx, ty))
        d.text((x0 + 18, y0 + tile_h - 82), f"{item['variant']['id']}  {item['variant']['name']}", fill=(31, 52, 61), font=title_font)
        d.text((x0 + 18, y0 + tile_h - 52), f"{grid.shape[1]} x {grid.shape[0]}  |  {grid.size:,} beads", fill=(91, 108, 114), font=body_font)
        d.text((x0 + 18, y0 + tile_h - 31), f"{len(item['counts'])} colors  |  focus crop", fill=(91, 108, 114), font=body_font)
    path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(path, format="JPEG", quality=94, optimize=True, subsampling=0)


def write_notes(path: Path, ai_info: dict[str, Any], pattern_records: list[dict[str, Any]]) -> None:
    lines = [
        "# 猫鼠拼豆对比样稿（TPU + 1 次视觉 AI 裁切建议）",
        "",
        "## 本轮处理",
        "",
        "- 4K：10 张 Drive 原图输出为长边 3840 px；Lanczos3 + 轻量对比度/锐化，属于确定性插值，不会恢复原片不存在的细节。",
        "- 拼豆：仅对 01《沙发盖被》做 3 个角色近景/互动裁切版本，不再把整张复杂壁纸硬塞进一个长条网格。",
        "- 视觉 AI 只用于建议 `duo_box` / `face_box`；真正缩放、颜色映射和网格输出在已经核验的 TPU 上运行。未启用 Kaggle GPU。",
        "- XHS 两个案例的 CDN 图片曾无法读取，因此本轮采用清晰的坐标网格、真实色号与用量表作为可比对原型；不声称已逐像素复刻案例，也不将此批称作用户已验收定稿。",
        "- MARD 221 色表是颜色参考，实物拼豆品牌/批次可能有差异；制作前请按手头色卡核色。",
        "",
        "## 版本比较",
        "",
        "| 版本 | 网格 | 豆数 | 使用颜色 | 目标 |",
        "| --- | ---: | ---: | ---: | --- |",
    ]
    for record in pattern_records:
        lines.append(f"| {record['variant']} | {record['grid_width']} × {record['grid_height']} | {record['total_beads']:,} | {record['unique_colors']} | {record['intent_zh']} |")
    lines += [
        "",
        "## AI 裁切说明",
        "",
        f"- 使用模型：{ai_info.get('model') or '未调用（回退到手工标注安全框）'}",
        f"- `duo_box`：`{ai_info.get('duo_box_normalized', FALLBACK_ROIS['duo_box'])}`（归一化 x0,y0,x1,y1）",
        f"- `face_box`：`{ai_info.get('face_box_normalized', FALLBACK_ROIS['face_box'])}`（归一化 x0,y0,x1,y1）",
        "- 裁切只是从用户原图取景，不生成角色新细节；每版 CSV 提供逐格颜色码，颜色统计表列出每色用量。",
        "",
        "## 可复现与限制",
        "",
        "- 需要 TPU v5e-8 / JAX TPU、Pillow、NumPy 与 `image_converter/mard_palette.json`。脚本在 TPU 检测失败时会硬失败，不退回 CPU/GPU。",
        "- 当前批次固定读取源文件夹中的 10 张照片；工具本身无固定图片数上限，批量规模受 TPU 时长、内存、存储与 Drive 上传约束。",
        "- 本轮只为照片 01 提供三种拼豆样稿以供挑选；若三版都不清楚，应该先调整主体裁切/布局，不把现有版本当定稿。",
        "",
    ]
    path.write_text("\n".join(lines), encoding="utf-8")


def drive_upload_resumable(uri: str, path: Path, mime: str) -> dict[str, Any]:
    if not uri:
        raise RuntimeError(f"Missing {BUNDLE_URI_ENV}; refusing to report an unuploaded result as delivered")
    total = path.stat().st_size
    offset = 0
    final_body = ""
    final_headers: dict[str, str] = {}
    with path.open("rb") as f:
        while offset < total:
            chunk = f.read(CHUNK_SIZE)
            if not chunk:
                break
            is_final = offset + len(chunk) == total
            headers = {
                "Content-Type": mime,
                "Content-Length": str(len(chunk)),
                "X-Goog-Upload-Offset": str(offset),
                "X-Goog-Upload-Command": "upload, finalize" if is_final else "upload",
                "X-Goog-Upload-Total-Size": str(total),
            }
            req = urllib.request.Request(uri, data=chunk, method="PUT", headers=headers)
            try:
                with urllib.request.urlopen(req, timeout=240) as response:
                    final_headers = dict(response.headers.items())
                    final_body = response.read().decode("utf-8", errors="replace")
            except urllib.error.HTTPError as exc:
                if exc.code == 308:
                    final_headers = dict(exc.headers.items())
                else:
                    raise RuntimeError(f"Drive upload HTTP {exc.code}: {exc.read().decode('utf-8', 'replace')[:300]}") from exc
            offset += len(chunk)
            if offset % (4 * 1024 * 1024) == 0 or is_final:
                log(f"[Drive upload] {offset:,}/{total:,} bytes")
    try:
        metadata = json.loads(final_body) if final_body.strip().startswith("{") else {}
    except json.JSONDecodeError:
        metadata = {}
    if final_headers.get("X-Goog-Upload-Status", "final") not in ("final", ""):
        raise RuntimeError(f"Drive upload session did not finalize: {final_headers.get('X-Goog-Upload-Status')}")
    return {
        "ok": True,
        "bytes": total,
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "upload_status": final_headers.get("X-Goog-Upload-Status", "final"),
        "file_id": metadata.get("id"),
        "name": metadata.get("name", path.name),
    }


def main() -> None:
    t0 = time.time()
    bundle_uri = os.environ.get(BUNDLE_URI_ENV, "").strip()
    if not bundle_uri:
        raise RuntimeError(f"{BUNDLE_URI_ENV} is not present; no untracked or unuploaded output will be called complete")
    if not PALETTE_PATH.is_file():
        raise RuntimeError(f"Attached palette not found at {PALETTE_PATH}")
    OUT.mkdir(parents=True, exist_ok=True)
    palette = load_palette()
    jax, jnp, hw = get_tpu()
    device = hw["device"]

    fourk_records: list[dict[str, Any]] = []
    bead_patterns: list[dict[str, Any]] = []
    crop_info: dict[str, Any] = {}

    for idx, (short_id, source_name, file_id) in enumerate(SOURCE_IMAGES, start=1):
        log(f"[source {idx}/{len(SOURCE_IMAGES)}] download {source_name}")
        raw = download_drive_file(file_id)
        source_sha = sha256_bytes(raw)
        with Image.open(io.BytesIO(raw)) as opened:
            src = opened.convert("RGB")
        if idx == 1:
            crop_info_boxes, crop_info = ai_select_rois(raw)
            crop_info["duo_box_normalized"] = crop_info_boxes["duo_box"]
            crop_info["face_box_normalized"] = crop_info_boxes["face_box"]
            crop_info["source_sha256"] = source_sha
            log(f"[AI crop] {json.dumps(crop_info, ensure_ascii=False)}")

        w, h = src.size
        if max(w, h) != 3200:
            log(f"[note] {source_name} actual source dimensions are {w}x{h}; long-edge rule still applies")
        scale = TARGET_LONG_EDGE / max(w, h)
        out_w, out_h = int(round(w * scale)), int(round(h * scale))
        upscaled = tpu_resize_rgb(src, out_w, out_h, jax, jnp, device, contrast=1.035, sharpen=0.28)
        out_name = f"{short_id}_catmouse_{out_w}x{out_h}_lanczos3.jpg"
        out_path = OUT / "4K" / out_name
        out_path.parent.mkdir(parents=True, exist_ok=True)
        Image.fromarray(upscaled, mode="RGB").save(out_path, format="JPEG", quality=95, optimize=True, subsampling=0)
        fourk_records.append({
            "source_name": source_name, "source_file_id": file_id, "source_sha256": source_sha,
            "source_dimensions": [w, h], "output_name": out_name, "output_dimensions": [out_w, out_h],
            "method": "JAX TPU lanczos3 resize + mild contrast/unsharp mask", "generative_restoration": False,
            "output_bytes": out_path.stat().st_size,
        })
        log(f"[4K {idx}/{len(SOURCE_IMAGES)}] {out_name} {out_w}x{out_h} on {hw['info']['device_kind']}")

        if idx == 1:
            records_for_counts: list[dict[str, Any]] = []
            for spec in VARIANTS:
                roi = crop_info_boxes[spec["roi"]]
                crop_box = scaled_pixel_box(roi, spec["scale"], w, h)
                crop = src.crop(crop_box)
                grid_w = int(spec["grid_width"])
                grid_h = max(1, int(round(crop.height * grid_w / crop.width)))
                sample = tpu_resize_rgb(crop, grid_w, grid_h, jax, jnp, device, contrast=spec["contrast"], sharpen=0.12)
                mapped, selected = quantize_on_tpu(sample.astype(np.float32) / 255.0, palette, int(spec["max_colors"]), 1.0, jax, jnp, device)
                counts = {c["code"]: 0 for c in selected}
                for value, count in zip(*np.unique(mapped, return_counts=True)):
                    counts[selected[int(value)]["code"]] = int(count)
                counts = {k: v for k, v in counts.items() if v}
                file_stub = f"{spec['id']}_{spec['name'].lower().replace(' ', '-')}_{grid_w}x{grid_h}"
                chart_path = OUT / "bead_patterns" / f"{file_stub}.png"
                csv_path = OUT / "bead_patterns" / f"{file_stub}_grid.csv"
                render_chart(mapped, selected, chart_path, spec, counts)
                write_grid_csv(csv_path, mapped, selected)
                count_items = [{"mard_code": c["code"], "hex": c["hex"], "count": counts[c["code"]]}
                               for c in selected if counts.get(c["code"], 0)]
                pattern_record = {
                    "variant": spec["id"], "name": spec["name"], "intent_zh": spec["intent_zh"],
                    "grid_width": grid_w, "grid_height": grid_h, "total_beads": int(mapped.size),
                    "unique_colors": len(counts), "max_colors": int(spec["max_colors"]),
                    "crop_box_pixels": list(crop_box), "crop_box_normalized": [round(crop_box[0]/w, 6), round(crop_box[1]/h, 6), round(crop_box[2]/w, 6), round(crop_box[3]/h, 6)],
                    "chart_png": chart_path.name, "grid_csv": csv_path.name,
                    "colors": count_items,
                }
                records_for_counts.append(pattern_record)
                bead_patterns.append({"variant": spec, "indices": mapped, "selected": selected, "counts": counts, "record": pattern_record})
                log(f"[beads {spec['id']}] {grid_w}x{grid_h}, {mapped.size:,} beads, {len(counts)} colors, crop={crop_box}")
            write_counts_csv(OUT / "bead_patterns" / "color_counts.csv", records_for_counts)
            render_comparison(bead_patterns, OUT / "bead_patterns" / "comparison_3_variants.jpg")
            write_notes(OUT / "bead_patterns" / "说明.md", crop_info, records_for_counts)

    report = {
        "task": "catmouse_4k_and_focus_bead_variants",
        "created_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "compute_policy": {"accelerator": "Kaggle TPU v5e-8", "gpu_enabled": False, "ai_vision_calls": 1 if crop_info.get("used") else 0},
        "tpu_hardware": hw["info"],
        "ai_crop": crop_info,
        "source_folder_id": "1b3ya3xExU-OfIFYQei4GuEm4q1pyAvSp",
        "upscale_policy": {"long_edge_px": TARGET_LONG_EDGE, "resampler": "JAX TPU lanczos3", "generative_restoration": False},
        "fourk_outputs": fourk_records,
        "bead_variants": [item["record"] for item in bead_patterns],
        "palette": {"name": "MARD basic palette", "attached_entries": len(palette), "max_colors_by_variant": [v["max_colors"] for v in VARIANTS]},
        "duration_sec_before_packaging": round(time.time() - t0, 2),
    }
    (OUT / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (OUT / "README_批次说明.md").write_text(
        "# 猫鼠 TPU 4K 与拼豆改进样稿\n\n"
        "4K 目录含 10 张竖图，按长边 3840px 输出；这是 TPU 上的 Lanczos3 插值与轻量锐化，不是生成式细节复原。\n\n"
        "bead_patterns 目录含《沙发盖被》三种角色近景拼豆图、逐格 CSV、颜色用量表与三版对比图。版本用于比较而非最终定稿。\n\n"
        "仅启用 TPU v5e-8 与 1 次视觉 AI 裁切建议；GPU 未启用。MARD 色号仅为参考，实物色卡可能有差异。\n",
        encoding="utf-8",
    )

    BUNDLE.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(BUNDLE, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for path in sorted(OUT.rglob("*")):
            if path.is_file():
                zf.write(path, arcname=path.relative_to(OUT).as_posix())
    log(f"[bundle] {BUNDLE.name} {BUNDLE.stat().st_size:,} bytes")
    upload_result = drive_upload_resumable(bundle_uri, BUNDLE, "application/zip")
    report["drive_upload"] = upload_result
    report["duration_sec_total"] = round(time.time() - t0, 2)
    (OUT / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    log("[TPU + AI complete] " + json.dumps({
        "status": "completed", "upload": upload_result,
        "fourk_count": len(fourk_records), "bead_variant_count": len(bead_patterns),
        "gpu_enabled": False, "tpu": hw["info"], "ai_crop_used": crop_info.get("used", False),
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
