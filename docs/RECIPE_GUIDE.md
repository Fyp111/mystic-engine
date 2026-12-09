# 配方写作指南（RECIPE_GUIDE.md）

## 三段式版式（竖屏 270×480 逻辑坐标）

```
y 0-40    顶部：栏目名 + 页码
y 48-80   关键词（kw_y 默认 68；低于 60 会压到金框顶线，别往下调）
y 60-260  中部：主视觉（人形/池/树/心脏）
y 380-460 底部：字幕（1-3 行，超出会自动向上排）
```

从根上避免元素重叠：关键词放顶部、主视觉中部、字幕底部。
个别拍需要特殊构图时，用该拍的 `layout` 覆盖，不要动全局。

## 顶层字段（字幕模式）

| 字段 | 默认 | 说明 |
|---|---|---|
| `chapter` | 0 | 经典章号。>0 时 QC 按「§原文 + 逐字释义」对校字幕 |
| `subtitle_mode` | `pair` | `pair`=逐字对校；`narrative`=自由叙事字幕，跳过配对/溯源断言（仍保留章号风格校验） |

自由叙事配方即使带 `chapter`（如「道德经·一章」故事化解说），也须显式写 `"subtitle_mode": "narrative"`，
否则 QC 会把叙事字幕误判为 ERROR。

## 每拍字段

| 字段 | 必填 | 说明 |
|---|---|---|
| `t` / `dur` | ✅ | 开始秒数 / 时长。相邻拍无缝隙最好（QC 会警告空隙） |
| `kind` | ✅ | 9 种原语之一 |
| `text` | 建议 | 关键词，≤8 字（过长自动缩号，QC 会警告） |
| `caption` | 建议 | 字幕，`\n` 分行，每行 ≤22 字，≤3 行 |
| `color` | 可选 | gold/red/violet/cyan |
| `seed` | 可选 | 确定性随机种子，微调粒子分布用 |
| `mode` | 可选 | 原语变体（如 container 的 shallow/deep） |
| `note` | 可选 | 写稿注记，不渲染 |
| `layout` | 可选 | 该拍布局覆盖（见下） |

## 常用 layout 参数

- 通用：`kw_x`/`kw_y`/`kw_size`（关键词位置，**所有原语共用这一套键**）
- heart：`heart_cy` `heart_scale`
- container：`cont_top` `cont_bot` `cont_cw` `cont_rain_spread`
- tree：`tree_top` `tree_bot`；标尺标签硬编码「祖10/父5/孙2.5」语义可用
  （顶标「明渠：天给」画在 tree_top−14，而关键词底约 79 → `tree_top` 建议 ≥102，否则顶标被关键词压住）
- overflow：`overflow_cy` `overflow_scale` `overflow_label`（引线标注文字，默认"池子浅"）
- meridian：`merid_cy` `merid_scale` `merid_label`（默认"运池"）
- gather：`gather_funnel_y` `gather_person_cy` `gather_person_scale`

> ⚠️ 旧键 `tree_kw_y` / `heart_kw_y` / `gather_kw_size` 这类「原语前缀 + kw_*」已废弃：
> 统一版式上线后引擎只读 `kw_x/kw_y/kw_size`，写了不生效（关键词仍落默认槽）。
> QC 规则 R8 会告警，见到就删掉改用统一键。
>
> 竖屏下 `kw_y` 建议 ≥62：金框顶线在 56，关键词上沿 = kw_y − 字号/2，
> 设 50/52 会横穿边框（2026-12-09 体检实测）。

## 卡点（BGM）

```bash
python -m mystic beats audio/bgm.m4a --bpm 162 --seconds 80 --out /tmp/beats.json
```

把输出的数组粘进配方 `beat_times`，引擎按拍点指数衰减脉冲让关键词发光呼吸。

## 写一期的推荐流程

1. 定一个反常识论点（钩子），围绕它找 3 个可量化的数据点
2. 每个论点选一个原语：容量比喻→container，争夺→hook，机制剖面→meridian/overflow，血脉→tree，情感高点→heart
3. 先写 12 拍的 caption 文案（每拍讲一件事），再回头配 text 关键词
4. `python tools/content_qc.py --recipe ...` → `python -m mystic qc` → 看蒙太奇 → 调 layout → 再 qc
5. `python -m mystic make` 出片

模板：复制 recipes/mozong.json 改文本即可。

## 统一与美观（审美 checklist，content_qc 第 7-10 节强制检查）

原则来自 impeccable critique：层级先行、克制重复、色彩有语义、排版有节奏。逐条对照：

1. **同类镜头同基准**：各原语的关键词基准位（`*_kw_y` 等公共 layout 基准）全片必须一致（全部 68），个别拍刻意调才允许覆盖——QC 会比对所有出现值
2. **动效交给引擎轮换**：金句拍**不要**手写 `kw_variant`，引擎按出现序号自动轮换 frame/ink/column；显式写死同类同款 = 画面雷同，QC 直接告警
3. **色彩有语义**：暗金为基调（≥80% 拍数）；cyan=虚空/水（「无」系概念）、violet=对立冲突、red=警示（全片 ≤1 拍）。每拍换色 = 基调涣散
4. **字幕排版**：≤2 行、每行 ≤14 字为佳（22 是硬上限）；引号统一「」古籍风；句末标点同一风格；引原文必须逐字对校（content_qc 自动）
5. **留白呼吸拍**：全片最多 1 拍无字幕，必须有 `note` 注明是刻意留白——让金句或强动效独立呼吸
6. **侧注统一**：凡引原文句的拍都标 `side_text`（去标点原文，≤10 字）；总起拍/留白拍可空
7. **节奏**：单拍 5.7~6.8s 为宜（>9s 偏拖、<1.2s 闪太快）；相邻两拍不同 kind；同类 kind 全片 ≤3 次或靠变体轮换
8. **钩子**：开场第一句要有问句/悬念标记；经典原文栏目以逐字原文开场视同钩子（content_qc 自动豁免）

## 动效预设（motion.py）

每拍可用 `layout: {"ease": "..."}` 选缓动曲线（Manim rate_functions 同源，确定性不变）：
`linear / smooth / ease_out_cubic(默认) / rush_from / rush_into / there_and_back / bounce_out / wobble / pulse`。
常用组合：大字砸落用 `bounce_out`，开闸放水用 `wobble`，强拍一闪用 `pulse`，试探又缩回用 `there_and_back`。
