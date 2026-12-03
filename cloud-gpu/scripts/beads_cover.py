#!/usr/bin/env python3
"""beads_cover.py — 小红书风「拼豆图纸合集」封面：把 beads_pattern.py 输出的 *_成品预览.png 拼成 5 列卡片。

用法: python beads_cover.py --beads-dir out/拼豆图纸 --out out/拼豆图纸/00_拼豆图纸合集_封面.jpg --title "猫和老鼠 · 拼豆图纸合集"
字体: 优先 ~/.fonts/NotoSansSC[wght].ttf，找不到时用 PIL 默认字体。
"""
import argparse
import glob
import json
import os
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


def font(sz):
    for p in (os.path.expanduser("~/.fonts/NotoSansSC[wght].ttf"), "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"):
        if os.path.exists(p):
            f = ImageFont.truetype(p, sz)
            try:
                f.set_variation_by_name("Bold")
            except Exception:  # noqa: BLE001
                pass
            return f
    return ImageFont.load_default()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--beads-dir", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--title", default="猫和老鼠 · 拼豆图纸合集")
    a = ap.parse_args()
    fs = sorted(glob.glob(str(Path(a.beads_dir) / "*_成品预览.png")))
    cols, cw, ch = 5, 420, 500
    nrow = (len(fs) + cols - 1) // cols
    cov = Image.new("RGB", (cols * cw + 60, 230 + nrow * ch + 30), (255, 246, 236))
    d = ImageDraw.Draw(cov)
    d.text((40, 40), f"{a.title} {len(fs)} 款", fill=(59, 42, 30), font=font(64))
    metas = [json.load(open(f.replace("_成品预览.png", "_用量.json"), encoding="utf-8")) for f in fs]
    sizes = [max(m["cols"], m["rows"]) * 0.26 for m in metas] or [0]
    d.text((40, 132), f"MARD 221 色号逐格标注 · 像素平涂 + 连续描边 · 5/10 格辅助线 · 色号用量表 · "
                      f"2.6mm 小豆成品约 {min(sizes):.0f}–{max(sizes):.0f} cm",
           fill=(122, 92, 69), font=font(30))
    for k, f in enumerate(fs):
        im = Image.open(f).convert("RGB")
        im.thumbnail((cw - 40, ch - 100))
        x, y = 40 + (k % cols) * cw, 220 + (k // cols) * ch
        d.rounded_rectangle([x, y, x + cw - 20, y + ch - 20], radius=24, fill=(255, 255, 255), outline=(232, 213, 192), width=3)
        cov.paste(im, (x + (cw - 20 - im.width) // 2, y + 14 + (ch - 100 - im.height) // 2))
        meta = json.load(open(f.replace("_成品预览.png", "_用量.json"), encoding="utf-8"))
        nm = meta["name"]
        label = nm.replace("-", " ", 1)
        d.text((x + 18, y + ch - 82), label, fill=(59, 42, 30), font=font(26))
        d.text((x + 18, y + ch - 48), f"{meta['cols']}×{meta['rows']} · {meta['total_beads']}颗 · {meta['colors']}色",
               fill=(154, 123, 98), font=font(20))
    cov.save(a.out, quality=92)
    print("[cover]", a.out, cov.size)


if __name__ == "__main__":
    main()
