# mystic-engine · 玄幻概念图解视频引擎

把一份**配方 JSON**变成一条竖屏 1080×1920 的玄幻概念图解视频（修仙世界观科普向）。
**配方写好之后，渲染全程本地、零网络、零 Token、确定性输出**——同配方永远同画面。

参考视觉风格：「域外魔尊讲道」系列概念图解（暗金粒子 + 打坐人形 + 修仙 HUD + 数据感字幕）。

## 快速开始

```bash
pip install pillow scipy   # scipy 仅 BGM 卡点检测需要

# 1. 静帧预览（不渲染视频）
python -m mystic preview recipes/mozong.json --times 2 10 25 40

# 2. 自动质检：时间轴 lint + 布局重叠检测 + 每拍静帧蒙太奇
python -m mystic qc recipes/mozong.json

# 3. 渲染成片（--bgm 卡点律动 / --voice 旁白）
python -m mystic render recipes/mozong.json -o output/mozong.mp4 --bgm audio/bgm.m4a --portrait

# 4. QC 门控渲染：质检不过不出片（推荐接流水线）
python -m mystic make recipes/mozong.json -o output/mozong.mp4 --bgm audio/bgm.m4a --portrait

# 5. BGM 强拍检测 → beat_times（注入配方实现卡点）
python -m mystic beats audio/bgm.m4a --bpm 162 --seconds 80 --out /tmp/beats.json
```

## 流水线

```
配方 JSON（只声明变量：12 拍文本 + 原语 + 布局微调）
  → QC 门控（时间轴 lint / 关键词×主视觉重叠检测 / 静帧蒙太奇）
  → frame(t) 纯函数逐帧渲染（确定性随机，同 seed 同画面）
  → ffmpeg rawvideo 管道 → H.264 MP4（+ BGM 卡点音轨 / edge-tts 旁白）
```

做新一期的成本：**一份 JSON + 一条命令**。9 种主视觉原语复用，
新概念配图只需一次性走资产管线（SVG 线稿 → alpha 蒙版 → 运行时染色），之后零成本复用。

## 9 种主视觉原语

| 原语 | 语义 | 画面 |
|---|---|---|
| `gather` | 粒子汇聚成焦点（开场钩子） | 漏斗光雨 + 打坐人形 |
| `container` | 气运=水池容量比喻 | 碗形池 + 金雨 + 液面贴合碗壁 |
| `hook` | 硬抢：紫钩把金线从一人拽向另一人 | 双人 + 金束 + 紫钩 |
| `meridian` | 人体经络剖面 + 运池标注 | 放大人形 + 腰腹空腔 |
| `overflow` | 装不下/被抽走 | 紫色剖面 + 注入魔气 + 可配标签 |
| `flow` | 金色粒子流导流 | 双人间金束 |
| `keyword` | 全屏大字（过渡/金句/CTA） | 书法大字 + 金尘 |
| `tree` | 血脉之树（明渠/暗渠 + 渠宽标尺） | 树形资产 + 三代渠宽 |
| `heart` | 节拍搏动（反噬/情感高点） | 心脏资产 + 扩散光环 |

详见 [docs/PRIMITIVES.md](docs/PRIMITIVES.md)，配方写法见 [docs/RECIPE_GUIDE.md](docs/RECIPE_GUIDE.md)，
流水线设计思想见 [docs/PIPELINE.md](docs/PIPELINE.md)。

## 配方结构（30 秒上手）

```json
{
  "title": "魔宗招人篇",
  "header": "域外魔尊讲道·魔宗招人篇",
  "duration": 69.5,
  "bpm": 162.0,
  "beat_times": [0.32, 1.3, "..."],
  "beats": [
    {"t": 0, "dur": 5.5, "kind": "heart", "color": "red", "seed": 41,
     "text": "魔宗招人",
     "caption": "上期说到：人死之后，\n气运顺着血脉流回祖辈。\n那魔宗为什么还要拼命招人？",
     "layout": {"heart_cy": 148, "heart_kw_y": 52}}
  ]
}
```

每拍声明：时间点 `t` / 时长 `dur` / 原语 `kind` / 关键词 `text` / 字幕 `caption`（`\n` 分行）。
`layout` 可选，注入该拍专属布局参数覆盖全局（`heart_cy`、`cont_rain_spread`、`overflow_label` 等）。

## 设计原则

1. **零 Token**：渲染不调任何大模型。AI（可选）只参与写配方文案，画面生成成本为 0。
2. **确定性**：所有随机数用固定 seed，同配方同输出——可复现、可增量迭代。
3. **数据层与渲染层分离**：配方只声明"变变量"，不变骨架（暗金底/粒子语言/版式）由引擎提供。
4. **QC 前置**：人只看一眼蒙太奇 + lint 报告，替代逐帧人肉检查。

## 架构思想来源

借鉴了三个成熟开源项目的工程实践（调研笔记见 docs/PIPELINE.md）：

- **Manim**（95k★）：不变骨架 + 变量声明分离；Scene 即数据
- **Remotion**（63k★）：`frame(t)` 纯函数渲染、可视化回归测试（我们的 QC 蒙太奇）
- **MoneyPrinterTurbo**（142k★）：LLM 只做文案层，视觉资产缓存复用，边际成本趋零

## 目录结构

```
mystic/          引擎包（spec 数据层 / engine 渲染层 / qc 质检 / cli 流水线）
recipes/         配方示例（气运篇 / 血运篇 / 魔宗招人篇）
assets/          线稿 alpha 蒙版资产（运行时染色，vtracer 矢量化）
fonts/           霞鹜文楷（SIL OFL 1.1）
docs/            设计文档
```

## License

代码 MIT。字体霞鹜文楷遵循 [SIL OFL 1.1](https://github.com/lxgw/LxgwWenKai)。
