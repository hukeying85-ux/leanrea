---
name: pindou-4k-tpu
description: 图片 → 4K（Real-ESRGAN animevideov3，JAX 重写跑在 Kaggle TPU）+ 图片 → 小红书风拼豆图纸（MARD 221 色号逐格标注、5/10 格辅助线、中心线、用量表、成品预览）。当用户说「这张图转 4K」「做成拼豆图纸 / 拼豆图纸合集」「像小红书一二布布 / 尼克朱迪拼豆图纸那样」「只用 TPU 额度跑」时使用。
---

# pindou-4k-tpu：壁纸 → 4K + 拼豆图纸（只用 Kaggle TPU 额度，AI 额度 0 调用）

脚本都在 `cloud-gpu/scripts/`，本地 CPU 和 Kaggle TPU 共用同一套代码：

| 步骤 | 脚本 | 说明 |
|---|---|---|
| 4K | `upscale_4k.py --backend auto\|jax\|ncnn` | AI x2（realesr-animevideov3）→ Lanczos 到 2160×4800 → USM。`auto` 在 TPU/GPU 上用 `esr_jax.py`，否则 ncnn CPU（2 核约 40 s/张） |
| TPU 推理 | `esr_jax.py` | 直接读 ncnn `.param/.bin` 权重，SRVGGNetCompact 用 JAX 重写；与 ncnn 平均差 0.17/255。`--selftest` 自检 |
| 拼豆 | `beads_pattern.py --spec <spec.json>` | 裁主体 → 去背景（颜色门控 flood + 可选 GrabCut）→ Lab k-means → MARD 221 最近色 → 每格众数 → 描边保护 → 去噪/合并近色/合并稀有色 → SVG 图纸 + PNG + CSV + 用量 JSON |
| 封面 | `beads_cover.py` | 「拼豆图纸合集 N 款」小红书封面 |
| Kaggle 作业 | `kaggle_catmouse_4k_beads_tpu_v2.py` | TpuV5E8；从 Drive 公开文件夹拉原图，跑 4K + 拼豆 + 封面，zip 后 PUT 到 `DRIVE_*_UPLOAD_URI` |

## 拼豆图纸要点（对齐小红书「一二布布拼豆图纸合集」「尼克朱迪 实用版」）
- **小尺寸**：54–58 列，2.6 mm 小豆成品约 14–20 cm；10–15 色。颜色越少越好买、越好拼。
- **每格写色号**（MARD），深色格白字、浅色格深字；每 5 格细线、每 10 格粗线，红色虚线为中心线；四边都标行列号。
- **描边统一 H6 #2C2C2C**（比纯黑柔和），孤立描边点自动删掉（胡须噪点）。
- **只保留角色**：背景必须去干净，空白格不放豆。复杂场景（沙发、枕头、夜色窗）在 spec 里给提示：
  ```json
  "bg": {"grabcut": true, "bg_sides": "tr", "wb": 1.0,
         "fg_rects": [[0.1,0.12,0.5,0.5]], "bg_rects": [[0.84,0,1,0.36]]}
  ```
  `bg_sides` 必为背景的边；`fg_rects/bg_rects` 是裁切内 0–1 比例框；`wb` 用近灰像素做白平衡（台灯暖光下汤姆会被量化成紫褐色）。
  GrabCut 不要全局开：简单背景时它可能把奶白嘴套当背景吃掉（猫鼠06 的教训），逐张开。
- 场景太乱时直接换更紧的主体裁切（例如只做汤姆晚安脸），小红书的挂件图纸本来就只画一个角色。

## Kaggle relay 陷阱
- `gpu_ctl.py` 只把名字形如 `DRIVE_*_UPLOAD_URI`（RESULT 除外）的变量注入 kernel。v1 用 `DRIVE_CATMOUSE_BUNDLE_URI`，结果永远拿不到上传地址。
- TPU 镜像里 pip 一律 `--no-deps`，不要让 opencv 把 numpy 升级到和 jax 不兼容的版本。
- TpuV5E8 排队可能很久；作业要设置 `max_queued_sec`，排队超时就用本地 CPU 结果先交付。
