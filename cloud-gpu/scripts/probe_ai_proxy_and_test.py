#!/usr/bin/env python3
"""Zero-GPU-Cost Exact Catalog & Live Test of Kaggle $10/day AI Model Proxy.

Verified proxy topology (Kaggle Benchmarks Model Proxy):
  - GET  $MODEL_PROXY_URL                              -> Authorized model list JSON
  - POST $MODEL_PROXY_URL/openapi/v1/chat/completions  -> OpenAI-compatible multimodal chat
  - POST $MODEL_PROXY_URL/openapi/v1/images/generations -> Probe image generation support
  - POST $MODEL_PROXY_URL/openapi/v1/videos/generations -> Probe video generation support
  - `kaggle benchmarks quota`                           -> Exact remaining USD balance
  - `kaggle benchmarks tasks models`                    -> Platform model catalog

Live tests executed against the user's real Round 9 wallpaper (ref_01.jpg) and
d4a4b453 video (source.mp4 keyframes) at 0.00 Kaggle GPU seconds!
"""

from __future__ import annotations

import base64
import json
import os
import pathlib
import subprocess
import sys
import time
import urllib.error
import urllib.request
from typing import Any


def run_cli(cmd: list[str], timeout: int = 30) -> dict[str, Any]:
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return {"rc": r.returncode, "stdout": r.stdout.strip()[:4000], "stderr": r.stderr.strip()[:1000]}
    except Exception as e:
        return {"rc": -1, "error": f"{type(e).__name__}: {e}"}


def http_json(url: str, headers: dict[str, str], payload: dict[str, Any] | None = None, method: str = "GET", timeout: int = 90) -> dict[str, Any]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            try:
                parsed = json.loads(raw)
            except Exception:
                parsed = raw[:2000]
            return {"ok": True, "status": resp.status, "sec": round(time.time() - t0, 2), "body": parsed}
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", errors="replace")
        return {"ok": False, "status": e.code, "sec": round(time.time() - t0, 2), "error": raw[:1200]}
    except Exception as e:
        return {"ok": False, "status": 0, "sec": round(time.time() - t0, 2), "error": f"{type(e).__name__}: {e}"}


def drive_put_file(uri: str, file_path: pathlib.Path, content_type: str) -> dict[str, Any]:
    total = file_path.stat().st_size
    chunk_size = 8 * 1024 * 1024
    offset = 0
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
                    last_body = resp.read().decode("utf-8", errors="replace")
            except urllib.error.HTTPError as e:
                if e.code != 308:
                    return {"ok": False, "http_code": e.code, "error": e.read().decode("utf-8", errors="replace")[:300]}
            offset += len(data)
            if total == 0:
                break
    meta = json.loads(last_body) if last_body.strip().startswith("{") else {}
    return {"ok": True, "bytes": total, "file_id": meta.get("id"), "name": meta.get("name")}


def main() -> None:
    run_dir = pathlib.Path(os.environ.get("LOCAL_RUN_DIR", "/tmp"))
    proxy_url = os.environ.get("MODEL_PROXY_URL", "").strip().rstrip("/")
    proxy_key = os.environ.get("MODEL_PROXY_API_KEY", "").strip()
    auth_hdr = {"Authorization": f"Bearer {proxy_key}", "Content-Type": "application/json"}

    report: dict[str, Any] = {
        "proxy_url_host_path": proxy_url.replace("https://", "") if proxy_url else "",
        "quota_before": run_cli(["kaggle", "benchmarks", "quota"]),
        "platform_models_cli": run_cli(["kaggle", "benchmarks", "tasks", "models"]),
        "proxy_models_raw": {},
        "authorized_models": [],
        "image_gen_models": [],
        "video_gen_models": [],
        "endpoint_probes": {},
        "live_test_round9_image": {},
        "live_test_d4_video_keyframes": {},
        "drive_uploads": {},
        "quota_after": {},
    }

    if not proxy_url or not proxy_key:
        report["error"] = "Missing MODEL_PROXY_URL or MODEL_PROXY_API_KEY"
        (run_dir / "ai_proxy_probe.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
        return

    # 1. Exact authorized models from GET $MODEL_PROXY_URL and GET $MODEL_PROXY_URL/openapi/v1/models
    all_models: list[str] = []
    for label, url in [
        ("root", proxy_url),
        ("openapi_v1_models", f"{proxy_url}/openapi/v1/models"),
        ("openapi_models", f"{proxy_url}/openapi/models"),
    ]:
        res = http_json(url, {"Authorization": f"Bearer {proxy_key}"}, timeout=30)
        if res["ok"] and isinstance(res["body"], dict):
            items = res["body"].get("data") or res["body"].get("models") or []
            ids = [it.get("id") or it.get("name") or str(it) for it in items if isinstance(it, dict)]
            report["proxy_models_raw"][label] = {"ok": True, "count": len(ids), "models": ids}
            for m in ids:
                if m not in all_models:
                    all_models.append(m)
        else:
            report["proxy_models_raw"][label] = {"ok": res["ok"], "status": res["status"], "error": str(res.get("error", res.get("body", "")))[:300]}

    report["authorized_models"] = all_models
    for m in all_models:
        ml = m.lower()
        if any(k in ml for k in ("image", "imagen", "dall", "flux", "banana", "sdxl", "recraft", "ideogram")):
            report["image_gen_models"].append(m)
        if any(k in ml for k in ("veo", "video", "sora", "kling", "runway", "luma", "hailuo", "seedance")):
            report["video_gen_models"].append(m)

    # 2. Probe OpenAI-compatible image/video endpoints under /openapi/v1/... and /google/...
    for label, url, payload in [
        ("openapi_images_gen_imagen", f"{proxy_url}/openapi/v1/images/generations", {"model": "google/imagen-3.0-generate-002", "prompt": "cartoon cat", "n": 1}),
        ("openapi_images_gen_gpt", f"{proxy_url}/openapi/v1/images/generations", {"model": "openai/gpt-image-1", "prompt": "cartoon cat", "n": 1}),
        ("openapi_videos_gen_veo", f"{proxy_url}/openapi/v1/videos/generations", {"model": "google/veo-2.0-generate-001", "prompt": "cartoon bear"}),
    ]:
        res = http_json(url, auth_hdr, payload=payload, method="POST", timeout=30)
        report["endpoint_probes"][label] = {
            "ok": res["ok"], "status": res["status"], "sec": res["sec"],
            "preview": str(res.get("body") if res["ok"] else res.get("error", ""))[:300],
        }

    # Test if ANY discovered image model or gemini image slug works via /openapi/v1/chat/completions or /google
    for cand in list(dict.fromkeys(report["image_gen_models"] + ["google/gemini-2.5-flash-image", "google/gemini-2.5-flash-image-preview", "google/gemini-3-pro-image-preview"]))[:4]:
        res = http_json(
            f"{proxy_url}/openapi/v1/chat/completions",
            auth_hdr,
            payload={"model": cand, "messages": [{"role": "user", "content": "Generate a small 1:1 pastel cartoon cat image."}], "max_tokens": 256},
            method="POST",
            timeout=45,
        )
        report["endpoint_probes"][f"chat_img_cand:{cand}"] = {
            "ok": res["ok"], "status": res["status"], "sec": res["sec"],
            "preview": str(res.get("body") if res["ok"] else res.get("error", ""))[:350],
        }

    # Pick the best available multimodal vision model from authorized_models!
    vision_model = ""
    for pref in ("gemini-3", "gemini-2.5-pro", "gemini-2.5-flash", "gemini", "gpt-5", "gpt-4o", "claude"):
        for m in all_models:
            if pref in m.lower() and "lite" not in m.lower():
                vision_model = m
                break
        if vision_model:
            break
    if not vision_model and all_models:
        vision_model = all_models[0]
    report["selected_vision_model"] = vision_model

    # Load user's actual files from PRIVATE_INPUTS_DIR
    priv_dir = pathlib.Path(os.environ.get("PRIVATE_INPUTS_DIR", "/tmp/private-inputs"))
    ref_jpg = priv_dir / "ref_01.jpg"
    src_mp4 = priv_dir / "source.mp4"

    # 3. LIVE TEST 1 — Round 9 Wallpaper Image (ref_01.jpg) on $10 AI Model Proxy
    if vision_model and ref_jpg.is_file():
        ref_b64 = base64.b64encode(ref_jpg.read_bytes()).decode("ascii")
        prompt_r9 = (
            "You are testing Kaggle's $10/day AI Model Proxy for image-replication workflows. "
            "Analyze this reference phone wallpaper (Tom & Jerry Round 9 scene 01) and return STRICT JSON with:\n"
            "1. 'can_output_images_directly': boolean (whether your endpoint can emit raster pixels directly or only text/JSON/SVG).\n"
            "2. 'exact_scene_breakdown': concise description of subjects, poses, blanket/props, background color hexes, lighting, and vertical framing.\n"
            "3. 'controlnet_sdxl_prompt': English high-precision prompt to replicate this scene cleanly at 1440x3200 with zero UI text.\n"
            "4. 'negative_prompt': concise English negative prompt.\n"
            "5. 'recommended_role_for_10usd_quota': 1-sentence verdict on how this $10 AI quota best helps image replication."
        )
        res = http_json(
            f"{proxy_url}/openapi/v1/chat/completions",
            auth_hdr,
            payload={
                "model": vision_model,
                "messages": [{
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt_r9},
                        {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{ref_b64}"}},
                    ],
                }],
                "max_tokens": 1200,
                "temperature": 0.2,
            },
            method="POST",
            timeout=90,
        )
        t1: dict[str, Any] = {"model": vision_model, "ok": res["ok"], "status": res["status"], "sec": res["sec"]}
        if res["ok"] and isinstance(res["body"], dict):
            choices = res["body"].get("choices") or []
            t1["reply"] = choices[0]["message"].get("content", "")[:2500] if choices else ""
            t1["usage"] = res["body"].get("usage")
        else:
            t1["error"] = str(res.get("error", ""))[:400]
        report["live_test_round9_image"] = t1

    # 4. LIVE TEST 2 — d4a4b4535dbaf5b7eba8e0e138716ea5.mp4 Video Keyframes (6 frames) on $10 AI Model Proxy
    if vision_model and src_mp4.is_file():
        kf_dir = run_dir / "kf"
        kf_dir.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            ["ffmpeg", "-y", "-i", str(src_mp4), "-vf", "fps=1,scale=320:-2", "-q:v", "4", str(kf_dir / "kf_%02d.jpg")],
            capture_output=True, text=True, timeout=30,
        )
        kf_files = sorted(kf_dir.glob("kf_*.jpg"))[:6]
        content_parts: list[dict[str, Any]] = [{
            "type": "text",
            "text": (
                "You are analyzing 6 sequential keyframes (1 fps, 0s..5s) from the user's 6.3-second 9:16 vertical cartoon video "
                "d4a4b4535dbaf5b7eba8e0e138716ea5.mp4. The user wants a HIGH-QUALITY video replication on Kaggle TPU v5e-8 "
                "(no blurry 4-step turbo smudges, crisp cartoon lineart & expressive eyes/mouths, faithful character actions & background). "
                "Return STRICT JSON with:\n"
                "1. 'characters_and_style': exact visual lock of the characters (species, colors, outlines, facial expressions, accessories) and art style.\n"
                "2. 'timeline_actions': array of {sec, action, pose_change, camera_or_bg} for each keyframe.\n"
                "3. 'exact_positive_prompt_per_shot': concise clean English SDXL/ControlNet-Lineart prompt preserving crisp 2D cartoon ink lines & flat cel shading.\n"
                "4. 'why_sdxl_turbo_failed_and_tpu_fix': 2 crisp technical bullets explaining why 4-step turbo img2img smudged cartoon faces and exact denoise/steps/ControlNet-Canny-or-Lineart/optical-flow settings for crisp TPU v5e-8 replication."
            ),
        }]
        for kf in kf_files:
            b64 = base64.b64encode(kf.read_bytes()).decode("ascii")
            content_parts.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}})
        res2 = http_json(
            f"{proxy_url}/openapi/v1/chat/completions",
            auth_hdr,
            payload={
                "model": vision_model,
                "messages": [{"role": "user", "content": content_parts}],
                "max_tokens": 1600,
                "temperature": 0.2,
            },
            method="POST",
            timeout=90,
        )
        t2: dict[str, Any] = {"model": vision_model, "keyframes_sent": len(kf_files), "ok": res2["ok"], "status": res2["status"], "sec": res2["sec"]}
        if res2["ok"] and isinstance(res2["body"], dict):
            choices = res2["body"].get("choices") or []
            t2["reply"] = choices[0]["message"].get("content", "")[:3500] if choices else ""
            t2["usage"] = res2["body"].get("usage")
        else:
            t2["error"] = str(res2.get("error", ""))[:400]
        report["live_test_d4_video_keyframes"] = t2

    # 5. Check exact USD quota AFTER live tests!
    report["quota_after"] = run_cli(["kaggle", "benchmarks", "quota"])

    (run_dir / "ai_proxy_probe.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[AI10 Exact Probe Done] authorized={len(all_models)} img_models={report['image_gen_models']} vid_models={report['video_gen_models']} vision={vision_model}")


if __name__ == "__main__":
    main()
