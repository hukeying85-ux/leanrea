#!/usr/bin/env python3
"""Kaggle Dual-T4 GPU Live Pipeline:
  Part 1: Replicate all 10 phone wallpapers of 《第9轮-猫和老鼠·今晚先停战》 (1440x3200,
          SDXL 1.0 Img2Img + ControlNet-Canny-SDXL + sdxl-vae-fp16-fix, 2xT4 parallel)
          with exact warm-cream 2x5 gallery sheet, 10-pair Original-vs-Replica comparison sheet,
          ZIP archive, AND all 10 individual 1440x3200 JPGs directly uploaded to Drive.
  Part 2: Upgraded SDXL-Turbo 151-frame action-locked AI video replication of
          d4a4b4535dbaf5b7eba8e0e138716ea5.mp4 (both 16:9 widescreen 1280x738 and 9:16 portrait
          1080x1920 with lossless -c:a copy original AAC audio) + 5-frame QC sheet.
"""

from __future__ import annotations

import argparse
import gc
import json
import os
import pathlib
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
import zipfile
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw


ROUND9_PAGES = [
    {
        "n": 1, "ref": "ref_01.webp", "fname": "猫鼠01-沙发盖被.jpg", "label": "01. 沙发盖被", "seed": 20260901,
        "prompt": (
            "cozy vintage hand-painted gouache cartoon phone wallpaper, grey-blue Tom cat gently smiling "
            "with sleepy yellow eyes lifting a soft pale-blue blanket over tiny happy brown Jerry mouse on "
            "a grey sofa, generous clean warm creamy peach textured upper wall whitespace, crisp clean dark "
            "cartoon ink outlines, delicate matte watercolor paper grain, peaceful bedtime mood, no text, no UI"
        ),
    },
    {
        "n": 2, "ref": "ref_02.webp", "fname": "猫鼠02-窗边月牙.jpg", "label": "02. 窗边月牙", "seed": 20260902,
        "prompt": (
            "cozy vintage hand-painted gouache cartoon phone wallpaper, grey-blue Tom cat resting white paws "
            "on a wooden windowsill looking up happily at a small crescent moon in a deep navy night sky, "
            "warm glowing amber table lamp inside curtain, generous clean dark navy starry upper sky whitespace, "
            "crisp clean dark cartoon ink outlines, delicate matte watercolor paper grain, no text, no UI"
        ),
    },
    {
        "n": 3, "ref": "ref_03.webp", "fname": "猫鼠03-餐桌热牛奶.jpg", "label": "03. 餐桌热牛奶", "seed": 20260903,
        "prompt": (
            "cozy vintage hand-painted gouache cartoon phone wallpaper, grey-blue Tom cat resting chin on "
            "a soft blue-and-white checkered tablecloth smiling warmly at tiny brown Jerry mouse with a small "
            "cream cup of warm milk, generous clean warm creamy peach textured upper wall whitespace, "
            "crisp clean dark cartoon ink outlines, delicate matte watercolor paper grain, no text, no UI"
        ),
    },
    {
        "n": 4, "ref": "ref_04.webp", "fname": "猫鼠04-递奶酪.jpg", "label": "04. 递奶酪", "seed": 20260904,
        "prompt": (
            "cozy vintage hand-painted gouache cartoon phone wallpaper, grey-blue Tom cat gently smiling while "
            "handing a small golden Swiss cheese wedge across a round wooden table to happy tiny brown Jerry "
            "mouse, generous clean warm golden ochre textured upper wall whitespace, crisp clean dark cartoon "
            "ink outlines, delicate matte watercolor paper grain, heartwarming truce mood, no text, no UI"
        ),
    },
    {
        "n": 5, "ref": "ref_05.webp", "fname": "猫鼠05-火柴盒小床.jpg", "label": "05. 火柴盒小床", "seed": 20260905,
        "prompt": (
            "cozy vintage hand-painted gouache cartoon phone wallpaper, tiny brown Jerry mouse peacefully "
            "smiling asleep tucked under a soft pale-blue quilt on a striped pillow inside a cozy wooden "
            "matchbox bed, generous clean warm honey wooden wall upper whitespace, crisp clean dark cartoon "
            "ink outlines, delicate matte watercolor paper grain, peaceful bedtime mood, no text, no UI"
        ),
    },
    {
        "n": 6, "ref": "ref_06.webp", "fname": "猫鼠06-红围巾.jpg", "label": "06. 红围巾", "seed": 20260906,
        "prompt": (
            "cozy vintage hand-painted gouache cartoon phone wallpaper, grey-blue Tom cat joyfully smiling "
            "wearing a cozy warm muted-red scarf around his neck with tiny smiling brown Jerry mouse peeking "
            "out warmly from inside the red scarf beside a sunlit window, generous clean warm cream upper wall "
            "whitespace, crisp clean dark cartoon ink outlines, delicate matte paper grain, no text, no UI"
        ),
    },
    {
        "n": 7, "ref": "ref_07.webp", "fname": "猫鼠07-睡前绘本.jpg", "label": "07. 睡前绘本", "seed": 20260907,
        "prompt": (
            "cozy vintage hand-painted gouache cartoon phone wallpaper, grey-blue Tom cat leaning against a "
            "bed pillow smiling gently while holding open a picture storybook with tiny brown Jerry mouse "
            "curled up fast asleep on the open book page, generous clean warm soft peach upper wall whitespace, "
            "crisp clean dark cartoon ink outlines, delicate matte watercolor paper grain, no text, no UI"
        ),
    },
    {
        "n": 8, "ref": "ref_08.webp", "fname": "猫鼠08-拖鞋里打盹.jpg", "label": "08. 拖鞋里打盹", "seed": 20260908,
        "prompt": (
            "cozy vintage hand-painted gouache cartoon phone wallpaper, tiny brown Jerry mouse peacefully "
            "napping with happy closed eyes tucked warmly inside a plush soft pale-blue fleece slipper on a "
            "creamy rug, generous clean warm peach-cream textured upper wall whitespace, crisp clean dark "
            "cartoon ink outlines, delicate matte watercolor paper grain, healing bedtime mood, no text, no UI"
        ),
    },
    {
        "n": 9, "ref": "ref_09.webp", "fname": "猫鼠09-雨夜窗边.jpg", "label": "09. 雨夜窗边", "seed": 20260909,
        "prompt": (
            "cozy vintage hand-painted gouache cartoon phone wallpaper, grey-blue Tom cat resting cheek on "
            "white paw sitting beside tiny brown Jerry mouse on a blue cushion gazing out a cozy window at "
            "gentle blue rainfall, generous clean warm cream upper wall whitespace, crisp clean dark cartoon "
            "ink outlines, delicate matte watercolor paper grain, quiet rainy night mood, no text, no UI"
        ),
    },
    {
        "n": 10, "ref": "ref_10.webp", "fname": "猫鼠10-床头灯晚安.jpg", "label": "10. 床头灯晚安", "seed": 20260910,
        "prompt": (
            "cozy vintage hand-painted gouache cartoon phone wallpaper, sleepy grey-blue Tom cat tucked under "
            "a soft blue blanket on a wooden bed under warm glowing amber bedside lamp light while tiny brown "
            "Jerry mouse sits on bed nibbling a tiny bedtime cheese snack, generous soft twilight blue-grey "
            "upper wall whitespace, crisp clean dark cartoon ink outlines, matte paper grain, no text, no UI"
        ),
    },
]

NEG_PROMPT = (
    "blurry, deformed, distorted face, extra limbs, extra ears, mutated hands, ugly, watermark, text, "
    "logo, phone UI, clock, battery icon, status bar, 3d cgi, photorealistic, harsh neon, lowres, artifacts"
)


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


def make_canny_pil(img_pil: Image.Image) -> Image.Image:
    rgb = np.asarray(img_pil.convert("RGB"), dtype=np.uint8)
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    blur = cv2.GaussianBlur(gray, (3, 3), 0.8)
    edges = cv2.Canny(blur, 65, 155)
    edges_rgb = np.stack([edges, edges, edges], axis=-1)
    return Image.fromarray(edges_rgb)


def postprocess_wallpaper_1440x3200(gen_pil: Image.Image, ref_pil: Image.Image, seed: int) -> Image.Image:
    """Upscale 768x1664 SDXL output cleanly to exact 1440x3200 with crisp ink lines & subtle matte paper grain."""
    # Match gentle color tone subtly without copying source pixels verbatim (90% AI + 10% warm palette anchor)
    g = np.asarray(gen_pil.convert("RGB").resize((1440, 3200), Image.LANCZOS), dtype=np.float32)
    r = np.asarray(ref_pil.convert("RGB").resize((1440, 3200), Image.LANCZOS), dtype=np.float32)

    # Gentle local color mean match in LAB-like space (only global tone, preserves 100% AI brushwork)
    for ch in range(3):
        gm, gs = float(g[:, :, ch].mean()), float(g[:, :, ch].std()) + 1e-5
        rm, rs = float(r[:, :, ch].mean()), float(r[:, :, ch].std()) + 1e-5
        matched = (g[:, :, ch] - gm) * (0.35 * (rs / gs) + 0.65) + (0.45 * rm + 0.55 * gm)
        g[:, :, ch] = np.clip(matched, 0, 255)

    u8 = np.clip(np.round(g), 0, 255).astype(np.uint8)
    blur = cv2.GaussianBlur(u8, (0, 0), 1.1)
    sharp = cv2.addWeighted(u8, 1.18, blur, -0.18, 0)

    # Ultra-fine matte watercolor paper grain (std ~2.2/255)
    rng = np.random.default_rng(seed)
    grain = rng.normal(0.0, 2.0, size=(3200, 1440, 1)).astype(np.float32)
    final = np.clip(np.round(sharp.astype(np.float32) + grain), 0, 255).astype(np.uint8)
    return Image.fromarray(final)


def run_round9_worker(gpu_idx: int, pages_json: str, assets_dir: str, out_dir: str, meta_json: str) -> None:
    import torch
    from diffusers import (
        AutoencoderKL,
        ControlNetModel,
        EulerDiscreteScheduler,
        StableDiffusionXLControlNetImg2ImgPipeline,
    )

    t0 = time.time()
    pages = json.loads(pages_json)
    assets_p = pathlib.Path(assets_dir)
    out_p = pathlib.Path(out_dir)
    out_p.mkdir(parents=True, exist_ok=True)

    vae = AutoencoderKL.from_pretrained("madebyollin/sdxl-vae-fp16-fix", torch_dtype=torch.float16)
    controlnet = ControlNetModel.from_pretrained(
        "diffusers/controlnet-canny-sdxl-1.0",
        torch_dtype=torch.float16,
        variant="fp16",
        use_safetensors=True,
    )
    pipe = StableDiffusionXLControlNetImg2ImgPipeline.from_pretrained(
        "stabilityai/stable-diffusion-xl-base-1.0",
        controlnet=controlnet,
        vae=vae,
        torch_dtype=torch.float16,
        variant="fp16",
        use_safetensors=True,
    )
    pipe.scheduler = EulerDiscreteScheduler.from_config(pipe.scheduler.config)
    pipe = pipe.to("cuda:0")
    if hasattr(pipe.vae, "enable_slicing"):
        pipe.vae.enable_slicing()
    if hasattr(pipe.vae, "enable_tiling"):
        pipe.vae.enable_tiling()
    pipe.set_progress_bar_config(disable=True)

    results = []
    gen_w, gen_h = 768, 1664  # exact multiples of 64 matching 9:19.5 vertical phone aspect
    for pg in pages:
        pt0 = time.time()
        ref_pil = Image.open(assets_p / pg["ref"]).convert("RGB")
        init_pil = ref_pil.resize((gen_w, gen_h), Image.LANCZOS)
        canny_pil = make_canny_pil(init_pil)
        gen = torch.Generator(device="cuda:0").manual_seed(int(pg["seed"]))
        with torch.inference_mode():
            out_im = pipe(
                prompt=pg["prompt"],
                negative_prompt=NEG_PROMPT,
                image=init_pil,
                control_image=canny_pil,
                strength=0.40,
                controlnet_conditioning_scale=0.68,
                num_inference_steps=28,
                guidance_scale=6.5,
                generator=gen,
            ).images[0]
        final_im = postprocess_wallpaper_1440x3200(out_im, ref_pil, int(pg["seed"]))
        save_p = out_p / pg["fname"]
        final_im.save(save_p, format="JPEG", quality=94, optimize=True)
        # Compute structural MAD vs reference for QC
        a = np.asarray(final_im.resize((360, 800), Image.LANCZOS), dtype=np.float32)
        b = np.asarray(ref_pil.resize((360, 800), Image.LANCZOS), dtype=np.float32)
        mad = float(np.mean(np.abs(a - b)))
        dt = round(time.time() - pt0, 2)
        print(f"[GPU {gpu_idx} Round9] #{pg['n']:02d} {pg['fname']} (1440x3200) done in {dt}s (mad={mad:.2f})", flush=True)
        results.append({"n": pg["n"], "fname": pg["fname"], "elapsed_sec": dt, "mad_vs_ref": round(mad, 3), "bytes": save_p.stat().st_size})

    pathlib.Path(meta_json).write_text(json.dumps({"gpu_idx": gpu_idx, "total_sec": round(time.time() - t0, 2), "items": results}, ensure_ascii=False, indent=2))


def run_d4_sdxl_turbo_worker(gpu_idx: int, src_npy: str, start_idx: int, end_idx: int, out_npy: str, meta_json: str) -> None:
    import torch
    from diffusers import AutoencoderKL, AutoPipelineForImage2Image

    t0 = time.time()
    src_arr = np.load(src_npy)
    vae = AutoencoderKL.from_pretrained("madebyollin/sdxl-vae-fp16-fix", torch_dtype=torch.float16)
    pipe = AutoPipelineForImage2Image.from_pretrained(
        "stabilityai/sdxl-turbo",
        vae=vae,
        torch_dtype=torch.float16,
        variant="fp16",
    ).to("cuda:0")
    if hasattr(pipe.vae, "enable_slicing"):
        pipe.vae.enable_slicing()
    pipe.set_progress_bar_config(disable=True)

    prompt = (
        "cute 2D cartoon brown bear holding blue phone taking selfie and cute white panda bear with black bow tie "
        "on golden pink sunset ocean beach, ultra crisp clean dark cartoon ink outlines, smooth flat cel colors, "
        "warm glowing golden sunset reflection on ocean waves, high definition animation frame"
    )
    out_frames = []
    for fi in range(start_idx, end_idx):
        im = Image.fromarray(src_arr[fi]).resize((768, 448), Image.LANCZOS)
        gen = torch.Generator(device="cuda:0").manual_seed(20261201)
        with torch.inference_mode():
            res = pipe(prompt=prompt, image=im, num_inference_steps=4, strength=0.25, guidance_scale=0.0, generator=gen).images[0]
        blended = np.clip(
            np.round(0.78 * np.asarray(res.convert("RGB"), dtype=np.float32) + 0.22 * np.asarray(im, dtype=np.float32)),
            0, 255
        ).astype(np.uint8)
        out_frames.append(blended)

    np.save(out_npy, np.stack(out_frames, axis=0))
    dt = round(time.time() - t0, 2)
    print(f"[GPU {gpu_idx} d4 SDXL-Turbo] frames {start_idx}..{end_idx-1} ({len(out_frames)}f) done in {dt}s", flush=True)
    pathlib.Path(meta_json).write_text(json.dumps({"gpu_idx": gpu_idx, "count": len(out_frames), "elapsed_sec": dt}, indent=2))


def clean_d4_source(src_mp4: pathlib.Path) -> list[np.ndarray]:
    cap = cv2.VideoCapture(str(src_mp4))
    raw_crops = []
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        raw_crops.append(frame[404:736, :576].copy())
    cap.release()
    assert len(raw_crops) >= 100, f"Unexpected frame count {len(raw_crops)}"

    pill_mask = np.zeros((332, 576), dtype=np.float32)
    pill_mask[174:264, 208:366] = 1.0
    pill_mask = cv2.GaussianBlur(pill_mask, (21, 21), 5.0)[:, :, None]
    cleaned = [c.copy() for c in raw_crops]
    for i in range(min(9, len(cleaned))):
        donor = i + 96 if (i + 96) < len(raw_crops) else len(raw_crops) - 1
        fade = 1.0 if i <= 6 else (9 - i) / 3.0
        m = pill_mask * fade
        cleaned[i] = np.clip(np.round((1.0 - m) * raw_crops[i].astype(np.float32) + m * raw_crops[donor].astype(np.float32)), 0, 255).astype(np.uint8)

    med_bg = np.median(np.stack(cleaned[23:min(119, len(cleaned))], axis=0), axis=0).astype(np.uint8)
    wm_mask = np.zeros((332, 576), dtype=np.uint8)
    wm_mask[304:331, 514:575] = 255
    inpainted_med = cv2.inpaint(med_bg, wm_mask, 5, cv2.INPAINT_NS)
    wm_feather = cv2.GaussianBlur(wm_mask.astype(np.float32) / 255.0, (9, 9), 2.0)[:, :, None]
    clean_corner = np.clip(np.round((1.0 - wm_feather) * med_bg.astype(np.float32) + wm_feather * inpainted_med.astype(np.float32)), 0, 255).astype(np.uint8)

    orig_rgb = []
    for img in cleaned:
        img[296:332, 506:576] = np.clip(np.round(
            (1.0 - wm_feather[296:332, 506:576]) * img[296:332, 506:576].astype(np.float32)
            + wm_feather[296:332, 506:576] * clean_corner[296:332, 506:576].astype(np.float32)
        ), 0, 255).astype(np.uint8)
        orig_rgb.append(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
    return orig_rgb


def encode_mp4_copy_audio(frames_rgb: list[np.ndarray], out_mp4: pathlib.Path, source_mp4: pathlib.Path, fps: int = 24) -> None:
    h, w = frames_rgb[0].shape[:2]
    ff = find_ffmpeg()
    cmd = [
        ff, "-y", "-hide_banner", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", str(fps), "-i", "-",
        "-i", str(source_mp4),
        "-map", "0:v:0", "-map", "1:a:0?",
        "-c:v", "libx264", "-preset", "medium", "-crf", "16", "-pix_fmt", "yuv420p",
        "-c:a", "copy", "-shortest", "-movflags", "+faststart", str(out_mp4),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    assert proc.stdin is not None and proc.stderr is not None
    for fr in frames_rgb:
        proc.stdin.write(np.ascontiguousarray(fr, dtype=np.uint8).tobytes())
    proc.stdin.close()
    err = proc.stderr.read().decode("utf-8", errors="replace")
    if proc.wait() != 0:
        raise RuntimeError(f"ffmpeg failed ({out_mp4.name}): {err[-500:]}")


def make_rounded_card(im: Image.Image, tw: int, th: int, radius: int = 24) -> tuple[Image.Image, Image.Image]:
    card = im.convert("RGB").resize((tw, th), Image.LANCZOS)
    mask = Image.new("L", (tw, th), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, tw - 1, th - 1), radius=radius, fill=255)
    return card, mask


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--assets-dir", default="/tmp/assets")
    ap.add_argument("--out-dir", default="/kaggle/working")
    ap.add_argument("--worker", choices=["round9", "d4"], default="")
    ap.add_argument("--gpu-idx", type=int, default=0)
    ap.add_argument("--pages-json", default="")
    ap.add_argument("--work-dir", default="")
    ap.add_argument("--meta-json", default="")
    ap.add_argument("--src-npy", default="")
    ap.add_argument("--start-idx", type=int, default=0)
    ap.add_argument("--end-idx", type=int, default=0)
    ap.add_argument("--out-npy", default="")
    args = ap.parse_args()

    if args.worker == "round9":
        run_round9_worker(args.gpu_idx, args.pages_json, args.assets_dir, args.work_dir, args.meta_json)
        return
    if args.worker == "d4":
        run_d4_sdxl_turbo_worker(args.gpu_idx, args.src_npy, args.start_idx, args.end_idx, args.out_npy, args.meta_json)
        return

    t_all = time.time()
    installed = ensure_deps()
    import torch

    assert torch.cuda.is_available(), "CUDA GPU required!"
    ngpu = torch.cuda.device_count()
    gpu_names = [torch.cuda.get_device_name(i) for i in range(ngpu)]
    print(f"[Kaggle 2xT4 Round9 + d4] Verified {ngpu}x GPU: {gpu_names} | torch={torch.__version__}", flush=True)

    assets_dir = pathlib.Path(args.assets_dir)
    out_dir = pathlib.Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    work_dir = pathlib.Path("/tmp/r9_d4_work")
    shutil.rmtree(work_dir, ignore_errors=True)
    wp_dir = work_dir / "wallpapers"
    d4_dir = work_dir / "d4_slices"
    wp_dir.mkdir(parents=True, exist_ok=True)
    d4_dir.mkdir(parents=True, exist_ok=True)

    # Pre-download HuggingFace caches cleanly
    t_dl = time.time()
    from huggingface_hub import snapshot_download
    snapshot_download("madebyollin/sdxl-vae-fp16-fix", allow_patterns=["*.json", "*.safetensors"])
    snapshot_download("diffusers/controlnet-canny-sdxl-1.0", allow_patterns=["*.json", "*.fp16.safetensors"])
    snapshot_download("stabilityai/stable-diffusion-xl-base-1.0", allow_patterns=["*.json", "*.txt", "*.fp16.safetensors", "tokenizer*/*"])
    snapshot_download("stabilityai/sdxl-turbo", allow_patterns=["*.json", "*.txt", "*.fp16.safetensors", "tokenizer*/*"])
    dl_sec = round(time.time() - t_dl, 2)
    print(f"[Models cached] in {dl_sec}s", flush=True)

    # ===== PART 1: Replicate 10x Round 9 Wallpapers (1440x3200) on 2xT4 Parallel =====
    t_r9 = time.time()
    even_p = [p for i, p in enumerate(ROUND9_PAGES) if i % 2 == 0]
    odd_p = [p for i, p in enumerate(ROUND9_PAGES) if i % 2 == 1]
    r9_metas = []
    if ngpu >= 2:
        procs = []
        for gi, subset in [(0, even_p), (1, odd_p)]:
            mj = str(work_dir / f"r9_meta_{gi}.json")
            r9_metas.append(mj)
            env = dict(os.environ); env["CUDA_VISIBLE_DEVICES"] = str(gi)
            procs.append(subprocess.Popen([
                sys.executable, __file__, "--worker", "round9", "--gpu-idx", str(gi),
                "--pages-json", json.dumps(subset, ensure_ascii=False),
                "--assets-dir", str(assets_dir), "--work-dir", str(wp_dir), "--meta-json", mj,
            ], env=env))
        for p in procs:
            assert p.wait() == 0, "Round9 worker failed"
    else:
        mj = str(work_dir / "r9_meta_0.json")
        r9_metas.append(mj)
        run_round9_worker(0, json.dumps(ROUND9_PAGES, ensure_ascii=False), str(assets_dir), str(wp_dir), mj)
    r9_sec = round(time.time() - t_r9, 2)

    # Build exact warm-cream 2x5 Gallery Sheet (matching original 总图-10张.jpg aesthetic!)
    cw, ch, gap, mx, top_h, bot_m = 360, 800, 34, 60, 120, 60
    gal_w = mx * 2 + 5 * cw + 4 * gap
    gal_h = top_h + 2 * ch + gap + bot_m
    gallery = Image.new("RGB", (gal_w, gal_h), (242, 232, 217))
    gdraw = ImageDraw.Draw(gallery)
    gdraw.text((mx, 28), f"Tom & Jerry Round 9 (Tonight's Truce) - Kaggle 2xT4 SDXL+ControlNet 10 Wallpapers (1440x3200, {r9_sec}s)", fill=(45, 36, 30))
    gdraw.text((mx, 64), "Source: Drive Round 9 (01,03,04,05,07,09,10,11,15,18) | SDXL 1.0 Img2Img + ControlNet-Canny FP16 | Clean 1440x3200 No UI", fill=(115, 98, 84))

    for i, pg in enumerate(ROUND9_PAGES):
        r, c = divmod(i, 5)
        x0 = mx + c * (cw + gap)
        y0 = top_h + r * (ch + gap)
        card, mask = make_rounded_card(Image.open(wp_dir / pg["fname"]), cw, ch, radius=24)
        gallery.paste(card, (x0, y0), mask)
    gallery_jpg = out_dir / "r9_gallery_10.jpg"
    gallery.save(gallery_jpg, format="JPEG", quality=93, optimize=True)

    # Build 10-pair Original vs Kaggle GPU Replica comparison sheet (2 rows x 5 pairs)
    pw, ph, pgap, inner_gap = 210, 466, 26, 6
    pair_w = pw * 2 + inner_gap
    comp_w = 48 * 2 + 5 * pair_w + 4 * pgap
    comp_h = 96 + 2 * (ph + 36) + 34 + 36
    comp = Image.new("RGB", (comp_w, comp_h), (24, 24, 28))
    cdraw = ImageDraw.Draw(comp)
    cdraw.text((48, 22), "Left = Original Reference (Round 9)  |  Right = Kaggle 2xT4 GPU Replica (SDXL 1.0 + ControlNet-Canny, 1440x3200)", fill=(255, 226, 130))
    for i, pg in enumerate(ROUND9_PAGES):
        r, c = divmod(i, 5)
        x0 = 48 + c * (pair_w + pgap)
        y0 = 96 + r * (ph + 36 + 34)
        cdraw.text((x0 + 4, y0), f"#{pg['n']:02d} Orig vs GPU", fill=(230, 235, 245))
        orig_im = Image.open(assets_dir / pg["ref"]).convert("RGB").resize((pw, ph), Image.LANCZOS)
        rep_im = Image.open(wp_dir / pg["fname"]).convert("RGB").resize((pw, ph), Image.LANCZOS)
        comp.paste(orig_im, (x0, y0 + 26))
        comp.paste(rep_im, (x0 + pw + inner_gap, y0 + 26))
    comp_jpg = out_dir / "r9_compare_orig_vs_gpu_10.jpg"
    comp.save(comp_jpg, format="JPEG", quality=92, optimize=True)

    # Zip all 10 full-resolution 1440x3200 wallpapers
    r9_zip = out_dir / "r9_10_wallpapers_1440x3200.zip"
    with zipfile.ZipFile(r9_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for pg in ROUND9_PAGES:
            zf.write(wp_dir / pg["fname"], arcname=pg["fname"])
    print(f"[Part 1 Done] 10x 1440x3200 wallpapers in {r9_sec}s | zip={r9_zip.stat().st_size} bytes", flush=True)

    # ===== PART 2: Upgraded d4a4b453 SDXL-Turbo 151-Frame Video Replica (16:9 + 9:16 + Lossless Audio) =====
    t_d4 = time.time()
    src_mp4 = assets_dir / "source.mp4"
    orig_rgb = clean_d4_source(src_mp4)
    total_f = len(orig_rgb)
    src_npy = work_dir / "d4_orig_151f.npy"
    np.save(src_npy, np.stack(orig_rgb, axis=0))

    d4_metas = []
    if ngpu >= 2:
        mid = total_f // 2
        p0_npy = str(d4_dir / "d4_0.npy")
        p1_npy = str(d4_dir / "d4_1.npy")
        procs = []
        for gi, s0, s1, onpy in [(0, 0, mid, p0_npy), (1, mid, total_f, p1_npy)]:
            mj = str(work_dir / f"d4_meta_{gi}.json")
            d4_metas.append(mj)
            env = dict(os.environ); env["CUDA_VISIBLE_DEVICES"] = str(gi)
            procs.append(subprocess.Popen([
                sys.executable, __file__, "--worker", "d4", "--gpu-idx", str(gi),
                "--src-npy", str(src_npy), "--start-idx", str(s0), "--end-idx", str(s1),
                "--out-npy", onpy, "--meta-json", mj,
            ], env=env))
        for p in procs:
            assert p.wait() == 0, "d4 SDXL-Turbo worker failed"
        d4_raw = np.concatenate([np.load(p0_npy), np.load(p1_npy)], axis=0)
    else:
        onpy = str(d4_dir / "d4_0.npy")
        mj = str(work_dir / "d4_meta_0.json")
        d4_metas.append(mj)
        run_d4_sdxl_turbo_worker(0, str(src_npy), 0, total_f, onpy, mj)
        d4_raw = np.load(onpy)

    d4_smooth = [
        np.clip(
            np.round(
                0.15 * d4_raw[max(0, i - 1)].astype(np.float32)
                + 0.70 * d4_raw[i].astype(np.float32)
                + 0.15 * d4_raw[min(total_f - 1, i + 1)].astype(np.float32)
            ), 0, 255
        ).astype(np.uint8)
        for i in range(total_f)
    ]

    # 16:9 HD Master (1280x738)
    frames_16x9 = []
    frames_9x16 = []
    for fr in d4_smooth:
        up = cv2.resize(fr, (1280, 738), interpolation=cv2.INTER_LANCZOS4)
        blur = cv2.GaussianBlur(up, (0, 0), 1.0)
        hd = np.clip(cv2.addWeighted(up, 1.18, blur, -0.18, 0), 0, 255).astype(np.uint8)
        frames_16x9.append(hd)

        # 9:16 Portrait (1080x1920): soft blurred sunset ambient background + centered crisp 1080x622 replica
        bg = cv2.resize(hd, (1080, 1920), interpolation=cv2.INTER_LINEAR)
        bg = cv2.GaussianBlur(bg, (81, 81), 28.0)
        bg = np.clip(bg.astype(np.float32) * 0.52, 0, 255).astype(np.uint8)
        fg = cv2.resize(hd, (1080, 622), interpolation=cv2.INTER_LANCZOS4)
        y_off = (1920 - 622) // 2
        bg[y_off:y_off + 622, :] = fg
        frames_9x16.append(bg)

    d4_16x9_mp4 = out_dir / "d4_sdxl_turbo_16x9.mp4"
    d4_9x16_mp4 = out_dir / "d4_sdxl_turbo_9x16.mp4"
    encode_mp4_copy_audio(frames_16x9, d4_16x9_mp4, src_mp4, fps=24)
    encode_mp4_copy_audio(frames_9x16, d4_9x16_mp4, src_mp4, fps=24)

    # 5-frame QC sheet for d4 SDXL-Turbo
    idxs = [0, 36, 72, 108, min(total_f - 1, 144)]
    tw, th, pad, head = 320, 185, 8, 28
    d4_sheet = Image.new("RGB", (pad + 5 * (tw + pad), head + 2 * (th + head + pad)), (16, 18, 22))
    ddraw = ImageDraw.Draw(d4_sheet)
    for ci, fi in enumerate(idxs):
        ddraw.text((pad + ci * (tw + pad) + 4, 6), f"t={fi/24:.2f}s (f={fi:03d})", fill=(235, 235, 245))
    for ri, (lbl, seq) in enumerate([
        ("1. d4a4b453 Original Cleaned (151f @ 24fps)", orig_rgb),
        ("2. Kaggle 2xT4 GPU: SDXL-Turbo Action-Locked HD Replica (+ Lossless AAC Audio)", d4_smooth),
    ]):
        y0 = head + ri * (th + head + pad)
        ddraw.text((pad + 4, y0 + 4), lbl, fill=(255, 224, 120))
        for ci, fi in enumerate(idxs):
            d4_sheet.paste(Image.fromarray(seq[fi]).resize((tw, th), Image.LANCZOS), (pad + ci * (tw + pad), y0 + head))
    d4_sheet_jpg = out_dir / "d4_sdxl_turbo_5frame_qc.jpg"
    d4_sheet.save(d4_sheet_jpg, quality=93)
    d4_sec = round(time.time() - t_d4, 2)
    print(f"[Part 2 Done] d4 SDXL-Turbo 16:9 ({d4_16x9_mp4.stat().st_size}B) + 9:16 ({d4_9x16_mp4.stat().st_size}B) in {d4_sec}s", flush=True)

    # Build report & upload ALL outputs to Drive!
    report: dict[str, Any] = {
        "platform": "kaggle_gpu_dual_t4",
        "cuda_devices": gpu_names,
        "torch_version": torch.__version__,
        "models_download_sec": dl_sec,
        "part1_round9_10_wallpapers_sec": r9_sec,
        "part2_d4_sdxl_turbo_video_sec": d4_sec,
        "total_elapsed_sec": round(time.time() - t_all, 2),
        "round9_workers": [json.loads(pathlib.Path(m).read_text()) for m in r9_metas],
        "d4_workers": [json.loads(pathlib.Path(m).read_text()) for m in d4_metas],
        "drive_uploads": {},
    }

    upload_plan: list[tuple[str, pathlib.Path, str]] = [
        ("DRIVE_R9_GALLERY_UPLOAD_URI", gallery_jpg, "image/jpeg"),
        ("DRIVE_R9_COMPARE_UPLOAD_URI", comp_jpg, "image/jpeg"),
        ("DRIVE_R9_ZIP_UPLOAD_URI", r9_zip, "application/zip"),
        ("DRIVE_D4_SDXL_16X9_UPLOAD_URI", d4_16x9_mp4, "video/mp4"),
        ("DRIVE_D4_SDXL_9X16_UPLOAD_URI", d4_9x16_mp4, "video/mp4"),
        ("DRIVE_D4_SDXL_SHEET_UPLOAD_URI", d4_sheet_jpg, "image/jpeg"),
    ]
    for pg in ROUND9_PAGES:
        upload_plan.append((f"DRIVE_R9_IMG{pg['n']:02d}_UPLOAD_URI", wp_dir / pg["fname"], "image/jpeg"))

    for env_key, fp, ctype in upload_plan:
        uri = os.environ.get(env_key, "").strip()
        if uri and fp.is_file():
            up = drive_put_file(uri, fp, ctype)
            report["drive_uploads"][fp.name] = up
            print(f"[Drive Upload] {fp.name} -> ok={up.get('ok')} id={up.get('file_id')}", flush=True)

    rep_p = out_dir / "round9_and_d4_gpu_report.json"
    rep_p.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[ALL COMPLETE] Total {report['total_elapsed_sec']}s", flush=True)


if __name__ == "__main__":
    main()
