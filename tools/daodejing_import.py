#!/usr/bin/env python3
"""daodejing_import.py — 简书《道德经1-81 正文及释义》按章导入知识库。

输入：data/daoist/import/jianshu_*.md（【第X章】原文 +【翻译】译文的批次文件）
校验：原文与公版 laozi_raw.json 逐字对比（去标点/空白/注码后），差异打印报告
合入：data/daoist/daodejing.json 每章新增字段——
      gloss_ref   参考译文（第三方参考，精做释文时改写用，不直接上片）
      ref_source  来源登记（URL + 导入日期）
注意：自产 gloss 字段不覆盖；上片释文仍须自产（合规口径见 docs/DAOIST_PIPELINE.md）。

用法：python3 tools/daodejing_import.py [--dry]
"""
import json
import os
import re
import sys
import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IMP = os.path.join(ROOT, "data", "daoist", "import")
DB = os.path.join(ROOT, "data", "daoist", "daodejing.json")
RAW = os.path.join(ROOT, "data", "daoist", "laozi_raw.json")
REF_SOURCE = "简书《道德经1-81 正文及释义》 https://www.jianshu.com/p/7b9ae1e5016f（参考译文，精做时须改写）"

_CN = "零一二三四五六七八九十"


def cn2int(s):
    s = s.strip()
    if s.isdigit():
        return int(s)
    if s == "十":
        return 10
    if "十" in s:
        a, _, b = s.partition("十")
        tens = _CN.index(a) if a else 1
        ones = _CN.index(b) if b else 0
        return tens * 10 + ones
    return _CN.index(s)


def clean(t):
    """去空白符/注码/引号，只留实义字符（用于原文对校，异体字差异会保留）。"""
    t = re.sub(r"\[\d+\]", "", t)
    return re.sub(r"[\s，。、；：？！「」『』“”‘’\"'（）()\[\]·．\-—~…<>《》*]", "", t)


def parse_import():
    """解析批次文件 → {章号: {original, gloss}}。"""
    out = {}
    for fn in sorted(os.listdir(IMP)):
        if not fn.endswith(".md"):
            continue
        with open(os.path.join(IMP, fn), encoding="utf-8") as f:
            text = f.read()
        marks = list(re.finditer(r"【\s*第\s*([一二三四五六七八九十百]+|\d+)\s*章\s*】", text))
        for i, m in enumerate(marks):
            no = cn2int(m.group(1))
            seg_end = marks[i + 1].start() if i + 1 < len(marks) else len(text)
            seg = text[m.end():seg_end]
            tm = re.search(r"【\s*翻\s*译\s*】*[：:]?", seg)
            if tm:
                original = seg[:tm.start()]
                gloss = seg[tm.end():]
            else:
                original, gloss = seg, ""
            strip = lambda s: re.sub(r"\s+", "", s.replace("*", ""))
            out[no] = {"original": strip(original), "gloss": gloss.strip()}
    return out


def main():
    dry = "--dry" in sys.argv
    imp = parse_import()
    db = json.load(open(DB, encoding="utf-8"))
    chs = {c["no"]: c for c in db["chapters"]}
    raw = None
    if os.path.exists(RAW):
        with open(RAW, encoding="utf-8") as f:
            raw = json.load(f)

    today = datetime.date.today().isoformat()
    imp_ok, miss, diff = 0, [], []
    for c in db["chapters"]:
        no = c["no"]
        if no not in imp:
            miss.append(no)
            continue
        entry = imp[no]
        # 原文对校：导入文本 vs 库内（公版）
        if clean(entry["original"]) != clean(c["original"]):
            pub = None
            if raw is not None:
                # 公版结构兼容：list 或 dict
                if isinstance(raw, list):
                    for it in raw:
                        if isinstance(it, dict) and int(it.get("no", it.get("chapter", -1)) or -1) == no:
                            pub = it.get("text") or it.get("original") or it.get("content")
                            break
                elif isinstance(raw, dict):
                    chapters = raw.get("chapters") or raw.get("data") or []
                    for it in chapters if isinstance(chapters, list) else []:
                        if isinstance(it, dict) and int(it.get("no", it.get("chapter", -1)) or -1) == no:
                            pub = it.get("text") or it.get("original") or it.get("content")
                            break
            note = "（库内原文=公版，导入本差异，按公版为准）" if pub and clean(pub) == clean(c["original"]) else ""
            diff.append((no, note))
        if not dry:
            c["gloss_ref"] = entry["gloss"]
            c["ref_source"] = REF_SOURCE
        imp_ok += 1

    print(f"导入 {imp_ok}/81 章；缺章: {miss or '无'}")
    if diff:
        print(f"原文对校差异 {len(diff)} 处：")
        for no, note in diff:
            print(f"  第{no}章 {note}")
    if not dry:
        db["_meta"]["ref_note"] = "参考译文 gloss_ref 来自简书整理稿（第三方，仅精做参考），上片释文仍须自产（gloss 字段）"
        db["_meta"]["updated"] = today
        with open(DB, "w", encoding="utf-8") as f:
            json.dump(db, f, ensure_ascii=False, indent=2)
        print(f"已写入 {DB}（gloss 自产字段未动）")


if __name__ == "__main__":
    main()
