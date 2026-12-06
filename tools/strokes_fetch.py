#!/usr/bin/env python3
"""strokes_fetch.py — 汉字笔顺数据预取（渲染零网络的前置步骤）。

数据源：hanzi-writer-data（MIT，9700+ 字，标准笔顺 medians 折线）。
下载：<字>.json 缓存到 data/strokes/；引擎渲染时只读缓存，缺字回退整字淡入。

用法：
    python3 tools/strokes_fetch.py 道德经           # 只取这几个字
    python3 tools/strokes_fetch.py --recipe xx.json # 取配方里所有 cover 拍的标题字
"""
import json
import os
import re
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "strokes")
BASE = "https://cdn.jsdelivr.net/gh/chanind/hanzi-writer-data@master/data/{}.json"
CJK = re.compile(r"[\u3400-\u9fff\uf900-\ufaff]")


def wanted_chars(text):
    return [ch for ch in text if CJK.match(ch)]


def fetch_char(ch):
    path = os.path.join(OUT, f"{ch}.json")
    if os.path.exists(path) and os.path.getsize(path) > 100:
        return "cached"
    url = BASE.format(urllib.request.quote(ch))
    with urllib.request.urlopen(url, timeout=20) as r:
        data = json.loads(r.read().decode("utf-8"))
    if not data.get("medians"):
        raise ValueError("no medians")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    return "downloaded"


def main():
    os.makedirs(OUT, exist_ok=True)
    texts = []
    args = sys.argv[1:]
    if args and args[0] == "--recipe":
        with open(args[1], encoding="utf-8") as f:
            recipe = json.load(f)
        for b in recipe.get("beats", []):
            if b.get("kind") == "cover":
                texts.append(b.get("text", ""))
                lay = b.get("layout", {})
                texts.append(lay.get("cover_sub", ""))
    else:
        texts = args
    chars = []
    for t in texts:
        for ch in wanted_chars(t or ""):
            if ch not in chars:
                chars.append(ch)
    if not chars:
        print("无可取的汉字")
        return
    ok, fail = 0, []
    for ch in chars:
        try:
            st = fetch_char(ch)
            print(f"  {st}  {ch}")
            ok += 1
        except Exception as e:
            print(f"  FAIL    {ch}: {e}")
            fail.append(ch)
    print(f"完成 {ok}/{len(chars)} → data/strokes/（缺字渲染时自动回退淡入）")


if __name__ == "__main__":
    main()
