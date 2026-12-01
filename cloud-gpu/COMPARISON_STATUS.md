# 视频比较：分支调查与验证状态（2026-12-01）

## 输入和交付边界

用户指定的 `d4a4b4535dbaf5b7eba8e0e138716ea5.mp4` 在所连接的 Google Drive 中有同名文件，约 6.291 秒、576×1280。Windows 的 `I:\我的云端硬盘\...` 是本机挂载路径，不能直接在云端使用。运行时需要把它通过用户自己的 Drive 挂载或 Kaggle 私有数据集传入；**不要把原视频、凭据或运行产物提交到仓库**。现有 Bubu 管线使用三张关键帧和竖屏背景，并不会自动读取这段 MP4，也不能假定它生成的内容就是该视频的复刻。

## 远端分支调查

检查了 origin 当前全部 22 个分支的分支头及文件树（包括 main、media-out）。与本任务直接相关的是 `arena/13373733-leanrea` 的 `cloud-gpu/`、视频脚本与 relay；其他分支可能含有名称为 Colab/Kaggle 的脚本，但例如 `arena/b5b0a1ef-leanrea` 的 Colab 脚本是 ESM2 蛋白特征提取，不是该视频生成器。不能直接合并所有分支解决此任务。

## 可证实的运行记录

- Kaggle GPU 的 [retry 7 报告](https://drive.google.com/file/d/1I70ppDZzmTaqLVdzA2mbALuis1SZWXGS/view) 显示运行被取消；GPU0 报 attention mask 形状错误；另一路 Wan 推理仅到 1/28。不能称为视频成功。历史控制器把 GPU kernel 时限截为 1200 秒，即使配置要求 8400 秒；该限制与报告约 20 分钟后取消的现象一致，但不能仅凭日志断言它是唯一原因。
- [retry 6 报告](https://drive.google.com/file/d/1c0tutJ91ninHtQfO_bc0GNsdnP3W_a4v/view) 为排队超时后 `pushed_async`，上传包仅 69 字节；Actions 显示成功也不代表视频生成成功。
- 另有 [旧 Colab GPU Notebook](https://colab.research.google.com/drive/1a38Rl25AFzEkrh4eL-6nqqFzP2NjsTIA)，但本次没有看到它执行成功或完成对指定视频的生成证据。
- 现有视频模型脚本依赖 CUDA、显式 `.cuda()` 和 CUDA 光流。Kaggle 选择 TPU 不会让它在 TPU 上运行；真实 TPU 版本需要兼容 TPU 的模型和依赖、独立迁移与实机验证。不能把 CPU 或 GPU 结果标作 TPU。

## 本次修正

`gpu_ctl.py` 不再悄悄把 kernel 时限压到 1200 秒；可通过 `kernel_timeout_sec` 独立指定，缺省使用 `timeout_sec`。服务端仍可能拒绝超限请求，Actions 的 180 分钟上限也仍存在。等待任务超时、取消、输出下载失败或没有预期视频时视为失败，不上传空包；保存失败详情，避免旧输出混入。上传需要设置新的一次性会话 URI；当前仓库没有有效私有输入或会话，不能直接重跑。Bubu CUDA 脚本明确拒绝被当作 TPU 任务提交。

本机回归：`python -m unittest discover -s cloud-gpu/tests -v`。这些是模拟测试，不是 Kaggle/TPU/Colab 的实机生成测试，也没有评价视频质量。现有仅按非空 MP4 数量检验产物，仍需用 ffprobe、播放检查画面和音频，确认与源视频及需求匹配。

## 实机完成所需步骤

1. 明确以原视频复刻哪些内容、镜头/音轨是否保持，以及三种版本是否必须用同一模型。现有仓库包含不同任务，不能把旧 Bubu 关键帧当成指定视频的内容。
2. GPU：准备正确私有输入与新的 Drive 回传会话；修复 attention mask 兼容问题，先用低成本短片验证，再逐项运行、检查 GPU、视频、日志和实际回传。先审查 relay：现有实现将私有输入和短期凭据内嵌到私有 Kaggle notebook 源码，私有 notebook 的访问范围和残留需要用户确认；Actions cache 不应视作安全的凭据保管库，建议改用 GitHub Secrets 和安全的短期传输方案后再运行。
3. TPU：先选定真正支持 TPU 的视频模型和版本、实现并在 Kaggle TPU 上验证设备及输出；目前没有可证明成功的 TPU 视频管线。
4. Colab：由账户持有人在 Colab 分配 GPU、挂载 Drive 并执行对应 notebook；验证产物。当前会话无法直接创建或操控 Colab 运行时。
5. 三平台都完成后，将各版本分别存放，保留设备、模型、种子、耗时、帧率及参数，比较质量与一致性。不应将空包、原片拷贝、模拟结果或平台启动状态作为生成结果交付。

## 补充调查与实测（2026-12-01）

- 曾有另一次真实 [Kaggle 双 T4 生成成功记录](https://drive.google.com/file/d/1Vbzg1VSVOFbQd40WaYIOrqXoERLReq9s/view)，产出约 2.43 秒的视频；[交接文件](https://drive.google.com/file/d/1X0hx3r4ufjPHOqOC3_YbTi2oUaReX-8p/view)明确列出输入是 `4b6df704f2f718ba6b1c5a0b914d5a52.mp4`，而不是本次指定的 `d4a4b4535dbaf5b7eba8e0e138716ea5.mp4`。因此它证明历史 GPU 可用，但不是本次的成品。此前只说明失败记录不够完整，应以这里为准。
- 在本分支新建并推送了只读 Kaggle 访问探测，不提交原视频、不打印账号信息及凭据，也不创建 Kaggle kernel。实际 [Actions 运行 46549401286](https://github.com/hukeying85-ux/leanrea/actions/runs/46549401286) 在“No Kaggle credential accessible on this branch”步骤失败，未能发起配额请求。旧缓存位于 `arena/13373733-leanrea` 的分支作用域，不能假定新分支可读取。历史配额报告不能证明现在的配额或设备可用。
- 已连接的 Google Drive 只提供文件访问，不等于可启动或操控 Colab 运行时。本次没有 Kaggle/Colab 的新视频生成或 TPU 实机验证。若恢复当前分支的受控 Kaggle 访问，需要重新验证账号权限和配额，并单独解决输入、回传与视频模型；Colab 需要实际可用的运行时及执行入口。切勿在聊天中发送任何凭据。
