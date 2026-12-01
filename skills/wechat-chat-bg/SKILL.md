---
name: wechat-chat-bg
description: 用生图模型批量做「微信聊天背景」（9:20 竖构图、情侣水彩双人、下半留白不挡键盘）和「情侣情头」（方形 1080×1080，和用户给的男版头像一一对应），产物直接上传 Google Drive。当用户说「做一套聊天背景」「生成微信背景 10 张」「把这个做成女生情头」「情侣头像对应一下」「男生在左女生在右」时使用。
---

# wechat-chat-bg：微信聊天背景 & 情侣情头

两个产物都服务于同一种请求：**用户给情侣水彩参考图 → 要一套能直接当微信聊天背景的壁纸，或一张和对方头像对应的情侣情头**。

铁律先行：

1. **比例靠传 `images` 保，不靠提示词。** 纯文生图长宽比不可控；把参考图传进 `images` 并在提示词里写死「Vertical 9:20」才能稳定出 688×1536。
2. **角色身份只能用源图裁切保证，AI 重画必漂。** 背景色、发丝、眼睛颜色都会变（见下文「两个教训」）。
3. **下半部分必须淡出留白。** 微信键盘盖住屏幕下三分之一左右，聊天气泡满屏滚动；人物脸必须在画面中上约 30–55% 高度，下半近白。

## 何时用 / 何时别用

- 用：情侣 / 双人水彩插画 → 聊天背景；男版头像参考 → 对应女生版（或互换）。
- 别用：要「和某张原作逐像素一样」（那叫裁切不是生成）；真人肖像；商用。

## 聊天背景 · 规格（三套 30 张已跑通）

| 项 | 约定 |
|---|---|
| 尺寸 | 688×1536，比例 0.4479（第三张参考图，用户明确点名） |
| 构图 | **男左女右**（用户明确要求）；两角色脸在中上区；视线默认朝向彼此（「眼神相互偏向彼此」），也可按用户改为看向镜头 |
| 下半 | 55%+ 近白 / 浅色渐变 + 高斯模糊，低对比、无细节 |
| 文字 | 一律无字、无水印、无 UI、无签名 |
| 画风 | 软水彩、high-key、淡暖光；参考用户给的两张单人白底图 + 一张全身场景图 |

角色固定串（男 / 女各一，整套 10 张原样带上）：

```
boy: tousled ash-brown hair with long bangs, tan dog ears with cream inner fur, blue-grey eyes
girl: long flaxen caramel hair with straight bangs, golden fox ears with fluffy white inner fur, olive-brown eyes with long lashes
```

提示词骨架（每张换场景，其余原样）：

```
Vertical 9:20 tall watercolor illustration, soft and airy high-key, <场景>. In the upper-middle of the frame,
a handsome boy (…固定串…) on the LEFT and a girl (…固定串…) on the RIGHT, both peeking over / lying on a
fluffy white duvet, their eyes turned toward each other gazing tenderly. The top of the frame is simple and pale.
The lower half of the frame fades into <白色被子/近白渐变> with almost no detail, clean and low contrast.
Minimal composition, lots of white space. Soft watercolor brush texture, dreamy high-key lighting.
No text, no letters, no watermark, no UI elements.
```

生成节奏：10 张一套，**分两批并行 5 张**；`offer_options=false`（大批量不给候选）；文件命名 `NN-场景.jpg`。
每批跑完拼一张 2×5 总览图（240×537 缩略 + 名），先自检再上 Drive。

已产出的三套（Drive 文件夹 id）：

| 套 | 主题 | 文件夹 |
|---|---|---|
| 01-甜蜜眼动 | 落日樱花 / 星空台灯 / 雨天窗台 / 雪夜窗前 等 10 场景 | `164OX_Rrs9XKIEKerr2-RppHohTBCGsFX` |
| 02-白底被窝 | 纯白底头探被子，全部看镜头方向变化 | `1k0MXAWuPgR73YSom5dpL4pp614VzVM6u` |
| 03-空灵晨光 | 高亮白 + 光束 + 细碎光点，按用户最后认可的构图 | `1n7XODHeSg6BwSJe-wmjtoJI_BZ-9MOrY` |

上 Drive：`create_file`（folder）新建 `微信聊天背景图-<主题>` → `upload_file` 10 张，命名 `微信聊天背景-<主题>-NN-<场景>.jpg`，description 里写主题和尺寸；`list_files` 核对数量。

## 情侣情头 · 流程（用户最终认可：背景同款版）

1. **先拿男版参考**（用户给）：量比例（一般不是正方形），**采样四角 RGB**（这组参考四角 ≈ 251–253，近白），量取景——这套示例男版 = 单人超近景特写：耳朵顶到上边缘被裁掉一点、眼睛大、双手抓白被子在下部、占满画幅。
2. **确定源**：
   - 用户要「和我的背景图一样」→ **从用户的聊天背景图本身裁女生**（本技能 assets 就是这么做的）；
   - 只要「对应男版 + 背景一致」→ 用同系列女生白底图裁；
   - 别用「画面相似但不同渲染」的图当女生源（见教训 1）。
3. **裁切方框**：
   - 先框女生整体（含耳朵尖部和手）估比例；场景图里女生区域常是竖长条（≈ 0.5 宽 × 0.38 高），**方框只能装下「脸 + 耳朵顶边 + 手/被子」**， ears-at-top-clipped，这正是男版的取景；
   - 男生在左侧常伸进方框（碎发 / 肩）：用一条 **42–46 px 软白渐变**（alpha 255→0 向画面内衰减）盖住左缘，不留痕；背景在该区域是近白或极淡光斑，渐变条天然融入；
   - 右缘就是图片右边缘时直接贴齐，别留白缝。
4. **背景**：方框外补色填充，颜色必须用男版四角实测 RGB（近白就填近白），**不要做径向/对角光晕**（高斯模糊的暖色多边形会糊成灰斑，已验证劣于纯白）；
   不足一方的留白保持纯白。
5. **输出**：1080×1080、JPG quality 95、sRGB。
6. **验收**：和男版参考并排摆一张对比图（`对比预览.jpg`），逐项看：背景白度一致 / 景别一致 / 眼睛完整 / 耳朵都被顶边裁一点点 / 没有男生残留 / 没有脏色块。
7. 上 Drive：`微信情侣头像`（`1ojANcgUOEUZJkqY9DGyxsJaqwgo1EIbQ`），命名 `微信情头-<性别>-<特色>.jpg`。

## 两个教训（都是用户反馈）

1. **「位置对了，但角色和我背景图不一样」**：第一次用白底单人女生图（684.jpeg）做女生情头，用户指出角色不像他背景图——因为那是两套不同渲染（平涂水彩白底 ≠ 空灵晨光细腻上色）。**要哪一套角色，就从哪一套源里裁**，不要凭印象选「长得像」的那张。
2. **「背景颜色不对」**：第二次对应男版换了裁切，但底色是暖米晨光，不是男版的近白。**背景色永远先采样男版四角再填**；给女生图单独加渐变光会和男版的纯白底穿帮。

## 常见坑

- generate_image 每轮上限 10 张，失败也计数；第 10 张留到最后发。
- 别把生图/裁切输出写进 `01-原片/` 之类会进 git 的原片目录；临时文件放 `/tmp`，成品放 `outputs/`（仓库里不进 git）。
- Drive 上传失败先 `list_files` 核对再补传；同名文件 Drive 不会自动覆盖，会新建一份。
- 一套聊天背景上 Drive 后记得把文件夹 id 写进本文件，下次直接复用。

## 本地产物（未进 git，仅工作区）

```
outputs/wechat-chat-bg/         01 甜蜜眼动（原图 688×1536 + 总览.jpg）
outputs/wechat-chat-bg-white/   02 白底被窝
outputs/wechat-chat-bg-airy/    03 空灵晨光（用户最终认可）
outputs/wechat-couple-avatar/   女生情头-背景同款.jpg（用户认可）+ 对应男版 + 靠紧右上 + 对比预览.jpg
```

assets/ 里放了三套总览图和最终认可的女生情头（预览用）。
