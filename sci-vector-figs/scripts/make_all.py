#!/usr/bin/env python3
"""Render every figure of the sci-vector-figs skill: SVG (editable vector) + *_预览.png (1.5x raster preview).

    python sci-vector-figs/scripts/make_all.py --out-dir out/sci
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import fig_amp_moa  # noqa: E402
import fig_cnf_wheel  # noqa: E402
import fig_nanocellulose  # noqa: E402

FIGS = [
    ("FigA_CNF结构材料轮盘_BioRender风", fig_cnf_wheel.fig_a),
    ("FigB_纳米纤维素多尺度层级_BioRender风", fig_nanocellulose.fig_b),
    ("FigC_抗菌肽作用机制_BioRender风", fig_amp_moa.fig_c),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", default="out/sci")
    ap.add_argument("--only", default="", help="substring filter, e.g. FigA")
    a = ap.parse_args()
    out = Path(a.out_dir)
    for name, fn in FIGS:
        if a.only and a.only not in name:
            continue
        print("wrote", fn().save(out / name))


if __name__ == "__main__":
    main()
