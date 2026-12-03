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

## 拼豆图纸要点（v6 像素风，对齐小红书「一二布布拼豆图纸合集」「尼克朱迪 实用版」）
v2–v5 走的是「照片量化」，被评「不清楚」两次。与参考图纸对比后，差距在 4 点，v6 都已改掉：

| | v2–v5（不清楚） | 小红书参考 / v6 |
|---|---|---|
| 内容 | 整个场景 54–58 列 | **只画一个角色头像/半身**，40–46 列 |
| 颜色 | 10–15 色，阴影渐变成斑点 | **6–9 个平涂色块**，无杂点 |
| 线条 | 胡须、毛发全变成黑点，五官反而丢了 | **连续 1 格黑描边**：剪影外圈 + 眼眶、瞳孔、鼻子、嘴 |
| 配色 | 粉耳朵被量化成和头同一种橘色 | 相邻区域必须用肉眼可分的色号 |

在 spec 里写 `"style": "pixel"`，就会走 `build_grid_pixel()`。它的流水线：
1. 在约等于原图的分辨率下工作（cell_px ≈ 原图宽 / 列数）。
2. ink 判定：L < 27，或者比高斯模糊后的周围暗 12 以上。
   - **不要**拿 mean-shift 图做比较基准，因为它会把粗黑线保留成黑的，导致所有真描边都被判掉。
3. 用 `stroke_px`（默认 4 个原图像素）的方块做开运算。
   - 实测：卡通描边宽 5–7 px，胡须和毛发排线宽 2–3 px。
   - 开运算后胡须消失，眼眶、瞳孔、鼻子、眉毛保留。
4. 格子 ink 占比大于 0.14 → 描边格；L < 28 的暗块占比大于 0.22 → 受保护的「五官」格（瞳孔、鼻头）。
5. 内部描边做 Zhang-Suen 细化，变成 1 格宽（`thin_cells`）。剪影外圈和五官格不参与细化。
6. 颜色在格子级做 kmeans，再用 `assign_distinct()` 映射到 MARD：
   - 亮度加权；
   - 两个差别明显的簇如果落到 ΔE < 12 的色号上，就把代价小的那个挪到下一个候选；
   - 源色接近中性灰时，惩罚彩度高的色号（否则夜景里的汤姆会变成紫褐色 M12）。
7. 收尾：众数滤波 → 删孤立描边点 → 合并稀有色。

spec 里每个角色可以加的提示：
```json
"bg": {"grabcut": true, "fg_poly": [[[0.08,0.0],[0.3,0.21],...]], "poly_exact": true,
       "lift": 12, "stroke_px": 4, "outline_thr": 0.14, "feature_thr": 0.22, "k": 9}
```
- **`fg_poly`**：手描的剪影多边形，坐标是裁切内 0–1 比例。
  - 只给 `fg_poly` 时，它作为 GrabCut 种子：多边形外是确定背景，内缩一圈是确定前景。
  - 再加 `poly_exact` 就直接用多边形本身，不跑 GrabCut。适用场景：沙发和汤姆同色（01）、杰瑞站在桌布上（03）、床头板（08）。
- **`lift`**：提亮暗部，用于夜景，避免毛发阴影被读成黑描边（10）。
- 其余规则照旧：
  - 每格写 MARD 色号；
  - 5 格细线、10 格粗线、红色中心线、四边行列号；
  - 描边统一用 H6 #2C2C2C；
  - 底部图例只列色块、色号和颗数。
- 自检方法：把 `*_成品预览.png` 拼成 5×2 小图看一眼。眼睛和鼻子在 300 px 宽的缩略图里还认得出来，才算合格。

## Kaggle relay 陷阱
- `gpu_ctl.py` 只把名字形如 `DRIVE_*_UPLOAD_URI`（RESULT 除外）的变量注入 kernel。v1 用 `DRIVE_CATMOUSE_BUNDLE_URI`，结果永远拿不到上传地址。
- TPU 镜像里 pip 一律 `--no-deps`，不要让 opencv 把 numpy 升级到和 jax 不兼容的版本。
- TpuV5E8 排队可能很久；作业要设置 `max_queued_sec`，排队超时就用本地 CPU 结果先交付。
