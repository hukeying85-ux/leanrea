#!/usr/bin/env python3
"""
esr_jax.py — Real-ESRGAN realesr-animevideov3 (SRVGGNetCompact) re-implemented in JAX so it runs ON the TPU.

Weights: parsed straight from the ncnn .param/.bin shipped inside the pypi wheel `realesrgan-ncnn-py`
(no HuggingFace / GitHub-release download needed). Graph (from the .param):
    Conv3x3(3→64) PReLU  →  16 × [Conv3x3(64→64) PReLU]  →  Conv3x3(64→3·r²)  →  PixelShuffle(r)
    + nearest-upsample(input, r)                                           [r = 4 inside every variant]
    the "-x2" variant then bicubic-downsamples ×0.5 (we use area 2×2 mean on TPU, equivalent within 1/255).

Usage as a library:  ESRJax(models_dir, "realesr-animevideov3-x2").upscale(np_uint8_hwc) → np_uint8 (2H, 2W, 3)
Self-test:           python esr_jax.py --selftest  (compares against ncnn CPU on one tile)
"""
from __future__ import annotations

import argparse
import os
import struct
from pathlib import Path

import numpy as np

import jax
import jax.numpy as jnp


def parse_ncnn(param: Path, binf: Path):
    lines = [l.split() for l in param.read_text().splitlines()[2:] if l.strip()]
    raw = binf.read_bytes()
    off = 0
    layers = []

    def take_flagged(n):
        nonlocal off
        flag = struct.unpack_from("<I", raw, off)[0]
        off += 4
        if flag == 0:
            arr = np.frombuffer(raw, np.float32, n, off).copy()
            off += 4 * n
        elif flag == 0x01306B47:  # fp16
            arr = np.frombuffer(raw, np.float16, n, off).astype(np.float32)
            off += 2 * n
            off = (off + 3) // 4 * 4
        else:
            raise ValueError(f"unsupported ncnn weight flag {flag:#x}")
        return arr

    def take_raw(n):
        nonlocal off
        arr = np.frombuffer(raw, np.float32, n, off).copy()
        off += 4 * n
        return arr

    for t in lines:
        typ = t[0]
        kv = dict(x.split("=") for x in t[4 + int(t[2]) + int(t[3]):])
        if typ == "Convolution":
            cout, k, wsz = int(kv["0"]), int(kv["1"]), int(kv["6"])
            cin = wsz // (cout * k * k)
            w = take_flagged(wsz).reshape(cout, cin, k, k)
            b = take_raw(cout) if kv.get("5", "0") == "1" else np.zeros(cout, np.float32)
            layers.append(("conv", w, b))
        elif typ == "PReLU":
            layers.append(("prelu", take_raw(int(kv["0"]))))
        elif typ == "PixelShuffle":
            layers.append(("ps", int(kv["0"])))
        elif typ == "Interp" and t[1].startswith("Resize") and float(kv.get("1", "1")) < 1:
            layers.append(("down", float(kv["1"])))
    assert off == len(raw), f"bin parse mismatch {off} != {len(raw)}"
    return layers


class ESRJax:
    def __init__(self, models_dir: Path, name: str = "realesr-animevideov3-x2"):
        self.layers = parse_ncnn(models_dir / f"{name}.param", models_dir / f"{name}.bin")
        self.r = next(v for k, v, *_ in [(l[0], l[1]) for l in self.layers] if k == "ps")
        self.down = next((l[1] for l in self.layers if l[0] == "down"), 1.0)
        self.scale = int(round(self.r * self.down))
        params = []
        for l in self.layers:
            if l[0] == "conv":
                params.append((jnp.asarray(l[1].transpose(2, 3, 1, 0)), jnp.asarray(l[2])))  # HWIO
            elif l[0] == "prelu":
                params.append(jnp.asarray(l[1]))
        self.params = params
        self._fwd = jax.jit(self._forward)
        self.devices = [d.platform for d in jax.devices()]

    def _forward(self, x):  # x: (N,H,W,3) float32 0..1
        h = x
        pi = 0
        for l in self.layers:
            if l[0] == "conv":
                w, b = self.params[pi]
                pi += 1
                h = jax.lax.conv_general_dilated(h, w, (1, 1), "SAME", dimension_numbers=("NHWC", "HWIO", "NHWC")) + b
            elif l[0] == "prelu":
                a = self.params[pi]
                pi += 1
                h = jnp.where(h >= 0, h, h * a)
        n, H, W, C = h.shape
        r = self.r
        h = h.reshape(n, H, W, 3, r, r).transpose(0, 1, 4, 2, 5, 3).reshape(n, H * r, W * r, 3)  # DepthToSpace (CRD)
        h = h + jnp.repeat(jnp.repeat(x, r, 1), r, 2)
        if self.down < 1:
            f = int(round(1 / self.down))
            h = h.reshape(n, H * r // f, f, W * r // f, f, 3).mean((2, 4))
        return jnp.clip(h, 0, 1)

    def upscale(self, img: np.ndarray, tile: int = 256, pad: int = 12, batch: int = 8) -> np.ndarray:
        h, w, _ = img.shape
        s = self.scale
        x = img.astype(np.float32) / 255.0
        xp = np.pad(x, ((pad, pad + tile), (pad, pad + tile), (0, 0)), mode="reflect")
        coords = [(y0, x0) for y0 in range(0, h, tile) for x0 in range(0, w, tile)]
        out = np.zeros((h * s, w * s, 3), np.float32)
        T = tile + 2 * pad
        for i in range(0, len(coords), batch):
            cs = coords[i : i + batch]
            tiles = np.stack([xp[y0 : y0 + T, x0 : x0 + T] for y0, x0 in cs])
            if len(cs) < batch:  # keep one compiled shape
                tiles = np.concatenate([tiles, np.zeros((batch - len(cs), T, T, 3), np.float32)])
            res = np.asarray(self._fwd(jnp.asarray(tiles)))
            for (y0, x0), r_ in zip(cs, res):
                hh, ww = min(tile, h - y0), min(tile, w - x0)
                out[y0 * s : (y0 + hh) * s, x0 * s : (x0 + ww) * s] = r_[pad * s : (pad + hh) * s, pad * s : (pad + ww) * s]
        return np.clip(out * 255 + 0.5, 0, 255).astype(np.uint8)


def _selftest(models: Path, img_path: str):
    from PIL import Image
    import time

    im = np.asarray(Image.open(img_path).convert("RGB"))[1500:1756, 300:556]
    e = ESRJax(models)
    t = time.time()
    a = e.upscale(im, tile=256, batch=1)
    print("jax", a.shape, round(time.time() - t, 2), "s", e.devices)
    try:
        import ncnn  # noqa: F401
        import sys

        sys.path.insert(0, str(Path(__file__).parent))
        from upscale_4k import ESR

        b = ESR(models).upscale(im, tile=256)
        d = np.abs(a.astype(int) - b.astype(int))
        print("vs ncnn: mean abs diff", round(float(d.mean()), 3), "p99", float(np.percentile(d, 99)))
    except Exception as ex:  # noqa: BLE001
        print("ncnn compare skipped:", ex)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--models", default=os.environ.get("ESR_MODELS", "/tmp/esr/realesrgan_ncnn_py/models"))
    ap.add_argument("--img", default="/tmp/work/src/猫鼠01-沙发盖被.jpg")
    a = ap.parse_args()
    if a.selftest:
        _selftest(Path(a.models), a.img)
