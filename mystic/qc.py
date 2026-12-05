# -*- coding: utf-8 -*-
"""自动质检（QC）：替代人肉逐帧看图，配方渲染前的最后一道门。

借鉴 Remotion 的 visual-testing 思路，三道检查：
  1. 时间轴 lint   —— beats 覆盖无缝隙/重叠、时长一致、字幕行数合法
  2. 布局 lint     —— 关键词 bbox 与主视觉 bbox 相交检测、长词溢出降级检测
  3. 视觉蒙太奇    —— 每拍起点/中点/终点静帧拼图，人眼 30 秒扫完全片

输出 qc_report.json + montage.png；有 error 退出码 1（可接 CI）。
"""
import os
import json
from PIL import Image, ImageDraw

from . import engine
from .engine import MysticRenderer, set_canvas, _kai
from .spec import from_json

# 各原语主视觉的 bbox 估算器（逻辑坐标）。返回 (x0, y0, x1, y1) 或 None。
# 与 engine 内部绘制逻辑保持同步——原语新增时在这里登记。
def _person_box(cx, cy, scale):
    """打坐人形：头顶 cy-56*s，盘腿底 cy+37*s，半宽约 27*s。"""
    s = scale
    return (cx - 27 * s, cy - 56 * s, cx + 27 * s, cy + 37 * s)


def _visual_box(beat, L):
    kind = beat.kind
    MW, MH = engine.MW, engine.MH
    lay = beat.layout or {}
    if kind == "gather":
        return _person_box(MW / 2, lay.get("gather_person_cy", L("gather_person_cy", 150)),
                           lay.get("gather_person_scale", L("gather_person_scale", 1.2)))
    if kind == "container":
        cw = lay.get("cont_cw", L("cont_cw", 150))
        top, bot = lay.get("cont_top", L("cont_top", 150)), lay.get("cont_bot", L("cont_bot", 186))
        return (MW / 2 - cw / 2 - 8, top - 14, MW / 2 + cw / 2 + 8, bot + 6)
    if kind in ("hook", "flow"):
        off = lay.get("pair_off", L("pair_off", 96))
        cy = lay.get("pair_cy", L("pair_cy", 142))
        return (MW / 2 - off - 30, cy - 70, MW / 2 + off + 30, cy + 45)
    if kind == "meridian":
        return _person_box(MW / 2, lay.get("merid_cy", L("merid_cy", 128)),
                           lay.get("merid_scale", L("merid_scale", 1.45)))
    if kind == "overflow":
        return _person_box(MW / 2, lay.get("overflow_cy", L("overflow_cy", 120)),
                           lay.get("overflow_scale", L("overflow_scale", 2.1)))
    if kind == "tree":
        top, bot = lay.get("tree_top", L("tree_top", 96)), lay.get("tree_bot", L("tree_bot", 224))
        return (MW / 2 - (bot - top) * 0.75, top - 20, MW / 2 + (bot - top) * 0.75, bot + 20)
    if kind == "heart":
        cy = lay.get("heart_cy", L("heart_cy", 150))
        h = 74 * lay.get("heart_scale", L("heart_scale", 1.0))
        w = h * 1.1
        return (MW / 2 - w, cy - h / 2 - 16, MW / 2 + w, cy + h / 2 + 16)
    return None


def _keyword_box(beat, L):
    """关键词 bbox（引擎 _ui_keyword 同款估算：中文宽≈字号）。"""
    if not beat.text:
        return None
    lay = beat.layout or {}
    MW, MH = engine.MW, engine.MH
    if beat.kind == "keyword":
        x = MW / 2
        y = MH / 2 - 6
        size = lay.get("big_kw_size", L("big_kw_size", 30))
    else:
        x = lay.get("hook_kw_x", L("hook_kw_x", 96))
        y = None
        for key in (f"{beat.kind}_kw_y", "kw_y"):
            if key in lay:
                y = lay[key]
                break
        if y is None:
            y = L(f"{beat.kind}_kw_y", L("kw_y", 66))
        size = lay.get(f"{beat.kind}_kw_size", L(f"{beat.kind}_kw_size", 22))
    # 引擎会自动缩字号防溢出，QC 按缩小后的字号估宽
    max_w = MW * 0.88
    est_w = len(beat.text) * size * 1.02
    if est_w > max_w:
        size = max(12, int(max_w / (len(beat.text) * 1.02)))
        est_w = len(beat.text) * size * 1.02
    if x is None:
        x = MW / 2
    return (x - est_w / 2, y - size / 2, x + est_w / 2, y + size / 2), size


def _intersect(a, b, margin=2.0):
    return not (a[2] + margin < b[0] or b[2] + margin < a[0] or
                a[3] + margin < b[1] or b[3] + margin < a[1])


def lint_recipe(spec, portrait=True):
    """时间轴 + 布局静态检查。返回 (errors, warnings)。"""
    errors, warnings = [], []
    beats = sorted(spec.beats, key=lambda b: b.t)
    # 1. 时间轴
    for i, b in enumerate(beats):
        if b.dur <= 0:
            errors.append(f"beat{i}({b.kind}) dur<=0")
        if i + 1 < len(beats):
            nxt = beats[i + 1]
            if b.t + b.dur < nxt.t - 0.01:
                warnings.append(f"beat{i} 与 beat{i+1} 之间有 {nxt.t - (b.t + b.dur):.2f}s 空隙（黑屏）")
            if b.t + b.dur > nxt.t + 0.01:
                warnings.append(f"beat{i} 与 beat{i+1} 重叠 {b.t + b.dur - nxt.t:.2f}s")
        if len(b.caption.split("\n")) > 3:
            warnings.append(f"beat{i}({b.kind}) 字幕超过 3 行，底部空间可能不够")
        for ln in b.caption.split("\n"):
            if len(ln) > 22:
                warnings.append(f"beat{i}({b.kind}) 字幕单行 {len(ln)} 字偏长（建议≤22）")
    covered = sum(b.dur for b in beats)
    tail = spec.duration - max(b.t + b.dur for b in beats)
    if tail > 0.2:
        warnings.append(f"片尾 {tail:.1f}s 无 beat 覆盖（黑屏收尾）")
    # 2. 布局：关键词 vs 主视觉
    engine.set_canvas("portrait" if portrait else "landscape")
    from .engine import L
    for i, b in enumerate(beats):
        kb = _keyword_box(b, L)
        vb = _visual_box(b, L)
        if kb and vb and _intersect(kb[0], vb):
            warnings.append(
                f"beat{i}({b.kind}) 关键词「{b.text}」bbox {tuple(round(v,1) for v in kb[0])} "
                f"与主视觉 bbox {tuple(round(v,1) for v in vb)} 可能重叠")
        if kb and kb[1] < 15:
            warnings.append(f"beat{i}({b.kind}) 关键词「{b.text}」缩号到 {kb[1]}px，太长考虑拆词")
    return errors, warnings


def montage(spec, renderer, path, per_beat=3, tile_w=270, tile_h=480, cols=6):
    """每拍 起点/中点/终点 静帧蒙太奇。返回拼图路径。"""
    cells = []
    for i, b in enumerate(spec.beats):
        for frac in (0.15, 0.5, 0.85):
            t = b.t + b.dur * frac
            im = renderer.frame(t).convert("RGB")
            cells.append((f"b{i+1} {t:.1f}s", im))
    tw, th = tile_w, tile_h
    rows = (len(cells) + cols - 1) // cols
    canvas = Image.new("RGB", (cols * tw, rows * (th + 16)), (18, 18, 28))
    d = ImageDraw.Draw(canvas)
    for i, (label, im) in enumerate(cells):
        x, y = (i % cols) * tw, (i // cols) * (th + 16)
        canvas.paste(im.resize((tw, th)), (x, y + 16))
        d.text((x + 4, y + 2), label, fill=(240, 220, 170))
    canvas.save(path)
    return path


def run_qc(recipe_path, portrait=True, montage_path=None, report_path=None):
    """完整 QC。返回 dict 报告；errors 非空时 exit code 应为 1。"""
    spec = from_json(json.load(open(recipe_path)))
    errors, warnings = lint_recipe(spec, portrait=portrait)
    montage_file = None
    if not errors:
        engine.set_canvas("portrait" if portrait else "landscape")
        renderer = MysticRenderer(spec)
        montage_file = montage(spec, renderer, montage_path or
                               os.path.splitext(recipe_path)[0] + "_qc.png")
    report = {
        "recipe": recipe_path,
        "title": spec.title,
        "beats": len(spec.beats),
        "duration": spec.duration,
        "errors": errors,
        "warnings": warnings,
        "montage": montage_file,
        "passed": not errors,
    }
    if report_path:
        with open(report_path, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
    return report
