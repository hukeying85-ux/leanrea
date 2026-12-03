---
name: xhs-relay-fetcher
description: Fetch lossless original images and structured metadata from Xiaohongshu (RED / xhslink.cn) share links or full URLs via a sandbox-friendly GitHub Actions Playwright + HTTP relay when direct sandbox outbound hosts are restricted.
---

# XHS Lossless Note & Image Relay (`xhs-relay-fetcher`)

## Overview
Resolves `xhslink.cn/o/...` short links or `xiaohongshu.com/explore/...` URLs (preserving `xsec_token`) and downloads **all lossless non-watermarked original images** (`01.jpg`..`NN.jpg`) plus `meta.json` (`title`, `desc`, `image_count`, `image_urls`) via `.github/workflows/xhs-relay.yml`.

## Quick Usage
1. Ensure `tools/xhs-relay/xhs_fetch.py` and `.github/workflows/xhs-relay.yml` are present on the active branch.
2. Add target URLs to `tools/xhs-relay/queue.json`:
   ```json
   {
     "jobs": [
       { "id": "note_01", "url": "https://xhslink.cn/o/...", "status": "pending" }
     ]
   }
   ```
3. Commit and push to trigger `xhs-relay.yml`, wait ~45s for completion, then `git pull --rebase origin <branch>` to inspect `tools/xhs-relay/out/<id>/`.
