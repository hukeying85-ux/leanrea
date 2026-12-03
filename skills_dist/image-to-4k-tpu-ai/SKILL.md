---
name: image-to-4k-tpu-ai
description: Upscale 2D/anime/cartoon wallpapers and illustrations to crisp 4K UHD (2160x4800 or 3840x2160) with zero ringing halos using JAX/XLA on Kaggle TPU v5e-8 + Kaggle $10/day AI Model Proxy (strictly zero GPU quota).
---

# 4K Cartoon & Illustration Upscaler — TPU v5e-8 + AI Proxy (`image-to-4k-tpu-ai`)

## Architecture & Compute Policy
- **Strictly Zero GPU Quota**: Uses ONLY Kaggle `TpuV5E8` (`jax` XLA tensor resize + edge-guided bilateral smoothing + halo-free ink crispness) and Kaggle `$10/day` Benchmarks Model Proxy (`MODEL_PROXY_URL` Gemini Vision), with automatic CPU Lanczos4 + bilateral edge-preserving fallback.
- **Zero-Leak Privacy**: Private source images are encrypted via RSA-4096 + AES-256 (`encrypt_secret.py`) into `PRIVATE_INPUTS_TAR_GZ.enc` and streamed back to Google Drive via Scotty resumable URIs.

## Usage
```bash
python scripts/xhs_perler_and_4k_suite.py --input-dir ./inputs --output-dir ./outputs_4k
```
