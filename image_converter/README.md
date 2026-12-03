# Image conversion: 4K wallpapers + bead charts

This folder contains reusable batch scripts and skills. No generated/private source images are committed.

## 4K batch

```bash
python -m pip install -r image_converter/requirements.txt
python image_converter/convert_wallpapers.py INPUT_DIR OUTPUT_DIR --scale 2
```

The script processes every supported image directly inside `INPUT_DIR` in one run; it has **no fixed image-count cap**. Practical limits are runtime and storage. Supported formats: JPG/JPEG, PNG, WebP, TIF/TIFF. The scan is one folder level, not recursive.

For a 1080 × 2400 wallpaper, `--scale 2` writes a 2160 × 4800 JPEG (quality 96) under `OUTPUT_DIR/4K_wallpapers/`, keeping the original 9:20 composition. It uses Pillow Lanczos resampling; it is **not AI super-resolution** and does not invent image details.

The reusable agent instructions are in [`SKILL.md`](SKILL.md).

## Bead charts

The general conversion script writes a 54 × 120 chart by default using a 39-color Perler reference palette. It is best for simple, high-contrast art; a full 9:20 wallpaper spends many beads on sky, scenery, and effects.

For character-heavy images, use the crop-focused comparison script:

```bash
python -m image_converter.create_bead_variants INPUT_DIR OUTPUT_DIR
```

It generates six **review samples**: a higher-grid full-frame comparison, couple half-body/face crops, separate character portraits, and a second couple crop. The variants use a 221-color MARD reference palette, median-cut reduction to a per-version color cap, and CIEDE2000 color matching. The output includes printable PNG charts, `bead_counts.csv`, a visual comparison sheet, and notes. Choose a crop/resolution only after looking at the comparison; larger grids need more beads and more time to assemble.

The charts are still a color conversion, not a semantic redraw. Cropping away irrelevant scenery and allocating more cells to faces/outlines is what makes complicated character art more recognizable. Always check actual plastic-bead colors before buying; MARD/Perler/Hama RGB references are approximate and not interchangeable.

## GitHub references and concrete examples

- [Jett-Wu/Perler_Beads_Generator](https://github.com/Jett-Wu/Perler_Beads_Generator) (MIT): editor with cartoon and realistic source/pattern examples. Direct examples: [cartoon chart](https://github.com/Jett-Wu/Perler_Beads_Generator/blob/main/docs/cartoon-pattern.png) and [realistic chart](https://github.com/Jett-Wu/Perler_Beads_Generator/blob/main/docs/realistic-pattern.png). Its workflow uses per-cell sampling, palette/color caps, background handling, and cleanup.
- [ya-chang/bead-pattern-generator](https://github.com/ya-chang/bead-pattern-generator) (MIT): 221-color MARD palette, edge-aware sampling, color reduction, and CIEDE2000 matching.
- [Aswellle/Pindou-Studio](https://github.com/Aswellle/Pindou-Studio) (MIT): editable charts, brand codes, grid coordinates, and bead-count exports.
- [Melty-Beads-Converter](https://github.com/miguelbeltrancastro/Melty-Beads-Converter) (MIT): initial bead-grid and color-count reference.
- [Real-ESRGAN](https://github.com/xinntao/Real-ESRGAN) (BSD-3-Clause): optional AI super-resolution reference; not used by the Lanczos batch.

Current repository branch: <https://github.com/hukeying85-ux/leanrea/tree/arena/b6ff0b95-leanrea>.

## Tests

```bash
python -m unittest discover -s image_converter -p 'test_*.py' -v
```
