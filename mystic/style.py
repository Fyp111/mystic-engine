# -*- coding: utf-8 -*-
"""风格档加载器（style profile）：mystic/style.json 是全项目唯一视觉规范源。

三方共同读取：
  engine   —— 字体 / 素材规范 / 竖屏布局 / 原语版式预设，全部从这里取默认值
  build_recipe —— 配方只写语义字段，像素参数由引擎按 prim_layouts 预设推导
  qc       —— 规则阈值（golden 帧容差等）从这里取

历史背景：2026-12-06 之前，这些结论散落在 engine 代码与 build_recipe 的
LAYOUTS 里，每轮用户反馈（线宽、描边、字体、题款）都要散改代码；
现在统一固化为 JSON——改风格只改 style.json，代码一行不动。
"""
import json
import os

_DIR = os.path.dirname(os.path.abspath(__file__))
STYLE_PATH = os.path.join(_DIR, "style.json")


def load(path=None):
    """读取并校验风格档；缺关键节即抛错（fail-fast，防静默走错风格）。"""
    with open(path or STYLE_PATH, encoding="utf-8") as f:
        s = json.load(f)
    for key in ("fonts", "asset_norms", "subtitle", "prim_layouts", "portrait_layout"):
        if key not in s:
            raise ValueError(f"style.json 缺少关键节: {key}")
    required = ("person_asset", "container_asset", "kw_x", "sub_size")
    for k in required:
        if k not in s["portrait_layout"]:
            raise ValueError(f"style.json portrait_layout 缺少必需键: {k}")
    return s


STYLE = load()


def prim_preset(kind):
    """原语版式预设（像素级）：配方 beat.layout 缺省时由引擎注入。"""
    return dict(STYLE.get("prim_layouts", {}).get(kind, {}))
