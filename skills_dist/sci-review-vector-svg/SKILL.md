---
name: sci-review-vector-svg
description: Programmatically author publication-grade pure-vector (.svg + true-vector .pdf + 300-DPI .png) scientific review summary figures in Nature Reviews Materials, Chemical Society Reviews, and Advanced Science styles (radial sunbursts, multiscale deconstruction-to-application panels, concentric COF/CNF wheels) with zero raster embedding and zero text overlap.
---

# High-IF SCI Review Pure-Vector Figure Suite (`sci-review-vector-svg`)

## Design Guarantees
1. **100% Pure Vector Primitives**: Every ring sector, Bezier arrow, crystalline lattice, fibril bundle, radar polygon, and callout card is authored in clean `<svg>` geometry (`<path>`, `<circle>`, `<line>`, `<polygon>`, `<linearGradient>`) — zero embedded bitmaps.
2. **Renderer-Portable Arc Typography**: Uses proportionally kerned per-glyph `<text transform="translate(...) rotate(...)">` placement instead of `<textPath>`, ensuring identical rendering across `svglib`/`reportlab` true-vector PDF export, `resvg-py` 300-DPI PNG preview, Adobe Illustrator, and Inkscape.
3. **3 Built-In High-IF Archetypes**:
   - `01`: 5-sector hierarchical radial sunburst review diagram (CNF Structural Materials)
   - `02`: *Nature Reviews Materials* 3-pillar multiscale cascade + quantitative radar benchmark
   - `03`: *Advanced Science / Chem. Soc. Rev.* 3-ring concentric wheel with central crystalline pore motif

## CLI Usage
```bash
python scripts/sci_review_vector_suite.py
```
