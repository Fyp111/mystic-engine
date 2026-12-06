# 内容策划流水线（Content Pipeline）

> 技术管线（渲染/QC/出片）之前的内容环节。2026-12-07 起补齐：选题 → 剧本 → 内容校验 → 配方。

## 六阶段流程

```
Stage 0 选题策划   docs/stories/<slug>_topic.json   选题卡（哪一章、什么角度、给谁看）
Stage 1 剧本策划   docs/stories/<slug>_story.json   剧本稿（叙事结构 + 每拍文案）
Stage 2 内容校验   python3 tools/content_qc.py --story ...   自动校验 + 人工过稿
Stage 3 配方落地   story → recipes/<slug>.json（可手写或转换脚本）
Stage 4 技术 QC    python3 -m mystic qc recipes/<slug>.json
Stage 5 出片       python -m mystic make ... --bgm ... --portrait
```

## Stage 0：选题卡（topic.json）

```json
{
  "slug": "daode08_shuishan",
  "chapter": 8,
  "series": "道德经图解",
  "angle": "水喻——上善若水讲处世策略",
  "audience_hook": "原文只有八个字，却讲透了处世的策略",
  "topic_reason": "gloss_ref 已备 / 水喻素材齐（waves/droplets/水波）",
  "compliance_note": "只讲哲学与文化，禁宗教阐释"
}
```

要点：优先挑 `gloss_status=精做` 或已有 `gloss_ref` 的章（改写降重）；素材库有支撑的意象优先。

## Stage 1：剧本稿（story.json）

叙事模板（固定四幕，参考抖音知识类节奏）：

| 幕 | 拍子数 | 职责 |
|---|---|---|
| 钩子 | 1~2 拍 | cover 封面 / 提问式开场，第一句必须制造悬念（问句/反差/数字） |
| 展开 | 4~8 拍 | 原文逐层拆解，一拍一个意象，字幕 ≤3 行 |
| 金句 | 1~2 拍 | 原文金句全屏独占（keyword 拍） |
| 收尾 | 1 拍 | 引导关注 + 下期预告 |

字幕即口播：全部 caption 连起来要能直接当 TTS 稿读。

## Stage 2：内容校验（tools/content_qc.py）

| # | 校验项 | 级别 |
|---|---|---|
| 1 | 结构完整性：首拍钩子类、末拍收尾引导 | ❌ |
| 2 | 经典引用一致性：字幕中 ≥6 字引文必须能在该章 original/gloss_ref 中找到（防篡改经典原文） | ❌ |
| 3 | 口播时长：caption 总字数 ÷ 4.5字/s ≈ duration，±25% | ⚠️ |
| 4 | 合规词表：开光/法事/符咒/改运/加持/消灾/转运 等宗教化表述 | ❌ |
| 5 | 钩子强度：首句含问句/悬念标记 | ⚠️ |
| 6 | 节奏：单拍 ≤9s、无 <1.2s 拍、caption ≤3 行 | ⚠️ |

用法：`python3 tools/content_qc.py --recipe recipes/daode08_shuishan.json`（配方需带顶层 `"chapter"` 字段做引用校验；无则跳过）。

## 分工边界

- **内容校验管**：叙事结构、引文准确性、口播节奏、合规红线
- **技术 QC 管**：渲染重叠、字幕溢出、bbox 碰撞（mystic/qc.py，已有）
- 两道闸都绿才出片。
