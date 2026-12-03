---
name: image-to-4k
description: Batch-convert local or Google Drive images into aspect-preserving 4K-class outputs. Use when the user asks to upscale phone wallpapers or many image files to 4K, including a Drive folder. The batch has no fixed image-count cap; verify the requested dimensions and be explicit that Lanczos resizing is not AI super-resolution.
---

# image-to-4k：批量图片转 4K 级图

Use the local script in this repository. It processes each image sequentially and does not overwrite its source.

## Batch quantity

- There is **no hard-coded image-count limit** in the script. It handles every supported image found directly inside the input directory in one run; the count is not capped at 10.
- Practical limits are runtime, available disk space, source/output size, and any upstream Drive/tool upload throughput. The upload connector accepts at most 100 MB per file; split uploads into smaller groups if necessary. This is a per-file limit, not a script batch-count limit.
- Supported formats: JPG/JPEG, PNG, WebP, TIF/TIFF. The current input scan is one directory level (not recursive).

## Procedure

1. Resolve the source folder and count the supported images before processing. For Google Drive, list the folder contents and download only the user's requested originals. Do not alter or replace the source files.
2. Preserve the original aspect ratio by default. For 1080 × 2400 mobile wallpaper, `--scale 2` yields **2160 × 4800**; do not silently crop to 16:9 UHD. If the user explicitly requests a fixed standard UHD canvas, confirm whether cropping or padding is preferred when it would change composition.
3. Run from the repository root:

   ```bash
   python -m pip install -r image_converter/requirements.txt
   python image_converter/convert_wallpapers.py INPUT_DIR OUTPUT_DIR --scale 2
   ```

4. The script writes one high-quality JPEG per input under `OUTPUT_DIR/4K_wallpapers/`. It uses Pillow Lanczos resampling, quality 96, and preserves an embedded ICC profile when present.
5. Verify that the output count matches the input count and spot-check output dimensions. Keep source and output folders separate. If asked to save to Drive, create a results subfolder alongside the originals and upload the outputs there.
6. State the method accurately: Lanczos increases pixel dimensions but does **not** infer new detail. Do not call it AI super-resolution. If the user explicitly needs AI restoration, use a suitable model such as [Real-ESRGAN](https://github.com/xinntao/Real-ESRGAN) only when its inference runtime and model weights are available, and label that as a separate AI result.

## Relevant project references

- [Real-ESRGAN](https://github.com/xinntao/Real-ESRGAN) for optional AI super-resolution.
- This repository's batch implementation and tests are in [`image_converter/convert_wallpapers.py`](./convert_wallpapers.py) and [`image_converter/test_convert_wallpapers.py`](./test_convert_wallpapers.py).
- Full link to the current working branch: <https://github.com/hukeying85-ux/leanrea/tree/arena/b6ff0b95-leanrea>.
