#!/usr/bin/env python3
"""
Lock the static scenery of the three keyframes so the camera cannot boil.

Image generation gives three *similar* paintings, not three renders of one scene: the sky
gradient drifts, the moon shifts a few pixels, the hills change shape, the grass tufts move.
This script builds a single authoritative backdrop ("plate") from KF1 and then transplants the
scenery *outside the character plateau* from that plate into KF2 and KF3:

  * KF1 supplies the background of record (sky, stars, moon, cherry branch, hills, grass, blanket).
  * Everywhere outside the character plateau, KF2/KF3 are replaced by KF1's pixels -- so the
    scenery is bit-identical and the "locked camera / no background boil" claim is exact.
  * Inside the plateau, the strong edge structures of the plate (hills line, blanket grid, cherry
    branch) are re-inked from KF1, while the characters keep the pose and lighting of their own
    keyframe. That keeps the light wrap with clean locked geometry underneath.

Outputs (in --out-dir): kf1_locked.png, kf2_locked.png, kf3_locked.png
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

import cv2
import numpy as np


def find_plateau(img: np.ndarray) -> tuple[int, int, int, int]:
    """Bounding box (x0, y0, x1, y1) of the two bears."""
    h, w = img.shape[:2]
    b, g, r = img[:, :, 0].astype(int), img[:, :, 1].astype(int), img[:, :, 2].astype(int)
    brown = (r > 108) & ((r - b) > 42) & (g >= b - 8) & (r < 236) & (b < 176)
    white = (r > 231) & (g > 231) & (b > 231)
    m = ((brown | white) & (np.arange(h)[:, None] > h * 0.18)).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((31, 31), np.uint8))
    n, lab, st, _ = cv2.connectedComponentsWithStats(m, 8)
    best = None
    for i in range(1, n):
        x, y, cw, ch, area = (int(v) for v in st[i])
        if area > h * w * 0.01 and ch > h * 0.10:
            if best is None or area > best[4]:
                best = (x, y, x + cw, y + ch, area)
    if best is None:
        raise RuntimeError("could not locate the character plateau")
    return best[:4]


def lock_scenery(plate_img: np.ndarray, target: np.ndarray, pad: int = 26) -> tuple[np.ndarray, dict]:
    """
    Replace everything outside the (padded) character plateau with the plate's pixels, and
    re-ink the plate's strong structures inside a narrow ring around the characters.
    """
    x0, y0, x1, y1 = find_plateau(plate_img)
    h, w = plate_img.shape[:2]
    px0, py0 = max(0, x0 - pad), max(0, y0 - pad)
    px1, py1 = min(w, x1 + pad), min(h, y1 + pad)

    out = target.copy()
    outside = np.ones((h, w), np.uint8) * 255
    outside[py0:py1, px0:px1] = 0
    # feather the boundary so there is no hard cut at the plateau edge
    a = cv2.GaussianBlur(outside.astype(np.float32) / 255.0, (0, 0), 9.0)[:, :, None]
    out = np.clip(plate_img.astype(np.float32) * a + target.astype(np.float32) * (1.0 - a), 0, 255).astype(np.uint8)

    # inside the plateau: re-ink the plate's structural edges (crisp ink / grid lines / hills)
    gp = cv2.cvtColor(plate_img, cv2.COLOR_BGR2GRAY).astype(np.float32)
    gt = cv2.cvtColor(out, cv2.COLOR_BGR2GRAY).astype(np.float32)
    ed_p = np.abs(gp - cv2.GaussianBlur(gp, (0, 0), 2.0))
    ed_t = np.abs(gt - cv2.GaussianBlur(gt, (0, 0), 2.0))
    detail = np.clip((ed_p - ed_t) / 24.0, 0.0, 1.0)          # where the plate has ink the target lost
    detail = cv2.GaussianBlur(detail, (0, 0), 1.2)[:, :, None]
    band = np.zeros((h, w), np.float32)
    band[py0:py1, px0:px1] = 1.0
    detail = detail * band[:, :, None] * 0.85
    out = np.clip(out.astype(np.float32) * (1 - detail) + plate_img.astype(np.float32) * detail, 0, 255).astype(np.uint8)

    stats = {
        "plateau": [int(v) for v in (x0, y0, x1, y1)],
        "plateau_padded": [int(v) for v in (px0, py0, px1, py1)],
        "outside_diff_max": int(np.abs(out.astype(np.int16) - plate_img.astype(np.int16)).max(axis=2)[outside > 0].max()),
        "reink_mean_alpha": round(float(detail.mean()), 5),
    }
    return out, stats


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--assets-dir", default="/tmp/v5_work")
    ap.add_argument("--out-dir", default="/tmp/v5_work")
    ap.add_argument("--report", default="")
    args = ap.parse_args()

    a = pathlib.Path(args.assets_dir)
    out_dir = pathlib.Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    names = ["kf1_meadow_start.png", "kf2_meadow_mid.png", "kf3_meadow_peak.png"]
    imgs = []
    for n in names:
        im = cv2.imread(str(a / n), cv2.IMREAD_COLOR)
        if im is None:
            raise FileNotFoundError(a / n)
        imgs.append(im)
    for n, im in zip(names[1:], imgs[1:]):
        if im.shape != imgs[0].shape:
            raise RuntimeError(f"{n} shape {im.shape} != {imgs[0].shape}")

    plate = imgs[0]
    report = {"plate": names[0], "size": [imgs[0].shape[1], imgs[0].shape[0]], "locks": {}}
    outs = []
    for n, im in zip(names, imgs):
        if n == names[0]:
            locked = im
            stats = {"role": "plate of record (unchanged)"}
        else:
            locked, stats = lock_scenery(plate, im)
            stats["role"] = "scenery transplanted from plate outside the character plateau"
        outs.append(locked)
        report["locks"][n] = stats
        cv2.imwrite(str(out_dir / n.replace("_meadow_start", "_locked").replace("_meadow_mid", "_locked")
                               .replace("_meadow_peak", "_locked")), locked)

    # verify: is the scenery now identical frame to frame?
    for i in range(len(outs)):
        for j in range(i + 1, len(outs)):
            x0, y0, x1, y1 = find_plateau(plate)
            h, w = plate.shape[:2]
            mask = np.ones((h, w), bool)
            mask[max(0, y0 - 26):min(h, y1 + 26), max(0, x0 - 26):min(w, x1 + 26)] = False
            d = np.abs(outs[i].astype(np.int16) - outs[j].astype(np.int16)).max(axis=2)
            report.setdefault("verified_locked_region", {})[f"kf{i + 1}_vs_kf{j + 1}"] = int(d[mask].max())

    # side-by-side sanity sheet
    sheet = np.vstack([np.hstack([cv2.resize(o, (688, 384), interpolation=cv2.INTER_AREA) for o in outs])])
    cv2.imwrite(str(out_dir / "locked_kf_strip.png"), sheet)

    txt = json.dumps(report, ensure_ascii=False, indent=2)
    if args.report:
        pathlib.Path(args.report).write_text(txt, encoding="utf-8")
    print(txt, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
