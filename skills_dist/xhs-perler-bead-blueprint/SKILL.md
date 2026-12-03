---
name: xhs-perler-bead-blueprint
description: Convert cartoon illustrations, IP characters, or photos into authentic Xiaohongshu-style MARD Perler bead blueprints (小红书实用版拼豆图纸) with character-only background removal, in-cell MARD codes (H7/M3/A8/F19/H2), 5x5 purple major guides, 4-side coordinate rulers, sorted BOM color legend, realistic 3D pegboard preview, and CSV table.
---

# Xiaohongshu-Style MARD Perler Bead Blueprint Skill (`xhs-perler-bead-blueprint`)

## Key Capabilities (V2.3 Character-Pure Edition)
- **True Character-Only Pegboard Silhouette**: Combines morphological black-hat ink barrier detection, multi-zone color flood-fill, `bg_rects` background prop cutouts, and `dark_bg_scene` night-sky handling so background walls, tables, cabinets, and window panes become empty `#F7F7F7` pegboard cells.
- **Sepia/Wallpaper Cast Normalization + Curated Cartoon MARD Palette**: Normalizes warm wallpaper color casts before Lab quantization onto solid MARD series (`A/B/C/D/E/F/G/H/M`), preserving `H7` crisp outlines, `A8` yellow eye highlights, `H2` white catchlights, and natural fur tones (`M3`/`G19`/`G13`/`G5`).
- **Authentic Xiaohongshu Blueprint Layout**:
  - 4-side coordinate axes (`1..W`, `1..H`) with bold purple 5-bead major ticks (`#7C3AED`)
  - Every active cell labeled with its exact MARD code (`H7`, `M3`, `F19`, `A8`, ...) in auto-contrasted bold text
  - Bottom rounded color BOM pills sorted descending by bead count (`xN`)
  - Companion 3D hollow-bead pegboard preview PNG + coordinate CSV

## CLI Usage
```bash
python scripts/xhs_perler_and_4k_suite.py \
  --input-dir ./inputs \
  --output-dir ./outputs/perler_suite \
  --pattern "*.jpg"
```
