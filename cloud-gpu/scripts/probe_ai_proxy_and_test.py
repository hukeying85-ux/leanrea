#!/usr/bin/env python3
"""Zero-GPU-Cost Exact Catalog & Live Test of Kaggle $10/day AI Model Proxy.

Runs on GitHub Actions CPU runner (0 GPU sec, 0 TPU sec):
  1. `kaggle benchmarks quota` (before & after) -> Exact USD balance & spend!
  2. `GET $MODEL_PROXY_URL` & `/openapi/v1/models` -> Exact authorized model list!
  3. Probes image-gen & video-gen endpoints (`/openapi/v1/images/generations`,
     `/openapi/v1/videos/generations`, `/google/v1beta/models/...`) to verify
     concretely what image/video generation capabilities exist on the $10 proxy.
  4. Runs 2 LIVE SCENARIO TESTS on the user's real files:
     - Scenario 1 (Round 9 wallpaper `ref_01.jpg`): Multimodal reverse-engineering
       blueprint + exact prompt/palette/layout JSON + image-output capability test.
     - Scenario 2 (`d4a4b453` video `source.mp4` + `a7_qc.jpg` 5-frame comparison):
       Direct video/multimodal analysis of `d4a4b453` actions, diagnosis of why
       4-step GPU SDXL-Turbo smudged the cartoon faces, and exact high-quality
       TPU v5e-8 replication spec (ControlNet Lineart/Canny + high-step BF16).
"""

from __future__ import annotations

import base64
import json
import os
import pathlib
import subprocess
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
        "live_test_d4_video_qc": {},
        "live_test_d4_raw_mp4": {},
        "quota_after": {},
    }

    try:
        if not proxy_url or not proxy_key:
            report["error"] = "Missing MODEL_PROXY_URL or MODEL_PROXY_API_KEY"
            return

        # 1. Exact authorized models from GET $MODEL_PROXY_URL and /openapi/v1/models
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
                report["proxy_models_raw"][label] = {
                    "ok": res["ok"], "status": res["status"],
                    "error": str(res.get("error", res.get("body", "")))[:300],
                }

        report["authorized_models"] = all_models
        for m in all_models:
            ml = m.lower()
            if any(k in ml for k in ("image", "imagen", "dall", "flux", "banana", "sdxl", "recraft", "ideogram")):
                report["image_gen_models"].append(m)
            if any(k in ml for k in ("veo", "video", "sora", "kling", "runway", "luma", "hailuo", "seedance")):
                report["video_gen_models"].append(m)

        # 2. Probe image-gen & video-gen endpoints explicitly
        for label, url, payload in [
            ("openapi_images_gen_imagen", f"{proxy_url}/openapi/v1/images/generations", {"model": "google/imagen-3.0-generate-002", "prompt": "cartoon cat", "n": 1}),
            ("openapi_images_gen_gpt", f"{proxy_url}/openapi/v1/images/generations", {"model": "openai/gpt-image-1", "prompt": "cartoon cat", "n": 1}),
            ("openapi_videos_gen_veo", f"{proxy_url}/openapi/v1/videos/generations", {"model": "google/veo-2.0-generate-001", "prompt": "cartoon bear"}),
            ("chat_gemini_image", f"{proxy_url}/openapi/v1/chat/completions", {"model": "google/gemini-2.5-flash-image", "messages": [{"role": "user", "content": "Generate a small cartoon cat image."}], "max_tokens": 256}),
            ("chat_gemini_3_image", f"{proxy_url}/openapi/v1/chat/completions", {"model": "google/gemini-3-pro-image-preview", "messages": [{"role": "user", "content": "Generate a small cartoon cat image."}], "max_tokens": 256}),
        ]:
            res = http_json(url, auth_hdr, payload=payload, method="POST", timeout=35)
            report["endpoint_probes"][label] = {
                "ok": res["ok"], "status": res["status"], "sec": res["sec"],
                "preview": str(res.get("body") if res["ok"] else res.get("error", ""))[:320],
            }

        # Pick best available Gemini multimodal model from authorized_models
        vision_model = ""
        for pref in ("gemini-3", "gemini-2.5-flash", "gemini-2.5-pro", "gemini", "gpt-5", "gpt-4o", "claude"):
            for m in all_models:
                if pref in m.lower():
                    vision_model = m
                    break
            if vision_model:
                break
        if not vision_model and all_models:
            vision_model = all_models[0]
        report["selected_vision_model"] = vision_model

        priv_dir = pathlib.Path(os.environ.get("PRIVATE_INPUTS_DIR", "/tmp/private-inputs"))
        ref_jpg = priv_dir / "ref_01.jpg"
        a7_jpg = priv_dir / "a7_qc.jpg"
        src_mp4 = priv_dir / "source.mp4"

        # 3. LIVE TEST 1 — Round 9 Wallpaper Image (ref_01.jpg)
        if vision_model and ref_jpg.is_file():
            ref_b64 = base64.b64encode(ref_jpg.read_bytes()).decode("ascii")
            prompt_r9 = (
                "Analyze this Tom & Jerry bedtime phone wallpaper (Round 9 scene 01) for high-precision replication. "
                "Return concise JSON with keys: exact_subjects_and_poses, color_palette_hex, layout_ratio, "
                "sdxl_controlnet_prompt, negative_prompt, can_this_model_emit_pixels (bool)."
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
                    "max_tokens": 1000,
                    "temperature": 0.2,
                },
                method="POST",
                timeout=90,
            )
            t1: dict[str, Any] = {"model": vision_model, "ok": res["ok"], "status": res["status"], "sec": res["sec"]}
            if res["ok"] and isinstance(res["body"], dict):
                choices = res["body"].get("choices") or []
                t1["reply"] = choices[0]["message"].get("content", "")[:2200] if choices else ""
                t1["usage"] = res["body"].get("usage")
            else:
                t1["error"] = str(res.get("error", ""))[:400]
            report["live_test_round9_image"] = t1

        # 4. LIVE TEST 2 — d4a4b453 5-Frame QC Comparison Sheet (Original vs Earlier GPU SDXL-Turbo)
        if vision_model and a7_jpg.is_file():
            a7_b64 = base64.b64encode(a7_jpg.read_bytes()).decode("ascii")
            prompt_a7 = (
                "This 5-column QC sheet compares our original cartoon video d4a4b453 (top row: f=0,36,72,108,150) "
                "against an earlier 4-step GPU SDXL-Turbo img2img replication (bottom row) which the user rejected as poor quality. "
                "Return concise JSON with keys:\n"
                "1. 'original_characters_and_action': exact visual description of the characters, faces, clothing/props, beach/scene, and actions across the 5 frames.\n"
                "2. 'exact_defects_in_bottom_row': concrete defects comparing bottom row vs top row.\n"
                "3. 'best_tpu_v5e8_pipeline_plan': concrete technical settings (model, steps, ControlNet/Lineart or Canny conditioning, denoise strength, temporal consistency) "
                "so Kaggle TPU v5e-8 BF16 produces crisp, clean, faithful 2D cartoon replication with zero smudging."
            )
            res2 = http_json(
                f"{proxy_url}/openapi/v1/chat/completions",
                auth_hdr,
                payload={
                    "model": vision_model,
                    "messages": [{
                        "role": "user",
                        "content": [
                            {"type": "text", "text": prompt_a7},
                            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{a7_b64}"}},
                        ],
                    }],
                    "max_tokens": 1400,
                    "temperature": 0.2,
                },
                method="POST",
                timeout=90,
            )
            t2: dict[str, Any] = {"model": vision_model, "ok": res2["ok"], "status": res2["status"], "sec": res2["sec"]}
            if res2["ok"] and isinstance(res2["body"], dict):
                choices = res2["body"].get("choices") or []
                t2["reply"] = choices[0]["message"].get("content", "")[:2800] if choices else ""
                t2["usage"] = res2["body"].get("usage")
            else:
                t2["error"] = str(res2.get("error", ""))[:400]
            report["live_test_d4_video_qc"] = t2

        # 5. LIVE TEST 3 — Direct raw MP4 video understanding on $10 AI Model Proxy (Gemini video input!)
        if vision_model and src_mp4.is_file():
            mp4_b64 = base64.b64encode(src_mp4.read_bytes()).decode("ascii")
            res3 = http_json(
                f"{proxy_url}/openapi/v1/chat/completions",
                auth_hdr,
                payload={
                    "model": vision_model,
                    "messages": [{
                        "role": "user",
                        "content": [
                            {"type": "text", "text": "Watch this 6.3-second cartoon MP4 and summarize the exact second-by-second action choreography and dialogue/sound cues in 5 short bullet lines."},
                            {"type": "image_url", "image_url": {"url": f"data:video/mp4;base64,{mp4_b64}"}},
                        ],
                    }],
                    "max_tokens": 800,
                    "temperature": 0.2,
                },
                method="POST",
                timeout=90,
            )
            t3: dict[str, Any] = {"model": vision_model, "mp4_bytes": src_mp4.stat().st_size, "ok": res3["ok"], "status": res3["status"], "sec": res3["sec"]}
            if res3["ok"] and isinstance(res3["body"], dict):
                choices = res3["body"].get("choices") or []
                t3["reply"] = choices[0]["message"].get("content", "")[:1800] if choices else ""
                t3["usage"] = res3["body"].get("usage")
            else:
                t3["error"] = str(res3.get("error", ""))[:400]
            report["live_test_d4_raw_mp4"] = t3

        report["quota_after"] = run_cli(["kaggle", "benchmarks", "quota"])
    finally:
        (run_dir / "ai_proxy_probe.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(
            f"[AI10 Live Test Done] models={len(report['authorized_models'])} "
            f"img_gen={report['image_gen_models']} vid_gen={report['video_gen_models']} "
            f"vision={report.get('selected_vision_model')}"
        )


if __name__ == "__main__":
    main()
