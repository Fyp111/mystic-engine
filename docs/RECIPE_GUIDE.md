# 配方写作指南（RECIPE_GUIDE.md）

## 三段式版式（竖屏 270×480 逻辑坐标）

```
y 0-40    顶部：栏目名 + 页码 + 关键词（kw_y 50 上下）
y 60-260  中部：主视觉（人形/池/树/心脏）
y 380-460 底部：字幕（1-3 行，超出会自动向上排）
```

从根上避免元素重叠：关键词放顶部、主视觉中部、字幕底部。
个别拍需要特殊构图时，用该拍的 `layout` 覆盖，不要动全局。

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

- 通用：`kw_x`/`kw_y`/`kw_size`（关键词位置）
- heart：`heart_cy` `heart_scale` `heart_kw_y` `heart_kw_size`
- container：`cont_top` `cont_bot` `cont_cw` `cont_rain_spread`
- tree：`tree_top` `tree_bot` `tree_kw_y`；标尺标签硬编码「祖10/父5/孙2.5」语义可用
- overflow：`overflow_cy` `overflow_scale` `overflow_label`（引线标注文字，默认"池子浅"）
- meridian：`merid_cy` `merid_scale` `merid_label`（默认"运池"）
- gather：`gather_funnel_y` `gather_person_cy` `gather_person_scale`

## 卡点（BGM）

```bash
python -m mystic beats audio/bgm.m4a --bpm 162 --seconds 80 --out /tmp/beats.json
```

把输出的数组粘进配方 `beat_times`，引擎按拍点指数衰减脉冲让关键词发光呼吸。

## 写一期的推荐流程

1. 定一个反常识论点（钩子），围绕它找 3 个可量化的数据点
2. 每个论点选一个原语：容量比喻→container，争夺→hook，机制剖面→meridian/overflow，血脉→tree，情感高点→heart
3. 先写 12 拍的 caption 文案（每拍讲一件事），再回头配 text 关键词
4. `python -m mystic qc` → 看蒙太奇 → 调 layout → 再 qc
5. `python -m mystic make` 出片

模板：复制 recipes/mozong.json 改文本即可。
