# -*- coding: utf-8 -*-
"""match_effects.py · 按文案语义推荐动效原语（解决"动效重复/与内容不匹配"）。

用法:
  python tools/match_effects.py recipes/daode01_daoke.json        # 只打印建议
  python tools/match_effects.py recipes/x.json --apply            # 把建议写回配方（cover 保留）

原理：每拍用 text+caption 匹配语义词表，得分最高者胜出；无命中保留原样。
词表按玄幻/道家叙事常见意象组织——新增意象时在 SEMANTIC 登记即可。
原语语义详见 docs/PRIMITIVES.md。
"""
import json
import argparse

# (语义词集, 原语, layout 注入, 理由)
SEMANTIC = [
    ({"无", "空", "虚", "始", "缺", "浅", "少", "什么都不"}, "container", {"mode": "empty"},
     "空池=「无/空」的比喻"),
    ({"满", "溢", "容", "装", "量", "深", "装不下"}, "container", {"mode": "deep"},
     "容量/深浅的比喻"),
    ({"聚", "汇", "凝", "集", "成", "生", "有", "涌现", "出现"}, "gather", {},
     "粒子汇聚=从无到有"),
    ({"流", "逝", "变", "传", "导", "出口", "说", "话", "荡", "涟漪", "字"}, "flow", {},
     "流动/传导/荡开"),
    ({"环", "转", "周", "循", "天", "运转", "循环", "轮", "复始"}, "armillary", {},
     "浑天仪=周而复始"),
    ({"心", "情", "痛", "反噬", "跳", "命", "情感"}, "heart", {},
     "心脏搏动=情感高点"),
    ({"树", "根", "脉", "代", "祖", "传承", "血脉", "族"}, "tree", {},
     "血脉之树=代际关系"),
    ({"抢", "夺", "钩", "吸", "拽", "偷", "拉"}, "hook", {},
     "硬抢/牵引"),
    ({"经", "络", "身", "体", "内", "窍", "穴"}, "meridian", {},
     "人体内部剖面"),
    ({"玄", "妙", "门", "名", "金句", "一句话", "强调", "重点"}, "keyword", {"kw_variant": "auto"},
     "金句/过渡/强调"),
]


def suggest(beat):
    """返回 (原语, layout注入, 理由, 命中词) 或 None。

    评分 = Σ命中词长度（单字命中权重 1，双字 2…）；总分 <2 不建议，
    避免单字泛命中（"名""身"这类高频字）造成误导。
    """
    blob = (beat.get("text", "") + beat.get("caption", "").replace("\n", " "))
    best, best_hits, best_score = None, [], 0
    for words, kind, layout, why in SEMANTIC:
        hits = [w for w in words if w in blob]
        score = sum(len(w) for w in hits)
        if score > best_score:
            best, best_hits, best_score = (kind, layout, why), hits, score
    if best is None or best_score < 2:
        return None
    return best + (best_hits,)


def main():
    ap = argparse.ArgumentParser(description="按文案语义推荐动效原语")
    ap.add_argument("recipe")
    ap.add_argument("--apply", action="store_true", help="把建议写回配方（cover 保留不动）")
    args = ap.parse_args()

    with open(args.recipe, encoding="utf-8") as f:
        data = json.load(f)
    beats = sorted(data["beats"], key=lambda b: b["t"])
    changed = 0
    print(f"{'#':>2}  {'现原语':<10} {'建议':<10} {'命中词':<16} 理由")
    for i, b in enumerate(beats):
        if b["kind"] == "cover":
            print(f"{i:>2}  {b['kind']:<10} {'—（封面保留）':<12}")
            continue
        sug = suggest(b)
        if not sug:
            print(f"{i:>2}  {b['kind']:<10} {'（保留原样）':<12} 无命中")
            continue
        kind, layout, why, hits = sug
        mark = "" if kind == b["kind"] else "  ← 换"
        print(f"{i:>2}  {b['kind']:<10} {kind:<10} {'、'.join(hits[:4]):<16} {why}{mark}")
        if args.apply and kind != b["kind"]:
            b["kind"] = kind
            lay = b.setdefault("layout", {})
            for k, v in layout.items():
                if v != "auto" or k not in lay:      # auto=交给引擎自动轮换
                    lay[k] = v
            changed += 1
    if args.apply:
        with open(args.recipe, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        print(f"\n已回写 {changed} 处建议 → {args.recipe}")
        print("提醒: 原语换了之后 layout 里的旧参数可能不适用，建议跑 python -m mystic qc 检查重叠")
    else:
        print("\n（预览模式，加 --apply 才会写回）")


if __name__ == "__main__":
    main()
