#!/usr/bin/env python3
"""内容校验（Stage 2）：叙事结构 / 经典引用一致性 / 口播时长 / 合规红线 / 节奏。

用法：
  python3 tools/content_qc.py --recipe recipes/daode08_shuishan.json
  python3 tools/content_qc.py --story docs/stories/xx_story.json
配方需带顶层 "chapter" 字段（道德经章号）才做引用校验；无则跳过该项。
退出码：0=通过；1=有 ❌ 阻断项。
"""
import json
import re
import sys
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KJ = os.path.join(ROOT, "data", "daoist", "daodejing.json")

WPM = 4.5                    # 口播语速（字/秒）
HOOK_KINDS = ("cover", "gather", "armillary", "hook")
TAIL_KINDS = ("keyword", "finale")
BAN_WORDS = [                # 合规红线：宗教化/玄学承诺表述（只讲哲学与文化）
    "开光", "法事", "符咒", "改运", "转运", "加持", "消灾", "祈福灵验",
    "烧香拜佛", "作法", "镇宅", "驱邪", "风水局", "逆天改命", "法力",
]
HOOK_MARKS = ("？", "?", "为什么", "什么才是", "怎么", "如何", "竟然", "却", "原来",
              "真相", "误区", "讲透", "没人", "多少人", "第一个", "一句")

# ---- 统一与美观（impeccable critique 落地：层级统一 / 克制重复 / 色彩语义 / 排版规范）----
QUOTE_PAIRS = (("「", "」"), ("\u201c", "\u201d"))   # 允许的引号对；混用即报
COLOR_SEMANTIC = {
    "gold":  "主色：常道/实体/正统（占比应 ≥ 80%）",
    "cyan":  "虚空/水/无名（仅用于「无」系概念）",
    "violet": "对立/魔性/反噬（仅用于冲突拍）",
    "red":   "警示/危险（全片最多 1 拍）",
}
KW_Y_KEYS = ("kw_y", "gather_kw_y", "big_kw_y", "cont_kw_y",
             "armillary_kw_y", "flow_kw_y", "tree_kw_y", "merid_kw_y")


def load_chapter(no):
    if not no:
        return None
    db = json.load(open(KJ, encoding="utf-8"))
    for c in db["chapters"]:
        if c["no"] == no:
            return c
    return None


def norm(t):
    """去标点/空白，只留实义字符（引文对校用）。"""
    return re.sub(r"[\s，。、；：？！「」『』“”‘’'\"（）()\-—~…·．]", "", t or "")


def find_quote(text, corpus):
    """在 corpus（原文+参考译文）里找 text 中最长的 ≥6 字连续引文片段，返回 (片段, 是否命中)。"""
    tn = norm(text)
    corpora = [norm(c) for c in corpus if c]
    best = ""
    for i in range(len(tn) - 5):
        for j in range(len(tn), i + 5, -1):
            seg = tn[i:j]
            if any(seg in cn for cn in corpora):
                if len(seg) > len(best):
                    best = seg
                break
    return best


def check(data, label):
    beats = data.get("beats", [])
    issues, warns = [], []

    # 1) 结构完整性
    if not beats:
        issues.append("没有任何拍子")
        return issues, warns
    if beats[0].get("kind") not in HOOK_KINDS:
        issues.append(f"首拍 kind={beats[0].get('kind')} 不是钩子类（{HOOK_KINDS}），缺开场钩子")
    if beats[-1].get("kind") not in TAIL_KINDS:
        warns.append(f"末拍 kind={beats[-1].get('kind')} 不是收尾拍（keyword），缺引导/预告")
    tail_cap = beats[-1].get("caption", "") + beats[-1].get("text", "")
    if not any(k in tail_cap for k in ("关注", "下期", "下一", "评论", "收藏")):
        warns.append("末拍文案没有引导语（关注/下期/评论/收藏）")

    # 2) 经典引用一致性
    ch = load_chapter(data.get("chapter"))
    if ch:
        corpus = [ch.get("original", ""), ch.get("gloss_ref", ""), ch.get("gloss", "")]
        for b in beats:
            cap = b.get("caption", "") + b.get("text", "")
            seg = find_quote(cap, corpus)
            if len(seg) >= 6:
                print(f"  引用「{seg[:18]}…」→ 已对校 ✓")

    # 3) 口播时长
    n_chars = sum(len(re.sub(r"\s", "", b.get("caption", ""))) for b in beats)
    est = n_chars / WPM
    dur = data.get("duration") or sum(b.get("dur", 0) for b in beats)
    if dur > 0 and abs(est - dur) / dur > 0.25:
        warns.append(f"口播时长失配：字幕 {n_chars} 字 ≈ {est:.0f}s，片长 {dur:.0f}s（偏差 {abs(est-dur)/dur*100:.0f}% > 25%）"
                     "——补旁白或压缩字幕")

    # 4) 合规红线
    all_text = " ".join((b.get("caption", "") + b.get("text", "")) for b in beats)
    all_text += data.get("title", "") + data.get("header", "")
    for w in BAN_WORDS:
        if w in all_text:
            issues.append(f"命中合规红线词「{w}」——道家内容只讲哲学与文化，禁宗教阐释")

    # 5) 钩子强度（cover 拍全屏无字幕是正常形态，钩子看下一拍）
    #    豁免：经典原文栏目以原文开场即是钩子——首句逐字命中语料（≥6 字对校命中）则不告警
    hook_beat = beats[0]
    if hook_beat.get("kind") == "cover" and len(beats) > 1:
        hook_beat = beats[1]
    first_cap = hook_beat.get("caption", "").split("\n")[0]
    ch_hook = load_chapter(data.get("chapter"))
    # 豁免阈值 4 字：「上善若水」等四字经典短语也算原文开场
    hook_quote = False
    if ch_hook:
        tn, on = norm(first_cap), norm(ch_hook.get("original", ""))
        hook_quote = len(on) > 0 and any(tn[i:i + 4] in on for i in range(len(tn) - 3))
    if first_cap.strip() and not any(m in first_cap for m in HOOK_MARKS) and not hook_quote:
        warns.append(f"开场第一句钩子偏弱：『{first_cap[:24]}…』缺问句/悬念标记")

    # 6) 节奏
    blank_count = 0
    for i, b in enumerate(beats):
        d = b.get("dur", 0)
        if d > 9:
            warns.append(f"拍 {i}（{b.get('kind')}）时长 {d}s > 9s，节奏偏拖")
        if 0 < d < 1.2:
            warns.append(f"拍 {i} 时长 {d}s < 1.2s，闪太快看不清")
        if len(b.get("caption", "").split("\n")) > 4:
            warns.append(f"拍 {i} 字幕超 4 行")
        if not b.get("caption", "").strip() and b.get("kind") != "cover":
            blank_count += 1
    if blank_count > 1:
        warns.append(f"空字幕拍 {blank_count} 个 > 1——留白呼吸拍全片最多 1 个（要有 note 注明是刻意留白）")

    # 7) 版式统一：同类镜头基准对齐（kw_y 等公共基准全片应一致，个别拍刻意调才允许覆盖）
    base = {}
    for b in beats:
        lay = b.get("layout") or {}
        for k in KW_Y_KEYS:
            if k in lay:
                base.setdefault(k, set()).add(lay[k])
    for k, vs in base.items():
        if len(vs) > 1:
            warns.append(f"版式基准不统一：layout.{k} 出现多个值 {sorted(vs)}——同类镜头关键词基准位应全片一致")

    # 8) 动效克制：同 kind 显式写死同一 variant → 破坏引擎自动轮换，画面雷同
    seen_var = {}
    for b in beats:
        v = (b.get("layout") or {}).get("kw_variant")
        if v:
            seen_var.setdefault(v, []).append(b.get("text", "?"))
    for v, texts in seen_var.items():
        if len(texts) >= 2:
            warns.append(f"kw_variant={v} 被显式指定 {len(texts)} 次（{texts}）——删掉让它自动轮换，防画面雷同")

    # 9) 色彩语义：暗金为主基调，异色拍占比过高 = 基调涣散
    n_gold = sum(1 for b in beats if (b.get("color") or "gold") == "gold")
    if beats and n_gold / len(beats) < 0.8:
        warns.append(f"非金主色拍占 {len(beats)-n_gold}/{len(beats)} > 20%——暗金基调应 ≥80%，异色只做语义点缀（{COLOR_SEMANTIC.get('cyan')}）")

    # 10) 排版规范：引号成对混用；每行字幕长度；句末标点风格
    used_quotes = {q for b in beats for q in ("\u300c", "\u300d", "\u201c", "\u201d") if q in (b.get("caption", "") + b.get("text", ""))}
    if "\u300c" in used_quotes and "\u201c" in used_quotes:
        warns.append("引号混用：「」与“”同时出现——全片统一用「」（古籍风）")
    long_lines = [(i, ln) for i, b in enumerate(beats)
                  for ln in b.get("caption", "").split("\n") if len(ln) > 22]
    for i, ln in long_lines:
        warns.append(f"拍 {i} 字幕行超 22 字：『{ln[:24]}…』")

    return issues, warns


def main():
    recipe = story = None
    argv = sys.argv[1:]
    if "--recipe" in argv:
        recipe = argv[argv.index("--recipe") + 1]
    if "--story" in argv:
        story = argv[argv.index("--story") + 1]
    if not recipe and not story:
        print(__doc__)
        sys.exit(2)
    path = recipe or story
    data = json.load(open(path, encoding="utf-8"))
    print(f"内容校验: {path} | 章 {data.get('chapter', '—')} | {len(data.get('beats', []))} 拍")
    issues, warns = check(data, os.path.basename(path))
    for w in warns:
        print(f"  [WARN] {w}")
    for e in issues:
        print(f"  [FAIL] {e}")
    print(f"结论: {'❌ 未过（' + str(len(issues)) + ' 项阻断）' if issues else '✅ 内容校验通过'}（warn {len(warns)}）")
    sys.exit(1 if issues else 0)


if __name__ == "__main__":
    main()
