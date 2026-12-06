# -*- coding: utf-8 -*-
"""build_daodejing.py — 生成 data/daoist/daodejing.json（道德经内容库）。

原文：开源公版（chinese-ancient-text/老子.json，jsDelivr 缓存于 laozi_raw.json）
释文：自产（本项目撰写，无版权负担）；前 8 章精做（含视觉映射），其余 73 章
      自动打主题标签（关键词规则），释文待补（gloss=null）。
用法：python3 tools/build_daodejing.py
"""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# 前 8 章：精做释文 + 可视化映射（primitives 对应 mystic/engine.py 九原语）
PRECISE = {
    1: {"gloss": "能说出口的道理，就不是恒常的道理。万物开端是'无名'，命名之后才成万物。所以从'无'看它的奥妙，从'有'看它的边界——无和有同出一源，只是名字不同，都是最深的地方的门。",
        "keywords": ["道", "无", "有", "名"],
        "primitives": ["keyword", "gather"], "visual": "开场镜头：'道'字粒子汇聚又散开——能聚成形（有名）也能散回虚空（无名）",
        "shot": "gather（聚→散循环）"},
    2: {"gloss": "天下都知道美之所以为美，丑的概念就产生了；都知道善之所以为善，不善的概念就产生了。有无互相生成，难易互相成就，长短互相显现，高低互相依存。所以圣人做事不硬造声势，功成而不居——正因为不居功，功才不会离开他。",
        "keywords": ["有无相生", "对立", "不居功"],
        "primitives": ["flow", "keyword"], "visual": "双色粒子互流：金↔紫两股流互为因果，一增一减（对比老片 hook 双人结构）",
        "shot": "flow（双向流）"},
    3: {"gloss": "不推崇能人，使民众不起争夺之心；不珍难得的货，使民众不去偷抢；不展示引发欲望的东西，使民心不乱。所以圣人治理：虚其心、实其腹，弱其志、强其骨——让聪明人不敢乱来，一切都'为无为'，就没有治不好的。",
        "keywords": ["不争", "无为而治"],
        "primitives": ["container", "keyword"], "visual": "三条'欲望支流'被逐一闸住，主池水位稳定不浑",
        "shot": "container（多支流封闸）"},
    4: {"gloss": "道是空的，但用起来永远装不满。深啊，好像是万物之祖。它磨钝锋锐、解开纠结、调和光明、混同尘垢。看不见，但似乎长存——我不知道它是谁的孩子，像是天地之前就存在了。",
        "keywords": ["虚", "用之不盈", "象帝之先"],
        "primitives": ["container", "overflow"], "visual": "深不见底的池：怎么注入都不满、怎么舀都舀不空（容器原语反用）",
        "shot": "container（不可满池）"},
    5: {"gloss": "天地不讲仁慈偏爱，把万物当作草扎的狗（用完即弃，一视同仁）；圣人不施私恩，把百姓当草狗。天地之间像风箱：越鼓动风越多，越掏弄越出不尽。说得太多反而加速穷竭，不如守着中间那口'空'。",
        "keywords": ["不仁", "风箱", "多言数穷"],
        "primitives": ["container", "gather"], "visual": "风箱剖面：拉杆越动、进气越多——粒子被'虚空'吸进来",
        "shot": "gather（双向进气的风箱）"},
    6: {"gloss": "山谷的虚空不死，这叫做'玄牝'（母性的深谷）。玄牝之门，是天地之根。它连绵不断好像一直存在，用起来从不竭尽。",
        "keywords": ["谷神", "玄牝", "不竭"],
        "primitives": ["container", "flow"], "visual": "山谷剖面 + 谷底泉眼：水从'空谷'里源源涌出——空，才是产能",
        "shot": "container（谷泉眼）"},
    7: {"gloss": "天地之所以长久，因为它们不为自己的生存打算，所以能长久。圣人把自己放在后面，反而站到前面；把自己置之度外，反而保全了自己。不正因为无私吗？反而成全了'私'。",
        "keywords": ["天长地久", "后其身", "无私"],
        "primitives": ["tree", "keyword"], "visual": "两棵树：抢阳光的争着长高却早衰，退让的把根扎深而长久",
        "shot": "tree（争与让的双树）"},
    8: {"gloss": "最高的善像水。水善于利于万物而不争，处在众人厌恶的低处，所以最接近道。居处善择地势，心境善于渊深，交往善讲仁爱，说话善守信义，为政善于治理，做事善尽其能，行动善择时机——只因为不争，才没有怨咎。",
        "keywords": ["上善若水", "不争", "处下"],
        "primitives": ["flow", "container", "keyword"], "visual": "全片核心：水往低处流绕开障碍最终汇海——与气运篇'水喻'直接同构，系列联动",
        "shot": "flow（绕障碍汇海）+ keyword（上善若水）"},
}

# 主题自动标签（关键词 → 标签），用于 9-81 章粗分类
THEME_RULES = [
    (("水", "江海", "谷"), "水喻"),
    (("兵", "战", "武器", "大军"), "兵事"),
    (("民", "天下", "侯王", "圣人", "治"), "治世"),
    (("德", "仁", "义", "礼", "善"), "德论"),
    (("身", "命", "生", "死", "寿"), "摄生"),
    (("知", "智", "学", "言", "辩"), "知论"),
    (("足", "欲", "得", "失", "祸", "福"), "祸福"),
    (("道", "朴", "玄", "母", "根"), "道体"),
]


def auto_theme(text):
    for keys, tag in THEME_RULES:
        if any(k in text for k in keys):
            return tag
    return "道体"


def main():
    raw = json.load(open(os.path.join(ROOT, "data", "daoist", "laozi_raw.json"), encoding="utf-8"))
    chapters = []
    for i, art in enumerate(raw["articles"], 1):
        text = "\n".join(art["content"]).strip()
        ch = {"no": i, "pian": "道经" if i <= 37 else "德经",
              "title": art["title"], "original": text}
        if i in PRECISE:
            ch.update(PRECISE[i])
            ch["gloss_status"] = "精做"
        else:
            ch["gloss"] = None
            ch["gloss_status"] = "待补"
            ch["keywords"] = []
            ch["theme"] = auto_theme(text)
        chapters.append(ch)

    out = {
        "_meta": {
            "name": "道德经内容库（道家思想赛道）",
            "source": "chinese-ancient-text/老子.json（公版原文，jsDelivr 缓存）",
            "gloss_note": "释文全部自产（本项目撰写），无第三方版权；精做 8 章 + 其余待补",
            "compliance": "定位=哲学思想/文学/民俗文化知识，非宗教教义阐释；写配方时话术锚定『道家思想』，禁『道教讲经/丹道』",
            "stats": f"81 章 | 精做 {len(PRECISE)} 章 | 待补 {81-len(PRECISE)} 章",
            "updated": "2026-12-06",
        },
        "chapters": chapters,
    }
    path = os.path.join(ROOT, "data", "daoist", "daodejing.json")
    json.dump(out, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    themes = {}
    for c in chapters:
        themes[c.get("theme", "精做")] = themes.get(c.get("theme", "精做"), 0) + 1
    print(f"81 章入库 → {path}")
    print("主题分布:", themes)


if __name__ == "__main__":
    main()
