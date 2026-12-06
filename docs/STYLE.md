# 风格档与一键流水线（STYLE.md）

> 2026-12-06 起：全项目视觉规范收敛到 `mystic/style.json` 单一来源。
> 参考「人生股票化」模板化经验——换主题只换策划表，像素参数零散改代码的时代结束。

## mystic/style.json 是唯一风格真源

| 节 | 内容 | 谁读 |
|---|---|---|
| `fonts` | 正文字体（霞鹜文楷）、回退字体、无描边政策 | engine |
| `asset_norms` | 素材统一金色 / 亮度 / 光晕 / 线稿瘦身线宽 | engine |
| `subtitle` | §原文金行 + 释义白行 配对规范、字号行距 | engine + qc |
| `side_text` | 竖排题款模板「{pian}·第{cn}章」 | build_recipe |
| `prim_layouts` | 各原语像素版式预设（kw_y/scale/线宽…） | engine 注入 |
| `portrait_layout` | 竖屏三段式全局布局 | engine |
| `audio` | 默认 BGM | cli story |
| `qc` | 黄金帧容差等规则阈值 | qc + golden |

**改风格只改 style.json；配方永远不写像素参数。**

## 分层架构

```
策划表 plan_chN.json      语义：一句原文 ↔ 一句释义 ↔ 动效指派（策划人写）
        ↓ build_recipe.py
语义配方 chNN_story.json   语义字段：kind/text/caption/mode + 素材指名（无坐标）
        ↓ engine 按 prim_layouts 预设推导像素
成片                       QC 门控（风格规则库 + 内容审核）→ 渲染 → 黄金帧回归
```

## 一键出片

```bash
python3 -m mystic.cli story 1 -o output/daode01.mp4 --portrait
# 流程：配对溯源校验 → 语义配方 → QC 门控 + 内容审核 → 渲染 → 黄金帧回归
```

策划表缺失时自动跑 `tools/plan_chapter.py` 生成对齐初稿（须复核）。

## QC 规则库（历史反馈 → 自动断言）

| 规则 | 来源反馈 | 级别 |
|---|---|---|
| R1 字体文件存在性 | 字体发糊/回退毛笔体 | ERROR |
| R2 字幕 §原文+释义 配对 | "每帧=一句原文+一句解释" | ERROR |
| R3 原文/释义逐字溯源数据 | "不要乱解释/夹带私货" | ERROR |
| R4 正文拍动效覆盖 | "有的页面没动效" | WARN |
| R5 asset_slim 线宽统一 | "线条粗细不一致" | WARN |
| R6 全片统一竖排题款 | "整个项目缺统一性" | WARN |

新用户反馈先落为规则，再修引擎——防同类问题复发。

## 黄金帧回归

```bash
python3 -m mystic.cli golden recipes/chNN_story.json --update  # 建/更新基线（每拍中点一帧）
python3 -m mystic.cli golden recipes/chNN_story.json           # 回归检查
python3 -m mystic.cli make ... --golden                        # 出片后自动检查
```

变化像素占比 > `qc.golden_diff_pct`（默认 0.6%）判定回归，exit 1。
