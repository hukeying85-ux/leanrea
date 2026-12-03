#!/usr/bin/env python3
"""Batch-create bead charts and 2x, aspect-preserving wallpaper upscales.

The bead workflow is inspired by the open-source Melty-Beads-Converter project;
its Perler RGB reference palette is included below. See THIRD_PARTY_NOTICES.md.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Iterable, Sequence

from PIL import Image, ImageDraw, ImageFont, ImageOps


@dataclass(frozen=True)
class BeadColor:
    code: str
    name: str
    rgb: tuple[int, int, int]


# Perler reference RGB values and codes adapted from the MIT-licensed
# Melty-Beads-Converter repository's Hama/Perler/Nabbi palette workbook.
PERLER_PALETTE: tuple[BeadColor, ...] = (
    BeadColor("P18", "Black", (0, 0, 0)),
    BeadColor("P92", "Dark Grey", (95, 100, 100)),
    BeadColor("P17", "Grey", (150, 155, 160)),
    BeadColor("P01", "White", (255, 255, 255)),
    BeadColor("P03", "Yellow", (255, 235, 55)),
    BeadColor("P56", "Pastel Yellow", (245, 240, 155)),
    BeadColor("P02", "Cream", (240, 230, 195)),
    BeadColor("P57", "Cheddar", (250, 200, 85)),
    BeadColor("P90", "Butterscotch", (240, 150, 110)),
    BeadColor("P35", "Tan", (205, 165, 135)),
    BeadColor("P12", "Brown", (110, 90, 85)),
    BeadColor("P20", "Rust", (165, 90, 90)),
    BeadColor("P21", "Light Brown", (160, 130, 95)),
    BeadColor("P88", "Raspberry", (190, 70, 115)),
    BeadColor("P05", "Red", (205, 70, 90)),
    BeadColor("P04", "Orange", (255, 115, 80)),
    BeadColor("P38", "Magenta", (255, 60, 130)),
    BeadColor("P59", "Hot Coral", (255, 90, 115)),
    BeadColor("P63", "Blush", (255, 150, 160)),
    BeadColor("P33", "Peach", (250, 205, 195)),
    BeadColor("P06", "Bubble Gum", (240, 130, 175)),
    BeadColor("P83", "Pink", (240, 95, 165)),
    BeadColor("P55", "Pastel Pink", (215, 155, 200)),
    BeadColor("P79", "Light Pink", (245, 200, 230)),
    BeadColor("P54", "Pastel Lavender", (155, 135, 205)),
    BeadColor("P62", "Turquoise", (5, 150, 205)),
    BeadColor("P70", "Periwinkle", (85, 125, 185)),
    BeadColor("P09", "Light Blue", (45, 130, 200)),
    BeadColor("P08", "Dark Blue", (35, 80, 145)),
    BeadColor("P60", "Plum", (175, 90, 160)),
    BeadColor("P07", "Purple", (120, 95, 155)),
    BeadColor("P52", "Pastel Blue", (90, 160, 205)),
    BeadColor("P58", "Toothpaste", (160, 215, 225)),
    BeadColor("P53", "Pastel Green", (135, 210, 145)),
    BeadColor("P61", "Kiwi Lime", (125, 210, 80)),
    BeadColor("P10", "Dark Green", (40, 140, 100)),
    BeadColor("P91", "Parrot Green", (0, 150, 165)),
    BeadColor("P11", "Light Green", (75, 195, 180)),
    BeadColor("P80", "Bright Green", (115, 185, 115)),
)

with Path(__file__).with_name("mard_palette.json").open(encoding="utf-8") as _palette_file:
    _MARD_PALETTE_DATA = json.load(_palette_file)
MARD_PALETTE: tuple[BeadColor, ...] = tuple(
    BeadColor(
        code=item["code"],
        name="",
        rgb=tuple(item["rgb"]),
    )
    for item in _MARD_PALETTE_DATA["colors"]
)

SUPPORTED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff"}
D65_WHITE = (0.95047, 1.00000, 1.08883)


def _srgb_channel_to_linear(value: int) -> float:
    channel = value / 255.0
    if channel <= 0.04045:
        return channel / 12.92
    return ((channel + 0.055) / 1.055) ** 2.4


def rgb_to_lab(rgb: tuple[int, int, int]) -> tuple[float, float, float]:
    """Convert an 8-bit sRGB triplet to CIE L*a*b* under D65."""
    red, green, blue = (_srgb_channel_to_linear(value) for value in rgb)
    x = (red * 0.4124564 + green * 0.3575761 + blue * 0.1804375) / D65_WHITE[0]
    y = (red * 0.2126729 + green * 0.7151522 + blue * 0.0721750) / D65_WHITE[1]
    z = (red * 0.0193339 + green * 0.1191920 + blue * 0.9503041) / D65_WHITE[2]
    delta = 6 / 29

    def lab_f(value: float) -> float:
        if value > delta**3:
            return value ** (1 / 3)
        return value / (3 * delta**2) + 4 / 29

    fx, fy, fz = lab_f(x), lab_f(y), lab_f(z)
    return (116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz))


@lru_cache(maxsize=4)
def _palette_lab(palette: tuple[BeadColor, ...]) -> tuple[tuple[BeadColor, tuple[float, float, float]], ...]:
    return tuple((color, rgb_to_lab(color.rgb)) for color in palette)


def delta_e_2000(lab1: tuple[float, float, float], lab2: tuple[float, float, float]) -> float:
    """CIEDE2000 perceptual color difference for two Lab colors."""
    lightness1, a1, b1 = lab1
    lightness2, a2, b2 = lab2
    chroma1 = math.hypot(a1, b1)
    chroma2 = math.hypot(a2, b2)
    mean_chroma = (chroma1 + chroma2) / 2
    mean_chroma7 = mean_chroma**7
    g = 0.5 * (1 - math.sqrt(mean_chroma7 / (mean_chroma7 + 25**7)))

    adjusted_a1 = (1 + g) * a1
    adjusted_a2 = (1 + g) * a2
    adjusted_c1 = math.hypot(adjusted_a1, b1)
    adjusted_c2 = math.hypot(adjusted_a2, b2)
    hue1 = math.degrees(math.atan2(b1, adjusted_a1)) % 360 if adjusted_c1 else 0.0
    hue2 = math.degrees(math.atan2(b2, adjusted_a2)) % 360 if adjusted_c2 else 0.0

    delta_lightness = lightness2 - lightness1
    delta_chroma = adjusted_c2 - adjusted_c1
    if adjusted_c1 * adjusted_c2 == 0:
        delta_hue_angle = 0.0
    else:
        hue_difference = hue2 - hue1
        if abs(hue_difference) <= 180:
            delta_hue_angle = hue_difference
        elif hue_difference > 180:
            delta_hue_angle = hue_difference - 360
        else:
            delta_hue_angle = hue_difference + 360
    delta_hue = 2 * math.sqrt(adjusted_c1 * adjusted_c2) * math.sin(math.radians(delta_hue_angle / 2))

    mean_lightness = (lightness1 + lightness2) / 2
    mean_adjusted_chroma = (adjusted_c1 + adjusted_c2) / 2
    if adjusted_c1 * adjusted_c2 == 0:
        mean_hue = hue1 + hue2
    elif abs(hue1 - hue2) <= 180:
        mean_hue = (hue1 + hue2) / 2
    elif hue1 + hue2 < 360:
        mean_hue = (hue1 + hue2 + 360) / 2
    else:
        mean_hue = (hue1 + hue2 - 360) / 2

    t = (
        1
        - 0.17 * math.cos(math.radians(mean_hue - 30))
        + 0.24 * math.cos(math.radians(2 * mean_hue))
        + 0.32 * math.cos(math.radians(3 * mean_hue + 6))
        - 0.20 * math.cos(math.radians(4 * mean_hue - 63))
    )
    delta_theta = 30 * math.exp(-(((mean_hue - 275) / 25) ** 2))
    mean_chroma7 = mean_adjusted_chroma**7
    rotation_chroma = 2 * math.sqrt(mean_chroma7 / (mean_chroma7 + 25**7))
    scale_lightness = 1 + 0.015 * ((mean_lightness - 50) ** 2) / math.sqrt(20 + (mean_lightness - 50) ** 2)
    scale_chroma = 1 + 0.045 * mean_adjusted_chroma
    scale_hue = 1 + 0.015 * mean_adjusted_chroma * t
    rotation_term = -math.sin(math.radians(2 * delta_theta)) * rotation_chroma

    l_term = delta_lightness / scale_lightness
    c_term = delta_chroma / scale_chroma
    h_term = delta_hue / scale_hue
    return math.sqrt(max(0.0, l_term**2 + c_term**2 + h_term**2 + rotation_term * c_term * h_term))


@lru_cache(maxsize=65536)
def closest_palette_color(rgb: tuple[int, int, int], palette: tuple[BeadColor, ...]) -> BeadColor:
    """Choose the closest available bead color using perceptual CIEDE2000."""
    lab = rgb_to_lab(rgb)
    return min(_palette_lab(palette), key=lambda item: delta_e_2000(lab, item[1]))[0]


def closest_perler_color(rgb: tuple[int, int, int]) -> BeadColor:
    return closest_palette_color(rgb, PERLER_PALETTE)


def grid_height_for(size: tuple[int, int], grid_width: int) -> int:
    width, height = size
    if width <= 0 or height <= 0 or grid_width <= 0:
        raise ValueError("Image dimensions and grid width must be positive")
    return max(1, round(grid_width * height / width))


def load_font(size: int, *, bold: bool = False) -> ImageFont.ImageFont:
    path = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    try:
        return ImageFont.truetype(path, size=size)
    except OSError:
        return ImageFont.load_default()


def sample_beads(
    image: Image.Image,
    grid_width: int,
    *,
    palette: tuple[BeadColor, ...] = PERLER_PALETTE,
    max_colors: int | None = None,
) -> list[list[BeadColor]]:
    """Area-average to the bead grid, optionally reduce colors, then match a palette."""
    source = ImageOps.exif_transpose(image).convert("RGB")
    grid_height = grid_height_for(source.size, grid_width)
    # BOX sampling makes each bead represent its source-area average and avoids
    # introducing the speckle that error-diffusion dithering can create.
    sampled = source.resize((grid_width, grid_height), Image.Resampling.BOX)
    if max_colors is not None:
        if not 1 <= max_colors <= 256:
            raise ValueError("max_colors must be between 1 and 256")
        # Median-cut keeps the image's dominant regions coherent before mapping
        # those color clusters to the chosen real bead palette.
        quantized = sampled.quantize(
            colors=max_colors,
            method=Image.Quantize.MEDIANCUT,
            dither=Image.Dither.NONE,
        )
        sampled = quantized.convert("RGB")
    sampled_pixels = sampled.load()
    pixels = [
        closest_palette_color(sampled_pixels[x, y], palette)
        for y in range(grid_height)
        for x in range(grid_width)
    ]
    return [pixels[row * grid_width : (row + 1) * grid_width] for row in range(grid_height)]


def _centered_text(
    draw: ImageDraw.ImageDraw,
    center_x: int,
    center_y: int,
    text: str,
    font: ImageFont.ImageFont,
    fill: tuple[int, int, int],
) -> None:
    box = draw.textbbox((0, 0), text, font=font)
    width, height = box[2] - box[0], box[3] - box[1]
    draw.text((center_x - width / 2 - box[0], center_y - height / 2 - box[1]), text, font=font, fill=fill)


def render_bead_chart(
    grid: Sequence[Sequence[BeadColor]],
    destination: Path,
    *,
    source_label: str,
    bead_px: int = 22,
    palette_name: str = "Perler",
) -> Counter[str]:
    """Render a labeled, printable bead chart and return per-code counts."""
    if not grid or not grid[0] or bead_px < 10:
        raise ValueError("A non-empty grid and bead_px >= 10 are required")
    rows, columns = len(grid), len(grid[0])
    if any(len(row) != columns for row in grid):
        raise ValueError("Bead grid rows must all have the same width")

    counts: Counter[str] = Counter(bead.code for row in grid for bead in row)
    color_by_code = {bead.code: bead for row in grid for bead in row}
    total_beads = rows * columns

    left, top, right = 82, 106, 56
    board_width, board_height = columns * bead_px, rows * bead_px
    legend_colors = [color_by_code[code] for code in counts]
    legend_colors.sort(key=lambda bead: (-counts[bead.code], bead.code))
    legend_columns = 3
    legend_rows = math.ceil(len(legend_colors) / legend_columns)
    legend_row_height = 31
    legend_top = top + board_height + 64
    legend_bottom = legend_rows * legend_row_height + 58
    canvas_width = left + board_width + right
    canvas_height = legend_top + legend_bottom

    canvas = Image.new("RGB", (canvas_width, canvas_height), (249, 248, 245))
    draw = ImageDraw.Draw(canvas)
    title_font = load_font(24, bold=True)
    subtitle_font = load_font(13)
    axis_font = load_font(10, bold=True)
    cell_font = load_font(max(7, round(bead_px * 0.39)), bold=True)
    legend_font = load_font(12)
    footer_font = load_font(11)

    safe_source_label = source_label.encode("ascii", "ignore").decode("ascii") or "Source image"
    draw.text((left, 26), f"{palette_name.upper()} BEAD PATTERN", font=title_font, fill=(35, 35, 39))
    draw.text(
        (left, 62),
        f"{safe_source_label}  |  {columns} x {rows} cells  |  {total_beads:,} beads  |  1-based axes",
        font=subtitle_font,
        fill=(80, 80, 85),
    )

    # Paint the one-bead-per-cell mosaic at nearest-neighbour scale.
    tiny_board = Image.new("RGB", (columns, rows))
    tiny_board.putdata([bead.rgb for row in grid for bead in row])
    board = tiny_board.resize((board_width, board_height), Image.Resampling.NEAREST)
    canvas.paste(board, (left, top))

    # Every cell gets a light rule; 10-bead intervals are emphasized.
    for column in range(columns + 1):
        line_x = left + column * bead_px
        major = column % 10 == 0 or column == columns
        draw.line(
            (line_x, top, line_x, top + board_height),
            fill=(55, 55, 58) if major else (165, 165, 165),
            width=2 if major else 1,
        )
    for row in range(rows + 1):
        line_y = top + row * bead_px
        major = row % 10 == 0 or row == rows
        draw.line(
            (left, line_y, left + board_width, line_y),
            fill=(55, 55, 58) if major else (165, 165, 165),
            width=2 if major else 1,
        )

    # Put the Perler code inside each square so close shades remain distinguishable.
    for y, row in enumerate(grid):
        for x, bead in enumerate(row):
            luminance = 0.2126 * bead.rgb[0] + 0.7152 * bead.rgb[1] + 0.0722 * bead.rgb[2]
            text_color = (20, 20, 20) if luminance > 150 else (255, 255, 255)
            _centered_text(
                draw,
                left + x * bead_px + bead_px // 2,
                top + y * bead_px + bead_px // 2,
                bead.code,
                cell_font,
                text_color,
            )

    # Axis marks: column numbers along the top, row numbers on the left.
    for column in range(0, columns, 10):
        _centered_text(
            draw,
            left + column * bead_px + bead_px // 2,
            top - 13,
            str(column + 1),
            axis_font,
            (55, 55, 60),
        )
    for row in range(0, rows, 10):
        _centered_text(
            draw,
            left - 32,
            top + row * bead_px + bead_px // 2,
            str(row + 1),
            axis_font,
            (55, 55, 60),
        )

    draw.text((left, legend_top), "PALETTE AND BEAD COUNTS", font=title_font, fill=(35, 35, 39))
    legend_y = legend_top + 39
    legend_column_width = board_width // legend_columns
    for index, bead in enumerate(legend_colors):
        column = index % legend_columns
        row = index // legend_columns
        x = left + column * legend_column_width
        y = legend_y + row * legend_row_height
        swatch_box = (x, y + 3, x + 22, y + 23)
        draw.rectangle(swatch_box, fill=bead.rgb, outline=(60, 60, 60), width=1)
        color_label = f"{bead.code} {bead.name}".strip()
        draw.text(
            (x + 30, y + 2),
            f"{color_label}  -  {counts[bead.code]:,}",
            font=legend_font,
            fill=(45, 45, 50),
        )

    footer_y = legend_y + legend_rows * legend_row_height + 8
    draw.text(
        (left, footer_y),
        f"{palette_name} RGB reference; closest-color match in CIEDE2000 Lab, no dithering. Verify physical colors before buying.",
        font=footer_font,
        fill=(95, 95, 98),
    )
    destination.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(destination, format="PNG", optimize=True)
    return counts


def upscale_wallpaper(source: Path, destination: Path, scale: int = 2) -> tuple[int, int]:
    """Make a high-quality Lanczos enlargement without cropping or changing ratio."""
    if scale < 1:
        raise ValueError("Scale must be at least 1")
    with Image.open(source) as opened:
        icc_profile = opened.info.get("icc_profile")
        image = ImageOps.exif_transpose(opened).convert("RGB")
    size = (image.width * scale, image.height * scale)
    upscaled = image.resize(size, Image.Resampling.LANCZOS)
    destination.parent.mkdir(parents=True, exist_ok=True)
    save_options: dict[str, object] = {
        "format": "JPEG",
        "quality": 96,
        "subsampling": 0,
        "optimize": True,
        "progressive": True,
    }
    if icc_profile:
        save_options["icc_profile"] = icc_profile
    upscaled.save(destination, **save_options)
    return size


def _source_images(input_path: Path) -> list[Path]:
    if input_path.is_file():
        if input_path.suffix.lower() not in SUPPORTED_EXTENSIONS:
            raise ValueError(f"Unsupported image type: {input_path.suffix}")
        return [input_path]
    if not input_path.is_dir():
        raise FileNotFoundError(input_path)
    return sorted(
        (path for path in input_path.iterdir() if path.is_file() and path.suffix.lower() in SUPPORTED_EXTENSIONS),
        key=lambda path: path.name,
    )


def _write_counts_csv(records: Iterable[dict[str, object]], destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(
            stream,
            fieldnames=("source_file", "grid_width", "grid_height", "total_beads", "color_code", "color_name", "rgb_hex", "count"),
        )
        writer.writeheader()
        writer.writerows(records)


def _write_processing_notes(
    destination: Path,
    *,
    grid_width: int,
    scale: int,
    files: int,
    source_sizes: set[tuple[int, int]],
    grid_sizes: set[tuple[int, int]],
) -> None:
    def size_list(sizes: set[tuple[int, int]]) -> str:
        return ", ".join(f"{width} × {height}" for width, height in sorted(sizes))

    grid_summary = ", ".join(
        f"{width} × {height}（{width * height:,} 颗/张）"
        for width, height in sorted(grid_sizes)
    )
    target_sizes = {(width * scale, height * scale) for width, height in source_sizes}
    notes = f"""# 处理说明 / Processing notes

共处理 **{files}** 张源图。原图未被覆盖。

## 4K 手机壁纸
- 源图尺寸：{size_list(source_sizes)} 像素；输出尺寸：{size_list(target_sizes)} 像素（宽 × 高）。
- 方法：按原图宽高各放大 {scale} 倍；Pillow Lanczos 高质量重采样，JPEG 质量 96；不裁切、不补边。
- 说明：这是分辨率放大，不是生成式 AI 超分；插值不会凭空恢复源图中不存在的细节。输出保留各自原始长宽比；本批 1080 × 2400 图输出 2160 × 4800，为 4K 级竖屏尺寸，非 16:9 UHD。

## 拼豆图纸
- 网格：{grid_summary}；宽度设为 {grid_width} 格，高度按每张源图比例计算。
- 颜色：Perler 参考色表（共 {len(PERLER_PALETTE)} 色）；按每格区域平均取样，再用 CIEDE2000 感知色差匹配，不加抖动。图纸内含色号、十格坐标线和颜色数量。
- `bead_counts.csv`：逐张列出色号与所需颗数。实际塑料颗粒受批次、光线和屏幕影响，颜色仅作近似参考；大批量制作前先核对实体色卡。

## 参考 GitHub 项目
- 拼豆转换：<https://github.com/miguelbeltrancastro/Melty-Beads-Converter>（MIT；参考其像素化、调色板匹配和颜色统计思路）。
- AI 超分辨率替代方案：<https://github.com/xinntao/Real-ESRGAN>（BSD-3-Clause；本次没有使用生成式模型，4K 输出使用 Lanczos 放大以避免改动画面内容）。
"""
    destination.write_text(notes, encoding="utf-8")


def convert_batch(input_path: Path, output_path: Path, *, grid_width: int = 54, bead_px: int = 22, scale: int = 2) -> list[Path]:
    sources = _source_images(input_path)
    if not sources:
        raise ValueError(f"No supported images found in {input_path}")

    four_k_dir = output_path / "4K_wallpapers"
    beads_dir = output_path / "拼豆图纸"
    records: list[dict[str, object]] = []
    outputs: list[Path] = []
    source_sizes: set[tuple[int, int]] = set()
    grid_sizes: set[tuple[int, int]] = set()

    for source in sources:
        with Image.open(source) as opened:
            image = ImageOps.exif_transpose(opened).convert("RGB")
            original_width, original_height = image.size
            grid = sample_beads(image, grid_width)
        grid_height = len(grid)
        source_sizes.add((original_width, original_height))
        grid_sizes.add((grid_width, grid_height))

        four_k_path = four_k_dir / f"{source.stem}_4K_{original_width * scale}x{original_height * scale}.jpg"
        bead_path = beads_dir / f"{source.stem}_拼豆图纸_{grid_width}x{grid_height}.png"
        upscaled_size = upscale_wallpaper(source, four_k_path, scale=scale)
        counts = render_bead_chart(grid, bead_path, source_label=source.stem.split("-", 1)[0], bead_px=bead_px)
        outputs.extend((four_k_path, bead_path))

        for color in PERLER_PALETTE:
            count = counts.get(color.code, 0)
            if count:
                records.append(
                    {
                        "source_file": source.name,
                        "grid_width": grid_width,
                        "grid_height": grid_height,
                        "total_beads": grid_width * grid_height,
                        "color_code": color.code,
                        "color_name": color.name,
                        "rgb_hex": "#%02X%02X%02X" % color.rgb,
                        "count": count,
                    }
                )
        print(
            f"{source.name}: {original_width}x{original_height} -> {upscaled_size[0]}x{upscaled_size[1]}; "
            f"bead grid {grid_width}x{grid_height} ({grid_width * grid_height:,} beads, {len(counts)} colors)"
        )

    _write_counts_csv(records, beads_dir / "bead_counts.csv")
    _write_processing_notes(
        output_path / "处理说明.md",
        grid_width=grid_width,
        scale=scale,
        files=len(sources),
        source_sizes=source_sizes,
        grid_sizes=grid_sizes,
    )
    return outputs


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Create Perler bead charts and 2x high-resolution wallpapers.")
    parser.add_argument("input", type=Path, help="An image file or a directory of images")
    parser.add_argument("output", type=Path, help="Output directory")
    parser.add_argument("--grid-width", type=int, default=54, help="Number of beads across; default: 54")
    parser.add_argument("--bead-px", type=int, default=22, help="Rendered pixels per bead in the chart; default: 22")
    parser.add_argument("--scale", type=int, default=2, help="Integer upscale factor; default: 2")
    return parser


def main() -> None:
    args = build_parser().parse_args()
    if args.grid_width <= 0:
        raise SystemExit("--grid-width must be positive")
    if args.bead_px < 10:
        raise SystemExit("--bead-px must be at least 10")
    if args.scale < 1:
        raise SystemExit("--scale must be at least 1")
    convert_batch(args.input, args.output, grid_width=args.grid_width, bead_px=args.bead_px, scale=args.scale)


if __name__ == "__main__":
    main()
