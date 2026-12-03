#!/usr/bin/env python3
"""
upscale_4k.py — 图片转 4K（AI 超分，非简单插值）

模型: Real-ESRGAN realesr-animevideov3 (SRVGGNetCompact, 动漫/赛璐璐专用)。
      权重随 pypi 包 `realesrgan-ncnn-py` 一起分发（BSD-3），这里只借用它的 .param/.bin。
      后端: --backend auto → 有 TPU/GPU 时用 esr_jax.py（JAX 重写，跑在 TPU 上，与 ncnn 结果平均差 0.17/255）；
            否则用 `ncnn` CPU 推理（沙盒 2 核也能跑，约 40 s/张）。
流程: 原图 1440x3200 → AI x2 (2880x6400, 线条重建 + 去 JPEG 块) → Lanczos 下采样到目标 4K
      (默认 2160x4800：宽度 = 4K 竖屏标准 2160，长边 4800 ≥ 3840) → 轻微 USM。
      先 x2 再降采样 = 超采样，边缘比直接 x1.5 干净。
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter


def find_models() -> Path:
    cands = []
    try:
        import realesrgan_ncnn_py  # type: ignore

        cands.append(Path(realesrgan_ncnn_py.__file__).parent / "models")
    except Exception:  # noqa: BLE001
        pass
    cands += [Path(os.environ.get("ESR_MODELS", "/nonexistent")), Path("/tmp/esr/realesrgan_ncnn_py/models")]
    for c in cands:
        if (c / "realesr-animevideov3-x2.param").exists():
            return c
    raise SystemExit("realesr-animevideov3 ncnn model not found (pip install realesrgan-ncnn-py --no-deps)")


class ESR:
    def __init__(self, model_dir: Path, name: str = "realesr-animevideov3-x2", scale: int = 2, threads: int = 0):
        import ncnn  # type: ignore

        self.ncnn = ncnn
        self.net = ncnn.Net()
        self.net.opt.use_vulkan_compute = False
        self.net.opt.num_threads = threads or os.cpu_count() or 2
        self.net.load_param(str(model_dir / f"{name}.param"))
        self.net.load_model(str(model_dir / f"{name}.bin"))
        self.scale = scale

    def _run(self, tile: np.ndarray) -> np.ndarray:
        ncnn = self.ncnn
        x = np.ascontiguousarray(tile.transpose(2, 0, 1).astype(np.float32) / 255.0)
        ex = self.net.create_extractor()
        ex.input("data", ncnn.Mat(x))
        _, out = ex.extract("output")
        y = np.array(out).transpose(1, 2, 0)
        return np.clip(y * 255.0 + 0.5, 0, 255).astype(np.uint8)

    def upscale(self, img: np.ndarray, tile: int = 320, pad: int = 12) -> np.ndarray:
        h, w, _ = img.shape
        s = self.scale
        out = np.zeros((h * s, w * s, 3), np.uint8)
        for y0 in range(0, h, tile):
            for x0 in range(0, w, tile):
                y1, x1 = min(h, y0 + tile), min(w, x0 + tile)
                py0, px0 = max(0, y0 - pad), max(0, x0 - pad)
                py1, px1 = min(h, y1 + pad), min(w, x1 + pad)
                res = self._run(img[py0:py1, px0:px1])
                oy, ox = (y0 - py0) * s, (x0 - px0) * s
                out[y0 * s : y1 * s, x0 * s : x1 * s] = res[oy : oy + (y1 - y0) * s, ox : ox + (x1 - x0) * s]
        return out


def to_4k(esr: ESR, src: Path, dst: Path, width: int = 2160) -> dict:
    t = time.time()
    im = Image.open(src).convert("RGB")
    up = Image.fromarray(esr.upscale(np.asarray(im)))
    h = round(im.height * width / im.width)
    out = up.resize((width, h), Image.LANCZOS).filter(ImageFilter.UnsharpMask(radius=1.2, percent=40, threshold=2))
    dst.parent.mkdir(parents=True, exist_ok=True)
    out.save(dst, quality=95, subsampling=0, optimize=True)
    return {"src": src.name, "in": list(im.size), "ai_x2": list(up.size), "out": list(out.size),
            "file": dst.name, "sec": round(time.time() - t, 1)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src-dir", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--width", type=int, default=2160)
    ap.add_argument("--only", default="")
    ap.add_argument("--backend", default="auto", choices=["auto", "jax", "ncnn"])
    a = ap.parse_args()
    esr, backend = None, "ncnn-cpu"
    if a.backend in ("auto", "jax"):
        try:
            import jax  # type: ignore

            plats = {d.platform for d in jax.devices()}
            if a.backend == "jax" or plats & {"tpu", "gpu"}:
                sys.path.insert(0, str(Path(__file__).resolve().parent))
                from esr_jax import ESRJax  # type: ignore

                esr, backend = ESRJax(find_models()), f"jax[{','.join(sorted(plats))}]"
        except Exception as e:  # noqa: BLE001
            print(f"[4k] jax backend unavailable: {e}", flush=True)
    if esr is None:
        esr = ESR(find_models())
    print(f"[4k] backend={backend}", flush=True)
    rows = []
    for p in sorted(Path(a.src_dir).glob("*.jpg")):
        if a.only and a.only not in p.name:
            continue
        r = to_4k(esr, p, Path(a.out_dir) / f"{p.stem}_4K.jpg", a.width)
        r["backend"] = backend
        rows.append(r)
        print(f"[4k] {r}", flush=True)
    Path(a.out_dir, "upscale_summary.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    sys.exit(main())
