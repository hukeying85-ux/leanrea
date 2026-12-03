#!/usr/bin/env python3
"""Create character-focused bead-chart alternatives for visual review."""

from __future__ import annotations

import argparse
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

from PIL import Image, ImageDraw, ImageFont, ImageOps

from image_converter.convert_wallpapers import (
    MARD_PALETTE,
    BeadColor,
    _write_counts_csv,
    render_bead_chart,
    sample_beads,
)


@dataclass(frozen=True)
class Variant:
    code: str
    source_prefix: str
    crop: tuple[int, int, int, int] | None
    grid_width: int
    max_colors: int
    name: str
    description: str


VARIANTS: tuple[Variant, ...] = (
    Variant(
        "V1",
        "05-",
        None,
        90,
        48,
        "Full frame",
        "保留整张壁纸；与人物裁切版对比，能看出背景占格对人物辨识度的影响。",
    ),
    Variant(
        "V2",
        "05-",
        (20, 600, 1060, 1700),
        100,
        48,
        "Couple half-body",
        "情侣半身裁切，保留两张脸、牵手和上半身，尽量去掉大块天空与地面。",
    ),
    Variant(
        "V3",
        "05-",
        (180, 690, 1010, 1310),
        128,
        56,
        "Couple close-up",
        "双人脸部与牵手近景；更高格数把有限的豆格集中给关键五官和轮廓。",
    ),
    Variant(
        "V4",
        "05-",
        (150, 790, 690, 1330),
        112,
        40,
        "Girl portrait",
        "女性角色单人头像/肩像裁切，减少另一角色与环境干扰。",
    ),
    Variant(
        "V5",
        "05-",
        (550, 620, 1080, 1150),
        112,
        40,
        "Boy portrait",
        "男性角色单人头像/肩像裁切，测试单角色图在拼豆里的辨识度。",
    ),
    Variant(
        "V6",
        "09-",
        (75, 520, 1030, 1570),
        112,
        48,
        "Wedding couple",
        "换一张更亮的双人图做半身裁切，检验裁切与高色板对另一组角色的改善。",
    ),
)


FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


def _find_source(input_dir: Path, prefix: str) -> Path:
    matches = sorted(path for path in input_dir.iterdir() if path.is_file() and path.name.startswith(prefix))
    if not matches:
        raise FileNotFoundError(f"No source image beginning with {prefix!r} in {input_dir}")
    return matches[0]


def _render_overview(items: Sequence[tuple[Variant, list[list[BeadColor]]]], destination: Path) -> None:
    tile_width, tile_height = 360, 520
    columns = 3
    rows = math.ceil(len(items) / columns)
    canvas = Image.new("RGB", (columns * tile_width, rows * tile_height), (237, 236, 232))
    draw = ImageDraw.Draw(canvas)
    title_font = ImageFont.truetype(FONT, 14)
    detail_font = ImageFont.truetype(FONT, 11)

    for index, (variant, grid) in enumerate(items):
        tile_x = (index % columns) * tile_width
        tile_y = (index // columns) * tile_height
        mosaic = Image.new("RGB", (len(grid[0]), len(grid)))
        mosaic.putdata([bead.rgb for row in grid for bead in row])
        max_width, max_height = tile_width - 28, tile_height - 92
        scale = min(max_width / mosaic.width, max_height / mosaic.height)
        preview_size = (max(1, round(mosaic.width * scale)), max(1, round(mosaic.height * scale)))
        mosaic = mosaic.resize(preview_size, Image.Resampling.NEAREST)
        x = tile_x + (tile_width - mosaic.width) // 2
        y = tile_y + 12 + (tile_height - 92 - mosaic.height) // 2
        canvas.paste(mosaic, (x, y))
        grid_height = len(grid)
        bead_count = len(grid[0]) * grid_height
        draw.text((tile_x + 14, tile_y + tile_height - 60), f"{variant.code} · {variant.name}", font=title_font, fill=(32, 34, 38))
        draw.text(
            (tile_x + 14, tile_y + tile_height - 38),
            f"{len(grid[0])} x {grid_height}  |  {bead_count:,} beads  |  up to {variant.max_colors} colors",
            font=detail_font,
            fill=(75, 76, 80),
        )

    destination.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(destination, format="JPEG", quality=94, subsampling=0, optimize=True)


def _write_notes(destination: Path, items: Sequence[tuple[Variant, list[list[BeadColor]]]]) -> None:
    lines = [
        "# 拼豆样稿改进版：6 个可选版本",
        "",
        "这组是根据 GitHub 拼豆图纸项目的效果范例与算法思路重新做的**预览样稿**，不是最终批量定稿。每张源图仍保存在原目录。",
        "",
        "## 为什么上一版不像",
        "",
        "原图是 9:20 手机壁纸：主体人物只占画面一部分，54×120 的格子有很多被天空/地面/装饰占掉；同时 39 色的 Perler 参考色表对复杂渐变插画过于窄。全图降采样会让脸部、眼睛和衣服轮廓塌成几格。",
        "",
        "## 本组改法",
        "",
        "- V1 保留全图但升到 90 列作对照；V2/V3 聚焦双人；V4/V5 分别做单角色头像；V6 测试另一张婚礼双人图。",
        "- 每格按区域采样，再用 median-cut 把颜色压到上限，最后映射到 221 色 MARD 参考色表，按 CIEDE2000 色差选近色；不抖动，避免噪点。",
        "- 这类复杂画面要先裁主体、加格数，再考虑加颜色。人物头像通常比整张壁纸更适合拼豆；越高格数用豆量也越大。",
        "- MARD 色号只是色彩参考，不保证与您手里的 Perler/Hama 实物完全一致；采购前应核对实体色卡。",
        "",
        "## 版本索引",
        "",
        "| 版本 | 源图 / 裁切 | 网格 | 颜色上限 |",
        "| --- | --- | ---: | ---: |",
    ]
    for variant, grid in items:
        lines.append(
            f"| {variant.code} {variant.name} | {variant.description} | {len(grid[0])} × {len(grid)} ({len(grid[0]) * len(grid):,} beads) | {variant.max_colors} |"
        )
    lines.extend(
        [
            "",
            "## GitHub 图纸参考",
            "",
            "- [Jett-Wu/Perler_Beads_Generator](https://github.com/Jett-Wu/Perler_Beads_Generator)：README 同时给出 cartoon / realistic 原图与导出图纸样例；实现中按格采样、背景处理、颜色上限与去杂点。具体示例：[cartoon pattern](https://github.com/Jett-Wu/Perler_Beads_Generator/blob/main/docs/cartoon-pattern.png)、[realistic pattern](https://github.com/Jett-Wu/Perler_Beads_Generator/blob/main/docs/realistic-pattern.png)。",
            "- [ya-chang/bead-pattern-generator](https://github.com/ya-chang/bead-pattern-generator)：MARD 221 色、CIEDE2000、边缘保护降采样与色数合并的参考实现。",
            "- [Aswellle/Pindou-Studio](https://github.com/Aswellle/Pindou-Studio)：可编辑图纸、真实色号、坐标尺和用量导出的参考。",
            "",
            "## 本仓库分支",
            "",
            "<https://github.com/hukeying85-ux/leanrea/tree/arena/b6ff0b95-leanrea>",
            "",
        ]
    )
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text("\n".join(lines), encoding="utf-8")


def create_variants(input_dir: Path, output_dir: Path, *, bead_px: int = 22) -> list[Path]:
    chart_dir = output_dir / "图纸"
    preview_dir = output_dir
    chart_paths: list[Path] = []
    items: list[tuple[Variant, list[list[BeadColor]]]] = []
    count_records: list[dict[str, object]] = []

    for variant in VARIANTS:
        source_path = _find_source(input_dir, variant.source_prefix)
        # Keep crop coordinates in oriented source-image pixel units.
        with Image.open(source_path) as opened:
            image = ImageOps.exif_transpose(opened).convert("RGB")
        if variant.crop is not None:
            x0, y0, x1, y1 = variant.crop
            if not (0 <= x0 < x1 <= image.width and 0 <= y0 < y1 <= image.height):
                raise ValueError(f"Crop {variant.crop} is outside {source_path.name} ({image.size})")
            image = image.crop(variant.crop)

        grid = sample_beads(image, variant.grid_width, palette=MARD_PALETTE, max_colors=variant.max_colors)
        grid_height = len(grid)
        image_name = f"{variant.code}_{variant.name.lower().replace(' ', '-')}_{variant.grid_width}x{grid_height}_MARD{variant.max_colors}.png"
        chart_path = chart_dir / image_name
        counts = render_bead_chart(
            grid,
            chart_path,
            source_label=variant.code,
            bead_px=bead_px,
            palette_name="MARD",
        )
        items.append((variant, grid))
        chart_paths.append(chart_path)
        for bead in MARD_PALETTE:
            count = counts.get(bead.code, 0)
            if count:
                count_records.append(
                    {
                        "source_file": f"{variant.code} {variant.name} — {source_path.name}",
                        "grid_width": variant.grid_width,
                        "grid_height": grid_height,
                        "total_beads": variant.grid_width * grid_height,
                        "color_code": bead.code,
                        "color_name": "MARD",
                        "rgb_hex": "#%02X%02X%02X" % bead.rgb,
                        "count": count,
                    }
                )
        print(
            f"{variant.code} {variant.name}: {source_path.name}; "
            f"{variant.grid_width}x{grid_height}, {variant.grid_width * grid_height:,} beads, {len(counts)} colors"
        )

    _write_counts_csv(count_records, output_dir / "bead_counts.csv")
    _render_overview(items, preview_dir / "拼豆样稿_6版本对比.jpg")
    _write_notes(output_dir / "版本说明.md", items)
    return chart_paths


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate cropped, higher-detail MARD bead chart variants for review.")
    parser.add_argument("input_dir", type=Path, help="Folder containing the original wallpaper images")
    parser.add_argument("output_dir", type=Path, help="Folder for the six charts, preview, and color counts")
    parser.add_argument("--bead-px", type=int, default=22, help="Rendered pixels per bead in the chart")
    args = parser.parse_args()
    if not args.input_dir.is_dir():
        parser.error(f"input directory not found: {args.input_dir}")
    if args.bead_px < 10:
        parser.error("--bead-px must be at least 10")
    create_variants(args.input_dir, args.output_dir, bead_px=args.bead_px)


if __name__ == "__main__":
    main()
