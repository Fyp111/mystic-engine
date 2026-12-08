# mystic-engine · 玄幻概念图解视频引擎

把一份**配方 JSON**变成一条竖屏 1080×1920 的玄幻概念图解视频（**文学设定拆解向**：玄幻/仙侠小说世界观 + 民俗文化知识，非现实指导）。
**配方写好之后，渲染全程本地、零网络、零 Token、确定性输出**——同配方永远同画面。

参考视觉风格：「域外魔尊讲道」系列概念图解（暗金粒子 + 打坐人形 + 修仙 HUD + 数据感字幕）。
选题文案从素材数据库抽取（[docs/DATA.md](docs/DATA.md)）：`data/concepts.json` 概念库 + `data/lexicon.json` 过审词表 + `tools/db_build.py` 双校验。

**内容流程六阶段**（[docs/CONTENT_PIPELINE.md](docs/CONTENT_PIPELINE.md)）：选题策划 → 剧本策划 → 内容校验（`tools/content_qc.py`：叙事结构/引文对校/口播时长/合规）→ 配方 → 技术 QC（`-m mystic qc`）→ 出片。两道闸都绿才出片。

## 快速开始

```bash
pip install pillow scipy   # scipy 仅 BGM 卡点检测需要

# 1. 静帧预览（不渲染视频）
python -m mystic preview recipes/mozong.json --times 2 10 25 40

# 2. 自动质检：时间轴 lint + 布局重叠检测 + 每拍静帧蒙太奇
python -m mystic qc recipes/mozong.json
python -m mystic qc recipes/                 # 批量 lint 所有配方（体检用，跳过蒙太奇）

# 3. 渲染成片（--bgm 卡点律动 / --voice 旁白）
python -m mystic render recipes/mozong.json -o output/mozong.mp4 --bgm audio/bgm.m4a --portrait

# 4. QC 门控渲染：质检不过不出片（推荐接流水线）
python -m mystic make recipes/mozong.json -o output/mozong.mp4 --bgm audio/bgm.m4a --portrait
#    并行渲染：默认自动取性能核数，-j 可指定（-j 1 串行）；75s 竖屏全片约 4~5 分钟
python -m mystic make recipes/mozong.json -o output/mozong.mp4 --portrait -j 8

# 5. 音乐卡点同步：检测强拍 → 镜头切点吸附 → beat_times/bpm 回写配方（原地）
python -m mystic sync recipes/mozong.json --bgm audio/bgm.m4a

# 6. BGM 强拍检测 → beat_times（只打印/导出，不改配方）
python -m mystic beats audio/bgm.m4a --bpm 162 --out /tmp/beats.json
```

卡点原理：`sync` 把每镜起点吸附到最近强拍（±1.2s 容差）并重算 `dur` 保持无缝覆盖，
同时把强拍时间数组写入配方 `beat_times`——渲染时引擎每帧计算节拍脉冲
`_BEAT_PULSE`（强拍瞬间=1，0.6s 内指数衰减），驱动关键词发光、心脏搏动和
全局暖光闪（α≤20/255 的轻冲击），让每个强拍都看得见。BPM 不传则自相关自动估计。

## 流水线

```
配方 JSON（只声明变量：12 拍文本 + 原语 + 布局微调）
  → QC 门控（时间轴 lint / 关键词×主视觉重叠检测 / 静帧蒙太奇）
  → frame(t) 纯函数逐帧渲染（确定性随机，同 seed 同画面）
  → ffmpeg rawvideo 管道 → H.264 MP4（+ BGM 卡点音轨 / edge-tts 旁白）
```

做新一期的成本：**一份 JSON + 一条命令**。9 种主视觉原语复用，
新概念配图只需一次性走资产管线（SVG 线稿 → alpha 蒙版 → 运行时染色），之后零成本复用。

## 11 种主视觉原语

| 原语 | 语义 | 画面 |
|---|---|---|
| `gather` | 粒子汇聚成焦点（开场钩子） | 漏斗光雨 + 打坐人形 |
| `cover` | 封面：宣纸底 + 枯笔圆相 + 标题逐笔书写（右起竖排）+ 朱印落款 | 古书封面 |
| `armillary` | 浑天仪/罗盘线稿运转（三环透视+旋转刻度星点；罗盘变体 armillary_style=luopan），替代粒子雨、无粒子 | 仪器钩子 |
| `container` | 气运=水池容量比喻 | 碗形池 + 金雨 + 液面贴合碗壁 |
| `hook` | 硬抢：紫钩把金线从一人拽向另一人 | 双人 + 金束 + 紫钩 |
| `meridian` | 人体经络剖面 + 运池标注 | 放大人形 + 腰腹空腔 |
| `overflow` | 装不下/被抽走 | 紫色剖面 + 注入魔气 + 可配标签 |
| `flow` | 金色粒子流导流 | 双人间金束 |
| `keyword` | 全屏大字（过渡/金句/CTA） | 书法大字 + 金尘 |
| `tree` | 血脉之树（明渠/暗渠 + 渠宽标尺） | 树形资产 + 三代渠宽 |
| `heart` | 节拍搏动（反噬/情感高点） | 心脏资产 + 扩散光环 |

详见 [docs/PRIMITIVES.md](docs/PRIMITIVES.md)，配方写法见 [docs/RECIPE_GUIDE.md](docs/RECIPE_GUIDE.md)，
流水线设计思想见 [docs/PIPELINE.md](docs/PIPELINE.md)，体检与完善规划见 [docs/IMPROVEMENT_PLAN.md](docs/IMPROVEMENT_PLAN.md)。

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
- **Remotion**（63k★）：`frame(t)` 纯函数渲染、可视化回归测试（我们的 QC 蒙太奇）、spring 物理弹性入场（motion.py，源自 Reanimated 2）
- **MoneyPrinterTurbo**（142k★）：LLM 只做文案层，视觉资产缓存复用，边际成本趋零

## 目录结构

```
mystic/          引擎包（spec 数据层 / engine 渲染层 / qc 质检 / cli 流水线）
recipes/         配方示例（气运篇 / 血运篇 / 魔宗招人篇）
data/            素材数据库（概念库 / 过审词表 / 数据源登记）+ tools/db_build.py 校验
assets/          线稿 alpha 蒙版资产（运行时染色，vtracer 矢量化）
fonts/           霞鹜文楷（正文小字）+ 马善政楷书（关键词大字），均 SIL OFL 1.1
docs/            设计文档（PIPELINE / PRIMITIVES / RECIPE_GUIDE / DATA / IMPROVEMENT_PLAN）
```

## License

代码 MIT。字体霞鹜文楷、马善政楷书遵循 [SIL OFL 1.1](https://github.com/lxgw/LxgwWenKai)。
