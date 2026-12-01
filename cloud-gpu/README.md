# Cloud-GPU + Kaggle AI ($10/day) Zero-Leak Relay

> **现状提醒（2026-12-01）：** 下文包含原有设计目标，不代表本次已实测交付。近期运行失败或仅排队，且现有缓存与私有 Kaggle notebook 中的明文注入不能保证“零泄漏”。请先阅读 [分支调查与验证状态](COMPARISON_STATUS.md)，完成隐私审查再传入私有数据。

本目录提供沙盒受限网络环境下的 **Kaggle 双卡 GPU (`NvidiaTeslaT4` = 2×Tesla T4, 32 GB 显存)** 与 **Kaggle Benchmarks Model Proxy (`$10/day` 多模态 AI 额度)** 全自动零泄漏接力管线：

## 核心架构与隐私保证

1. **零明文隐私红线（适配 Public 仓库）**
   - 凭据（`KAGGLE_API_TOKEN`）、私有输入帧包（`PRIVATE_INPUTS_TAR_GZ`）与一次性 Google Drive 可续传上传会话 URI（`DRIVE_*_UPLOAD_URI`）均通过 `cloud-gpu/scripts/encrypt_secret.py` 进行 **RSA-4096-OAEP-SHA256 + AES-256-CBC + HMAC-SHA256** 混合信封加密（`cloud-gpu/secrets/*.enc`）。
   - `.github/workflows/gpu-relay.yml` 在内存盘中完成解密、将 `KAGGLE_API_TOKEN` 持久化于加密 Actions Cache（`~/.gpu-relay`），并**立即 `git rm` 销毁一次性信封**，从不将任何私人媒体、账号用户名、日志或产物写入 Git。

2. **Kaggle 双配额协同（GPU 配额 + `$10/day` AI 配额）**
   - **AI 额度层（0 秒 GPU 消耗）**：通过 `kaggle benchmarks auth -y` 自动签发短期 `MODEL_PROXY_URL` / `MODEL_PROXY_API_KEY`（支持 `google/gemini-3-flash-preview` 等多模态模型），执行渲染前参数规划与渲染后 5 帧时序条多模态选片。
   - **双卡 GPU 并行层（`2 × Tesla T4`）**：`cloud-gpu/scripts/kaggle_svd_ai_pipeline.py` 先单次拉取 `stabilityai/stable-video-diffusion-img2vid-xt` 纯 `fp16` 权重（约 4.6 GB），随后跨 `CUDA_VISIBLE_DEVICES=0` 与 `CUDA_VISIBLE_DEVICES=1` 双进程纯 FP16 直载显卡并行渲染多组候选片。
   - **本地终混对标封装**：`cloud-gpu/scripts/finalize_dog_replica.py` 将优选母片执行 Lanczos 几何对齐、双向块匹配运动补偿插帧（`minterpolate` 30 fps 精确帧数对齐）、`libx265` (`hvc1` / `bt709`) 重编码、原片 AAC 音轨逐比特流拷贝（`-c:a copy`），并输出左右并排逐帧对比视频与 5 帧时序对比表。

## 常用命令

```bash
# 1. 加密私有输入归档与一次性回传 URI
python3 cloud-gpu/scripts/encrypt_secret.py encrypt \
  --pubkey cloud-gpu/relay_pubkey.pem \
  --from-file /tmp/private_inputs.tar.gz \
  --out cloud-gpu/secrets/PRIVATE_INPUTS_TAR_GZ.enc

# 2. 入队 Kaggle 双卡 GPU + AI 任务
python3 cloud-gpu/scripts/gpu_ctl.py enqueue \
  --id i2v-dual-run \
  --provider kaggle \
  --mode run \
  --accelerator NvidiaTeslaT4 \
  --kernel-slug i2v-dual-gpu-runner \
  --script cloud-gpu/scripts/kaggle_svd_ai_pipeline.py \
  --script-args "--first-frame /tmp/first_frame.webp --source-strip /tmp/source_strip.jpg --out-dir /kaggle/working --steps 25 --max-candidates 4" \
  --timeout-sec 1080

# 3. 回传后本地 30fps 运动补偿插帧 + HEVC bt709 + 原片音轨封装 + 对比视频生成
.venv/bin/python cloud-gpu/scripts/finalize_dog_replica.py \
  --raw outputs/raw_best.mp4 \
  --source /path/to/source.mp4 \
  --out outputs/replica_final.mp4 \
  --compare outputs/replica_compare.mp4 \
  --sheet outputs/replica_sheet.jpg
```

---

## Part B：锁机位 2D 定格动画（B1/B2/B3 三版交付）

一条镜头，机位 100% 锁死（无摇、无推、无抖），全部动作由角色承担。

```bash
# 0. 先把三张关键帧的"外景"锁死（去掉 AI 生图之间的背景漂移）
.venv/bin/python cloud-gpu/lock_keyframe_scenery_v5.py \
  --assets-dir outputs_v5_kissfix_and_cloudgpu/_assets_B \
  --out-dir   /tmp/v5_work

# 1. 一次流式渲染出三个版本 + 核验图 + 质检报告（约 55 s / 201 帧）
.venv/bin/python cloud-gpu/render_v5_locked_meadow_local.py \
  --assets-dir /tmp/v5_work \
  --out-dir   outputs_v5_kissfix_and_cloudgpu
```

产出：`01_B1`（1920x1080 16:9 母带）、`02_B2`（1080x1920 9:16 满屏无缝）、
`03_B3`（576x1280 原版 1:1 构图，与 Part A 的 A2 对照）、`04_B4` 核验图、`05_B5` 质检 JSON。

### 为什么 9:16 要用"外扩底板"而不是"拼接"

把横屏动画带贴进另一张竖屏底图，永远会露馅：两张画不是同一幅画，天空渐变、山形、
草地笔触都不一样，调色匹配只能把接缝从"很硬"变成"很淡"，做不到"没有"。

真正的解法是让 9:16 底板**就是这幅画的外扩**（`_assets_B/kf1_portrait_9x16.png`）：
底板本来就有同一个天空、同一棵樱花树、同一个月亮，于是不需要拼接、也就不存在接缝，
只需要把两只熊重新合成上去（`vertical_stage_mask` + `landscape_to_plate`）。
熊的位置由 `fit_band_to_plate()` 多尺度模板匹配求得（scale 1.02, corr 0.84）。

### 关键帧背景必须锁死

AI 生图给的是三张"很像"的画，不是同一场景的三次渲染。直接做动作插值，背景会"沸腾"
（山形位移、月亮跳动、草叶重排），锁机位的说法就站不住。
`lock_keyframe_scenery_v5.py` 以第一张为准，把角色区之外的地景**逐比特替换**成第一张，
角色区内再补回底板的结构线。16:9 实测锁机位差分 = **0**（核验图最后一行为纯黑）。
