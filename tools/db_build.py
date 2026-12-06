# -*- coding: utf-8 -*-
"""素材数据库校验器：配方写好后跑一遍，做两道门：

  1. coverage 无遗漏校验 —— 每拍的 关键词+字幕 必须能命中概念库（term/aliases），
     命不中的拍列出来，逼着写配方的人把新概念登记进库，库才越用越厚。
  2. compliance 过审校验 —— 配方的 header/标题/字幕 逐行扫禁用词（lexicon.json），
     命中即 error；同时统计框架限定词覆盖，命中禁用词但该行带框架词则降级为 warning。

用法：
  python tools/db_build.py                     # 校验全部配方
  python tools/db_build.py recipes/qiyun.json  # 校验单个配方
  python tools/db_build.py --stats             # 只看库统计
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")


def _load(name):
    with open(os.path.join(DATA, name), encoding="utf-8") as f:
        return json.load(f)


def _recipes(args):
    if args:
        return args
    rd = os.path.join(ROOT, "recipes")
    return [os.path.join(rd, f) for f in sorted(os.listdir(rd)) if f.endswith(".json")]


def build_alias_index(concepts):
    idx = {}
    for c in concepts:
        for name in [c["term"]] + c.get("aliases", []):
            idx.setdefault(name, []).append(c["id"])
    return idx


def match_beat(beats_text, alias_idx):
    """返回该拍命中的概念 id 集合（别名最长优先匹配）。"""
    hits = set()
    names = sorted(alias_idx, key=len, reverse=True)
    for name in names:
        if name in beats_text:
            hits.update(alias_idx[name])
    return hits


def check_coverage(spec, alias_idx, path):
    """每拍 关键词+字幕 拼接后做别名匹配；一拍都没命中 = 遗漏。"""
    errors = []
    covered_concepts = set()
    for i, b in enumerate(spec["beats"]):
        blob = (b.get("text", "") + b.get("caption", ""))
        hits = match_beat(blob, alias_idx)
        covered_concepts |= hits
        if not hits:
            errors.append(f"coverage: {os.path.basename(path)} beat{i}({b.get('kind')})"
                          f"「{b.get('text','')}」未命中任何概念 → 请登记进 data/concepts.json")
    return errors, covered_concepts


def check_compliance(spec, lex, path):
    """header+每行字幕扫禁用词；带框架词则降级 warning。"""
    errors, warnings = [], []
    frames = lex["frame_words"]
    forbidden = {e["word"]: e for e in lex["forbidden"]}
    lines = [spec.get("header", ""), spec.get("title", "")]
    for b in spec["beats"]:
        lines += (b.get("caption", "") or "").split("\n")
        if b.get("text"):
            lines.append(b["text"])
    frame_hits = 0
    for ln in lines:
        frame_hits += sum(1 for w in frames if w in ln)
        for w, e in forbidden.items():
            if w in ln:
                has_frame = any(f in ln for f in frames)
                msg = f"compliance: {os.path.basename(path)} 「{w}」命中（{e['why']}）行：{ln[:30]}"
                (warnings if has_frame else errors).append(msg + ("（已带框架词）" if has_frame else " → 替换为：" + e["replace"]))
    # 全片至少要有过审框架词
    if frame_hits == 0:
        errors.append(f"compliance: {os.path.basename(path)} 全片 0 个框架限定词（{('、'.join(frames[:5]))}…）→ 过审风险，请至少加 1 处")
    return errors, warnings, frame_hits


def main():
    concepts = _load("concepts.json")["concepts"]
    lex = _load("lexicon.json")
    alias_idx = build_alias_index(concepts)

    if "--stats" in sys.argv:
        cats = {}
        for c in concepts:
            cats[c["category"]] = cats.get(c["category"], 0) + 1
        print(f"概念库: {len(concepts)} 条 | 别名 {len(alias_idx)} 个")
        for k, v in sorted(cats.items(), key=lambda x: -x[1]):
            print(f"  {k}: {v}")
        n_src = sum(1 for _ in open(os.path.join(DATA, "sources.jsonl"), encoding="utf-8"))
        print(f"数据源: {n_src} 个（sources.jsonl） | 禁用词: {len(lex['forbidden'])} | 框架词: {len(lex['frame_words'])}")
        return

    all_errors, all_warnings = [], []
    used = set()
    for path in _recipes([a for a in sys.argv[1:] if not a.startswith("--")]):
        with open(path, encoding="utf-8") as f:
            spec = json.load(f)
        errs, cov = check_coverage(spec, alias_idx, path)
        all_errors += errs
        used |= cov
        cerrs, cwarns, fh = check_compliance(spec, lex, path)
        all_errors += cerrs
        all_warnings += cwarns
        status = "✅" if not errs and not cerrs else "❌"
        print(f"{status} {os.path.basename(path)}: "
              f"{len(spec['beats'])}拍 | 概念覆盖 {len(cov)} | 框架词 {fh} 处 | "
              f"errors {len(errs)+len(cerrs)} / warnings {len(cwarns)}")
        for m in errs + cerrs + cwarns:
            print(f"    {m}")

    dead = [c["term"] for c in concepts if c["id"] not in used]
    if "--stats" not in sys.argv:
        print(f"\n库使用率: {len(used)}/{len(concepts)} 概念被配方引用")
        if dead:
            print(f"未被引用（备选题库）: {'、'.join(dead)}")
    sys.exit(1 if all_errors else 0)


if __name__ == "__main__":
    main()
