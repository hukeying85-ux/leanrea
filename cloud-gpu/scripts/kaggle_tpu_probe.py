#!/usr/bin/env python3
"""Minimal Kaggle Cloud TPU v5e-8 hardware & runtime probe (JAX + Flax + PyTorch/XLA + Diffusers)."""

from __future__ import annotations

import importlib.metadata
import json
import os
import pathlib
import platform
import shutil
import sys
import time
from typing import Any


def pkg_ver(name: str) -> str | None:
    try:
        return importlib.metadata.version(name)
    except Exception:
        return None


def main() -> int:
    t0 = time.time()
    info: dict[str, Any] = {
        "python": sys.version,
        "platform": platform.platform(),
        "cpu_count": os.cpu_count(),
        "tpu_env": {k: v for k, v in sorted(os.environ.items()) if any(x in k.upper() for x in ("TPU", "XLA", "PJRT", "JAX", "KAGGLE")) and "TOKEN" not in k.upper() and "KEY" not in k.upper()},
        "dev_entries": sorted([p for p in ("/dev/accel0", "/dev/vfio") if os.path.exists(p)]),
        "vfio_entries": sorted(os.listdir("/dev/vfio")) if os.path.isdir("/dev/vfio") else [],
        "disk_free_gb": round(shutil.disk_usage("/kaggle/working").free / (1024**3), 2) if os.path.isdir("/kaggle/working") else None,
        "ffmpeg": shutil.which("ffmpeg"),
        "packages": {
            p: pkg_ver(p)
            for p in (
                "jax",
                "jaxlib",
                "flax",
                "optax",
                "libtpu",
                "libtpu-nightly",
                "torch",
                "torch_xla",
                "torch-xla",
                "diffusers",
                "transformers",
                "accelerate",
                "safetensors",
                "opencv-python",
                "opencv-python-headless",
                "imageio-ffmpeg",
                "pillow",
            )
        },
        "jax_probe": {},
        "torch_xla_probe": {},
        "torch_cuda_probe": {},
    }

    # 1) Probe JAX on TPU
    try:
        import jax
        import jax.numpy as jnp

        devs = jax.devices()
        info["jax_probe"]["backend"] = jax.default_backend()
        info["jax_probe"]["device_count"] = len(devs)
        info["jax_probe"]["devices"] = [
            {"id": d.id, "platform": d.platform, "device_kind": getattr(d, "device_kind", str(d)), "repr": repr(d)}
            for d in devs
        ]
        # Run a real BF16 matmul on TPU
        tb0 = time.time()
        x = jnp.ones((2048, 2048), dtype=jnp.bfloat16)
        y = jnp.dot(x, x)
        y.block_until_ready()
        info["jax_probe"]["bf16_2048_matmul_sec"] = round(time.time() - tb0, 4)
        info["jax_probe"]["bf16_2048_mean"] = float(y.mean())
        info["jax_probe"]["ok"] = True
    except Exception as exc:
        info["jax_probe"]["ok"] = False
        info["jax_probe"]["error"] = f"{type(exc).__name__}: {exc}"

    # 2) Probe PyTorch/XLA
    try:
        os.environ.setdefault("PJRT_DEVICE", "TPU")
        import torch
        import torch_xla
        import torch_xla.core.xla_model as xm

        xdev = xm.xla_device()
        tb0 = time.time()
        a = torch.ones((1024, 1024), device=xdev, dtype=torch.bfloat16)
        b = a @ a
        xm.mark_step()
        val = float(b.cpu().mean())
        info["torch_xla_probe"] = {
            "ok": True,
            "device": str(xdev),
            "bf16_1024_matmul_sec": round(time.time() - tb0, 4),
            "bf16_1024_mean": val,
        }
    except Exception as exc:
        info["torch_xla_probe"] = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}

    # 3) Probe PyTorch CUDA
    try:
        import torch

        info["torch_cuda_probe"] = {
            "cuda_available": torch.cuda.is_available(),
            "device_count": torch.cuda.device_count() if torch.cuda.is_available() else 0,
        }
    except Exception as exc:
        info["torch_cuda_probe"] = {"error": f"{type(exc).__name__}: {exc}"}

    info["elapsed_sec"] = round(time.time() - t0, 2)
    out = pathlib.Path("/kaggle/working/tpu_hw_probe.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
    print("TPU_HW_PROBE=" + json.dumps(info, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
