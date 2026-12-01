#!/usr/bin/env python3
"""Kaggle Dual-T4 GPU Live Demo: Tom & Jerry (猫和老鼠) Batch SDXL Image Gen + AI Video Gen & Video Replication.

Pipeline on real Kaggle 2x Tesla T4 (FP16 CUDA):
  Stage 1 — Parallel SDXL 1.0 (1024x576, 26 steps) 8-scene Tom & Jerry batch generation
            across GPU 0 (4 images) + GPU 1 (4 images) simultaneously:
            -> T1_Kaggle_GPU_猫和老鼠_8张SDXL高清生图总览图.jpg
            -> T2_Kaggle_GPU_猫和老鼠_8张原图完整包.zip
  Stage 2 — Parallel SVD-XT FP16 (3 hero scenes across GPU 0 & GPU 1) + CUDA RAFT-Large 24fps
            optical-flow stitching + vintage cartoon piano melody AAC audio:
            -> T3_Kaggle_GPU_猫和老鼠_SDXL图生视频_SVD_XT_RAFT.mp4 (1280x720, 24fps, 6.0s)
  Stage 3 — Parallel 144-frame AI Video Replication (Action-Locked V2V restyle into
            hand-painted Technicolor watercolor cel, preserving exact motion + lossless AAC audio):
            -> T4_Kaggle_GPU_猫和老鼠_AI视频复刻_原片vs重绘同屏对比.mp4
            -> T5_Kaggle_GPU_猫和老鼠_视频复刻五帧对比图.jpg
            -> T6_Kaggle_GPU_猫和老鼠_实测质检报告.json
"""

from __future__ import annotations

import argparse
import gc
import json
import math
import os
import pathlib
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
import wave
import zipfile
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw


SCENES = [
    {
        "idx": 1,
        "id": "01_classic_cel_chase",
        "title": "01. 1950s Classic Cel Chase (Living Room)",
        "seed": 20260101,
        "prompt": (
            "1950s classic Hanna-Barbera hand-drawn cel animation still, Tom the grey-blue tuxedo cat "
            "chasing Jerry the small brown mouse running across a sunlit vintage wooden living room floor "
            "carrying a huge golden Swiss cheese wedge, expressive cartoon faces, bold clean ink outlines, "
            "warm Technicolor gouache painted background, masterpiece animation frame"
        ),
        "neg": "blurry, deformed, extra limbs, watermark, text, logo, lowres, ugly, bad anatomy, 3d cgi",
    },
    {
        "idx": 2,
        "id": "02_pixar_3d_kitchen",
        "title": "02. 3D Cinema Animation (Sunlit Kitchen)",
        "seed": 20260102,
        "prompt": (
            "high-budget 3D animated feature film still, cute cheeky brown cartoon mouse peeking out "
            "behind a giant wedge of Swiss cheese on a glossy checkered retro kitchen tile floor, "
            "tall blue-grey cartoon cat tiptoeing slyly behind with wide mischievous eyes, volumetric "
            "morning sunbeams, rich fur texture, Pixar Disney lighting, ultra detailed 8k render"
        ),
        "neg": "blurry, deformed, extra limbs, watermark, text, logo, lowres, flat 2d, ugly, horror",
    },
    {
        "idx": 3,
        "id": "03_watercolor_fireplace",
        "title": "03. Watercolor Storybook (Winter Fireplace)",
        "seed": 20260103,
        "prompt": (
            "warm hand-painted watercolor storybook illustration, grey-blue cartoon cat and tiny brown "
            "cartoon mouse calling a peaceful truce curled up together on a soft knitted rug in front of "
            "a glowing stone fireplace on a snowy winter night, cozy golden firelight, delicate ink and "
            "watercolor wash texture, charming whimsical children book art"
        ),
        "neg": "blurry, deformed, watermark, text, logo, lowres, harsh neon, dark horror, ugly",
    },
    {
        "idx": 4,
        "id": "04_mousetrap_comedy",
        "title": "04. Slapstick Comedy Close-Up (Mousetrap)",
        "seed": 20260104,
        "prompt": (
            "classic golden-age cartoon slapstick comedy close-up, clever tiny brown mouse grinning "
            "mischievously while pushing an oversized wooden spring mousetrap toward a shocked blue-grey "
            "cartoon cat whose fur stands on end with hilarious wide cartoon eyes, vibrant retro animation "
            "colors, crisp cel shading, dramatic comedic lighting"
        ),
        "neg": "blurry, deformed, extra limbs, watermark, text, logo, lowres, gore, realistic photo",
    },
    {
        "idx": 5,
        "id": "05_piano_concert",
        "title": "05. The Cat Concerto (Grand Piano Hall)",
        "seed": 20260105,
        "prompt": (
            "iconic cartoon concert hall masterpiece, blue-grey cartoon cat wearing a formal black tuxedo "
            "and white bow tie passionately playing a gleaming black grand piano under warm golden stage "
            "spotlights, tiny brown cartoon mouse joyfully tap-dancing on the ivory piano keys, rich velvet "
            "curtains, classical 1940s animated movie frame, crisp detail"
        ),
        "neg": "blurry, deformed, extra hands, watermark, text, logo, lowres, ugly, bad anatomy",
    },
    {
        "idx": 6,
        "id": "06_ghibli_moonlight_garden",
        "title": "06. Studio Cinema Moonlight (Backyard)",
        "seed": 20260106,
        "prompt": (
            "cinematic hand-painted anime film frame, blue-grey cartoon cat tiptoeing through a lush "
            "moonlit backyard garden holding a glowing warm yellow flashlight beam, tiny brown cartoon "
            "mouse giggling while hiding behind terracotta flowerpots and fireflies, silver moonlight, "
            "painterly grass and wooden fence, atmospheric magical lighting"
        ),
        "neg": "blurry, deformed, watermark, text, logo, lowres, ugly, daytime, harsh shadows",
    },
    {
        "idx": 7,
        "id": "07_cyberpunk_neon_chase",
        "title": "07. Cyberpunk Neon Chase (Rainy Street)",
        "seed": 20260107,
        "prompt": (
            "stylized animated sci-fi cyberpunk action shot, blue-grey cartoon cat riding a sleek mini "
            "retro scooter chasing a fearless brown cartoon mouse zooming on a glowing cyan hover-skateboard "
            "down a rain-slicked neon city alley at night, pink and electric blue reflections on wet "
            "pavement, dynamic motion energy, crisp Spider-Verse inspired animation style"
        ),
        "neg": "blurry, deformed, extra limbs, watermark, text, logo, lowres, muddy, ugly",
    },
    {
        "idx": 8,
        "id": "08_sunset_beach_selfie",
        "title": "08. Sunset Beach Selfie (Tribute Easter Egg)",
        "seed": 20260108,
        "prompt": (
            "adorable 2D cartoon illustration on a golden pink sunset ocean beach, blue-grey cartoon cat "
            "holding up a light-blue smartphone taking a happy selfie, tiny brown cartoon mouse standing "
            "beside him winking and waving happily, glowing sunset sun reflecting over calm ocean waves, "
            "warm pastel pink and gold sky, clean dark cartoon outlines"
        ),
        "neg": "blurry, deformed, extra limbs, watermark, text, logo, lowres, ugly, photo",
    },
]

HERO_VIDEO_INDICES = [0, 4, 7]  # 01 Classic Chase, 05 Piano Concert, 08 Sunset Beach Selfie


def ensure_deps() -> list[str]:
    installed = []
    for pkg, spec in [
        ("diffusers", "diffusers>=0.31"),
        ("transformers", "transformers>=4.44"),
        ("accelerate", "accelerate>=0.30"),
        ("safetensors", "safetensors>=0.4"),
        ("imageio_ffmpeg", "imageio-ffmpeg>=0.5"),
    ]:
        try:
            __import__(pkg)
        except Exception:
            subprocess.check_call([sys.executable, "-m", "pip", "install", "-q", spec])
            installed.append(spec)
    return installed


def find_ffmpeg() -> str:
    ff = shutil.which("ffmpeg")
    if ff:
        return ff
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def drive_put_file(uri: str, file_path: pathlib.Path, content_type: str) -> dict[str, Any]:
    total = file_path.stat().st_size
    chunk_size = 8 * 1024 * 1024
    offset = 0
    last_headers: dict[str, str] = {}
    last_body = ""
    with file_path.open("rb") as f:
        while offset < total or total == 0:
            data = f.read(chunk_size)
            is_final = (offset + len(data)) >= total
            headers = {
                "Content-Type": content_type,
                "Content-Length": str(len(data)),
                "X-Goog-Upload-Offset": str(offset),
                "X-Goog-Upload-Command": "upload, finalize" if is_final else "upload",
                "X-Goog-Upload-Total-Size": str(total),
            }
            if total > 0:
                headers["Content-Range"] = f"bytes {offset}-{offset + len(data) - 1}/{total}"
            req = urllib.request.Request(uri, data=data, method="PUT", headers=headers)
            try:
                with urllib.request.urlopen(req, timeout=180) as resp:
                    last_headers = dict(resp.headers.items())
                    last_body = resp.read().decode("utf-8", errors="replace")
            except urllib.error.HTTPError as e:
                if e.code == 308:
                    last_headers = dict(e.headers.items())
                else:
                    return {"ok": False, "http_code": e.code, "error": e.read().decode("utf-8", errors="replace")[:400]}
            except Exception as e:
                return {"ok": False, "error": f"{type(e).__name__}: {e}"}
            offset += len(data)
            if total == 0:
                break
    meta = {}
    if last_body.strip().startswith("{"):
        try:
            meta = json.loads(last_body)
        except Exception:
            pass
    return {
        "ok": True,
        "bytes": total,
        "upload_status": last_headers.get("X-Goog-Upload-Status", "final"),
        "file_id": meta.get("id"),
        "name": meta.get("name"),
    }


def synth_cartoon_piano_wav(wav_path: pathlib.Path, duration_sec: float = 6.0, sr: int = 44100) -> None:
    """Synthesize a playful vintage cartoon piano/ragtime melody (pure numpy + wave)."""
    n_samples = int(duration_sec * sr)
    t = np.arange(n_samples, dtype=np.float64) / sr
    audio = np.zeros(n_samples, dtype=np.float64)

    # Playful C-major cartoon ragtime melody notes (freq_hz, start_sec, dur_sec, amp)
    notes = [
        (523.25, 0.00, 0.24, 0.30), (659.25, 0.25, 0.24, 0.28), (783.99, 0.50, 0.24, 0.30), (1046.50, 0.75, 0.36, 0.34),
        (987.77, 1.15, 0.20, 0.26), (880.00, 1.38, 0.20, 0.26), (783.99, 1.62, 0.35, 0.30),
        (659.25, 2.00, 0.22, 0.28), (698.46, 2.25, 0.22, 0.28), (783.99, 2.50, 0.22, 0.30), (880.00, 2.75, 0.38, 0.32),
        (783.99, 3.15, 0.22, 0.28), (659.25, 3.40, 0.22, 0.26), (587.33, 3.65, 0.32, 0.28),
        (523.25, 4.00, 0.22, 0.30), (659.25, 4.25, 0.22, 0.28), (783.99, 4.50, 0.22, 0.30), (987.77, 4.75, 0.22, 0.30),
        (1046.50, 5.00, 0.45, 0.36), (783.99, 5.48, 0.20, 0.25), (1046.50, 5.70, 0.28, 0.35),
    ]
    # Bouncy ragtime bassline (oom-pah)
    bass_freqs = [130.81, 196.00, 146.83, 196.00, 130.81, 196.00, 164.81, 196.00, 174.61, 220.00, 196.00, 130.81]
    for bi, bf in enumerate(bass_freqs):
        st = bi * 0.50
        if st >= duration_sec:
            break
        notes.append((bf, st, 0.35, 0.22))

    for freq, st, dur, amp in notes:
        i0 = int(st * sr)
        i1 = min(n_samples, int((st + dur) * sr))
        if i1 <= i0:
            continue
        lt = np.arange(i1 - i0, dtype=np.float64) / sr
        env = np.minimum(1.0, lt / 0.012) * np.exp(-lt * 4.5)
        sig = (
            1.00 * np.sin(2.0 * math.pi * freq * lt)
            + 0.40 * np.sin(2.0 * math.pi * freq * 2.0 * lt)
            + 0.16 * np.sin(2.0 * math.pi * freq * 3.0 * lt)
        )
        audio[i0:i1] += amp * env * sig

    peak = max(1e-6, float(np.max(np.abs(audio))))
    pcm = np.clip(np.round((audio / peak) * 28000.0), -32767, 32767).astype(np.int16)
    with wave.open(str(wav_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


def encode_mp4(frames_rgb: list[np.ndarray], out_mp4: pathlib.Path, audio_path: pathlib.Path, fps: int = 24, copy_audio: bool = False) -> None:
    h, w = frames_rgb[0].shape[:2]
    ff = find_ffmpeg()
    audio_args = ["-c:a", "copy"] if copy_audio else ["-c:a", "aac", "-b:a", "128k"]
    cmd = [
        ff, "-y", "-hide_banner", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", str(fps), "-i", "-",
        "-i", str(audio_path),
        "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "libx264", "-preset", "medium", "-crf", "16", "-pix_fmt", "yuv420p",
        *audio_args,
        "-shortest", "-movflags", "+faststart", str(out_mp4),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    assert proc.stdin is not None and proc.stderr is not None
    for fr in frames_rgb:
        proc.stdin.write(np.ascontiguousarray(fr, dtype=np.uint8).tobytes())
    proc.stdin.close()
    err = proc.stderr.read().decode("utf-8", errors="replace")
    if proc.wait() != 0:
        raise RuntimeError(f"ffmpeg failed ({out_mp4.name}): {err[-500:]}")


def run_sdxl_worker(gpu_idx: int, scenes_json: str, out_dir: str, meta_json: str) -> None:
    import torch
    from diffusers import AutoencoderKL, EulerDiscreteScheduler, StableDiffusionXLPipeline

    t0 = time.time()
    scenes = json.loads(scenes_json)
    out_p = pathlib.Path(out_dir)
    out_p.mkdir(parents=True, exist_ok=True)

    vae = AutoencoderKL.from_pretrained("madebyollin/sdxl-vae-fp16-fix", torch_dtype=torch.float16)
    pipe = StableDiffusionXLPipeline.from_pretrained(
        "stabilityai/stable-diffusion-xl-base-1.0",
        vae=vae,
        torch_dtype=torch.float16,
        variant="fp16",
        use_safetensors=True,
    )
    pipe.scheduler = EulerDiscreteScheduler.from_config(pipe.scheduler.config)
    pipe = pipe.to("cuda:0")
    if hasattr(pipe.vae, "enable_slicing"):
        pipe.vae.enable_slicing()
    pipe.set_progress_bar_config(disable=True)

    results = []
    for sc in scenes:
        st0 = time.time()
        gen = torch.Generator(device="cuda:0").manual_seed(int(sc["seed"]))
        with torch.inference_mode():
            im = pipe(
                prompt=sc["prompt"],
                negative_prompt=sc["neg"],
                width=1024,
                height=576,
                num_inference_steps=26,
                guidance_scale=7.0,
                generator=gen,
            ).images[0]
        p = out_p / f"{sc['id']}.png"
        im.save(p)
        dt = round(time.time() - st0, 2)
        print(f"[GPU {gpu_idx} SDXL] {sc['id']} (1024x576) done in {dt}s", flush=True)
        results.append({"id": sc["id"], "idx": sc["idx"], "path": str(p), "gpu": torch.cuda.get_device_name(0), "elapsed_sec": dt})

    pathlib.Path(meta_json).write_text(json.dumps({"gpu_idx": gpu_idx, "total_sec": round(time.time() - t0, 2), "items": results}, indent=2))


def run_svd_worker(gpu_idx: int, jobs_json: str, out_dir: str, meta_json: str) -> None:
    import torch
    from diffusers import StableVideoDiffusionPipeline

    t0 = time.time()
    jobs = json.loads(jobs_json)
    out_p = pathlib.Path(out_dir)
    out_p.mkdir(parents=True, exist_ok=True)

    pipe = StableVideoDiffusionPipeline.from_pretrained(
        "stabilityai/stable-video-diffusion-img2vid-xt",
        torch_dtype=torch.float16,
        variant="fp16",
    ).to("cuda:0")
    pipe.set_progress_bar_config(disable=True)

    results = []
    for jb in jobs:
        st0 = time.time()
        cond = Image.open(jb["img"]).convert("RGB").resize((768, 448), Image.LANCZOS)
        gen = torch.Generator(device="cuda:0").manual_seed(int(jb["seed"]))
        with torch.inference_mode():
            frs = pipe(
                cond,
                width=768,
                height=448,
                num_frames=14,
                num_inference_steps=20,
                min_guidance_scale=1.0,
                max_guidance_scale=2.2,
                fps=12,
                motion_bucket_id=int(jb["motion"]),
                noise_aug_strength=0.015,
                decode_chunk_size=7,
                generator=gen,
            ).frames[0]
        arr = np.stack([np.asarray(im.convert("RGB"), dtype=np.uint8) for im in frs], axis=0)
        npy_p = out_p / f"{jb['id']}.npy"
        np.save(npy_p, arr)
        mad = float(np.mean(np.abs(arr[1:].astype(np.float32) - arr[:-1].astype(np.float32))))
        dt = round(time.time() - st0, 2)
        print(f"[GPU {gpu_idx} SVD-XT] {jb['id']} 14f done in {dt}s (mad={mad:.2f})", flush=True)
        results.append({"id": jb["id"], "npy": str(npy_p), "elapsed_sec": dt, "mad": round(mad, 3)})

    pathlib.Path(meta_json).write_text(json.dumps({"gpu_idx": gpu_idx, "total_sec": round(time.time() - t0, 2), "items": results}, indent=2))


def run_v2v_worker(gpu_idx: int, src_npy: str, start_idx: int, end_idx: int, out_npy: str, meta_json: str) -> None:
    import torch
    from diffusers import AutoPipelineForImage2Image

    t0 = time.time()
    src_arr = np.load(src_npy)
    pipe = AutoPipelineForImage2Image.from_pretrained(
        "stabilityai/sd-turbo",
        torch_dtype=torch.float16,
        variant="fp16",
        safety_checker=None,
    ).to("cuda:0")
    pipe.set_progress_bar_config(disable=True)

    prompt = (
        "vintage hand-painted watercolor and classic 1950s Technicolor cel animation artwork, "
        "Tom the blue-grey cartoon cat and Jerry the brown cartoon mouse, rich expressive brush strokes, "
        "warm luminous cinematic colors, crisp clean ink outlines, masterpiece illustration"
    )

    out_frames = []
    for fi in range(start_idx, end_idx):
        im = Image.fromarray(src_arr[fi]).resize((768, 448), Image.LANCZOS)
        gen = torch.Generator(device="cuda:0").manual_seed(20261201)
        with torch.inference_mode():
            res = pipe(prompt=prompt, image=im, num_inference_steps=4, strength=0.30, guidance_scale=0.0, generator=gen).images[0]
        blended = np.clip(
            np.round(0.75 * np.asarray(res.convert("RGB"), dtype=np.float32) + 0.25 * np.asarray(im, dtype=np.float32)),
            0, 255
        ).astype(np.uint8)
        out_frames.append(blended)

    np.save(out_npy, np.stack(out_frames, axis=0))
    dt = round(time.time() - t0, 2)
    print(f"[GPU {gpu_idx} V2V Replica] frames {start_idx}..{end_idx-1} ({len(out_frames)}f) done in {dt}s", flush=True)
    pathlib.Path(meta_json).write_text(json.dumps({"gpu_idx": gpu_idx, "count": len(out_frames), "elapsed_sec": dt}, indent=2))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", default="/kaggle/working")
    ap.add_argument("--worker", choices=["sdxl", "svd", "v2v"], default="")
    ap.add_argument("--gpu-idx", type=int, default=0)
    ap.add_argument("--jobs-json", default="")
    ap.add_argument("--work-dir", default="")
    ap.add_argument("--meta-json", default="")
    ap.add_argument("--src-npy", default="")
    ap.add_argument("--start-idx", type=int, default=0)
    ap.add_argument("--end-idx", type=int, default=0)
    ap.add_argument("--out-npy", default="")
    args = ap.parse_args()

    if args.worker == "sdxl":
        run_sdxl_worker(args.gpu_idx, args.jobs_json, args.work_dir, args.meta_json)
        return
    if args.worker == "svd":
        run_svd_worker(args.gpu_idx, args.jobs_json, args.work_dir, args.meta_json)
        return
    if args.worker == "v2v":
        run_v2v_worker(args.gpu_idx, args.src_npy, args.start_idx, args.end_idx, args.out_npy, args.meta_json)
        return

    t_all = time.time()
    installed = ensure_deps()
    import torch
    import torch.nn.functional as F
    from torchvision.models.optical_flow import Raft_Large_Weights, raft_large

    assert torch.cuda.is_available(), "CUDA GPU required!"
    ngpu = torch.cuda.device_count()
    gpu_names = [torch.cuda.get_device_name(i) for i in range(ngpu)]
    print(f"[Kaggle GPU Tom&Jerry] Verified {ngpu}x GPU: {gpu_names} | torch={torch.__version__}", flush=True)

    out_dir = pathlib.Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    work_dir = pathlib.Path("/tmp/tj_work")
    shutil.rmtree(work_dir, ignore_errors=True)
    work_dir.mkdir(parents=True, exist_ok=True)
    img_dir = work_dir / "sdxl_imgs"
    svd_dir = work_dir / "svd_clips"
    v2v_dir = work_dir / "v2v_slices"
    img_dir.mkdir(); svd_dir.mkdir(); v2v_dir.mkdir()

    # Pre-download HuggingFace caches once cleanly before parallel workers
    t_dl = time.time()
    from huggingface_hub import snapshot_download
    snapshot_download("madebyollin/sdxl-vae-fp16-fix", allow_patterns=["*.json", "*.safetensors"])
    snapshot_download("stabilityai/stable-diffusion-xl-base-1.0", allow_patterns=["*.json", "*.txt", "*.fp16.safetensors", "tokenizer*/*"])
    snapshot_download("stabilityai/stable-video-diffusion-img2vid-xt", allow_patterns=["*.json", "*.fp16.safetensors", "*.fp16.bin"])
    snapshot_download("stabilityai/sd-turbo", allow_patterns=["*.json", "*.txt", "*.fp16.safetensors", "*.fp16.bin", "tokenizer*/*"])
    dl_sec = round(time.time() - t_dl, 2)
    print(f"[Models cached] in {dl_sec}s", flush=True)

    # ===== STAGE 1: Parallel 8-Image SDXL 1.0 (1024x576) =====
    t_s1 = time.time()
    even_sc = [s for i, s in enumerate(SCENES) if i % 2 == 0]
    odd_sc = [s for i, s in enumerate(SCENES) if i % 2 == 1]
    sdxl_metas = []
    procs = []
    worker_splits = [(0, even_sc), (1 if ngpu > 1 else 0, odd_sc)]
    if ngpu >= 2:
        for gi, subset in worker_splits:
            mj = str(work_dir / f"sdxl_meta_{gi}.json")
            sdxl_metas.append(mj)
            env = dict(os.environ); env["CUDA_VISIBLE_DEVICES"] = str(gi)
            procs.append(subprocess.Popen([
                sys.executable, __file__, "--worker", "sdxl", "--gpu-idx", str(gi),
                "--jobs-json", json.dumps(subset), "--work-dir", str(img_dir), "--meta-json", mj,
            ], env=env))
        for p in procs:
            assert p.wait() == 0, "SDXL worker failed"
    else:
        mj = str(work_dir / "sdxl_meta_0.json")
        sdxl_metas.append(mj)
        run_sdxl_worker(0, json.dumps(SCENES), str(img_dir), mj)
    sdxl_sec = round(time.time() - t_s1, 2)

    # Assemble 2x4 High-Res SDXL Contact Sheet + Zip Bundle
    tw, th, pad, head = 640, 360, 14, 34
    cols, rows = 4, 2
    sheet = Image.new("RGB", (pad + cols * (tw + pad), 54 + rows * (th + head + pad)), (16, 18, 24))
    draw = ImageDraw.Draw(sheet)
    draw.text((pad, 14), f"Kaggle 2xT4 GPU | SDXL 1.0 (1024x576 FP16, 26 steps) | Tom & Jerry 8-Scene Batch Test ({sdxl_sec}s total)", fill=(255, 224, 120))
    zip_path = out_dir / "tj_sdxl_8images_1024x576.zip"
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for i, sc in enumerate(SCENES):
            p = img_dir / f"{sc['id']}.png"
            zf.write(p, arcname=f"{sc['id']}.png")
            r, c = divmod(i, cols)
            x0 = pad + c * (tw + pad)
            y0 = 54 + r * (th + head + pad)
            draw.text((x0 + 4, y0 + 8), sc["title"], fill=(235, 240, 250))
            sheet.paste(Image.open(p).convert("RGB").resize((tw, th), Image.LANCZOS), (x0, y0 + head))
    sheet_jpg = out_dir / "tj_sdxl_8images_contact_sheet.jpg"
    sheet.save(sheet_jpg, quality=93)
    print(f"[Stage 1 Done] Contact sheet {sheet_jpg.stat().st_size} bytes, Zip {zip_path.stat().st_size} bytes ({sdxl_sec}s)", flush=True)

    # ===== STAGE 2: Parallel SVD-XT FP16 (3 Hero Scenes) + CUDA RAFT-Large 24fps =====
    t_s2 = time.time()
    hero_jobs = [
        {"id": SCENES[0]["id"], "img": str(img_dir / f"{SCENES[0]['id']}.png"), "seed": 20260901, "motion": 72},
        {"id": SCENES[4]["id"], "img": str(img_dir / f"{SCENES[4]['id']}.png"), "seed": 20260905, "motion": 68},
        {"id": SCENES[7]["id"], "img": str(img_dir / f"{SCENES[7]['id']}.png"), "seed": 20260908, "motion": 58},
    ]
    svd_metas = []
    if ngpu >= 2:
        p0_jobs = [hero_jobs[0], hero_jobs[2]]
        p1_jobs = [hero_jobs[1]]
        procs = []
        for gi, jb in [(0, p0_jobs), (1, p1_jobs)]:
            mj = str(work_dir / f"svd_meta_{gi}.json")
            svd_metas.append(mj)
            env = dict(os.environ); env["CUDA_VISIBLE_DEVICES"] = str(gi)
            procs.append(subprocess.Popen([
                sys.executable, __file__, "--worker", "svd", "--gpu-idx", str(gi),
                "--jobs-json", json.dumps(jb), "--work-dir", str(svd_dir), "--meta-json", mj,
            ], env=env))
        for p in procs:
            assert p.wait() == 0, "SVD worker failed"
    else:
        mj = str(work_dir / "svd_meta_0.json")
        svd_metas.append(mj)
        run_svd_worker(0, json.dumps(hero_jobs), str(svd_dir), mj)
    svd_sec = round(time.time() - t_s2, 2)

    # RAFT-Large 24fps interpolation (48 frames per hero scene -> 144 frames = 6.00s @ 24fps)
    t_raft = time.time()
    device = torch.device("cuda:0")
    raft_w = Raft_Large_Weights.DEFAULT
    raft = raft_large(weights=raft_w, progress=False).to(device).eval()
    raft_tf = raft_w.transforms()

    def raft_blend(img_a: np.ndarray, img_b: np.ndarray, alpha: float) -> np.ndarray:
        if alpha <= 0.005: return img_a
        if alpha >= 0.995: return img_b
        h, w = img_a.shape[:2]
        ta = torch.from_numpy(img_a).permute(2, 0, 1).unsqueeze(0).to(device)
        tb = torch.from_numpy(img_b).permute(2, 0, 1).unsqueeze(0).to(device)
        ia, ib = raft_tf(ta, tb)
        with torch.inference_mode():
            f_ab = raft(ia, ib)[-1]
            f_ba = raft(ib, ia)[-1]
        yy, xx = torch.meshgrid(
            torch.arange(h, device=device, dtype=torch.float32),
            torch.arange(w, device=device, dtype=torch.float32),
            indexing="ij",
        )
        def warp(im_u8, fl, sc):
            gx = 2.0 * (xx + fl[0, 0] * sc) / max(1, w - 1) - 1.0
            gy = 2.0 * (yy + fl[0, 1] * sc) / max(1, h - 1) - 1.0
            return F.grid_sample(im_u8.float(), torch.stack([gx, gy], dim=-1).unsqueeze(0), mode="bilinear", padding_mode="border", align_corners=True)
        out = (1.0 - alpha) * warp(ta, f_ba, alpha) + alpha * warp(tb, f_ab, 1.0 - alpha)
        return out[0].permute(1, 2, 0).clamp(0, 255).byte().cpu().numpy()

    svd_timeline: list[np.ndarray] = []
    seg_len = 48
    for hj in hero_jobs:
        arr = np.load(svd_dir / f"{hj['id']}.npy")
        for step in range(seg_len):
            pos = (step / max(1, seg_len - 1)) * (arr.shape[0] - 1)
            i0 = int(np.floor(pos))
            i1 = min(arr.shape[0] - 1, i0 + 1)
            frac = float(pos - i0)
            fr = arr[i0] if (frac < 0.05 or i0 == i1) else raft_blend(arr[i0], arr[i1], frac)
            svd_timeline.append(fr)

    del raft
    torch.cuda.empty_cache()
    gc.collect()
    raft_sec = round(time.time() - t_raft, 2)

    # Synthesize playful vintage piano melody & encode T3 (source Tom & Jerry AI video)
    wav_path = work_dir / "cartoon_piano.wav"
    synth_cartoon_piano_wav(wav_path, duration_sec=len(svd_timeline) / 24.0)
    def upscale_720p(frames: list[np.ndarray]) -> list[np.ndarray]:
        out = []
        for fr in frames:
            up = cv2.resize(fr, (1280, 720), interpolation=cv2.INTER_LANCZOS4)
            blur = cv2.GaussianBlur(up, (0, 0), 1.0)
            out.append(np.clip(cv2.addWeighted(up, 1.16, blur, -0.16, 0), 0, 255).astype(np.uint8))
        return out

    t3_mp4 = out_dir / "tj_svd_xt_raft_720p.mp4"
    encode_mp4(upscale_720p(svd_timeline), t3_mp4, wav_path, fps=24, copy_audio=False)
    print(f"[Stage 2 Done] {t3_mp4.name} ({t3_mp4.stat().st_size} bytes, svd={svd_sec}s, raft={raft_sec}s)", flush=True)

    # ===== STAGE 3: Parallel AI Video Replication (Action-Locked V2V Style Replica + Copy Audio) =====
    t_s3 = time.time()
    src_npy = work_dir / "svd_timeline_144f.npy"
    np.save(src_npy, np.stack(svd_timeline, axis=0))
    total_f = len(svd_timeline)
    mid = total_f // 2
    v2v_metas = []
    if ngpu >= 2:
        p0_npy = str(v2v_dir / "v2v_0.npy")
        p1_npy = str(v2v_dir / "v2v_1.npy")
        procs = []
        for gi, s0, s1, onpy in [(0, 0, mid, p0_npy), (1, mid, total_f, p1_npy)]:
            mj = str(work_dir / f"v2v_meta_{gi}.json")
            v2v_metas.append(mj)
            env = dict(os.environ); env["CUDA_VISIBLE_DEVICES"] = str(gi)
            procs.append(subprocess.Popen([
                sys.executable, __file__, "--worker", "v2v", "--gpu-idx", str(gi),
                "--src-npy", str(src_npy), "--start-idx", str(s0), "--end-idx", str(s1),
                "--out-npy", onpy, "--meta-json", mj,
            ], env=env))
        for p in procs:
            assert p.wait() == 0, "V2V worker failed"
        v2v_raw = np.concatenate([np.load(p0_npy), np.load(p1_npy)], axis=0)
    else:
        onpy = str(v2v_dir / "v2v_0.npy")
        mj = str(work_dir / "v2v_meta_0.json")
        v2v_metas.append(mj)
        run_v2v_worker(0, str(src_npy), 0, total_f, onpy, mj)
        v2v_raw = np.load(onpy)

    v2v_smooth = [
        np.clip(
            np.round(
                0.15 * v2v_raw[max(0, i - 1)].astype(np.float32)
                + 0.70 * v2v_raw[i].astype(np.float32)
                + 0.15 * v2v_raw[min(total_f - 1, i + 1)].astype(np.float32)
            ),
            0, 255
        ).astype(np.uint8)
        for i in range(total_f)
    ]
    v2v_sec = round(time.time() - t_s3, 2)

    # Side-by-side comparison MP4 (Top: Original Tom & Jerry I2V | Bottom: AI Video Replica V2V, -c:a copy from T3!)
    cw, ch, bh = 768, 432, 28
    def mk_tile(rgb: np.ndarray, txt: str) -> np.ndarray:
        im = Image.fromarray(cv2.resize(rgb, (cw, ch), interpolation=cv2.INTER_LANCZOS4))
        tile = Image.new("RGB", (cw, ch + bh), (16, 18, 24))
        ImageDraw.Draw(tile).text((10, 6), txt, fill=(255, 224, 120))
        tile.paste(im, (0, bh))
        return np.asarray(tile, dtype=np.uint8)

    comp_frames = [
        np.concatenate([
            mk_tile(svd_timeline[i], f"1. Tom & Jerry Source AI Video (SDXL + SVD-XT + RAFT, f={i:03d}, t={i/24:.2f}s)"),
            mk_tile(v2v_smooth[i], f"2. AI Video Replica (Action-Locked Watercolor/Cel V2V + Original Audio Copy)"),
        ], axis=0)
        for i in range(total_f)
    ]
    t4_mp4 = out_dir / "tj_video_replica_compare.mp4"
    encode_mp4(comp_frames, t4_mp4, t3_mp4, fps=24, copy_audio=True)

    # 5-frame video replication QC sheet
    sample_idxs = [4, 36, 60, 108, 136]
    stw, sth, spad, shead = 320, 180, 10, 28
    vsheet = Image.new("RGB", (spad + 5 * (stw + spad), shead + 2 * (sth + shead + spad)), (16, 18, 24))
    vdraw = ImageDraw.Draw(vsheet)
    for ci, fi in enumerate(sample_idxs):
        vdraw.text((spad + ci * (stw + spad) + 4, 6), f"t={fi/24:.2f}s (f={fi:03d})", fill=(235, 240, 250))
    for ri, (lbl, seq) in enumerate([
        ("1. Tom & Jerry Source AI Video (SDXL -> SVD-XT + RAFT 24fps)", svd_timeline),
        ("2. AI Video Replica (Action-Locked Watercolor/Cel V2V + Audio Copy)", v2v_smooth),
    ]):
        y0 = shead + ri * (sth + shead + spad)
        vdraw.text((spad + 4, y0 + 4), lbl, fill=(255, 224, 120))
        for ci, fi in enumerate(sample_idxs):
            vsheet.paste(Image.fromarray(seq[fi]).resize((stw, sth), Image.LANCZOS), (spad + ci * (stw + spad), y0 + shead))
    t5_jpg = out_dir / "tj_video_replica_5frame_qc.jpg"
    vsheet.save(t5_jpg, quality=93)

    align_mad = float(np.mean([
        np.mean(np.abs(v2v_smooth[i].astype(np.float32) - svd_timeline[i].astype(np.float32)))
        for i in range(total_f)
    ]))
    temp_mad_src = float(np.mean([
        np.mean(np.abs(svd_timeline[i].astype(np.float32) - svd_timeline[i - 1].astype(np.float32)))
        for i in range(1, total_f)
    ]))
    temp_mad_rep = float(np.mean([
        np.mean(np.abs(v2v_smooth[i].astype(np.float32) - v2v_smooth[i - 1].astype(np.float32)))
        for i in range(1, total_f)
    ]))

    report: dict[str, Any] = {
        "platform": "kaggle_gpu_dual_t4",
        "cuda_device_count": ngpu,
        "cuda_devices": gpu_names,
        "torch_version": torch.__version__,
        "installed_deps": installed,
        "models_download_sec": dl_sec,
        "stage1_sdxl_8imgs_sec": sdxl_sec,
        "stage2_svd_xt_3scenes_sec": svd_sec,
        "stage2_raft_24fps_sec": raft_sec,
        "stage3_v2v_144f_replica_sec": v2v_sec,
        "total_elapsed_sec": round(time.time() - t_all, 2),
        "metrics": {
            "sdxl_count": len(SCENES),
            "sdxl_resolution": "1024x576",
            "video_frames": total_f,
            "video_fps": 24,
            "video_duration_sec": round(total_f / 24.0, 3),
            "source_temporal_mad": round(temp_mad_src, 3),
            "replica_temporal_mad": round(temp_mad_rep, 3),
            "replica_vs_source_alignment_mad": round(align_mad, 3),
            "audio_copied_losslessly": True,
        },
        "drive_uploads": {},
    }

    upload_plan = [
        ("DRIVE_TJ_SHEET_UPLOAD_URI", sheet_jpg, "image/jpeg"),
        ("DRIVE_TJ_ZIP_UPLOAD_URI", zip_path, "application/zip"),
        ("DRIVE_TJ_I2V_UPLOAD_URI", t3_mp4, "video/mp4"),
        ("DRIVE_TJ_COMPARE_UPLOAD_URI", t4_mp4, "video/mp4"),
        ("DRIVE_TJ_VQC_UPLOAD_URI", t5_jpg, "image/jpeg"),
    ]
    for env_key, fp, ctype in upload_plan:
        uri = os.environ.get(env_key, "").strip()
        if uri and fp.is_file():
            up = drive_put_file(uri, fp, ctype)
            report["drive_uploads"][fp.name] = up
            print(f"[Drive Upload] {fp.name} -> {up}", flush=True)

    rep_path = out_dir / "tj_gpu_report.json"
    rep_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    rep_uri = os.environ.get("DRIVE_TJ_REPORT_UPLOAD_URI", "").strip()
    if rep_uri:
        up = drive_put_file(rep_uri, rep_path, "application/json")
        print(f"[Drive Upload] {rep_path.name} -> {up}", flush=True)

    print(f"[ALL DONE] Total {report['total_elapsed_sec']}s", flush=True)


if __name__ == "__main__":
    main()
