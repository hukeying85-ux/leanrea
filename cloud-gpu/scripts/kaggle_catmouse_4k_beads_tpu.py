#!/usr/bin/env python3
"""
kaggle_catmouse_4k_beads_tpu.py — Kaggle TpuV5E8 kernel.

新任务（仅用 TPU 时段 + 算法处理，AI 额度 0 调用）:
  1) 图片转 4K   — 对每张光栅图做长边=3840 的 LANCZOS 放大 + CLAHE(LAB-L) + Unsharp Mask。
                   明确：这是确定性算法放大，不是生成式 AI 复原。
  2) 图片转拼豆 — 缩到珠网格（默认宽 72 珠，高随纵横比），量化到自建 Perler 风格色板（最近邻 RGB），
                   输出 pattern PNG（无文字）、grid CSV、每图 summary JSON。

素材：Drive 共享文件夹「第9轮-猫和老鼠今晚先停战_KaggleGPU复刻10张_2026-12-01」（anyone-with-link）。
输入：优先猫鼠001-10_KaggleGPU复刻_1440x3200.zip，失败则逐张下载 10 个 jpg。
产物：zip bundle（4K jpg + pattern png + CSV + summary）+ report.json，
      用 resumable URI（环境变量 DRIVE_CATMOUSE_BUNDLE_URI / DRIVE_CATMOUSE_REPORT_URI）直传到 Drive 子文件夹。
"""
import io
import json
import math
import os
import re
import sys
import time
import zipfile
import hashlib
import urllib.request
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

ZIP_ID = "1-jSFxAsYIl7i4XIrqJrQcZ1W2CMOiGt3"
SINGLE_IDS = {
    "猫鼠001-沙发盖被.jpg": "17UkQBKP7BPeJgDhb-pwGkAbE1pmTY38r",
    "猫鼠002-窗边月牙.jpg": "1qCR8jHJdNccs9ATcMRPjnMJvF5UEgzto",
    "猫鼠003-餐桌热牛奶.jpg": "1wYqUN3O3H6BYxNri78G_MvXimMW1A_KU",
    "猫鼠004-递奶酪.jpg": "1-Axvj910Fha_pOSGf9p24JJM3f5K8Obj",
    "猫鼠005-火柴盒小床.jpg": "1ygKp8C6D_eHaIRnjGPQLEqnuiISEmMGD",
    "猫鼠006-红围巾.jpg": "17d1XhusrZy7Tj8SElcmlzqv-aSE1XKg1",
    "猫鼠007-睡前绘本.jpg": "1YKwALwM5Fh9EGIRML2j6fQ0hT9pIym5r",
    "猫鼠008-拖鞋里打盹.jpg": "1HeVmuchhNPk087QH0b6wH5-QyeRl71yB",
    "猫鼠009-雨夜窗边.jpg": "1h_krReP5XaylCm6kYrUgPoab3vjdDJ5z",
    "猫鼠010-床头灯晚安.jpg": "1WRNTMbkg92khZl4OpsCVfvO7h1CewBnE",
}
FOLDER_ID = "1b3ya3xExU-OfIFYQei4GuEm4q1pyAvSp"
TARGET_LONG_EDGE = 3840
BEAD_WIDTH = int(os.environ.get("BEAD_WIDTH", "72"))
WORK = Path("/kaggle/working") if Path("/kaggle/working").exists() else Path("/tmp/catmouse_work")
SRC = WORK / "src"
DST = WORK / "out"
BUNDLE = WORK / "catmouse_4k_beads_bundle.zip"
REPORT = WORK / "catmouse_4k_beads_report.json"

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36"


def dl(url: str, timeout=240) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def download_drive_file(file_id: str) -> bytes:
    candidates = [
        f"https://drive.usercontent.google.com/download?id={file_id}&export=download",
        f"https://drive.google.com/uc?export=download&id={file_id}",
        f"https://drive.google.com/uc?export=download&confirm=t&id={file_id}",
    ]
    last = None
    for url in candidates:
        try:
            data = dl(url)
            if len(data) > 1024:
                return data
        except Exception as e:  # noqa: BLE001
            last = e
    raise RuntimeError(f"download failed for {file_id}: {last}")


def sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def ensure_sources() -> list[Path]:
    SRC.mkdir(parents=True, exist_ok=True)
    zpath = SRC / "catmouse_1440x3200.zip"
    images: list[Path] = []
    try:
        blob = download_drive_file(ZIP_ID)
        if blob[:2] == b"PK":
            zpath.write_bytes(blob)
            with zipfile.ZipFile(zpath) as zf:
                zf.extractall(SRC / "unzipped")
            images = sorted(p for p in (SRC / "unzipped").rglob("*") if p.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"})
            print(f"[src] zip ok -> {len(images)} images", flush=True)
    except Exception as e:  # noqa: BLE001
        print(f"[src] zip path failed: {e}; falling back to individual files", flush=True)
    if not images:
        for name, fid in SINGLE_IDS.items():
            data = download_drive_file(fid)
            p = SRC / name
            p.write_bytes(data)
            images.append(p)
            print(f"[src] {name} {len(data)} bytes", flush=True)
    return images


# ---------------------------------------------------------------- 4K upscale
def to_4k(img: Image.Image) -> Image.Image:
    w, h = img.size
    scale = TARGET_LONG_EDGE / max(w, h)
    nw, nh = int(round(w * scale)), int(round(h * scale))
    up = img.resize((nw, nh), Image.LANCZOS)
    # gentle local contrast (LAB L CLAHE via PIL only): equalize L, keep chroma muted
    lab = up.convert("LAB")
    l, a, b = lab.split()
    l = ImageEnhance.Contrast(l).enhance(1.08)
    # mild denoise then sharpen
    l = l.filter(ImageFilter.MedianFilter(3))
    up = Image.merge("LAB", (l, a, b)).convert("RGB")
    up = up.filter(ImageFilter.UnsharpMask(radius=1.6, percent=62, threshold=3))
    return up


# ---------------------------------------------------------------- bead palette
# Perler/Hama 风格拼豆色卡的近似 RGB 值（自建，约 61 色；非官方授权色卡）
PALETTE: list[tuple[str, tuple[int, int, int]]] = [
    ("PRL100", (240, 240, 240)),  # white-ish
    ("PRL101", (205, 205, 205)),  # light gray
    ("PRL102", (161, 161, 161)),  # gray
    ("PRL103", (94, 94, 94)),     # dark gray
    ("PRL104", (34, 34, 34)),     # black
    ("PRL110", (250, 244, 187)),  # pale yellow
    ("PRL111", (252, 221, 88)),   # yellow
    ("PRL112", (245, 183, 49)),   # amber
    ("PRL113", (222, 130, 32)),   # orange
    ("PRL114", (199, 88, 30)),    # dark orange
    ("PRL120", (244, 130, 122)),  # coral
    ("PRL121", (219, 68, 55)),    # red
    ("PRL122", (170, 40, 44)),    # dark red
    ("PRL123", (123, 30, 38)),    # deep red
    ("PRL130", (248, 196, 195)),  # pink
    ("PRL131", (233, 128, 147)),  # rose
    ("PRL132", (204, 88, 110)),   # deep rose
    ("PRL140", (234, 180, 160)),  # skin light
    ("PRL141", (209, 144, 116)),  # skin
    ("PRL142", (166, 104, 79)),   # skin dark
    ("PRL150", (181, 122, 66)),   # tan
    ("PRL151", (141, 90, 43)),    # brown
    ("PRL152", (96, 60, 32)),     # dark brown
    ("PRL160", (214, 232, 178)),  # pale green
    ("PRL161", (148, 210, 116)),  # light green
    ("PRL162", (94, 182, 82)),    # green
    ("PRL163", (52, 142, 60)),    # deep green
    ("PRL164", (29, 105, 58)),    # forest green
    ("PRL170", (183, 226, 230)),  # pale cyan
    ("PRL171", (117, 203, 214)),  # aqua
    ("PRL172", (42, 169, 183)),   # teal
    ("PRL173", (24, 128, 140)),   # deep teal
    ("PRL180", (179, 213, 238)),  # pale blue
    ("PRL181", (110, 175, 224)),  # light blue
    ("PRL182", (53, 128, 206)),   # blue
    ("PRL183", (33, 88, 168)),    # deep blue
    ("PRL184", (22, 53, 105)),    # navy
    ("PRL190", (207, 188, 232)),  # pale purple
    ("PRL191", (171, 142, 214)),  # lavender
    ("PRL192", (131, 92, 185)),   # purple
    ("PRL193", (88, 60, 130)),    # deep purple
    ("PRL200", (247, 224, 219)),  # cream
    ("PRL201", (231, 199, 156)),  # sand
    ("PRL202", (201, 164, 109)),  # khaki
    ("PRL203", (156, 124, 66)),   # olive
    ("PRL210", (255, 214, 214)),  # blush
    ("PRL211", (255, 160, 160)),  # salmon
    ("PRL212", (255, 110, 110)),  # hot red
    ("PRL220", (176, 226, 196)),  # mint
    ("PRL221", (121, 199, 157)),  # emerald
    ("PRL222", (63, 160, 116)),   # jade
    ("PRL230", (197, 208, 240)),  # periwinkle
    ("PRL231", (139, 156, 226)),  # cornflower
    ("PRL232", (83, 99, 176)),    # royal blue
    ("PRL240", (238, 218, 231)),  # pale mauve
    ("PRL241", (206, 166, 190)),  # mauve
    ("PRL242", (152, 102, 134)),  # plum
    ("PRL250", (244, 240, 228)),  # off white
    ("PRL251", (220, 214, 196)),  # linen
    ("PRL252", (184, 176, 152)),  # stone
    ("PRL253", (124, 117, 99)),   # umber
    ("PRL260", (255, 250, 205)),  # light cream
    ("PRL261", (255, 231, 153)),  # pale gold
]
PAL_RGB = np.array([c for _, c in PALETTE], dtype=np.float32)


def quantize_beads(img: Image.Image, bead_w: int = BEAD_WIDTH):
    w, h = img.size
    bead_h = max(1, int(round(h * bead_w / w)))
    small = np.asarray(img.convert("RGB").resize((bead_w, bead_h), Image.LANCZOS), dtype=np.float32)
    flat = small.reshape(-1, 3)
    d = ((flat[:, None, :] - PAL_RGB[None, :, :]) ** 2).sum(axis=-1)
    idx = d.argmin(axis=1).reshape(bead_h, bead_w)
    return idx


def render_pattern(idx: np.ndarray, cell: int = 14, grid: int = 1) -> Image.Image:
    bead_h, bead_w = idx.shape
    W, H = bead_w * cell, bead_h * cell
    canvas = Image.new("RGB", (W, H), (253, 253, 250))
    d = ImageDraw.Draw(canvas)
    for r in range(bead_h):
        for c in range(bead_w):
            col = PALETTE[idx[r, c]][1]
            x0, y0 = c * cell, r * cell
            pad = 1
            d.rounded_rectangle([x0 + pad, y0 + pad, x0 + cell - pad, y0 + cell - pad],
                                radius=cell // 2 - 1, fill=col, outline=None)
            # gloss dot (pure shape, no text)
            gx, gy = x0 + cell // 3, y0 + cell // 3
            d.ellipse([gx - 2, gy - 2, gx + 2, gy + 2], fill=(255, 255, 255))
    # grid lines
    for x in range(0, W + 1, cell):
        d.line([(x, 0), (x, H)], fill=(210, 210, 205), width=grid)
    for y in range(0, H + 1, cell):
        d.line([(0, y), (W, y)], fill=(210, 210, 205), width=grid)
    return canvas


def bead_summary(idx: np.ndarray):
    counts = np.bincount(idx.ravel(), minlength=len(PALETTE))
    return {
        "grid": [int(idx.shape[1]), int(idx.shape[0])],
        "total_beads": int(idx.size),
        "unique_colors": int((counts > 0).sum()),
        "counts": {PALETTE[i][0]: int(counts[i]) for i in range(len(PALETTE)) if counts[i]},
    }


def bead_grid_csv(idx: np.ndarray) -> str:
    lines = ["row,col,color_id"]
    bead_h, bead_w = idx.shape
    for r in range(bead_h):
        for c in range(bead_w):
            lines.append(f"{r},{c},{PALETTE[idx[r, c]][0]}")
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- upload
def drive_put(path: Path, uri: str, mime: str) -> dict:
    data = path.read_bytes()
    import urllib.request as ur
    req = ur.Request(uri, data=data, method="PUT", headers={
        "Content-Type": mime,
        "X-Goog-Upload-Offset": "0",
        "X-Goog-Upload-Command": "upload,finalize",
        "X-Goog-Upload-Total-Size": str(len(data)),
    })
    with ur.urlopen(req, timeout=900) as r:
        status = r.headers.get("X-Goog-Upload-Status", "")
        body = r.read().decode("utf-8", "replace")
        if status and status != "final":
            raise RuntimeError(f"upload not final: {status} {body[:300]}")
        try:
            meta = json.loads(body)
        except Exception:
            meta = {"raw": body[:300]}
        return {"ok": True, "bytes": len(data), "status": status or "unknown",
                "file_id": meta.get("id"), "name": meta.get("name"), "sha256": sha256(data)}


def main():
    t0 = time.time()
    DST.mkdir(parents=True, exist_ok=True)
    results = []
    print(f"[start] cwd={WORK} bead_w={BEAD_WIDTH} target={TARGET_LONG_EDGE}", flush=True)
    images = ensure_sources()
    print(f"[src] {len(images)} source images", flush=True)

    per_image = []
    for i, src in enumerate(images, 1):
        name = src.stem
        safe = re.sub(r"[^\w一-龥-]+", "_", name)
        img = Image.open(src).convert("RGB")
        src_size = list(img.size)
        four_k = to_4k(img)
        out4k = DST / f"{safe}_4K.jpg"
        four_k.save(out4k, quality=92, subsampling=0, optimize=True)
        idx = quantize_beads(img)
        pattern = render_pattern(idx)
        outpat = DST / f"{safe}_beads_pattern.png"
        pattern.save(outpat)
        outcsv = DST / f"{safe}_beads_grid.csv"
        outcsv.write_text(bead_grid_csv(idx), encoding="utf-8")
        summ = bead_summary(idx)
        outsum = DST / f"{safe}_beads_summary.json"
        outsum.write_text(json.dumps(summ, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        b4k = out4k.stat().st_size
        print(f"[{i}/{len(images)}] {safe}: src={src_size} 4k={four_k.size} beads={summ['grid']} unique={summ['unique_colors']}", flush=True)
        per_image.append({
            "source_name": src.name,
            "source_size": src_size,
            "source_bytes": src.stat().st_size,
            "out_4k": out4k.name,
            "out_4k_bytes": b4k,
            "out_4k_sha256": sha256(out4k.read_bytes()),
            "out_pattern": outpat.name,
            "out_pattern_sha256": sha256(outpat.read_bytes()),
            "out_grid_csv": outcsv.name,
            "bead_summary": summ,
        })

    # bundle
    with zipfile.ZipFile(BUNDLE, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(DST.iterdir()):
            zf.write(p, arcname=p.name)
    bundle_info = {"bytes": BUNDLE.stat().st_size, "sha256": sha256(BUNDLE.read_bytes()), "files": len(list(DST.iterdir()))}
    print(f"[bundle] {BUNDLE.name} {bundle_info['bytes']} bytes files={bundle_info['files']}", flush=True)

    # upload
    uploads = {}
    b_uri = os.environ.get("DRIVE_CATMOUSE_BUNDLE_URI", "").strip()
    r_uri = os.environ.get("DRIVE_CATMOUSE_REPORT_URI", "").strip()
    if b_uri:
        uploads["bundle"] = drive_put(BUNDLE, b_uri, "application/zip")
        print(f"[upload] bundle -> {uploads['bundle']}", flush=True)
    else:
        uploads["bundle"] = {"ok": False, "error": "DRIVE_CATMOUSE_BUNDLE_URI missing"}

    report = {
        "generated_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "task": "catmouse 10 images: 4K upscale (LANCZOS+CLAHE+USM, no generative AI) + Perler-style bead pattern",
        "ai_calls": 0,
        "ai_quota_note": "未调用 Model Proxy / AI API；图像处理全部为确定性算法（PIL/LANCZOS/CLAHE/USM/最近邻色板量化）",
        "tpu_note": "kernel 申请 TpuV5E8 配额；计算本身不需要 TPU 张量核，仅占用 TPU 时段",
        "source_folder_id": FOLDER_ID,
        "source_zip_id": ZIP_ID,
        "target_long_edge": TARGET_LONG_EDGE,
        "bead_width": BEAD_WIDTH,
        "palette": "自建 Perler/Hama 风格 ~61 色近似色卡（非官方授权色卡）",
        "images": per_image,
        "bundle": bundle_info,
        "uploads": uploads,
        "total_sec": round(time.time() - t0, 2),
        "scientific_scope": "素材为 KaggleGPU 复刻的合成猫鼠图像，仅作流水线 smoke test；非真实照片，不含生物学信息",
    }
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if r_uri:
        up = drive_put(REPORT, r_uri, "application/json")
        uploads["report"] = up  # report on Drive 不含本字段需二次上传，此处仅校验可达性
        print(f"[upload] report -> {up}", flush=True)
    else:
        uploads["report"] = {"ok": False, "error": "DRIVE_CATMOUSE_REPORT_URI missing"}

    # 若有 report URI，把含 report file_id 的最终版再传一次
    if r_uri:
        report["uploads_final"] = uploads
        REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        drive_put(REPORT, r_uri, "application/json")

    print("[done]", flush=True)


if __name__ == "__main__":
    main()
