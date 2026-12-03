#!/usr/bin/env python3
"""
kaggle_catmouse_4k_beads_tpu_v2.py — Kaggle TpuV5E8 kernel（只用 TPU 额度；AI 额度 0 调用）

v2 相比 v1 的改动（v1 的 Drive 子文件夹一直是空的）:
  * v1 读的是 DRIVE_CATMOUSE_BUNDLE_URI，而 gpu_ctl.py 只注入以 `_UPLOAD_URI` 结尾的 DRIVE_* 变量 → 永远拿不到上传地址。
    v2 改为 DRIVE_BEADS4K_BUNDLE_UPLOAD_URI / DRIVE_BEADS4K_REPORT_UPLOAD_URI。
  * 图片转 4K：v1 是 Lanczos+USM（不是 AI）。v2 用 Real-ESRGAN animevideov3，JAX 重写后直接在 TPU 上推理
    （esr_jax.py；与 ncnn 参考实现平均差 0.17/255），x2 超采样后 Lanczos 落到 2160x4800。
  * 图片转拼豆：v1 是整张壁纸 72 列硬量化、无色号 → 看不清。v2 = 主体裁切 + 去背景 + MARD 221 色号逐格标注 +
    5/10 格辅助线 + 中心线 + 用量表（beads_pattern.py，最近色匹配走 jax/TPU）。

输入：Drive 公开文件夹「第9轮-猫和老鼠今晚先停战_KaggleGPU复刻10张_2026-12-01」中的 10 张 1440x3200 jpg。
附件（gpu_ctl attach_files → /tmp/assets）：beads_pattern.py, beads_cover.py, upscale_4k.py, esr_jax.py, drive_put.py,
                                           mard221_palette.json, catmouse_beads_spec_v2.json
pip（脚本内自举，全部 --no-deps，避免升级 numpy 弄坏 TPU 版 jax）：realesrgan-ncnn-py(只取模型权重) ncnn resvg-py opencv-python-headless
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
import zipfile
from pathlib import Path

SRC_IDS = {
    "猫鼠01-沙发盖被.jpg": "17UkQBKP7BPeJgDhb-pwGkAbE1pmTY38r",
    "猫鼠02-窗边月牙.jpg": "1qCR8jHJdNccs9ATcMRPjnMJvF5UEgzto",
    "猫鼠03-餐桌热牛奶.jpg": "1wYqUN3O3H6BYxNri78G_MvXimMW1A_KU",
    "猫鼠04-递奶酪.jpg": "1-Axvj910Fha_pOSGf9p24JJM3f5K8Obj",
    "猫鼠05-火柴盒小床.jpg": "1ygKp8C6D_eHaIRnjGPQLEqnuiISEmMGD",
    "猫鼠06-红围巾.jpg": "17d1XhusrZy7Tj8SElcmlzqv-aSE1XKg1",
    "猫鼠07-睡前绘本.jpg": "1YKwALwM5Fh9EGIRML2j6fQ0hT9pIym5r",
    "猫鼠08-拖鞋里打盹.jpg": "1HeVmuchhNPk087QH0b6wH5-QyeRl71yB",
    "猫鼠09-雨夜窗边.jpg": "1h_krReP5XaylCm6kYrUgPoab3vjdDJ5z",
    "猫鼠10-床头灯晚安.jpg": "1WRNTMbkg92khZl4OpsCVfvO7h1CewBnE",
}
FONTS = {  # google/fonts (OFL) — only for the PNG previews of the SVG sheets
    "Arimo[wght].ttf": "https://github.com/google/fonts/raw/main/ofl/arimo/Arimo%5Bwght%5D.ttf",
    "NotoSansSC[wght].ttf": "https://github.com/google/fonts/raw/main/ofl/notosanssc/NotoSansSC%5Bwght%5D.ttf",
}
WORK = Path("/kaggle/working") if Path("/kaggle/working").exists() else Path("/tmp/beads4k_work")
PIPE = WORK / "pipe"
SRC = WORK / "src"
OUT = WORK / "out"
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36"


def log(*a):
    print(time.strftime("[%H:%M:%S]"), *a, flush=True)


def fetch(url: str, timeout=300) -> bytes:
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=timeout) as r:
        return r.read()


def drive_dl(fid: str) -> bytes:
    for u in (f"https://drive.usercontent.google.com/download?id={fid}&export=download&confirm=t",
              f"https://drive.google.com/uc?export=download&confirm=t&id={fid}"):
        try:
            b = fetch(u)
            if len(b) > 4096 and b[:2] == b"\xff\xd8":
                return b
        except Exception as e:  # noqa: BLE001
            log("dl retry", fid, e)
    raise RuntimeError(f"drive download failed: {fid}")


def drive_put(path: Path, uri: str, mime: str) -> dict:
    sys.path.insert(0, os.environ.get("GPU_RELAY_ASSETS_DIR", "/tmp/assets"))
    from drive_put import upload_resumable  # chunked 8 MiB resumable PUT

    r = upload_resumable(uri, str(path), mime)
    r["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    return r


def bootstrap_pip():
    pk = ["realesrgan-ncnn-py", "ncnn", "resvg-py", "opencv-python-headless"]
    r = subprocess.run([sys.executable, "-m", "pip", "install", "-q", "--no-deps", *pk], capture_output=True, text=True)
    log("pip", r.returncode, r.stderr[-800:])
    for mod in ("scipy", "sklearn"):
        try:
            __import__(mod)
        except Exception:  # noqa: BLE001
            subprocess.run([sys.executable, "-m", "pip", "install", "-q", "scipy" if mod == "scipy" else "scikit-learn"])


def stage_pipeline():
    (PIPE / "scripts").mkdir(parents=True, exist_ok=True)
    (PIPE / "assets").mkdir(parents=True, exist_ok=True)
    (PIPE / "jobs").mkdir(parents=True, exist_ok=True)
    a = Path(os.environ.get("GPU_RELAY_ASSETS_DIR", "/tmp/assets"))
    for f in ("beads_pattern.py", "beads_cover.py", "upscale_4k.py", "esr_jax.py"):
        shutil.copy(a / f, PIPE / "scripts" / f)
    shutil.copy(a / "mard221_palette.json", PIPE / "assets" / "mard221_palette.json")
    shutil.copy(a / "catmouse_beads_spec_v2.json", PIPE / "jobs" / "catmouse_beads_spec_v2.json")
    fd = Path.home() / ".fonts"
    fd.mkdir(exist_ok=True)
    for n, u in FONTS.items():
        try:
            (fd / n).write_bytes(fetch(u))
        except Exception as e:  # noqa: BLE001
            log("font fetch failed (PNG previews fall back to default font):", n, e)


def main():
    t0 = time.time()
    report = {"kernel": "catmouse-4k-beads-tpu-v2", "ai_calls": 0, "steps": {}}
    try:
        import jax

        report["jax_devices"] = [f"{d.platform}:{d.device_kind}" for d in jax.devices()]
    except Exception as e:  # noqa: BLE001
        report["jax_devices"] = [f"jax import failed: {e}"]
    log("devices", report["jax_devices"])
    bootstrap_pip()
    stage_pipeline()
    SRC.mkdir(parents=True, exist_ok=True)
    for n, fid in SRC_IDS.items():
        if not (SRC / n).exists():
            (SRC / n).write_bytes(drive_dl(fid))
    log("sources ok", len(list(SRC.glob("*.jpg"))))

    env = dict(os.environ, BEADS_PALETTE_JSON=str(PIPE / "assets" / "mard221_palette.json"))
    only = os.environ.get("BEADS4K_ONLY", "")  # local smoke test hook
    extra = ["--only", only] if only else []
    for step, cmd in (
        ("4k", [sys.executable, str(PIPE / "scripts" / "upscale_4k.py"), "--src-dir", str(SRC), "--out-dir", str(OUT / "4K"), "--backend", "auto", *extra]),
        ("beads", [sys.executable, str(PIPE / "scripts" / "beads_pattern.py"), "--spec", str(PIPE / "jobs" / "catmouse_beads_spec_v2.json"),
                   "--src-dir", str(SRC), "--out-dir", str(OUT / "拼豆图纸"), *extra]),
    ):
        ts = time.time()
        r = subprocess.run(cmd, env=env, capture_output=True, text=True)
        report["steps"][step] = {"rc": r.returncode, "sec": round(time.time() - ts, 1), "log": (r.stdout + r.stderr)[-6000:]}
        log(step, r.returncode, round(time.time() - ts, 1), "s")
        print(r.stdout[-3000:], r.stderr[-3000:], flush=True)
    subprocess.run([sys.executable, str(PIPE / "scripts" / "beads_cover.py"), "--beads-dir", str(OUT / "拼豆图纸"),
                    "--out", str(OUT / "拼豆图纸" / "00_拼豆图纸合集_封面.jpg")])

    bundle = WORK / "catmouse_4K_拼豆_TPU_v2.zip"
    with zipfile.ZipFile(bundle, "w", zipfile.ZIP_STORED) as z:
        for p in sorted(OUT.rglob("*")):
            if p.is_file():
                z.write(p, p.relative_to(OUT))
    report["bundle_mb"] = round(bundle.stat().st_size / 1e6, 1)
    report["total_sec"] = round(time.time() - t0, 1)
    uploads = {}
    b_uri = os.environ.get("DRIVE_BEADS4K_BUNDLE_UPLOAD_URI", "").strip()
    if b_uri:
        try:
            uploads["bundle"] = drive_put(bundle, b_uri, "application/zip")
        except Exception as e:  # noqa: BLE001
            uploads["bundle"] = {"ok": False, "error": str(e)[:300]}
    else:
        uploads["bundle"] = {"ok": False, "error": "DRIVE_BEADS4K_BUNDLE_UPLOAD_URI not injected"}
    report["uploads"] = uploads
    rp = WORK / "catmouse_4K_拼豆_TPU_v2_report.json"
    rp.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    r_uri = os.environ.get("DRIVE_BEADS4K_REPORT_UPLOAD_URI", "").strip()
    if r_uri:
        try:
            drive_put(rp, r_uri, "application/json")
        except Exception as e:  # noqa: BLE001
            log("report upload failed", e)
    log(json.dumps({k: v for k, v in report.items() if k != "steps"}, ensure_ascii=False))


if __name__ == "__main__":
    main()
