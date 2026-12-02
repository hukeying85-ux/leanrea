#!/usr/bin/env python3
"""Zero-GPU-Cost Live Probe & Real Test of Kaggle $10/day AI Model Proxy.

Runs directly on GitHub Actions CPU runner (0 GPU sec, 0 TPU sec):
  1. Inspects MODEL_PROXY_URL / MODEL_PROXY_API_KEY and discovers EVERY model endpoint
     available on the $10/day Kaggle Benchmarks AI quota (OpenAI-compatible /v1/models,
     Gemini /v1beta/models, Kaggle SDK list_models, etc.).
  2. Categorizes which models support:
     - Image generation / image editing (e.g. gemini-*-image*, imagen*, gpt-image*, dall-e*)
     - Video generation (e.g. veo*, sora*, kling*, runway*, luma*)
     - Vision / Multimodal understanding (Gemini / GPT / Claude)
  3. Runs live smoke tests on the user's ACTUAL Round 9 Tom & Jerry reference (ref_01.webp)
     and d4a4b453 keyframe if image/video generation models are supported, uploading any
     generated media straight to Google Drive!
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


def http_json(url: str, headers: dict[str, str], payload: dict[str, Any] | None = None, method: str = "GET", timeout: int = 60) -> dict[str, Any]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            try:
                parsed = json.loads(raw)
            except Exception:
                parsed = raw[:1500]
            return {"ok": True, "status": resp.status, "body": parsed}
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", errors="replace")
        return {"ok": False, "status": e.code, "error": raw[:1200]}
    except Exception as e:
        return {"ok": False, "status": 0, "error": f"{type(e).__name__}: {e}"}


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
                if e.code == 308:
                    pass
                else:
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
    llms_env = os.environ.get("LLMS_AVAILABLE", "").strip()

    report: dict[str, Any] = {
        "proxy_url_present": bool(proxy_url),
        "proxy_url_host": proxy_url.split("/")[2] if "://" in proxy_url else proxy_url,
        "proxy_url_path": "/" + "/".join(proxy_url.split("/")[3:]) if "://" in proxy_url else "",
        "proxy_key_present": bool(proxy_key),
        "llms_available_env": llms_env,
        "llm_default_env": os.environ.get("LLM_DEFAULT", ""),
        "llm_default_eval_env": os.environ.get("LLM_DEFAULT_EVAL", ""),
        "discovered_endpoints": {},
        "all_models": [],
        "image_models": [],
        "video_models": [],
        "live_tests": {},
        "drive_uploads": {},
    }

    if not proxy_url or not proxy_key:
        report["error"] = "MODEL_PROXY_URL or MODEL_PROXY_API_KEY missing"
        (run_dir / "ai_proxy_probe.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return

    # 1. Discover available models across standard proxy paths
    base_roots = [proxy_url]
    if "/v1" in proxy_url:
        base_roots.append(proxy_url.split("/v1")[0])
    seen_models: list[str] = []

    probe_paths = [
        ("openai_models", f"{proxy_url}/models", {"Authorization": f"Bearer {proxy_key}"}),
        ("openai_v1_models", f"{proxy_url}/v1/models", {"Authorization": f"Bearer {proxy_key}"}),
        ("gemini_v1beta_models", f"{proxy_url}/v1beta/models", {"x-goog-api-key": proxy_key, "Authorization": f"Bearer {proxy_key}"}),
        ("google_v1beta_models", f"{proxy_url}/google/v1beta/models", {"x-goog-api-key": proxy_key, "Authorization": f"Bearer {proxy_key}"}),
        ("root_models_key", f"{base_roots[-1]}/models", {"Authorization": f"Bearer {proxy_key}"}),
    ]
    for label, url, hdrs in probe_paths:
        res = http_json(url, hdrs, timeout=30)
        summary: dict[str, Any] = {"ok": res["ok"], "status": res["status"]}
        if res["ok"]:
            body = res["body"]
            if isinstance(body, dict):
                items = body.get("data") or body.get("models") or []
                ids = []
                for it in items:
                    if isinstance(it, dict):
                        mid = it.get("id") or it.get("name") or str(it)
                        ids.append(mid)
                        if mid not in seen_models:
                            seen_models.append(mid)
                summary["count"] = len(ids)
                summary["sample"] = ids[:50]
            else:
                summary["preview"] = str(body)[:400]
        else:
            summary["error"] = res.get("error", "")[:250]
        report["discovered_endpoints"][label] = summary

    # Also probe kaggle benchmarks CLI / kagglesdk for model catalog!
    try:
        r_cli = subprocess.run(["kaggle", "benchmarks", "--help"], capture_output=True, text=True, timeout=20)
        report["kaggle_benchmarks_help"] = (r_cli.stdout or r_cli.stderr)[:1200]
    except Exception as e:
        report["kaggle_benchmarks_help_err"] = str(e)

    try:
        r_sdk = subprocess.run(
            [
                sys.executable, "-c",
                "import json; from kaggle.api.kaggle_api_extended import KaggleApi; "
                "api=KaggleApi(); api.authenticate(); "
                "c=api.build_kaggle_client(); "
                "print(json.dumps([a for a in dir(c) if not a.startswith('_')]))"
            ],
            capture_output=True, text=True, timeout=25,
        )
        report["kagglesdk_clients"] = r_sdk.stdout.strip()[:1000]
    except Exception as e:
        report["kagglesdk_err"] = str(e)

    # Also test Kaggle benchmarks models API if present
    try:
        r_bm = subprocess.run(
            [
                sys.executable, "-c",
                "import json; from kaggle.api.kaggle_api_extended import KaggleApi; "
                "api=KaggleApi(); api.authenticate(); "
                "with api.build_kaggle_client() as c: "
                "  bm = getattr(c, 'benchmarks', None); "
                "  print('BM_ATTRS=' + json.dumps([a for a in dir(bm) if not a.startswith('_')] if bm else []))"
            ],
            capture_output=True, text=True, timeout=25,
        )
        report["kagglesdk_benchmarks"] = (r_bm.stdout + r_bm.stderr).strip()[:1200]
    except Exception as e:
        report["kagglesdk_bm_err"] = str(e)

    report["all_models"] = seen_models
    for m in seen_models:
        ml = m.lower()
        if any(k in ml for k in ("image", "imagen", "dall", "flux", "banana", "sdxl", "recraft", "ideogram")):
            report["image_models"].append(m)
        if any(k in ml for k in ("veo", "video", "sora", "kling", "runway", "luma", "hailuo", "minimax", "seedance")):
            report["video_models"].append(m)

    # 2. Live test specific candidate image & video endpoints on the $10/day proxy!
    priv_dir = pathlib.Path(os.environ.get("PRIVATE_INPUTS_DIR", "/tmp/private-inputs"))
    ref_img = priv_dir / "ref_01.jpg"
    ref_mime = "image/jpeg"
    if not ref_img.is_file():
        ref_img = priv_dir / "ref_01.webp"
        ref_mime = "image/webp"
    ref_b64 = base64.b64encode(ref_img.read_bytes()).decode("ascii") if ref_img.is_file() else ""

    # Test candidates for image generation / editing (both from discovered list and common Google/OpenAI proxy IDs)
    img_candidates = list(dict.fromkeys(
        report["image_models"]
        + [
            "google/gemini-2.5-flash-image",
            "google/gemini-2.5-flash-image-preview",
            "google/gemini-3-pro-image-preview",
            "google/imagen-3.0-generate-002",
            "google/imagen-4.0-generate-001",
            "openai/gpt-image-1",
            "openai/dall-e-3",
        ]
    ))

    # 2a. Probe OpenAI /images/generations endpoint
    for cand in img_candidates[:6]:
        res = http_json(
            f"{proxy_url}/images/generations",
            {"Authorization": f"Bearer {proxy_key}", "Content-Type": "application/json"},
            payload={"model": cand, "prompt": "cozy vintage cartoon grey cat and brown mouse under blue blanket", "n": 1, "size": "1024x1024"},
            method="POST",
            timeout=60,
        )
        rec = {"ok": res["ok"], "status": res["status"]}
        if res["ok"] and isinstance(res["body"], dict) and res["body"].get("data"):
            d0 = res["body"]["data"][0]
            rec["has_b64"] = bool(d0.get("b64_json"))
            rec["has_url"] = bool(d0.get("url"))
            if d0.get("b64_json"):
                out_png = run_dir / "ai10_test_img_gen.png"
                out_png.write_bytes(base64.b64decode(d0["b64_json"]))
                rec["saved_bytes"] = out_png.stat().st_size
                uri = os.environ.get("DRIVE_AI10_IMG_UPLOAD_URI", "").strip()
                if uri:
                    report["drive_uploads"]["ai10_test_img_gen.png"] = drive_put_file(uri, out_png, "image/png")
            report["live_tests"][f"images_gen:{cand}"] = rec
            break
        else:
            rec["error"] = str(res.get("error", res.get("body", "")))[:220]
            report["live_tests"][f"images_gen:{cand}"] = rec

    # 2b. Probe Gemini native multimodal image-generation/editing via chat/completions or generateContent!
    gemini_img_cands = [m for m in seen_models if "image" in m.lower() or "gemini-2.5-flash" in m.lower() or "gemini-3" in m.lower()][:4]
    if not gemini_img_cands:
        gemini_img_cands = ["google/gemini-2.5-flash-image-preview", "google/gemini-2.5-flash"]
    for cand in gemini_img_cands:
        # Try OpenAI chat/completions with image input + modalities=["text","image"]
        msg_content: list[dict[str, Any]] = [
            {"type": "text", "text": "Replicate this cozy vintage Tom & Jerry bedtime phone wallpaper cleanly as a high-res 9:16 vertical illustration with zero text/UI. If you cannot output an image, reply concisely in 1 sentence explaining your modalities."}
        ]
        if ref_b64:
            msg_content.append({"type": "image_url", "image_url": {"url": f"data:{ref_mime};base64,{ref_b64}"}})
        res = http_json(
            f"{proxy_url}/chat/completions",
            {"Authorization": f"Bearer {proxy_key}", "Content-Type": "application/json"},
            payload={"model": cand, "messages": [{"role": "user", "content": msg_content}], "max_tokens": 300},
            method="POST",
            timeout=60,
        )
        rec = {"ok": res["ok"], "status": res["status"]}
        if res["ok"] and isinstance(res["body"], dict):
            choices = res["body"].get("choices") or []
            if choices:
                msg = choices[0].get("message", {})
                rec["reply_preview"] = str(msg.get("content", ""))[:300]
                rec["has_images_field"] = bool(msg.get("images"))
            rec["usage"] = res["body"].get("usage")
        else:
            rec["error"] = str(res.get("error", ""))[:220]
        report["live_tests"][f"chat_vision:{cand}"] = rec

    # 2c. Probe video endpoints (Veo / videos)
    for vid_cand in (report["video_models"] or ["google/veo-2.0-generate-001", "google/veo-3.0-generate-preview"])[:2]:
        res = http_json(
            f"{proxy_url}/videos/generations",
            {"Authorization": f"Bearer {proxy_key}", "Content-Type": "application/json"},
            payload={"model": vid_cand, "prompt": "cute cartoon bear and panda waving at sunset beach"},
            method="POST",
            timeout=30,
        )
        report["live_tests"][f"video_gen:{vid_cand}"] = {
            "ok": res["ok"], "status": res["status"], "error": str(res.get("error", res.get("body", "")))[:220]
        }

    # 2d. Also test Gemini generateContent endpoint directly for image output (responseModalities: IMAGE)
    for g_model in ["gemini-2.5-flash-image-preview", "gemini-2.5-flash-image", "gemini-2.0-flash-exp-image-generation"]:
        for path_prefix in [f"{proxy_url}/v1beta/models/{g_model}:generateContent", f"{base_roots[-1]}/v1beta/models/{g_model}:generateContent"]:
            parts: list[dict[str, Any]] = [{"text": "Redraw this cozy vintage Tom & Jerry bedtime phone wallpaper in soft gouache style with clean warm cream top space, no text, no UI."}]
            if ref_b64:
                parts.append({"inlineData": {"mimeType": ref_mime, "data": ref_b64}})
            res = http_json(
                path_prefix,
                {"Authorization": f"Bearer {proxy_key}", "x-goog-api-key": proxy_key, "Content-Type": "application/json"},
                payload={"contents": [{"parts": parts}], "generationConfig": {"responseModalities": ["TEXT", "IMAGE"]}},
                method="POST",
                timeout=60,
            )
            rec = {"ok": res["ok"], "status": res["status"]}
            if res["ok"] and isinstance(res["body"], dict):
                # Check for inlineData image!
                saved = False
                for c in res["body"].get("candidates", []):
                    for p in c.get("content", {}).get("parts", []):
                        idata = p.get("inlineData") or p.get("inline_data")
                        if idata and idata.get("data"):
                            out_p = run_dir / "ai10_gemini_img_edit.png"
                            out_p.write_bytes(base64.b64decode(idata["data"]))
                            rec["saved_bytes"] = out_p.stat().st_size
                            rec["mime_type"] = idata.get("mimeType") or idata.get("mime_type")
                            uri = os.environ.get("DRIVE_AI10_IMG_UPLOAD_URI", "").strip()
                            if uri and not report["drive_uploads"].get("ai10_gemini_img_edit.png"):
                                report["drive_uploads"]["ai10_gemini_img_edit.png"] = drive_put_file(uri, out_p, rec["mime_type"] or "image/png")
                            saved = True
                            break
                rec["got_image"] = saved
                report["live_tests"][f"gemini_native:{g_model}"] = rec
                if saved:
                    break
            else:
                rec["error"] = str(res.get("error", ""))[:200]
                report["live_tests"][f"gemini_native:{g_model}:{path_prefix.split('/')[-2]}"] = rec

    (run_dir / "ai_proxy_probe.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("[AI Proxy Probe Done] models:", len(seen_models), "image_models:", report["image_models"], "video_models:", report["video_models"])


if __name__ == "__main__":
    main()
