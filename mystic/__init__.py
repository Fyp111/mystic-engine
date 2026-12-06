# -*- coding: utf-8 -*-
"""mystic · 玄幻概念图解视频引擎（零 Token、纯本地渲染）。

三层架构（借鉴 Manim 的 Scene 抽象 + Remotion 的 frame(t) 纯函数思想）：
  spec.py     数据层：配方 JSON → Recipe/Beat（只声明变量，不含渲染逻辑）
  engine.py   渲染层：frame(t) 纯函数，确定性随机，同配方同输出
  cli.py      流水线层：preview / qc / render / make（QC→渲染）→ MP4
"""
from .spec import Recipe, Beat, from_json
from .engine import MysticRenderer, set_canvas

# 注意：不导出 MW/MH——它们是 set_canvas() 会变的全局值，
# `from mystic import MW` 会拿到过期快照，请统一用 engine.MW。
__all__ = ["Recipe", "Beat", "from_json", "MysticRenderer", "set_canvas"]
__version__ = "1.0.0"
