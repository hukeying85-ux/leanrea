import tempfile
import unittest
from pathlib import Path

from PIL import Image

from convert_wallpapers import (
    MARD_PALETTE,
    PERLER_PALETTE,
    closest_perler_color,
    convert_batch,
    delta_e_2000,
    grid_height_for,
    rgb_to_lab,
    sample_beads,
)


class ColorMatchingTests(unittest.TestCase):
    def test_lab_reference_points(self):
        black = rgb_to_lab((0, 0, 0))
        white = rgb_to_lab((255, 255, 255))
        self.assertAlmostEqual(black[0], 0.0, places=3)
        self.assertAlmostEqual(white[0], 100.0, places=2)

    def test_exact_palette_rgb_maps_to_its_code(self):
        for bead in PERLER_PALETTE:
            with self.subTest(code=bead.code):
                self.assertEqual(closest_perler_color(bead.rgb).code, bead.code)

    def test_grid_height_preserves_9_by_20_aspect_ratio(self):
        self.assertEqual(grid_height_for((1080, 2400), 54), 120)

    def test_non_positive_grid_width_is_rejected(self):
        with self.assertRaises(ValueError):
            grid_height_for((1080, 2400), 0)

    def test_ciede2000_reference_pair(self):
        # Published CIEDE2000 test pair; expected Delta E is 2.0425.
        difference = delta_e_2000((50.0, 2.6772, -79.7751), (50.0, 0.0, -82.7485))
        self.assertAlmostEqual(difference, 2.0425, places=4)

    def test_mard_palette_has_221_unique_codes(self):
        self.assertEqual(len(MARD_PALETTE), 221)
        self.assertEqual(len({bead.code for bead in MARD_PALETTE}), 221)

    def test_median_cut_respects_requested_color_cap(self):
        image = Image.new("RGB", (50, 20))
        image.putdata([(x * 5, (x * 13) % 256, (x * 29) % 256) for y in range(20) for x in range(50)])
        grid = sample_beads(image, 20, palette=MARD_PALETTE, max_colors=6)
        used_codes = {bead.code for row in grid for bead in row}
        self.assertLessEqual(len(used_codes), 6)


class BatchConversionTests(unittest.TestCase):
    def test_creates_upscale_chart_and_count_csv(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            source_directory = root / "source"
            output_directory = root / "out"
            source_directory.mkdir()

            Image.new("RGB", (9, 20), (255, 255, 255)).save(source_directory / "01-test.png")
            results = convert_batch(source_directory, output_directory, grid_width=9, bead_px=10, scale=2)

            self.assertEqual(len(results), 2)
            upscaled = output_directory / "4K_wallpapers" / "01-test_4K_18x40.jpg"
            chart = output_directory / "拼豆图纸" / "01-test_拼豆图纸_9x20.png"
            counts = output_directory / "拼豆图纸" / "bead_counts.csv"
            self.assertTrue(upscaled.is_file())
            self.assertTrue(chart.is_file())
            self.assertTrue(counts.is_file())
            with Image.open(upscaled) as image:
                self.assertEqual(image.size, (18, 40))
            with Image.open(chart) as image:
                self.assertGreater(image.width, 9 * 10)
                self.assertGreater(image.height, 20 * 10)


if __name__ == "__main__":
    unittest.main()
