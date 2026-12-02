#!/usr/bin/env python3
"""Kaggle TPU v5e-8 + $10/day AI: ML Screening of Antimicrobial Peptides Review SVG.

ZERO Kaggle GPU quota used! Runs strictly on real Kaggle TPU v5e-8 (torch_xla).

What this does (TPU + AI quota test for scientific review figure):
  1. AI ($10/day Model Proxy, google/gemini-3-flash-preview): generates the
     review figure content (title EN/ZH, 5-stage workflow, model comparison,
     challenges, caption) as structured JSON. ~$0.005.
  2. TPU v5e-8 (torch_xla/XLA): runs a real ML AMP-screening demo
     (synthetic AMP vs non-AMP, 2000 peptides, MLP trained on TPU) and
     reports accuracy / AUC / confusion matrix.
  3. TPU Python (matplotlib): renders the publication-ready review figure
     as SVG (vector, bilingual) + PNG (300 DPI) + PDF, validates the SVG,
     and auto-uploads C1/C2/C3/C4 to Google Drive via Scotty resumable PUT.

If the AI call fails, a hardcoded expert template is used. A TPU/XLA failure is
reported as a failed test (never silently relabeled as CPU success).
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


# Shared AI-content, CJK-font, rendering, and multimodal-QC implementation is
# attached by gpu_ctl.py as /tmp/amp_svg_cpu_ai.py for the TPU kernel.
sys.path.insert(0, "/tmp")
from amp_svg_cpu_ai import FALLBACK_CONTENT, ai_generate_content, ai_vision_qc, normalize_content, render_figure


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

    torch.manual_seed(42)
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
        perm = torch.randperm(Xtr.shape[0], device=dev)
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


def main() -> None:
    t_all0 = time.time()
    report: dict[str, Any] = {"started_at_epoch": int(t_all0), "status": "running", "drive_uploads": {}}
    c1 = OUT_DIR / "C1_机器学习筛选抗菌肽_综述图.svg"
    c2 = OUT_DIR / "C2_机器学习筛选抗菌肽_综述图.png"
    c3 = OUT_DIR / "C3_机器学习筛选抗菌肽_综述图.pdf"
    c4 = OUT_DIR / "C4_TPU_AI_运行报告.json"
    try:
        print("[AMP-SVG] Calling $10/day AI Model Proxy (Gemini 3 Flash)...", flush=True)
        ai = ai_generate_content()
        content = normalize_content(ai.get("content", FALLBACK_CONTENT))
        report["ai"] = {"source": ai.get("source"), "sec": ai.get("sec"), "usage": ai.get("usage"), "error": ai.get("error")}
        print(f"[AMP-SVG] AI source={ai.get('source')} sec={ai.get('sec')}", flush=True)

        print("[AMP-SVG] Training synthetic-feature AMP classifier on TPU v5e-8 XLA...", flush=True)
        ml = run_tpu_mlp_demo()
        if not str(ml.get("xla_device", "")).startswith("xla:"):
            raise RuntimeError(f"TPU acceptance gate failed; expected xla device, got {ml.get('xla_device')}")
        report["tpu_ml"] = ml
        report["scientific_scope"] = "Synthetic AMP-like feature distributions only; no real peptide sequences or experimental labels. Metrics are pipeline smoke-test values, not biological performance claims."
        print(f"[AMP-SVG] TPU MLP done: device={ml.get('xla_device')} AUC={ml.get('auc')} Acc={ml.get('accuracy')} in {ml.get('train_sec')}s", flush=True)

        print("[AMP-SVG] Rendering vector SVG + 300-DPI PNG/PDF...", flush=True)
        report["render"] = render_figure(
            content, ml, c1, c2, c3,
            model_label=f"MLP on TPU v5e-8 ({ml.get('xla_device')})",
            footer_text="TPU v5e-8 + AI $10/day  •  synthetic-feature smoke test  •  SVG vector",
        )
        report["content"] = content
        print("[AMP-SVG] Requesting Gemini 3 Flash visual QC on rendered PNG...", flush=True)
        report["ai_vision_qc"] = ai_vision_qc(c2)
        report["total_sec"] = round(time.time() - t_all0, 2)
        report["status"] = "completed"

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
        report["c4_upload_result"] = c4_upload
        c4.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"[AMP-SVG DONE] total={report['total_sec']}s device={ml.get('xla_device')} C4={c4_upload}", flush=True)
    except Exception as exc:
        report["status"] = "failed"
        report["error"] = str(exc)
        report["traceback"] = traceback.format_exc()[-3000:]
        report["total_sec"] = round(time.time() - t_all0, 2)
        c4.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        uri_c4 = os.environ.get("DRIVE_C4_UPLOAD_URI", "").strip()
        if uri_c4:
            try:
                drive_put_file(uri_c4, c4, "application/json")
            except Exception as upload_exc:
                print(f"[AMP-SVG WARN] Could not upload failure report: {upload_exc}", flush=True)
        raise


if __name__ == "__main__":
    main()
