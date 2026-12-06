#!/usr/bin/env python3
"""配方生成器：从剧本（data/daoist/plan_chN.json）生成统一版式配方。

剧本 = 唯一内容源（像「人生股票化」的 story.json）：
  - beats[]：逐句配对表（一句原文 ↔ 一句释义 ↔ 动效指派）
  - narrative：封面/章名/正文/结尾的时长与文案、bgm、卡点文件
  换章节 = 写一份新剧本文件，本工具与引擎零改动。

统一版式规范（每帧必有）：
  - HUD 顶题（系列名）+ 右上页码
  - 大字标题 = 本句关键词（须∈数据 keywords 或原文子串）
  - 中央动效主体 = 策划表 prim + asset
  - 右侧竖排题款 = 「{pian}·第N章」全片统一（配方顶层 side_text，引擎自动注入正文拍）
  - 底部字幕 = §原文句（金） / 释义句（白），逐句配对

内容层瘦身原则（2026-12-06）：
  配方只写语义字段（kind/text/caption/mode + 动效变体与素材指名），
  像素级版式参数（kw_y/scale/线宽…）一律由引擎按 mystic/style.json
  的 prim_layouts 预设推导——改版式改风格档，配方永远不写坐标。

用法: python3 tools/build_recipe.py 1
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)          # 直跑脚本时也能 import mystic 包


def _cn_num(no):
    return "一二三四五六七八九十"[no - 1]


def _wrap(s, width=None):
    """字幕显示级自动断行：在标点后断，每行 ≤ width；无标点硬断。
    width 缺省取风格档 subtitle.max_chars（按画布宽-金框内边距折算的像素安全行宽）。"""
    import re
    if width is None:
        from mystic.style import STYLE
        width = int(STYLE["subtitle"].get("max_chars", 18))
    parts, cur = [], ""
    for seg in re.split(r"(?<=[，。、；！？])", s):
        if not seg:
            continue
        if len(cur) + len(seg) <= width:
            cur += seg
        else:
            if cur:
                parts.append(cur)
            while len(seg) > width:                     # 无标点超长段硬断
                parts.append(seg[:width])
                seg = seg[width:]
            cur = seg
    if cur:
        parts.append(cur)
    return "\n".join(parts)


def build(chapter_no, out_path=None):
    """剧本 → 语义配方 dict（并写出 JSON）。返回配方文档。"""
    plan = json.load(open(os.path.join(ROOT, f"data/daoist/plan_ch{chapter_no}.json")))
    data = json.load(open(os.path.join(ROOT, "data/daoist/daodejing.json")))
    ch = next(c for c in data["chapters"] if c.get("no") == chapter_no)
    kw_valid = set(ch["keywords"]) | {ch["original"]}  # 关键词白名单：数据keywords + 原文全文

    from mystic.style import STYLE
    nar = plan.get("narrative", {})
    side = STYLE["side_text"]["template"].format(pian=plan["pian"], cn=_cn_num(chapter_no))

    # 叙事节缺省值：无 narrative 的剧本也能出片（全走风格档/流水线默认）
    cover_n = nar.get("cover", {})
    chapter_n = nar.get("chapter", {})
    body_n = nar.get("body", {})
    finale_n = nar.get("finale", {})
    bgm = nar.get("bgm") or STYLE.get("audio", {}).get("bgm_default")
    beats_ref = nar.get("beats")
    beat_times = []
    if beats_ref:
        bp = beats_ref if os.path.isabs(beats_ref) else os.path.join(ROOT, beats_ref)
        if os.path.exists(bp):
            beat_times = json.load(open(bp))

    def beat(kind, dur, seed, text, caption, layout, color="gold", mode=None):
        b = {"t": 0.0, "dur": dur, "kind": kind, "color": color, "seed": seed,
             "text": text, "caption": caption, "layout": layout}
        if mode:
            b["mode"] = mode
        return b

    # 大字关键词：剧本每拍 big 字段（策划决策），缺省用原文前三字；须是原文子串（防夹带）
    big_keys = [pb.get("big") or pb["original"][:3] for pb in plan["beats"]]
    for k in big_keys:
        assert k in kw_valid or k in ch["original"], f"大字关键词不在原文中: {k!r}"

    beats = []
    # b0 封面：文案全部来自剧本 narrative.cover（声明式）
    beats.append(beat("cover", cover_n.get("dur", 3.4), 30,
                      cover_n.get("text", "道德经"), "",
                      {"cover_sub": cover_n.get("sub", f"第{_cn_num(chapter_no)}章")}))
    # b1 章名拍：太极聚形，大字=第N章
    beats.append(beat("gather", chapter_n.get("dur", 5.7), 31,
                      f"第{_cn_num(chapter_no)}章", "",
                      {"person_asset": "assets/daoist/taiji_line/taiji_line_alpha.png"}))
    # b2.. 正文：一句一拍，layout 只留动效变体/素材指名等语义字段
    for i, pb in enumerate(plan["beats"]):
        prim = pb["prim"]
        semantic = {k: v for k, v in pb["asset"].items()
                    if k in ("person_text", "person_asset", "flow_style", "armillary_style")}
        # 变体指名（语义）：flow=涟漪/分叉、armillary=浑天仪/罗盘、container=深/空
        if prim == "flow":
            semantic.setdefault("flow_style", "fork" if pb["asset"].get("flow_variant") == "taiji" else "rings")
        if prim == "armillary":
            semantic.setdefault("armillary_style",
                                "luopan" if pb["asset"].get("arm_variant") == "gate" else "armillary")
        mode = "deep" if pb["asset"].get("deep") else ("empty" if prim == "container" else None)
        gloss = pb['gloss']
        # 句尾标点显示级统一：半句以「；」收尾的释义句，独立成帧时以句号收尾更自然
        if gloss.endswith("；"):
            gloss = gloss[:-1] + "。"
        caption = f"\u00a7{pb['original']}\n{_wrap(gloss)}"
        beats.append(beat(prim, body_n.get("dur", 6.0), 32 + i, big_keys[i], caption, semantic, mode=mode))
    # 结尾拍：引导文案全部来自剧本 narrative.finale
    beats.append(beat("finale", finale_n.get("dur", 5.8), 42,
                      finale_n.get("text", "道德经"), finale_n.get("caption", ""),
                      {"finale_sub": finale_n.get("sub", f"八十一章 · 今启第{_cn_num(chapter_no + 1)}章")}))

    # t 累计
    t = 0.0
    for b in beats:
        b["t"] = round(t, 2)
        t += b["dur"]
    doc = {"title": f"道德经·{chapter_no}章", "chapter": chapter_no, "side_text": side,
           "bgm": bgm, "beat_times": beat_times, "beats": beats}
    out = out_path or os.path.join(ROOT, f"recipes/ch{chapter_no:02d}_plan.json")
    json.dump(doc, open(out, "w"), ensure_ascii=False, indent=1)
    print(f"配方 → {out}  |  {len(beats)} 拍  |  总时长 {t:.1f}s  |  题款:{side}")
    for i, b in enumerate(beats):
        print(f"[{i:2d}] {b['kind']:10s} {b['dur']:4.1f}s 大字:{b['text'] or '—':10s} layout:{b['layout']}")
    return doc


if __name__ == "__main__":
    build(int(sys.argv[1]) if len(sys.argv) > 1 else 1)
