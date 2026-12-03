---
name: sci-vector-figs
description: Draw high-impact SCI review figures (TOC wheels, multiscale zoom chains, mechanism panels) as pure, editable SVG vector graphics in BioRender style — soft-3D gradient objects, lipid bilayers, bacteria, helices, DNA, zoom call-outs. Use when the user wants publication-style schematic figures, "像 BioRender 那样", or wants a raster review figure re-drawn as vector.
---

# sci-vector-figs — BioRender-style vector figures for SCI reviews

Pure-Python, zero-dependency SVG generator (resvg-py is optional, only for PNG previews).
Every output is a hand-written vector `.svg`: text stays text, shapes stay paths, gradients stay gradients.
You can drag it straight into Illustrator, Inkscape, PowerPoint, Figma or Affinity and edit text and colours.

## Quick start

```bash
pip install resvg-py            # optional: PNG previews
python sci-vector-figs/scripts/make_all.py --out-dir out/sci          # all figures
python sci-vector-figs/scripts/make_all.py --out-dir out/sci --only FigC
```

Outputs (examples in `examples/`):

| file | content |
|---|---|
| `FigA_CNF结构材料轮盘_BioRender风.svg` | radial TOC wheel: hub with fibril network → 5 categories on curved text → 10 soft-3D icons on white badges |
| `FigB_纳米纤维素多尺度层级_BioRender风.svg` | multiscale zoom chain: tree → wood cell wall → microfibril bundle → H-bonded glucan chains → materials, with scale pills and top-down / bottom-up arrows |
| `FigC_抗菌肽作用机制_BioRender风.svg` | 5-panel mechanism figure: bacterium context + magnifier, then barrel-stave / toroidal / carpet / intracellular targets |

## The BioRender look — rules the kit enforces (`scripts/brkit.py`)

1. **Soft-3D objects, no black outlines.**
   - `s.soft(base)` gives a radial gradient: highlight (tint) → base → rim (shade).
   - Each outline is a darker shade of the object's own hue, 1.3–3 px wide.
2. **Fixed palette `C`.**
   - Colours: blue, sky, teal, green, yellow, orange, coral, red, pink, purple, lavender, slate, sand and brown.
   - Pastel sector fills use `tint(c, .8–.9)`; saturated accents use the base colour.
3. **Biology drawn as objects:**
   - `lipid`, and `bilayer(path_fn, holes=…, charge='-')` along any parametric curve;
   - `bacterium`, with flagella, double envelope and nucleoid;
   - `helix`, an amphipathic capsule with a cationic (+) face and a hydrophobic face plus helical turns;
   - `dna`, with coloured base pairs;
   - `ribosome`, `nanoparticle`, `fibril` and `charge`.
4. **Context + zoom.** `cid = s.zoom(sx, sy, sr, tx, ty, tr)` draws the magnifier and its tangent lines. Draw the inset inside `<g clip-path="url(#cid)">`.
5. **Typography.**
   - Arial/Helvetica (with Arimo as fallback).
   - Panel letter is a lowercase bold glyph with no badge, via `s.panel(x, y, w, h, "a", "Title")`.
   - Labels are regular-weight slate text.
   - `s.leader(x0, y0, x1, y1, "label")` draws a thin line with a dot and places the label away from the line automatically.
6. **Panels.** White, with a 1.6 px `#E2E8F0` rounded border and no drop shadow. `soft_sh` is only for floating badges.
7. **Process arrows.** Use `s.arrow(path_d, colour)` for thin curved arrows (a per-colour marker is generated) and `s.block_arrow(...)` for fat gradient arrows.

## Making a new figure

```python
from brkit import Svg, C, tint, shade
s = Svg(1600, 900)
s.title(800, 60, "Mechanism of X", "one-line subtitle")
s.panel(40, 120, 740, 740, "a", "Context")
s.bacterium(400, 420, 380, 160, angle=-15, color="teal")
cid = s.zoom(520, 380, 36, 400, 700, 150)
s.add(f'<g clip-path="url(#{cid})">')
s.bilayer(lambda t: (250 + 300 * t, 720), charge='-')
s.helix(400, 640, 120, 0, 16)
s.add('</g>')
s.save("out/FigX")          # FigX.svg + FigX_预览.png
```

Checklist before delivering:
- View the PNG preview and look for overlapping labels.
- Make sure no text is clipped by a zoom circle.
- Keep 6–10 hues at most.
- All figures are schematic: never encode numbers that weren't given.
- Name files `FigX_<中文主题>_BioRender风.svg`.

## Relation to other skills
- Replaces `cloud-gpu/scripts/sci_vector_figs.py` (the v2 "infographic" style, kept for reference).
- `pindou-4k-tpu` and `leanrea` are unrelated, but are delivered in the same skills zip.
