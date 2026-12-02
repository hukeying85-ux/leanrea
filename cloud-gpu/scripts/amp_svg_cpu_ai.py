#!/usr/bin/env python3
"""CPU + $10/day AI: ML Screening of Antimicrobial Peptides Review SVG.

ZERO Kaggle GPU quota, ZERO TPU quota! Runs on GitHub Actions CPU runner.

What this does (AI quota test for scientific review figure, TPU queued behind d4):
  1. AI ($10/day Model Proxy, google/gemini-3-flash-preview): generates the
     review figure content (title EN/ZH, 5-stage workflow, model comparison,
     challenges, caption) as structured JSON. ~$0.005.
  2. CPU (sklearn): runs a real ML AMP-screening demo
     (synthetic AMP vs non-AMP, 2000 peptides, RandomForest) and
     reports accuracy / AUC / confusion matrix.
  3. CPU Python (matplotlib): renders the publication-ready review figure
     as SVG (vector, bilingual) + PNG (300 DPI) + PDF, validates the SVG,
     and auto-uploads C1_CPU/C2_CPU/C3_CPU/C4_CPU to Google Drive.

Fallback: if AI proxy fails -> hardcoded expert template. SVG/PNG/PDF always produced.
TPU v5e-8 version (kaggle_amp_svg_tpu.py) will run after d4 completes.
"""

from __future__ import annotations

import json
import os
import pathlib
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import traceback
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from typing import Any

# Bootstrap: fresh GitHub Actions CPU runners may not have scientific Python packages.
try:
    import numpy as np
    import matplotlib  # noqa: F401
    import sklearn  # noqa: F401
    import fontTools  # noqa: F401
except ImportError:
    print("[CPU-AI] Installing numpy/matplotlib/scikit-learn/fonttools...", flush=True)
    subprocess.check_call([sys.executable, "-m", "pip", "install", "-q", "numpy", "matplotlib", "scikit-learn", "fonttools"])
    import numpy as np

_local_run = os.environ.get("LOCAL_RUN_DIR", "").strip()
if _local_run:
    OUT_DIR = pathlib.Path(_local_run)
elif pathlib.Path("/kaggle/working").is_dir():
    OUT_DIR = pathlib.Path("/kaggle/working")
else:
    OUT_DIR = pathlib.Path("/tmp/cpu_out")
OUT_DIR.mkdir(parents=True, exist_ok=True)


# ---------------------------------------------------------------------------
# Scotty resumable upload (same pattern as d4 TPU script)
# ---------------------------------------------------------------------------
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
                with urllib.request.urlopen(req, timeout=300) as resp:
                    last_body = resp.read().decode("utf-8", errors="replace")
            except urllib.error.HTTPError as e:
                if e.code != 308:
                    raise RuntimeError(f"Drive upload failed for {file_path.name} (HTTP {e.code}): {e.read().decode('utf-8', errors='replace')[:350]}") from e
            offset += len(data)
            if total == 0:
                break
    meta = json.loads(last_body) if last_body.strip().startswith("{") else {}
    return {"ok": True, "bytes": total, "file_id": meta.get("id"), "name": meta.get("name")}


# ---------------------------------------------------------------------------
# AI proxy: generate review figure content as JSON
# ---------------------------------------------------------------------------
FALLBACK_CONTENT: dict[str, Any] = {
    "title_en": "Machine Learning for Antimicrobial Peptide Screening: From Data to Clinic",
    "title_zh": "机器学习筛选抗菌肽：从数据到临床的综述框架",
    "subtitle_en": "A five-stage framework integrating data resources, feature encoding, model design, experimental validation and mechanism-guided optimization",
    "stages": [
        {"n": "1", "en": "Data Resources", "zh": "数据资源", "items": ["APD, DBAASP, CAMPR3, DRAMP", "MIC / hemolysis / cytotoxicity labels", "Negative sampling & de-duplication"]},
        {"n": "2", "en": "Feature Encoding", "zh": "特征编码", "items": ["Physicochemical: charge, hydrophobicity", "AAindex, ProtVec, ESM embeddings", "Amphipathicity & structure"]},
        {"n": "3", "en": "Model Design", "zh": "模型设计", "items": ["SVM / RF / XGBoost baselines", "CNN / Transformer / LLM", "Multi-task & uncertainty"]},
        {"n": "4", "en": "Screening & Validation", "zh": "筛选验证", "items": ["In silico ranking (AUC / MCC)", "MIC, hemolysis, cytotoxicity assays", "Stability & synthesis cost"]},
        {"n": "5", "en": "Mechanism & Optimization", "zh": "机制与优化", "items": ["Membrane disruption, immunomodulation", "D-amino acid / cyclization / delivery", "Explainability (SHAP, attention)"]},
    ],
    "models": [
        {"name": "SVM / RF / XGBoost", "strength": "Strong baselines, interpretable", "limit": "Limited on imbalanced data"},
        {"name": "CNN / Transformer", "strength": "Sequence + structure motifs", "limit": "Needs large labeled sets"},
        {"name": "LLM / ESM-guided", "strength": "Transfer learning, generation", "limit": "Compute & hallucination risk"},
    ],
    "challenges": [
        "Data bias: few Gram-negative / fungal labels",
        "Explainability: black-box predictions",
        "Generalization: lab-to-clinic gap",
        "Synthesis cost & stability in vivo",
    ],
    "caption_en": "Figure 1. ML-guided AMP discovery workflow. Metrics are a synthetic-feature pipeline smoke test only, not biological performance estimates.",
    "outline_zh": "综述提纲：1) 抗菌肽与耐药背景 2) 数据资源与标注规范 3) 特征编码与表示学习 4) 传统ML与深度学习模型对比 5) 筛选验证与MIC评价 6) 作用机制与成药性优化 7) 可解释性、泛化与临床转化挑战 8) 展望：多模态与生成式设计",
}


def _strip_fences(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        # Drop the first fence line and a trailing fence, if present.
        body = text.split("\n", 1)[-1]
        if body.rstrip().endswith("```"):
            body = body.rstrip()[:-3]
        text = body.strip()
        if text.lower().startswith("json"):
            text = text[4:].strip()
    return text


def _unescape_one(s: str) -> str:
    """Decode one layer of backslash-escaping, preserving UTF-8 text."""
    return (
        s.replace("\\\\", "\x01")
        .replace('\\"', '"')
        .replace("\\n", "\n")
        .replace("\\t", "\t")
        .replace("\\/", "/")
        .replace("\x01", "\\")
    )


def _string_layers(text: str) -> list[str]:
    """If `text` is a JSON string literal (a document encoded as one), yield
    successive decoded layers: text, json.loads('"'+text+'"'), and so on."""
    layers = [text]
    cur = text
    for _ in range(4):
        try:
            nxt = json.loads('"' + cur + '"', strict=False)
        except Exception:
            break
        if not isinstance(nxt, str) or nxt == cur:
            break
        layers.append(nxt)
        cur = nxt
    return layers


def _json_candidates(text: str) -> list[str]:
    seeds = [text]
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end > start:
        seeds.append(text[start : end + 1])
    out: list[str] = []

    def _push(cand: str) -> None:
        if cand not in out:
            out.append(cand)
        s, e = cand.find("{"), cand.rfind("}")
        if s != -1 and e > s:
            sub = cand[s : e + 1]
            if sub not in out:
                out.append(sub)

    for seed in seeds:
        for layer in _string_layers(seed):
            _push(layer)
            cur = layer
            for _ in range(3):  # backup: manual one-layer unescape rounds
                nxt = _unescape_one(cur)
                if nxt == cur:
                    break
                _push(nxt)
                cur = nxt
    return out


def _loose_json_loads(text: str) -> Any | None:
    """Parse model-emitted JSON tolerating fences, prose, CJK and nested
    backslash-escaping layers around the document. Returns None only when no
    JSON object can be recovered."""
    for cand in _json_candidates(text):
        for strict in (True, False):
            try:
                parsed = json.loads(cand, strict=strict)
            except Exception:
                continue
            if isinstance(parsed, str):
                inner = _loose_json_loads(parsed)
                if inner is not None:
                    return inner
                continue
            return parsed
    return None


def ai_generate_content() -> dict[str, Any]:
    proxy_url = os.environ.get("MODEL_PROXY_URL", "").strip().rstrip("/")
    proxy_key = os.environ.get("MODEL_PROXY_API_KEY", "").strip()
    if not proxy_url or not proxy_key:
        return {"source": "fallback_no_proxy_env", "content": FALLBACK_CONTENT, "usage": None, "sec": 0.0}
    prompt = (
        "You are a senior reviewer in antimicrobial peptide (AMP) bioinformatics. "
        "Design a publication-ready scientific review figure for 'Machine Learning for Antimicrobial Peptide Screening'. "
        "Return STRICT compact JSON on a SINGLE line (no markdown fences, no pretty printing) with keys: "
        "title_en, title_zh, subtitle_en, stages (array of 5 objects with n,en,zh,items[3]), "
        "models (array of 3 objects with name,strength,limit), challenges (array of 4 strings), caption_en, outline_zh. "
        "All string values must be single-line; never use a literal newline, tab, or an unescaped double quote inside a string. "
        "Keep each items entry <= 38 characters. Focus on: data resources (APD/DBAASP/CAMPR3/DRAMP), "
        "feature encoding (physicochemical, AAindex, ProtVec, ESM), models (SVM/RF/XGBoost, CNN/Transformer, LLM), "
        "validation (MIC/hemolysis/cytotoxicity), mechanism (membrane disruption, D-amino acid, delivery)."
    )
    payload = {
        "model": "google/gemini-3-flash-preview",
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": 2200,
        "temperature": 0.3,
    }
    req = urllib.request.Request(
        f"{proxy_url}/openapi/v1/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": f"Bearer {proxy_key}", "Content-Type": "application/json"},
        method="POST",
    )
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=90) as resp:
            body = json.loads(resp.read().decode("utf-8", errors="replace"))
        sec = round(time.time() - t0, 2)
        text = body["choices"][0]["message"].get("content", "")
        if isinstance(text, list):
            text = "\n".join(str(p.get("text", "")) if isinstance(p, dict) else str(p) for p in text)
        text = _strip_fences(str(text))
        parsed = _loose_json_loads(text)
        if parsed is None:
            raise ValueError(f"unparseable JSON from model; repr(first 240 chars): {text[:240]!r}")
        # Basic validation
        if not isinstance(parsed.get("stages"), list) or len(parsed["stages"]) != 5:
            raise ValueError(f"AI stages != 5 (got {type(parsed.get('stages')).__name__})")
        return {"source": "ai_gemini3_flash", "content": parsed, "usage": body.get("usage"), "sec": sec, "raw_chars": len(text)}
    except Exception as exc:
        return {"source": "fallback_ai_error", "content": FALLBACK_CONTENT, "error": str(exc)[:500], "sec": round(time.time() - t0, 2)}


def normalize_content(raw: dict[str, Any]) -> dict[str, Any]:
    """Bound AI-authored copy to keep all labels inside the figure panels."""
    base = json.loads(json.dumps(FALLBACK_CONTENT, ensure_ascii=False))
    for key in ("title_en", "title_zh", "subtitle_en", "caption_en", "outline_zh"):
        val = raw.get(key)
        if isinstance(val, str) and val.strip():
            base[key] = val.strip()[:380]
    stages = raw.get("stages")
    if isinstance(stages, list) and len(stages) == 5:
        cleaned = []
        for i, st in enumerate(stages):
            if not isinstance(st, dict):
                return base
            items = st.get("items") if isinstance(st.get("items"), list) else []
            cleaned.append({
                "n": str(st.get("n", i + 1))[:3],
                "en": str(st.get("en", ""))[:28],
                "zh": str(st.get("zh", ""))[:24],
                "items": [str(item)[:46] for item in items[:3]],
            })
        base["stages"] = cleaned
    models = raw.get("models")
    if isinstance(models, list) and len(models) >= 2:
        base["models"] = [
            {k: str(m.get(k, ""))[:60] for k in ("name", "strength", "limit")}
            for m in models[:3] if isinstance(m, dict)
        ]
    challenges = raw.get("challenges")
    if isinstance(challenges, list) and challenges:
        base["challenges"] = [str(x)[:72] for x in challenges[:4]]
    return base


def ai_vision_qc(png_path: pathlib.Path) -> dict[str, Any]:
    """Ask the authorized multimodal model to inspect the rendered PNG."""
    proxy_url = os.environ.get("MODEL_PROXY_URL", "").strip().rstrip("/")
    proxy_key = os.environ.get("MODEL_PROXY_API_KEY", "").strip()
    if not proxy_url or not proxy_key:
        return {"ok": False, "skipped": True, "reason": "Model Proxy credentials missing"}
    image_b64 = __import__("base64").b64encode(png_path.read_bytes()).decode("ascii")
    prompt = (
        "You are a scientific-figure visual QA reviewer. Inspect the attached rendered figure for an AMP machine-learning review. "
        "Evaluate legibility, clipping/overlap, visual hierarchy, scientific coherence, and whether the model panel is clearly disclosed "
        "as a synthetic-feature smoke test rather than a biological result. Do not infer experimental validation. "
        "Return concise JSON only with keys: score_1_to_5 (integer), readable (boolean), clipped_text (array), "
        "scientific_concerns (array), suggested_fixes (array), summary (string)."
    )
    payload = {
        "model": "google/gemini-3-flash-preview",
        "messages": [{"role": "user", "content": [
            {"type": "text", "text": prompt},
            {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{image_b64}"}},
        ]}],
        "max_tokens": 700,
        "temperature": 0.1,
    }
    req = urllib.request.Request(
        f"{proxy_url}/openapi/v1/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": f"Bearer {proxy_key}", "Content-Type": "application/json"},
        method="POST",
    )
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=90) as resp:
            body = json.loads(resp.read().decode("utf-8", errors="replace"))
        choices = body.get("choices") or []
        msg = choices[0].get("message", {}) if choices else {}
        text = msg.get("content", "")
        if isinstance(text, list):
            text = "\n".join(str(part.get("text", "")) if isinstance(part, dict) else str(part) for part in text)
        text = str(text).strip()
        cleaned = _strip_fences(text)
        parsed = _loose_json_loads(cleaned)
        return {"ok": True, "model": "google/gemini-3-flash-preview", "sec": round(time.time() - t0, 2),
                "usage": body.get("usage"), "assessment": parsed, "reply": text[:2600]}
    except Exception as exc:
        return {"ok": False, "sec": round(time.time() - t0, 2), "error": f"{type(exc).__name__}: {exc}"[:600]}


# ---------------------------------------------------------------------------
# CPU ML demo: synthetic AMP screening with scikit-learn Random Forest
# ---------------------------------------------------------------------------
def make_synthetic_amp_data(seed: int = 42) -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.RandomState(seed)
    n = 2000
    # 20 features: charge, hydrophobicity, amphipathicity, helix propensity, etc.
    # AMP class: higher charge (+), moderate hydrophobicity, high amphipathicity
    X_amp = rng.randn(n // 2, 20).astype(np.float32)
    X_non = rng.randn(n // 2, 20).astype(np.float32)
    X_amp[:, 0] += 1.6   # charge
    X_amp[:, 1] += 0.9   # hydrophobicity
    X_amp[:, 2] += 1.4   # amphipathicity
    X_amp[:, 3] += 0.7   # helix
    X_amp[:, 4] -= 0.5   # aggregation propensity (lower in AMP)
    X = np.vstack([X_amp, X_non])
    y = np.array([1] * (n // 2) + [0] * (n // 2), dtype=np.float32)
    idx = rng.permutation(n)
    return X[idx], y[idx]


def run_sklearn_fallback() -> dict[str, Any]:
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.metrics import accuracy_score, confusion_matrix, roc_auc_score, roc_curve

    X, y = make_synthetic_amp_data()
    n_train = int(0.8 * len(X))
    clf = RandomForestClassifier(n_estimators=200, max_features="sqrt", random_state=42, n_jobs=-1)
    t0 = time.time()
    clf.fit(X[:n_train], y[:n_train])
    train_sec = round(time.time() - t0, 2)
    probs = clf.predict_proba(X[n_train:])[:, 1]
    preds = (probs >= 0.5).astype(int)
    cm = confusion_matrix(y[n_train:], preds, labels=[0, 1])
    tn, fp, fn, tp = int(cm[0, 0]), int(cm[0, 1]), int(cm[1, 0]), int(cm[1, 1])
    fpr, tpr, _ = roc_curve(y[n_train:], probs)
    return {
        "device": "CPU (GitHub Actions runner)",
        "model": "RandomForestClassifier",
        "n_total": int(len(X)),
        "n_train": int(n_train),
        "n_test": int(len(X) - n_train),
        "train_sec": train_sec,
        "accuracy": round(float(accuracy_score(y[n_train:], preds)), 4),
        "precision": round(float(tp / max(1, tp + fp)), 4),
        "recall": round(float(tp / max(1, tp + fn)), 4),
        "f1": round(float(2 * tp / max(1, 2 * tp + fp + fn)), 4),
        "auc": round(float(roc_auc_score(y[n_train:], probs)), 4),
        "confusion": {"tp": tp, "tn": tn, "fp": fp, "fn": fn},
        "roc_fpr": [round(float(v), 4) for v in fpr],
        "roc_tpr": [round(float(v), 4) for v in tpr],
        "note": "Synthetic AMP-like feature distributions for pipeline smoke testing only; not real sequences, assay labels, or a biological benchmark.",
    }


# ---------------------------------------------------------------------------
# Figure rendering (matplotlib -> SVG/PNG/PDF)
# ---------------------------------------------------------------------------
def ensure_cjk_font() -> tuple[str, str]:
    """Use an installed CJK font or fetch one small Noto WOFF subset from npm.

    The npm tarball is temporary (not added to the repo/output); only its
    Simplified Chinese regular WOFF file is converted to TTF for rendering.
    """
    from matplotlib import font_manager
    from fontTools.ttLib import TTFont

    for family in ("Noto Sans CJK SC", "Noto Sans SC", "WenQuanYi Zen Hei", "Source Han Sans SC", "SimHei"):
        try:
            font_manager.findfont(family, fallback_to_default=False)
            return family, "system"
        except Exception:
            pass

    npm = shutil.which("npm")
    if npm:
        temp_root = pathlib.Path(tempfile.gettempdir()) / "amp-svg-noto-font"
        temp_root.mkdir(parents=True, exist_ok=True)
        pack = subprocess.run(
            [npm, "pack", "@fontsource/noto-sans-sc@5.3.1", "--pack-destination", str(temp_root)],
            capture_output=True, text=True, timeout=120,
        )
        if pack.returncode == 0:
            archive = next(iter(sorted(temp_root.glob("fontsource-noto-sans-sc-*.tgz"))), None)
            if archive:
                family = "Noto Sans SC Thin"
                with tarfile.open(archive, "r:gz") as tf:
                    for weight in ("400", "700"):
                        member_name = f"package/files/noto-sans-sc-chinese-simplified-{weight}-normal.woff"
                        member = tf.extractfile(member_name)
                        if member is None:
                            continue
                        woff_path = temp_root / f"noto-sans-sc-{weight}.woff"
                        ttf_path = temp_root / f"noto-sans-sc-{weight}.ttf"
                        woff_path.write_bytes(member.read())
                        font = TTFont(str(woff_path))
                        font.flavor = None
                        font.save(str(ttf_path))
                        font_manager.fontManager.addfont(str(ttf_path))
                        family = font_manager.FontProperties(fname=str(ttf_path)).get_name()
                if (temp_root / "noto-sans-sc-400.ttf").is_file():
                    return family, "npm:@fontsource/noto-sans-sc (400/700 WOFF subsets converted to TTF)"
        print(f"[CPU-AI WARN] Could not install CJK font: {pack.stderr[-400:] if npm else 'npm missing'}", flush=True)
    return "DejaVu Sans", "fallback; host may substitute CJK glyphs"


def render_figure(
    content: dict[str, Any],
    ml: dict[str, Any],
    out_svg: pathlib.Path,
    out_png: pathlib.Path,
    out_pdf: pathlib.Path,
    model_label: str = "Random Forest (CPU)",
    footer_text: str = "CPU + AI $10/day  •  TPU v5e-8 run queued behind d4  •  SVG vector",
) -> dict[str, Any]:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

    font_family, font_source = ensure_cjk_font()
    plt.rcParams["font.family"] = font_family
    plt.rcParams["axes.unicode_minus"] = False
    plt.rcParams["svg.fonttype"] = "path"
    plt.rcParams["pdf.fonttype"] = 42

    TEAL_DARK = "#0F4C5C"
    TEAL = "#2A9D8F"
    AMBER = "#E9C46A"
    CORAL = "#E76F51"
    SLATE = "#264653"
    LIGHT = "#F4F7F7"
    MID = "#D9E8E5"

    fig = plt.figure(figsize=(14, 8), dpi=300)
    fig.patch.set_facecolor("white")
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, 14)
    ax.set_ylim(0, 8)
    ax.axis("off")

    # Title block
    ax.text(7, 7.55, content.get("title_en", ""), ha="center", va="center", fontsize=15, weight="bold", color=TEAL_DARK)
    ax.text(7, 7.18, content.get("title_zh", ""), ha="center", va="center", fontsize=11, color=SLATE)
    ax.text(7, 6.88, content.get("subtitle_en", ""), ha="center", va="center", fontsize=8.5, style="italic", color="#4A6B74", wrap=True)
    ax.plot([1.2, 12.8], [6.68, 6.68], color=TEAL, lw=2, solid_capstyle="round")

    # Five-stage workflow
    stages = content.get("stages", FALLBACK_CONTENT["stages"])
    box_w, box_h = 2.35, 2.15
    y0 = 4.15
    xs = [0.55 + i * 2.62 for i in range(5)]
    colors = [TEAL_DARK, TEAL, "#3A86FF", CORAL, "#8338EC"]
    for i, st in enumerate(stages):
        x = xs[i]
        box = FancyBboxPatch((x, y0), box_w, box_h, boxstyle="round,pad=0.08,rounding_size=0.12",
                             facecolor="white", edgecolor=colors[i], linewidth=1.8)
        ax.add_patch(box)
        # Header strip
        hdr = FancyBboxPatch((x, y0 + box_h - 0.52), box_w, 0.52, boxstyle="round,pad=0.02,rounding_size=0.10",
                             facecolor=colors[i], edgecolor=colors[i], linewidth=0)
        ax.add_patch(hdr)
        ax.text(x + box_w / 2, y0 + box_h - 0.26, f"{st.get('n','')}  {st.get('en','')}", ha="center", va="center",
                fontsize=8.5, weight="bold", color="white")
        ax.text(x + box_w / 2, y0 + box_h - 0.72, st.get("zh", ""), ha="center", va="center", fontsize=8, color=SLATE)
        for j, item in enumerate(st.get("items", [])[:3]):
            ax.text(x + 0.14, y0 + 1.18 - j * 0.38, f"• {item}", ha="left", va="center", fontsize=6.8, color="#333333")
        if i < 4:
            arr = FancyArrowPatch((x + box_w + 0.02, y0 + box_h / 2), (xs[i + 1] - 0.02, y0 + box_h / 2),
                                  arrowstyle="-|>", mutation_scale=14, color=SLATE, linewidth=1.6)
            ax.add_patch(arr)

    # Bottom left: CPU ML demo panel (ROC + confusion); explicitly not a biological benchmark.
    ax.text(0.55, 3.85, "Machine-learning screening demo (synthetic AMP-like features)", fontsize=8.7, weight="bold", color=TEAL_DARK)
    ax.text(0.55, 3.58, f"{model_label}  •  AUC={ml.get('auc')}  •  Acc={ml.get('accuracy')}  •  F1={ml.get('f1')}  •  n={ml.get('n_total')}",
            fontsize=7.2, color="#333333")
    ax.text(0.55, 3.32, "Synthetic distributions only — no real peptide sequences or assay labels", fontsize=6.7, color="#9B3A2A")
    # ROC inset
    ax_roc = fig.add_axes([0.045, 0.10, 0.20, 0.26])
    if ml.get("roc_fpr"):
        ax_roc.plot(ml["roc_fpr"], ml["roc_tpr"], color=TEAL_DARK, lw=2, label="RF-CPU")
        ax_roc.plot([0, 1], [0, 1], "k--", lw=1, alpha=0.5)
        ax_roc.set_xlabel("FPR", fontsize=7)
        ax_roc.set_ylabel("TPR", fontsize=7)
        ax_roc.set_title("ROC", fontsize=8)
        ax_roc.tick_params(labelsize=6)
        ax_roc.grid(alpha=0.3)
    else:
        ax_roc.text(0.5, 0.5, "ROC n/a\n(CPU fallback)", ha="center", va="center", fontsize=7)
        ax_roc.set_axis_off()
    # Confusion matrix inset
    ax_cm = fig.add_axes([0.28, 0.10, 0.20, 0.26])
    cm = ml.get("confusion", {})
    cm_arr = np.array([[cm.get("tn", 0), cm.get("fp", 0)], [cm.get("fn", 0), cm.get("tp", 0)]])
    im = ax_cm.imshow(cm_arr, cmap="Blues", vmin=0, vmax=max(1, int(cm_arr.max())))
    ax_cm.set_xticks([0, 1], ["Pred 0", "Pred 1"], fontsize=7)
    ax_cm.set_yticks([0, 1], ["True 0", "True 1"], fontsize=7)
    ax_cm.set_title("Confusion matrix", fontsize=8)
    for r in range(2):
        for c in range(2):
            ax_cm.text(c, r, str(int(cm_arr[r, c])), ha="center", va="center", fontsize=9,
                       color="white" if cm_arr[r, c] > cm_arr.max() / 2 else "black", weight="bold")
    ax_cm.tick_params(labelsize=6)

    # Bottom right: models + challenges
    ax.text(7.55, 3.85, "Model comparison & key challenges", fontsize=9, weight="bold", color=TEAL_DARK)
    y = 3.55
    for m in content.get("models", FALLBACK_CONTENT["models"]):
        ax.text(7.55, y, f"• {m.get('name','')}: {m.get('strength','')}  |  Limit: {m.get('limit','')}",
                fontsize=7.2, color="#222222", va="center")
        y -= 0.32
    y -= 0.08
    for ch in content.get("challenges", FALLBACK_CONTENT["challenges"]):
        ax.text(7.55, y, f"Risk: {ch}", fontsize=7.2, color="#7A3B2E", va="center")
        y -= 0.30

    # Caption footer
    caption = content.get("caption_en", "").strip()
    if len(caption) > 185:
        caption = caption[:185].rsplit(" ", 1)[0] + "…"
    ax.text(0.55, 0.035, caption, fontsize=6.0, color="#555555", va="bottom", ha="left", wrap=True)
    ax.text(13.45, 0.035, footer_text, fontsize=6.2, color="#555555", va="bottom", ha="right")

    fig.savefig(out_svg, format="svg", bbox_inches="tight")
    fig.savefig(out_png, format="png", bbox_inches="tight")
    fig.savefig(out_pdf, format="pdf", bbox_inches="tight")
    plt.close(fig)

    # Validate SVG is well-formed XML
    ET.parse(str(out_svg))
    return {
        "svg_bytes": out_svg.stat().st_size,
        "png_bytes": out_png.stat().st_size,
        "pdf_bytes": out_pdf.stat().st_size,
        "font_family": font_family,
        "font_source": font_source,
        "png_dpi": 300,
        "svg_xml_valid": True,
    }


def main() -> None:
    t_all0 = time.time()
    report: dict[str, Any] = {"started_at_epoch": int(t_all0), "status": "running", "drive_uploads": {}}
    try:
        # 1. AI quota: generate review content
        print("[AMP-SVG] Calling $10/day AI Model Proxy (Gemini 3 Flash)...", flush=True)
        ai = ai_generate_content()
        report["ai"] = {"source": ai.get("source"), "sec": ai.get("sec"), "usage": ai.get("usage"), "error": ai.get("error")}
        content = normalize_content(ai.get("content", FALLBACK_CONTENT))
        print(f"[AMP-SVG] AI source={ai.get('source')} sec={ai.get('sec')}", flush=True)

        # 2. CPU-only model smoke test; the TPU v5e-8 run is intentionally held until d4 releases its slot.
        print("[AMP-SVG] Running synthetic-feature AMP classification smoke test on CPU...", flush=True)
        ml = run_sklearn_fallback()
        report["cpu_ml_demo"] = ml
        report["scientific_scope"] = "Synthetic feature distributions only; no real peptide sequences or experimental labels. Metrics are pipeline smoke-test values, not biological performance claims."
        print(f"[AMP-SVG] CPU RF done: AUC={ml.get('auc')} Acc={ml.get('accuracy')} in {ml.get('train_sec')}s", flush=True)

        # 3. Render bilingual review figure in publication-oriented vector + raster formats.
        c1 = OUT_DIR / "C1_CPU_机器学习筛选抗菌肽_综述图.svg"
        c2 = OUT_DIR / "C2_CPU_机器学习筛选抗菌肽_综述图.png"
        c3 = OUT_DIR / "C3_CPU_机器学习筛选抗菌肽_综述图.pdf"
        c4 = OUT_DIR / "C4_CPU_TPU_AI_运行报告.json"
        print("[AMP-SVG] Rendering SVG/PNG/PDF...", flush=True)
        report["render"] = render_figure(content, ml, c1, c2, c3)
        report["content"] = content

        # 4. Multimodal AI quality check of the actual rendered PNG.
        print("[AMP-SVG] Asking Gemini 3 Flash to visually inspect the rendered PNG...", flush=True)
        report["ai_vision_qc"] = ai_vision_qc(c2)
        report["total_sec"] = round(time.time() - t_all0, 2)
        report["status"] = "completed"

        # 4. Upload C1/C2/C3
        for env_key, fpath, mime in [
            ("DRIVE_C1_UPLOAD_URI", c1, "image/svg+xml"),
            ("DRIVE_C2_UPLOAD_URI", c2, "image/png"),
            ("DRIVE_C3_UPLOAD_URI", c3, "application/pdf"),
        ]:
            uri = os.environ.get(env_key, "").strip()
            if not uri:
                raise RuntimeError(f"Missing required Drive upload session: {env_key}")
            print(f"[AMP-SVG] Uploading {fpath.name}...", flush=True)
            report["drive_uploads"][env_key] = drive_put_file(uri, fpath, mime)

        c4.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        uri_c4 = os.environ.get("DRIVE_C4_UPLOAD_URI", "").strip()
        if not uri_c4:
            raise RuntimeError("Missing required Drive upload session: DRIVE_C4_UPLOAD_URI")
        c4_upload = drive_put_file(uri_c4, c4, "application/json")
        # Update the local relay copy with C4's final upload result. The uploaded
        # C4 report itself necessarily records the preceding three file uploads.
        report["c4_upload_result"] = c4_upload
        c4.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        print(f"[AMP-SVG DONE] Total={report['total_sec']}s uploads={list(report['drive_uploads'].keys()) + ['DRIVE_C4_UPLOAD_URI']} C4={c4_upload}", flush=True)
    except Exception as exc:
        report["status"] = "failed"
        report["error"] = str(exc)
        report["traceback"] = traceback.format_exc()[-3000:]
        report["total_sec"] = round(time.time() - t_all0, 2)
        c4 = OUT_DIR / "C4_CPU_TPU_AI_运行报告.json"
        c4.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        uri_c4 = os.environ.get("DRIVE_C4_UPLOAD_URI", "").strip()
        if uri_c4:
            try:
                drive_put_file(uri_c4, c4, "application/json")
            except Exception:
                pass
        raise


if __name__ == "__main__":
    main()
