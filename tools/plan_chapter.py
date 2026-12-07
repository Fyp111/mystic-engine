#!/usr/bin/env python3
"""章节策划器：数据驱动的逐句拆解表生成。

核心原则：
  1. 「一句原文 ↔ 一句释义」的配对是策划决策，显式声明在 PAIRINGS 中
  2. 工具强制校验：每个配对必须逐字出自数据原文/参考译文（防止策划人夹带私货）
  3. 动效指派按「对仗句组」规划：平行句式同款/对仗动效，每帧必有动效主体
  4. 未声明配对的章节 → 逗号级半句 + 字数比例 DP 对齐生成初稿（供策划人复核）

用法: python3 tools/plan_chapter.py 1
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# ---------------------------------------------------------------- 第一章配对表
# (原文句, 释义句, 动效, 素材/变体, 大字关键词, 策划说明)
# —— 每条原文/释义/大字必须逐字出自数据；narrative（封面/结尾文案）也在剧本声明
PAIRINGS_1 = [
    ("道可道，非常道；", "道可以说，但不是通常所说的道。",
     "gather", {"person_text": "道"}, "道可道", "聚「道」字（数据 visual：道字粒子汇聚散开）"),
    ("名可名，非常名。", "名可以起，但不是通常所起的名。",
     "gather", {"person_text": "名"}, "名可名", "聚「名」字，与句1同款对仗"),
    ("无名天地之始，", "可以说他是无，因为他在天地创始之前；",
     "container", {}, "无名", "空碗盛虚=无名（程序化碗）"),
    ("有名万物之母。", "也可以说他是有，因为他是万物的母亲。",
     "gather", {"person_asset": "assets/daoist/lotus_line/lotus_line_alpha.png", "asset_slim": 7}, "有名", "莲花生发=万物之母"),
    ("故常无欲以观其妙；", "所以，从虚无的角度，可以揣摩他的奥妙。",
     "armillary", {}, "常无", "浑天仪仰观=观其妙"),
    ("常有欲以观其徼。", "从实有的角度，可以看到他的踪迹。",
     "flow", {}, "常有", "涟漪轨迹=观其徼（看踪迹）"),
    ("此两者同出而异名，", "实有与虚无只是说法不同，两者实际上同出一源。",
     "flow", {"flow_variant": "taiji"}, "同出而异名", "太极同源分涟漪=同出而异名"),
    ("同谓之玄。", "这种同一，就叫做玄秘。",
     "container", {"deep": True}, "同谓之玄", "深碗幽水=玄（深不可测，程序化碗）"),
    ("玄之又玄，", "玄秘而又玄秘啊！",
     "gather", {"person_text": "玄"}, "玄之又玄", "聚「玄」字=玄之又玄"),
    ("众妙之门。", "宇宙间万般奥妙的源头。",
     "armillary", {"arm_variant": "gate"}, "众妙之门", "罗盘门=众妙之门"),
]

# ---------------------------------------------------------------- 第三章配对表
# 视觉总提示（数据 visual）：三条「欲望支流」被逐一闸住，主池水位稳定不浑
PAIRINGS_3 = [
    ("不尚贤，使民不争；", "不崇尚贤能之辈，方能使世人停止争斗。",
     "hook", {}, "不争",
     "支流一·争：双核粒子桥（争夺意象）被闸住、粒子被截断"),
    ("不贵难得之货，使民不为盗；", "不看重珍奇财宝，方能使世人不去偷窃。",
     "container", {"deep": True}, "不为盗",
     "支流二·盗：珍货诱惑沉入黑洞吸积盘，深不可见"),
    ("不见可欲，使民心不乱。", "不诱发邪情私欲，方能使世人平静安稳。",
     "flow", {}, "心不乱",
     "支流三·乱：粒子涟漪星盘渐平，心湖不荡"),
    ("是以圣人之治，虚其心，实其腹；", "所以，圣人掌管万民，是使他们心里谦卑，腹里饱足，",
     "armillary", {}, "圣人之治",
     "治理机制：双环X交叉轨道稳定运转（承接支流闸住后的秩序）"),
    ("弱其志，强其骨。", "血气淡化，筋骨强壮。",
     "gather", {"person_text": "骨"}, "强其骨",
     "聚「骨」字=筋骨强壮，与上拍虚实对仗"),
    ("常使民无知无欲。", "人们常常处于不求知、无所欲的状态，",
     "container", {}, "无知无欲",
     "主池：星系常态生发，水位稳定不浑（数据 visual 主池）"),
    ("使夫知者不敢为也。", "那么，即使有卖弄智慧的人，也不能胡作非为了。",
     "hook", {}, "不敢为",
     "知者的能量桥刚抬起就被闸住，末端爆闪收敛为小亮核"),
    ("为无为，则无不治。", "遵从无为之道，则没有不太平之理。",
     "armillary", {}, "无为而治",
     "治理轨道圆满运转=无不治；big 用 keywords「无为而治」收束"),
]

# 剧本 narrative 默认节：换章时策划人只改文案，结构默认值兜底
NARRATIVE_DEFAULT = {
    "chapter": {"dur": 5.7},
    "body": {"dur": 6.0},
}

# 章节专属 narrative（封面副题用本章开篇句；finale.caption 预告下一章开篇句）
NARRATIVES = {
    3: {
        "cover": {"dur": 3.4, "text": "道德经", "sub": "第三章 · 不尚贤，使民不争"},
        "chapter": {"dur": 5.7},
        "body": {"dur": 6.0},
        "finale": {"dur": 5.8, "text": "道德经", "sub": "八十一章 · 今启第三章",
                   "caption": "§道冲，而用之或不盈\n下期预告：杯子为什么是空的？\n关注不迷路"},
        "bgm": "audio/bgm_ext.m4a",
        "beats": "audio/beat_times_ext.json",
    },
}


def _norm(s):
    return re.sub(r"[\s]", "", s)


def verify_pairs(ch, pairs):
    """强制校验：配对的原文/释义必须逐字出自数据（策划人不得夹带私货）。"""
    orig_full = _norm(ch["original"])
    gloss_full = _norm(ch["gloss_ref"])
    errs = []
    for pair in pairs:
        o, g = pair[0], pair[1]
        big = pair[4] if len(pair) > 4 and pair[4] else None
        if _norm(o) not in orig_full:
            errs.append(f"原文不在数据中: {o!r}")
        if _norm(g) not in gloss_full:
            errs.append(f"释义不在数据中: {g!r}")
        if big:
            if _norm(big) not in orig_full and big not in (ch.get("keywords") or []):
                errs.append(f"大字关键词不在数据中: {big!r}")
    return errs


def auto_align(ch):
    """通用兜底：逗号级半句 + 字数比例 DP 对齐（初稿，须策划人复核）。"""
    def units(text):
        return [u for u in re.split(r"(?<=[，；。！？])", text) if u.strip()]
    o_units, g_units = units(ch["original"]), units(ch["gloss_ref"])
    oc = [len(_norm(u)) for u in o_units]
    gc = [len(_norm(u)) for u in g_units]
    # 双指针按累计字数比例对齐到统一句数（取两序列单元数的均值）
    n = max(len(o_units), len(g_units))
    o_bounds = [round(i * len(o_units) / n) for i in range(n + 1)]
    g_bounds = [round(i * len(g_units) / n) for i in range(n + 1)]
    pairs = []
    for i in range(n):
        o = "".join(o_units[o_bounds[i]:o_bounds[i + 1]])
        g = "".join(g_units[g_bounds[i]:g_bounds[i + 1]])
        pairs.append((o, g, "gather", {}, "自动对齐初稿——须策划人复核"))
    return pairs


def plan(chapter_no):
    data = json.load(open(os.path.join(ROOT, "data/daoist/daodejing.json")))
    ch = next(c for c in data["chapters"] if c.get("no") == chapter_no)

    if chapter_no == 1:
        pairs = PAIRINGS_1
    elif chapter_no == 3:
        pairs = PAIRINGS_3
    else:
        pairs = auto_align(ch)
        print("⚠ 使用自动对齐初稿，须策划人复核后再出片")

    errs = verify_pairs(ch, pairs)
    if errs:
        for e in errs:
            print("✗ 校验失败:", e)
        sys.exit(1)
    print(f"✓ 校验通过：{len(pairs)} 组配对全部逐字出自数据")

    beats = []
    for i, pair in enumerate(pairs):
        o, g, prim, asset = pair[0], pair[1], pair[2], pair[3]
        big = pair[4] if len(pair) > 4 and isinstance(pair[4], str) else ""
        note = pair[5] if len(pair) > 5 and isinstance(pair[5], str) else (pair[4] if len(pair) > 4 else "")
        beats.append({"idx": i, "original": o, "gloss": g, "prim": prim,
                      "asset": asset, "big": big, "note": note})
    plan_doc = {
        "chapter": chapter_no,
        "title": ch["title"],
        "pian": ch["pian"],
        "keywords": ch["keywords"],
        "narrative": dict(NARRATIVES.get(chapter_no, NARRATIVE_DEFAULT)),
        "rules": [
            "每帧 = 一句原文(字幕金行) + 一句释义(字幕白行)",
            "每帧必有动效主体（PRIMS 之一）",
            "对仗句用同款或对仗动效",
            "配对/大字必须逐字出自数据（verify_pairs 强制）",
            "封面/结尾文案在 narrative 节声明（换章节=换剧本）",
        ],
        "beats": beats,
    }
    out = os.path.join(ROOT, f"data/daoist/plan_ch{chapter_no}.json")
    json.dump(plan_doc, open(out, "w"), ensure_ascii=False, indent=1)
    print(f"策划表 → {out}\n")
    for b in beats:
        print(f"[{b['idx']}] {b['prim']:10s} {b['original']}")
        print(f"             ↳ {b['gloss']}")
    return plan_doc


if __name__ == "__main__":
    plan(int(sys.argv[1]) if len(sys.argv) > 1 else 1)
