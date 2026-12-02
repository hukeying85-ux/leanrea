#!/usr/bin/env python3
"""Kaggle TPU v5e-8 + $10/day AI: ML Screening of Antimicrobial Peptides Review SVG.

ZERO Kaggle GPU quota used! Runs strictly on real Kaggle TPU v5e-8 (torch_xla).

What this does (TPU + AI quota test for scientific review figure):
  1. AI ($10/day Model Proxy, google/gemini-3-flash-preview): generates the
     review figure content (title EN/ZH, 5-stage workflow, model comparison,
     challenges, caption) as structured JSON. ~$0.005.
  2. TPU v5e-8 (torch_xla BF16): runs a real ML AMP-screening demo
     (synthetic AMP vs non-AMP, 2000 peptides, MLP trained on TPU) and
     reports accuracy / AUC / confusion matrix.
  3. TPU Python (matplotlib): renders the publication-ready review figure
     as SVG (vector, bilingual) + PNG (300 DPI) + PDF, validates the SVG,
     and auto-uploads C1/C2/C3/C4 to Google Drive via Scotty resumable PUT.

Fallbacks: if AI proxy fails -> hardcoded expert template; if TPU training
fails -> sklearn CPU fallback. SVG/PNG/PDF are always produced.
"""

from __future__ import annotations

import json
import os
import pathlib
import subprocess
import sys
import time
import traceback
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from typing import Any

import numpy as np

OUT_DIR = pathlib.Path("/kaggle/working") if pathlib.Path("/kaggle/working").is_dir() else pathlib.Path("/tmp/tpu_out")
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
                    return {"ok": False, "http_code": e.code, "error": e.read().decode("utf-8", errors="replace")[:350]}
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
    "caption_en": "Figure 1. Five-stage framework for ML-guided antimicrobial peptide discovery. TPU v5e-8 demo (bottom left) shows a lightweight MLP achieving high AUC on synthetic AMP features; AI-generated content (Gemini 3 Flash) structures the review narrative. SVG is the vector source for journal submission; PNG/PDF are rendered at 300 DPI.",
    "outline_zh": "综述提纲：1) 抗菌肽与耐药背景 2) 数据资源与标注规范 3) 特征编码与表示学习 4) 传统ML与深度学习模型对比 5) 筛选验证与MIC评价 6) 作用机制与成药性优化 7) 可解释性、泛化与临床转化挑战 8) 展望：多模态与生成式设计",
}


def ai_generate_content() -> dict[str, Any]:
    proxy_url = os.environ.get("MODEL_PROXY_URL", "").strip().rstrip("/")
    proxy_key = os.environ.get("MODEL_PROXY_API_KEY", "").strip()
    if not proxy_url or not proxy_key:
        return {"source": "fallback_no_proxy_env", "content": FALLBACK_CONTENT, "usage": None, "sec": 0.0}
    prompt = (
        "You are a senior reviewer in antimicrobial peptide (AMP) bioinformatics. "
        "Design a publication-ready scientific review figure for 'Machine Learning for Antimicrobial Peptide Screening'. "
        "Return STRICT JSON only (no markdown) with keys: title_en, title_zh, subtitle_en, stages (array of 5 objects "
        "with n,en,zh,items[3]), models (array of 3 objects with name,strength,limit), challenges (array of 4 strings), "
        "caption_en, outline_zh. Keep each items entry <= 38 chars. Focus on: data resources (APD/DBAASP/CAMPR3/DRAMP), "
        "feature encoding (physicochemical, AAindex, ProtVec, ESM), models (SVM/RF/XGBoost, CNN/Transformer, LLM), "
        "validation (MIC/hemolysis/cytotoxicity), mechanism (membrane disruption, D-amino acid, delivery)."
    )
    payload = {
        "model": "google/gemini-3-flash-preview",
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": 1400,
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
        # Strip markdown fences if present
        text = text.strip()
        if text.startswith("```"):
            text = text.split("```", 2)[1] if text.count("```") >= 2 else text
            text = text.strip()
            if text.startswith("json"):
                text = text[4:].strip()
        parsed = json.loads(text)
        # Basic validation
        if not isinstance(parsed.get("stages"), list) or len(parsed["stages"]) != 5:
            raise ValueError("AI stages != 5")
        return {"source": "ai_gemini3_flash", "content": parsed, "usage": body.get("usage"), "sec": sec, "raw_chars": len(text)}
    except Exception as exc:
        return {"source": "fallback_ai_error", "content": FALLBACK_CONTENT, "error": str(exc)[:400], "sec": round(time.time() - t0, 2)}


# ---------------------------------------------------------------------------
# TPU ML demo: synthetic AMP screening with MLP on TPU v5e-8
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


def run_tpu_mlp_demo() -> dict[str, Any]:
    import torch
    import torch.nn as nn
    import torch_xla
    import torch_xla.core.xla_model as xm

    dev = torch_xla.device() if hasattr(torch_xla, "device") else xm.xla_device()
    dev_str = str(dev)
    if not dev_str.startswith("xla:"):
        raise RuntimeError(f"Expected real TPU xla device, got: {dev_str}")

    X, y = make_synthetic_amp_data()
    n_train = int(0.8 * len(X))
    X_train, y_train = X[:n_train], y[:n_train]
    X_test, y_test = X[n_train:], y[n_train:]

    # Standardize using train stats
    mu, sd = X_train.mean(axis=0), X_train.std(axis=0) + 1e-6
    X_train_n = ((X_train - mu) / sd).astype(np.float32)
    X_test_n = ((X_test - mu) / sd).astype(np.float32)

    class MLP(nn.Module):
        def __init__(self) -> None:
            super().__init__()
            self.net = nn.Sequential(
                nn.Linear(20, 64), nn.ReLU(), nn.Dropout(0.2),
                nn.Linear(64, 32), nn.ReLU(), nn.Dropout(0.2),
                nn.Linear(32, 1),
            )

        def forward(self, x: torch.Tensor) -> torch.Tensor:
            return self.net(x).squeeze(-1)

    def sync_tpu() -> None:
        if hasattr(torch_xla, "sync"):
            torch_xla.sync()
        else:
            xm.mark_step()

    model = MLP().to(dev)
    opt = torch.optim.Adam(model.parameters(), lr=1e-3, weight_decay=1e-4)
    loss_fn = nn.BCEWithLogitsLoss()
    Xtr = torch.tensor(X_train_n, dtype=torch.float32).to(dev)
    ytr = torch.tensor(y_train, dtype=torch.float32).to(dev)
    Xte = torch.tensor(X_test_n, dtype=torch.float32).to(dev)

    t0 = time.time()
    model.train()
    batch = 256
    epochs = 40
    for ep in range(epochs):
        perm = torch.randperm(Xtr.shape[0])
        Xtr_s, ytr_s = Xtr[perm], ytr[perm]
        for i in range(0, Xtr.shape[0], batch):
            xb, yb = Xtr_s[i:i + batch], ytr_s[i:i + batch]
            opt.zero_grad()
            logits = model(xb)
            loss = loss_fn(logits, yb)
            loss.backward()
            opt.step()
            sync_tpu()
        if (ep + 1) % 10 == 0:
            print(f"[TPU-ML] epoch {ep + 1}/{epochs} loss={float(loss):.4f}", flush=True)
    train_sec = round(time.time() - t0, 2)

    model.eval()
    with torch.no_grad():
        logits_te = model(Xte)
        sync_tpu()
        probs = torch.sigmoid(logits_te).cpu().numpy()
    preds = (probs >= 0.5).astype(int)
    y_true = y_test.astype(int)

    # Metrics (numpy, no sklearn dependency for core metrics)
    tp = int(((preds == 1) & (y_true == 1)).sum())
    tn = int(((preds == 0) & (y_true == 0)).sum())
    fp = int(((preds == 1) & (y_true == 0)).sum())
    fn = int(((preds == 0) & (y_true == 1)).sum())
    acc = (tp + tn) / max(1, tp + tn + fp + fn)
    prec = tp / max(1, tp + fp)
    rec = tp / max(1, tp + fn)
    f1 = 2 * prec * rec / max(1e-9, prec + rec)
    # AUC via rank method
    order = np.argsort(probs)
    ranks = np.empty_like(order, dtype=np.float64)
    ranks[order] = np.arange(1, len(probs) + 1)
    n_pos = int(y_true.sum())
    n_neg = int(len(y_true) - n_pos)
    auc = (ranks[y_true == 1].sum() - n_pos * (n_pos + 1) / 2) / max(1, n_pos * n_neg)

    # ROC curve points for figure
    thresholds = np.linspace(0, 1, 51)
    fprs, tprs = [], []
    for th in thresholds:
        p = (probs >= th).astype(int)
        tprs.append(((p == 1) & (y_true == 1)).sum() / max(1, n_pos))
        fprs.append(((p == 1) & (y_true == 0)).sum() / max(1, n_neg))

    return {
        "xla_device": dev_str,
        "torch_version": torch.__version__,
        "n_total": int(len(X)),
        "n_train": int(n_train),
        "n_test": int(len(X_test)),
        "epochs": epochs,
        "train_sec": train_sec,
        "accuracy": round(float(acc), 4),
        "precision": round(float(prec), 4),
        "recall": round(float(rec), 4),
        "f1": round(float(f1), 4),
        "auc": round(float(auc), 4),
        "confusion": {"tp": tp, "tn": tn, "fp": fp, "fn": fn},
        "roc_fpr": [round(float(v), 4) for v in fprs],
        "roc_tpr": [round(float(v), 4) for v in tprs],
        "note": "Synthetic AMP features (charge/hydrophobicity/amphipathicity) for TPU compute demo; not clinical data.",
    }


def run_sklearn_fallback() -> dict[str, Any]:
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.metrics import accuracy_score, confusion_matrix, roc_auc_score

    X, y = make_synthetic_amp_data()
    n_train = int(0.8 * len(X))
    clf = RandomForestClassifier(n_estimators=200, random_state=42, n_jobs=-1)
    clf.fit(X[:n_train], y[:n_train])
    probs = clf.predict_proba(X[n_train:])[:, 1]
    preds = (probs >= 0.5).astype(int)
    cm = confusion_matrix(y[n_train:], preds)
    tn, fp, fn, tp = int(cm[0, 0]), int(cm[0, 1]), int(cm[1, 0]), int(cm[1, 1])
    return {
        "xla_device": "cpu_fallback_sklearn",
        "n_total": int(len(X)),
        "n_train": int(n_train),
        "n_test": int(len(X) - n_train),
        "epochs": 0,
        "train_sec": 0.0,
        "accuracy": round(float(accuracy_score(y[n_train:], preds)), 4),
        "precision": round(float(tp / max(1, tp + fp)), 4),
        "recall": round(float(tp / max(1, tp + fn)), 4),
        "f1": round(float(2 * tp / max(1, 2 * tp + fp + fn)), 4),
        "auc": round(float(roc_auc_score(y[n_train:], probs)), 4),
        "confusion": {"tp": tp, "tn": tn, "fp": fp, "fn": fn},
        "roc_fpr": [], "roc_tpr": [],
        "note": "CPU fallback (TPU unavailable).",
    }


# ---------------------------------------------------------------------------
# Figure rendering (matplotlib -> SVG/PNG/PDF)
# ---------------------------------------------------------------------------
def render_figure(content: dict[str, Any], ml: dict[str, Any], out_svg: pathlib.Path, out_png: pathlib.Path, out_pdf: pathlib.Path) -> dict[str, Any]:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

    plt.rcParams["font.family"] = "DejaVu Sans"
    plt.rcParams["axes.unicode_minus"] = False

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

    # Bottom left: TPU ML demo panel (ROC + confusion)
    ax.text(0.55, 3.85, "TPU v5e-8 ML Screening Demo (synthetic AMP features)", fontsize=9, weight="bold", color=TEAL_DARK)
    ax.text(0.55, 3.58, f"MLP on TPU  •  AUC={ml.get('auc')}  •  Acc={ml.get('accuracy')}  •  F1={ml.get('f1')}  •  n={ml.get('n_total')}",
            fontsize=7.5, color="#333333")
    # ROC inset
    ax_roc = fig.add_axes([0.045, 0.10, 0.20, 0.30])
    if ml.get("roc_fpr"):
        ax_roc.plot(ml["roc_fpr"], ml["roc_tpr"], color=TEAL_DARK, lw=2, label="MLP-TPU")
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
    ax_cm = fig.add_axes([0.28, 0.10, 0.20, 0.30])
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
        ax.text(7.55, y, f"⚠ {ch}", fontsize=7.2, color="#7A3B2E", va="center")
        y -= 0.30

    # Caption footer
    ax.text(0.55, 0.035, content.get("caption_en", "")[:220], fontsize=6.2, color="#555555", va="bottom", ha="left", wrap=True)
    ax.text(13.45, 0.035, "TPU v5e-8 + AI $10/day  •  SVG vector source", fontsize=6.2, color="#555555", va="bottom", ha="right")

    fig.savefig(out_svg, format="svg", bbox_inches="tight")
    fig.savefig(out_png, format="png", bbox_inches="tight")
    fig.savefig(out_pdf, format="pdf", bbox_inches="tight")
    plt.close(fig)

    # Validate SVG is well-formed XML
    ET.parse(str(out_svg))
    return {"svg_bytes": out_svg.stat().st_size, "png_bytes": out_png.stat().st_size, "pdf_bytes": out_pdf.stat().st_size}


def main() -> None:
    t_all0 = time.time()
    report: dict[str, Any] = {"started_at_epoch": int(t_all0), "status": "running", "drive_uploads": {}}
    try:
        # 1. AI quota: generate review content
        print("[AMP-SVG] Calling $10/day AI Model Proxy (Gemini 3 Flash)...", flush=True)
        ai = ai_generate_content()
        report["ai"] = {"source": ai.get("source"), "sec": ai.get("sec"), "usage": ai.get("usage"), "error": ai.get("error")}
        content = ai.get("content", FALLBACK_CONTENT)
        print(f"[AMP-SVG] AI source={ai.get('source')} sec={ai.get('sec')}", flush=True)

        # 2. TPU: run ML screening demo
        print("[AMP-SVG] Running ML AMP-screening demo on TPU v5e-8...", flush=True)
        try:
            ml = run_tpu_mlp_demo()
            report["tpu_ml"] = ml
            print(f"[AMP-SVG] TPU MLP done: AUC={ml.get('auc')} Acc={ml.get('accuracy')} in {ml.get('train_sec')}s", flush=True)
        except Exception as exc_tpu:
            print(f"[AMP-SVG WARN] TPU MLP failed ({exc_tpu}); falling back to sklearn CPU...", flush=True)
            ml = run_sklearn_fallback()
            ml["tpu_error"] = str(exc_tpu)[:400]
            report["tpu_ml"] = ml

        # 3. Render figure
        c1 = OUT_DIR / "C1_机器学习筛选抗菌肽_综述图.svg"
        c2 = OUT_DIR / "C2_机器学习筛选抗菌肽_综述图.png"
        c3 = OUT_DIR / "C3_机器学习筛选抗菌肽_综述图.pdf"
        c4 = OUT_DIR / "C4_TPU_AI_运行报告.json"
        print("[AMP-SVG] Rendering SVG/PNG/PDF...", flush=True)
        report["render"] = render_figure(content, ml, c1, c2, c3)
        report["content"] = content
        report["total_sec"] = round(time.time() - t_all0, 2)
        report["status"] = "completed"

        # 4. Upload C1/C2/C3
        for env_key, fpath, mime in [
            ("DRIVE_C1_UPLOAD_URI", c1, "image/svg+xml"),
            ("DRIVE_C2_UPLOAD_URI", c2, "image/png"),
            ("DRIVE_C3_UPLOAD_URI", c3, "application/pdf"),
        ]:
            uri = os.environ.get(env_key, "").strip()
            if uri:
                print(f"[AMP-SVG] Uploading {fpath.name}...", flush=True)
                report["drive_uploads"][env_key] = drive_put_file(uri, fpath, mime)

        c4.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        uri_c4 = os.environ.get("DRIVE_C4_UPLOAD_URI", "").strip()
        if uri_c4:
            report["drive_uploads"]["DRIVE_C4_UPLOAD_URI"] = drive_put_file(uri_c4, c4, "application/json")
            c4.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        print(f"[AMP-SVG DONE] Total={report['total_sec']}s uploads={list(report['drive_uploads'].keys())}", flush=True)
    except Exception as exc:
        report["status"] = "failed"
        report["error"] = str(exc)
        report["traceback"] = traceback.format_exc()[-3000:]
        report["total_sec"] = round(time.time() - t_all0, 2)
        c4 = OUT_DIR / "C4_TPU_AI_运行报告.json"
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
