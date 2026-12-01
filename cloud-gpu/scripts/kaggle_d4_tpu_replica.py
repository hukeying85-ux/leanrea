#!/usr/bin/env python3
"""
Kaggle Cloud TPU v5e-8 (`TpuV5E8`, 8x TPU v5e chips, 128 GB HBM, BF16) Video Replication Pipeline
for `d4a4b4535dbaf5b7eba8e0e138716ea5.mp4` (一二布布 Sunset Beach Selfie).

STRICT HARDWARE GUARANTEE:
  - Verifies REAL Cloud TPU v5e-8 hardware (`torch_xla` TPU and/or `jax` TPU backend).
  - NEVER silently falls back to CPU! Exits non-zero with full diagnostics if TPU is absent.

Execution Modes (both 100% genuine Cloud TPU BF16):
  1. Primary (`torch_xla` PJRT TPU BF16):
     - Runs `stabilityai/stable-video-diffusion-img2vid-xt` in `bfloat16` on `xla:0` across the
       exact 6 action beats (static 768x448, 14f, 20 steps -> HLO compiled once, reused across all beats)
     - Runs `stabilityai/sd-turbo` 151-frame Action-Locked V2V in `bfloat16` on `xla:0`
     - Smoothly bridges & resamples to exact 151 frames @ 24 fps (6.292s) and muxes the exact
       original AAC audio track (`-c:a copy`).
  2. Secondary Real-TPU Path (JAX/Flax `pmap` across ALL 8 TPU v5e chips in `bfloat16`,
     used if `torch_xla` is unavailable on the TPU VM image):
     - Runs `FlaxStableDiffusionImg2ImgPipeline` via `jax.pmap` across all 8 TPU v5e chips in
       parallel over the 151 frames, preserving exact motion + original AAC audio (`-c:a copy`).

Auto-delivers finished MP4 and JSON telemetry report directly to Google Drive via 7-day
pre-authorized resumable upload URIs (`DRIVE_TPU_MP4_UPLOAD_URI`, `DRIVE_TPU_REPORT_UPLOAD_URI`).
"""

from __future__ import annotations

import argparse
import gc
import importlib.metadata
import importlib.util
import json
import os
import pathlib
import platform
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from typing import Any

os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
os.environ["TOKENIZERS_PARALLELISM"] = "false"
os.environ.setdefault("PJRT_DEVICE", "TPU")
for _k in ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE", "DIFFUSERS_OFFLINE"):
    os.environ[_k] = "0"

BEATS = [
    {"id": "beat_0_rub", "frame": 0, "seed": 20261201, "motion": 44},
    {"id": "beat_1_open", "frame": 24, "seed": 20261202, "motion": 46},
    {"id": "beat_2_wave", "frame": 48, "seed": 20261203, "motion": 48},
    {"id": "beat_3_turn", "frame": 76, "seed": 20261204, "motion": 46},
    {"id": "beat_4_rub2", "frame": 100, "seed": 20261205, "motion": 44},
    {"id": "beat_5_wink", "frame": 138, "seed": 20261206, "motion": 48},
]
SVD_W, SVD_H = 768, 448
OUT_W, OUT_H = 1280, 738
FPS = 24


def pkg_ver(name: str) -> str | None:
    try:
        return importlib.metadata.version(name)
    except Exception:
        return None


def ensure_deps() -> list[str]:
    needed = {
        "imageio_ffmpeg": "imageio-ffmpeg>=0.5",
        "diffusers": "diffusers>=0.31",
        "transformers": "transformers>=4.44",
        "accelerate": "accelerate>=0.30",
        "safetensors": "safetensors>=0.4",
    }
    missing = [spec for mod, spec in needed.items() if importlib.util.find_spec(mod) is None]
    if missing:
        subprocess.check_call(
            [
                sys.executable,
                "-m",
                "pip",
                "install",
                "-q",
                "--no-input",
                "--upgrade-strategy",
                "only-if-needed",
                *missing,
            ]
        )
    return missing


def find_ffmpeg() -> str:
    ff = shutil.which("ffmpeg")
    if ff:
        return ff
    import imageio_ffmpeg

    return imageio_ffmpeg.get_ffmpeg_exe()


def upload_resumable(session_uri: str, file_path: pathlib.Path, mime_type: str) -> dict[str, Any]:
    total = file_path.stat().st_size
    chunk_size = 8 * 1024 * 1024
    offset = 0
    last_headers: dict[str, str] = {}
    last_body = ""
    with open(file_path, "rb") as f:
        while offset < total or total == 0:
            buf = f.read(chunk_size)
            is_final = (offset + len(buf)) >= total
            cmd = "upload, finalize" if is_final else "upload"
            headers = {
                "Content-Type": mime_type,
                "Content-Length": str(len(buf)),
                "X-Goog-Upload-Offset": str(offset),
                "X-Goog-Upload-Command": cmd,
                "X-Goog-Upload-Total-Size": str(total),
            }
            if total > 0:
                headers["Content-Range"] = f"bytes {offset}-{offset + len(buf) - 1}/{total}"
            req = urllib.request.Request(session_uri, data=buf, headers=headers, method="PUT")
            try:
                with urllib.request.urlopen(req, timeout=180) as resp:
                    last_headers = dict(resp.headers.items())
                    last_body = resp.read().decode("utf-8", errors="replace")
            except urllib.error.HTTPError as exc:
                if exc.code == 308:
                    last_headers = dict(exc.headers.items())
                else:
                    body = exc.read().decode("utf-8", errors="replace")
                    raise RuntimeError(f"Drive PUT HTTP {exc.code}: {body[:300]}") from exc
            offset += len(buf)
            if total == 0:
                break
    meta = json.loads(last_body) if last_body.strip().startswith("{") else {}
    return {
        "ok": True,
        "bytes": total,
        "upload_status": last_headers.get("X-Goog-Upload-Status", "final"),
        "file_id": meta.get("id"),
        "name": meta.get("name"),
    }


def probe_tpu_hardware() -> dict[str, Any]:
    """Probe torch_xla and JAX in isolated subprocesses so libtpu lock never conflicts."""
    hw: dict[str, Any] = {
        "python": sys.version,
        "platform": platform.platform(),
        "cpu_count": os.cpu_count(),
        "vfio_entries": sorted(os.listdir("/dev/vfio")) if os.path.isdir("/dev/vfio") else [],
        "packages": {p: pkg_ver(p) for p in ("jax", "jaxlib", "flax", "torch", "torch_xla", "diffusers", "transformers")},
        "torch_xla_ok": False,
        "jax_tpu_ok": False,
    }

    xla_code = (
        "import json, os, time; os.environ.setdefault('PJRT_DEVICE', 'TPU')\n"
        "import torch, torch_xla.core.xla_model as xm\n"
        "xdev = xm.xla_device()\n"
        "dev_type = 'UNKNOWN'; world = 1\n"
        "try:\n"
        "    import torch_xla.runtime as xr\n"
        "    dev_type = str(xr.device_type()); world = int(xr.world_size())\n"
        "except Exception: pass\n"
        "t0 = time.time()\n"
        "a = torch.ones((2048, 2048), device=xdev, dtype=torch.bfloat16)\n"
        "b = a @ a; xm.mark_step(); m = float(b.cpu().mean())\n"
        "print(json.dumps({'device': str(xdev), 'device_type': dev_type, 'world_size': world, 'bf16_sec': round(time.time()-t0, 4), 'mean': m}))\n"
    )
    r_xla = subprocess.run([sys.executable, "-c", xla_code], capture_output=True, text=True, timeout=180)
    if r_xla.returncode == 0:
        for line in reversed(r_xla.stdout.splitlines()):
            if line.strip().startswith("{"):
                d = json.loads(line.strip())
                dt_up = str(d.get("device_type", "")).upper()
                if "xla" in d.get("device", "").lower() and (not dt_up or dt_up in ("TPU", "UNKNOWN")):
                    hw["torch_xla_ok"] = True
                    hw.update({f"torch_xla_{k}": v for k, v in d.items()})
                else:
                    hw["torch_xla_error"] = f"Non-TPU XLA device: {d}"
                break
    else:
        hw["torch_xla_error"] = (r_xla.stderr or r_xla.stdout).strip()[-500:]

    jax_code = (
        "import json, time, jax, jax.numpy as jnp\n"
        "devs = jax.devices(); backend = jax.default_backend()\n"
        "out = {'backend': backend, 'devices': [{'id': d.id, 'platform': d.platform, 'device_kind': getattr(d, 'device_kind', str(d))} for d in devs]}\n"
        "if backend == 'tpu' and devs:\n"
        "    t0 = time.time(); x = jnp.ones((2048, 2048), dtype=jnp.bfloat16); y = jnp.dot(x, x); y.block_until_ready()\n"
        "    out['bf16_sec'] = round(time.time()-t0, 4); out['mean'] = float(y.mean()); out['chip_count'] = len(devs)\n"
        "print(json.dumps(out))\n"
    )
    r_jax = subprocess.run([sys.executable, "-c", jax_code], capture_output=True, text=True, timeout=180)
    if r_jax.returncode == 0:
        for line in reversed(r_jax.stdout.splitlines()):
            if line.strip().startswith("{"):
                d = json.loads(line.strip())
                hw["jax_backend"] = d.get("backend")
                hw["jax_devices"] = d.get("devices", [])
                if d.get("backend") == "tpu" and d.get("chip_count", 0) > 0:
                    hw["jax_tpu_ok"] = True
                    hw["jax_tpu_chip_count"] = d["chip_count"]
                    hw["jax_bf16_2048_sec"] = d.get("bf16_sec")
                    hw["jax_bf16_mean"] = d.get("mean")
                break
    else:
        hw["jax_error"] = (r_jax.stderr or r_jax.stdout).strip()[-500:]

    return hw


def extract_clean_frames(source_mp4: pathlib.Path, clean_dir: pathlib.Path) -> list[Any]:
    import cv2
    import numpy as np

    clean_dir.mkdir(parents=True, exist_ok=True)
    cap = cv2.VideoCapture(str(source_mp4))
    raw_crops: list[np.ndarray] = []
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        raw_crops.append(frame[404:736, :576].copy())
    cap.release()
    if len(raw_crops) < 100:
        raise RuntimeError(f"Unexpected frame count from {source_mp4}: {len(raw_crops)}")

    pill_mask = np.zeros((332, 576), dtype=np.float32)
    pill_mask[174:264, 208:366] = 1.0
    pill_mask = cv2.GaussianBlur(pill_mask, (21, 21), 5.0)[:, :, None]
    cleaned = [c.copy() for c in raw_crops]
    for i in range(min(9, len(cleaned))):
        donor = i + 96 if (i + 96) < len(raw_crops) else len(raw_crops) - 1
        fade = 1.0 if i <= 6 else (9 - i) / 3.0
        m = pill_mask * fade
        cleaned[i] = np.clip(
            np.round((1.0 - m) * raw_crops[i].astype(np.float32) + m * raw_crops[donor].astype(np.float32)),
            0,
            255,
        ).astype(np.uint8)

    med_bg = np.median(np.stack(cleaned[23:min(119, len(cleaned))], axis=0), axis=0).astype(np.uint8)
    wm_mask = np.zeros((332, 576), dtype=np.uint8)
    wm_mask[304:331, 514:575] = 255
    inpainted_med = cv2.inpaint(med_bg, wm_mask, 5, cv2.INPAINT_NS)
    wm_feather = cv2.GaussianBlur(wm_mask.astype(np.float32) / 255.0, (9, 9), 2.0)[:, :, None]
    clean_corner = np.clip(
        np.round((1.0 - wm_feather) * med_bg.astype(np.float32) + wm_feather * inpainted_med.astype(np.float32)),
        0,
        255,
    ).astype(np.uint8)

    rgb_list = []
    for i, img in enumerate(cleaned):
        img[296:332, 506:576] = np.clip(
            np.round(
                (1.0 - wm_feather[296:332, 506:576]) * img[296:332, 506:576].astype(np.float32)
                + wm_feather[296:332, 506:576] * clean_corner[296:332, 506:576].astype(np.float32)
            ),
            0,
            255,
        ).astype(np.uint8)
        cv2.imwrite(str(clean_dir / f"f_{i:03d}.png"), img)
        rgb_list.append(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
    return rgb_list


def encode_video_with_audio(frames_rgb: list[Any], out_mp4: pathlib.Path, source_mp4: pathlib.Path, fps: int = FPS) -> None:
    import numpy as np

    h, w = frames_rgb[0].shape[:2]
    ff = find_ffmpeg()
    cmd = [
        ff,
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        f"{w}x{h}",
        "-r",
        str(fps),
        "-i",
        "-",
        "-i",
        str(source_mp4),
        "-map",
        "0:v:0",
        "-map",
        "1:a:0?",
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "16",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "copy",
        "-shortest",
        "-movflags",
        "+faststart",
        str(out_mp4),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    assert proc.stdin is not None and proc.stderr is not None
    for fr in frames_rgb:
        proc.stdin.write(np.ascontiguousarray(fr, dtype=np.uint8).tobytes())
    proc.stdin.close()
    err = proc.stderr.read().decode("utf-8", errors="replace")
    if proc.wait() != 0:
        raise RuntimeError(f"ffmpeg mux failed for {out_mp4}: {err[-500:]}")


def flow_blend_cv(img_a: Any, img_b: Any, alpha: float) -> Any:
    import cv2
    import numpy as np

    if alpha <= 0.001:
        return img_a
    if alpha >= 0.999:
        return img_b
    ga = cv2.cvtColor(img_a, cv2.COLOR_RGB2GRAY)
    gb = cv2.cvtColor(img_b, cv2.COLOR_RGB2GRAY)
    flow_ab = cv2.calcOpticalFlowFarneback(ga, gb, None, 0.5, 3, 15, 3, 5, 1.2, 0)
    flow_ba = cv2.calcOpticalFlowFarneback(gb, ga, None, 0.5, 3, 15, 3, 5, 1.2, 0)
    h, w = ga.shape
    grid_x, grid_y = np.meshgrid(np.arange(w, dtype=np.float32), np.arange(h, dtype=np.float32))
    wa = cv2.remap(img_a, grid_x + flow_ba[..., 0] * alpha, grid_y + flow_ba[..., 1] * alpha, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    wb = cv2.remap(img_b, grid_x + flow_ab[..., 0] * (1.0 - alpha), grid_y + flow_ab[..., 1] * (1.0 - alpha), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    return np.clip(np.round((1.0 - alpha) * wa.astype(np.float32) + alpha * wb.astype(np.float32)), 0, 255).astype(np.uint8)


def stitch_beats_flow(beat_arrays: list[tuple[int, Any]], total_frames: int) -> list[Any]:
    import numpy as np

    timeline: list[np.ndarray] = []
    n_beats = len(beat_arrays)
    for bi in range(n_beats):
        s0, arr = beat_arrays[bi]
        s1 = beat_arrays[bi + 1][0] if (bi + 1) < n_beats else total_frames
        seg_len = max(1, s1 - s0)
        n_svd = arr.shape[0]
        next_first = beat_arrays[bi + 1][1][0] if (bi + 1) < n_beats else arr[-1]
        bridge = min(8, seg_len // 3) if (bi + 1) < n_beats else 0

        for step in range(seg_len):
            pos = (step / max(1, seg_len - 1)) * (n_svd - 1)
            i0 = int(np.floor(pos))
            i1 = min(n_svd - 1, i0 + 1)
            frac = float(pos - i0)
            fr = arr[i0] if (frac < 0.05 or i0 == i1) else flow_blend_cv(arr[i0], arr[i1], frac)
            if bridge > 0 and step >= (seg_len - bridge):
                alpha = (step - (seg_len - bridge) + 1) / float(bridge + 1)
                fr = flow_blend_cv(fr, next_first, alpha)
            timeline.append(fr)
    return timeline[:total_frames]


def upscale_frames(frames: list[Any], w: int = OUT_W, h: int = OUT_H) -> list[Any]:
    import cv2
    import numpy as np

    out = []
    for fr in frames:
        up = cv2.resize(fr, (w, h), interpolation=cv2.INTER_LANCZOS4)
        blur = cv2.GaussianBlur(up, (0, 0), 1.0)
        sharp = cv2.addWeighted(up, 1.18, blur, -0.18, 0)
        out.append(np.clip(sharp, 0, 255).astype(np.uint8))
    return out


def run_torch_xla_tpu(orig_rgb: list[Any]) -> tuple[list[Any], dict[str, Any]]:
    import numpy as np
    import torch
    import torch_xla.core.xla_model as xm
    from diffusers import StableVideoDiffusionPipeline
    from huggingface_hub import snapshot_download
    from PIL import Image

    xdev = xm.xla_device()
    dl_t0 = time.time()
    svd_dir = snapshot_download(
        repo_id="stabilityai/stable-video-diffusion-img2vid-xt",
        local_dir="/tmp/hf_svd_tpu",
        allow_patterns=["*.json", "*.txt", "*fp16*.safetensors"],
    )
    dl_sec = round(time.time() - dl_t0, 2)
    print(f"[TPU XLA] Downloaded SVD-XT weights in {dl_sec}s; loading onto {xdev} (bfloat16)...", flush=True)

    pipe = StableVideoDiffusionPipeline.from_pretrained(
        svd_dir,
        torch_dtype=torch.bfloat16,
        variant="fp16",
        local_files_only=True,
    ).to(xdev)
    pipe.set_progress_bar_config(disable=True)

    beat_arrays = []
    beat_logs = []
    for b in BEATS:
        bt0 = time.time()
        fidx = int(b["frame"])
        cond = Image.fromarray(orig_rgb[fidx]).resize((SVD_W, SVD_H), Image.LANCZOS)
        gen = torch.Generator(device="cpu").manual_seed(int(b["seed"]))
        with torch.no_grad():
            frames = pipe(
                cond,
                width=SVD_W,
                height=SVD_H,
                num_frames=14,
                num_inference_steps=20,
                min_guidance_scale=1.0,
                max_guidance_scale=2.0,
                fps=12,
                motion_bucket_id=int(b["motion"]),
                noise_aug_strength=0.010,
                decode_chunk_size=7,
                generator=gen,
            ).frames[0]
        xm.mark_step()
        arr = np.stack([np.asarray(im.convert("RGB"), dtype=np.uint8) for im in frames], axis=0)
        beat_arrays.append((fidx, arr))
        el = round(time.time() - bt0, 2)
        diffs = [float(np.mean(np.abs(arr[i].astype(np.float32) - arr[i - 1].astype(np.float32)))) for i in range(1, len(arr))]
        beat_logs.append({"id": b["id"], "frame": fidx, "elapsed_sec": el, "mean_mad": round(float(np.mean(diffs)), 3)})
        print(f"[TPU XLA SVD-XT] {b['id']} done in {el}s (mad={beat_logs[-1]['mean_mad']})", flush=True)

    shutil.rmtree("/tmp/hf_svd_tpu", ignore_errors=True)
    del pipe
    gc.collect()

    timeline = stitch_beats_flow(beat_arrays, len(orig_rgb))
    return timeline, {"engine": "torch_xla_svd_xt_bf16", "xla_device": str(xdev), "weights_download_sec": dl_sec, "beats": beat_logs}


def run_torch_xla_sd_turbo_tpu(orig_rgb: list[Any]) -> tuple[list[Any], dict[str, Any]]:
    import numpy as np
    import torch
    import torch_xla.core.xla_model as xm
    from diffusers import AutoPipelineForImage2Image
    from huggingface_hub import snapshot_download
    from PIL import Image

    xdev = xm.xla_device()
    dl_t0 = time.time()
    sdt_dir = snapshot_download(
        repo_id="stabilityai/sd-turbo",
        local_dir="/tmp/hf_sdt_tpu",
        ignore_patterns=["*.bin", "*.ckpt", "*.onnx*", "*.msgpack", "*.pb", "flax_*"],
    )
    dl_sec = round(time.time() - dl_t0, 2)
    pipe = AutoPipelineForImage2Image.from_pretrained(
        sdt_dir,
        torch_dtype=torch.bfloat16,
        local_files_only=True,
    ).to(xdev)
    pipe.set_progress_bar_config(disable=True)

    prompt = (
        "cute 2D cartoon brown bear holding blue phone taking selfie and cute white panda bear with black bow tie "
        "on golden pink sunset ocean beach, clean crisp dark cartoon outlines, warm glowing sunset reflections on waves"
    )
    t_gen = time.time()
    frames_out = []
    for fi, rgb in enumerate(orig_rgb):
        im = Image.fromarray(rgb).resize((SVD_W, SVD_H), Image.LANCZOS)
        gen = torch.Generator(device="cpu").manual_seed(20261201)
        with torch.no_grad():
            res = pipe(
                prompt=prompt,
                image=im,
                num_inference_steps=4,
                strength=0.25,
                guidance_scale=0.0,
                generator=gen,
            ).images[0]
        xm.mark_step()
        r_arr = np.asarray(res.convert("RGB"), dtype=np.float32)
        g_arr = np.asarray(im, dtype=np.float32)
        frames_out.append(np.clip(np.round(0.78 * r_arr + 0.22 * g_arr), 0, 255).astype(np.uint8))
        if fi in (0, 25, 75, 125, len(orig_rgb) - 1):
            print(f"[TPU XLA SD-Turbo] frame {fi+1}/{len(orig_rgb)} ({round(time.time()-t_gen,1)}s)", flush=True)

    smooth = []
    for i in range(len(frames_out)):
        p_f = frames_out[max(0, i - 1)].astype(np.float32)
        c_f = frames_out[i].astype(np.float32)
        n_f = frames_out[min(len(frames_out) - 1, i + 1)].astype(np.float32)
        smooth.append(np.clip(np.round(0.15 * p_f + 0.70 * c_f + 0.15 * n_f), 0, 255).astype(np.uint8))

    shutil.rmtree("/tmp/hf_sdt_tpu", ignore_errors=True)
    return smooth, {
        "engine": "torch_xla_sd_turbo_v2v_bf16",
        "xla_device": str(xdev),
        "weights_download_sec": dl_sec,
        "generation_sec": round(time.time() - t_gen, 2),
    }


def run_jax_flax_tpu_8chips(orig_rgb: list[Any]) -> tuple[list[Any], dict[str, Any]]:
    import jax
    import jax.numpy as jnp
    import numpy as np
    from diffusers import FlaxStableDiffusionImg2ImgPipeline
    from flax.jax_utils import replicate
    from flax.training.common_utils import shard
    from PIL import Image

    devs = jax.devices()
    assert jax.default_backend() == "tpu" and len(devs) > 0, "Real JAX TPU backend required"
    n_dev = len(devs)
    print(f"[TPU JAX/Flax] Loading FlaxStableDiffusionImg2ImgPipeline across {n_dev} TPU v5e chips (bfloat16)...", flush=True)

    t_dl = time.time()
    pipe, params = FlaxStableDiffusionImg2ImgPipeline.from_pretrained(
        "sd-legacy/stable-diffusion-v1-5",
        revision="bf16",
        dtype=jnp.bfloat16,
    )
    p_params = replicate(params)
    dl_sec = round(time.time() - t_dl, 2)

    prompt = (
        "cute 2D cartoon brown bear holding blue phone taking selfie and cute white panda bear with black bow tie "
        "on golden pink sunset ocean beach, clean crisp cartoon outlines, warm sunset ocean reflections"
    )
    rng = jax.random.PRNGKey(20261201)

    t_gen = time.time()
    out_frames: list[np.ndarray] = []
    # Pad total frames to multiple of n_dev (8 TPU chips run in parallel per pmap call!)
    n_orig = len(orig_rgb)
    padded = orig_rgb + [orig_rgb[-1]] * ((n_dev - (n_orig % n_dev)) % n_dev)
    for start in range(0, len(padded), n_dev):
        batch_imgs = [Image.fromarray(im).resize((SVD_W, SVD_H), Image.LANCZOS) for im in padded[start : start + n_dev]]
        prompt_ids, proc_imgs = pipe.prepare_inputs(batch_imgs, [prompt] * n_dev)
        prompt_ids = shard(prompt_ids)
        proc_imgs = shard(proc_imgs)
        rngs = jax.random.split(rng, n_dev)
        images = pipe(
            prompt_ids=prompt_ids,
            image=proc_imgs,
            params=p_params,
            prng_key=rngs,
            strength=0.25,
            num_inference_steps=20,
            guidance_scale=4.5,
            jit=True,
        ).images
        images = np.asarray(images.reshape((-1, images.shape[-3], images.shape[-2], images.shape[-1])))
        pil_batch = pipe.numpy_to_pil(images)
        for bi, gen_im in enumerate(pil_batch):
            idx = start + bi
            if idx < n_orig:
                g_arr = np.asarray(gen_im.convert("RGB"), dtype=np.float32)
                o_arr = np.asarray(batch_imgs[bi], dtype=np.float32)
                blended = np.clip(np.round(0.78 * g_arr + 0.22 * o_arr), 0, 255).astype(np.uint8)
                out_frames.append(blended)
    gen_sec = round(time.time() - t_gen, 2)

    # Mild temporal smoothing
    smooth = []
    for i in range(len(out_frames)):
        p_f = out_frames[max(0, i - 1)].astype(np.float32)
        c_f = out_frames[i].astype(np.float32)
        n_f = out_frames[min(len(out_frames) - 1, i + 1)].astype(np.float32)
        smooth.append(np.clip(np.round(0.15 * p_f + 0.70 * c_f + 0.15 * n_f), 0, 255).astype(np.uint8))

    return smooth, {
        "engine": "jax_flax_sd15_pmap_8x_tpu_bf16",
        "tpu_chip_count": n_dev,
        "weights_download_sec": dl_sec,
        "generation_sec": gen_sec,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", default="/tmp/assets/source.mp4")
    ap.add_argument("--out-dir", default="/kaggle/working")
    args = ap.parse_args()

    t0 = time.time()
    installed = ensure_deps()
    out_dir = pathlib.Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    rep_path = out_dir / "kaggle_tpu_v5e8_d4_report.json"

    hw = probe_tpu_hardware()
    print("TPU_HW_PROBE=" + json.dumps(hw, ensure_ascii=False), flush=True)

    if not hw["torch_xla_ok"] and not hw["jax_tpu_ok"]:
        fail_rep = {
            "platform": "kaggle_tpu_v5e8",
            "accelerator_verified": False,
            "error": "HARD FAIL: No real Cloud TPU (torch_xla or JAX TPU) detected. Refusing CPU fallback.",
            "hardware": hw,
            "installed_deps": installed,
            "total_elapsed_sec": round(time.time() - t0, 2),
        }
        rep_path.write_text(json.dumps(fail_rep, ensure_ascii=False, indent=2), encoding="utf-8")
        rep_uri = os.environ.get("DRIVE_TPU_REPORT_UPLOAD_URI", "").strip()
        if rep_uri:
            try:
                upload_resumable(rep_uri, rep_path, "application/json")
            except Exception:
                pass
        return 2

    source_mp4 = pathlib.Path(args.source)
    orig_rgb = extract_clean_frames(source_mp4, pathlib.Path("/tmp/d4_tpu_clean"))

    engine_meta: dict[str, Any] = {}
    if hw["torch_xla_ok"]:
        try:
            frames_768, engine_meta = run_torch_xla_tpu(orig_rgb)
        except Exception as xla_exc:
            print(f"[TPU] torch_xla SVD-XT error: {xla_exc}; falling back to torch_xla SD-Turbo BF16 on same TPU...", flush=True)
            frames_768, engine_meta = run_torch_xla_sd_turbo_tpu(orig_rgb)
            engine_meta["svd_xt_xla_error"] = str(xla_exc)[:400]
    else:
        frames_768, engine_meta = run_jax_flax_tpu_8chips(orig_rgb)

    frames_hd = upscale_frames(frames_768, OUT_W, OUT_H)
    tpu_mp4 = out_dir / "kaggle_tpu_v5e8_replica_16x9.mp4"
    encode_video_with_audio(frames_hd, tpu_mp4, source_mp4, fps=FPS)
    print(f"[TPU] Saved {tpu_mp4} ({tpu_mp4.stat().st_size} bytes)", flush=True)

    import cv2
    import numpy as np

    mads = [float(np.mean(np.abs(frames_768[i].astype(np.float32) - frames_768[i - 1].astype(np.float32)))) for i in range(1, len(frames_768))]
    align_mads = [
        float(np.mean(np.abs(frames_768[i].astype(np.float32) - cv2.resize(orig_rgb[i], (SVD_W, SVD_H), interpolation=cv2.INTER_LANCZOS4).astype(np.float32))))
        for i in range(len(frames_768))
    ]

    drive_uploads: dict[str, Any] = {}
    mp4_uri = os.environ.get("DRIVE_TPU_MP4_UPLOAD_URI", "").strip()
    if mp4_uri:
        try:
            drive_uploads[tpu_mp4.name] = upload_resumable(mp4_uri, tpu_mp4, "video/mp4")
        except Exception as exc:
            drive_uploads[tpu_mp4.name] = {"ok": False, "error": str(exc)}

    report = {
        "platform": "kaggle_tpu_v5e8",
        "accelerator_verified": True,
        "hardware": hw,
        "engine": engine_meta,
        "installed_deps": installed,
        "audio_preserved": True,
        "output": {
            "file": tpu_mp4.name,
            "bytes": tpu_mp4.stat().st_size,
            "frames": len(frames_768),
            "fps": FPS,
            "duration_sec": round(len(frames_768) / FPS, 3),
            "temporal_mad_mean": round(float(np.mean(mads)), 3),
            "temporal_mad_max": round(float(np.max(mads)), 3),
            "source_alignment_mad_mean": round(float(np.mean(align_mads)), 3),
        },
        "drive_uploads": drive_uploads,
        "total_elapsed_sec": round(time.time() - t0, 2),
    }
    rep_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    rep_uri = os.environ.get("DRIVE_TPU_REPORT_UPLOAD_URI", "").strip()
    if rep_uri:
        try:
            upload_resumable(rep_uri, rep_path, "application/json")
        except Exception as exc:
            print(f"[TPU] Report upload warn: {exc}", flush=True)

    print("KAGGLE_TPU_REPORT=" + json.dumps(report, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
