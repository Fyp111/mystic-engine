# -*- coding: utf-8 -*-
"""自动质检（QC）：替代人肉逐帧看图，配方渲染前的最后一道门。

借鉴 Remotion 的 visual-testing 思路，四道检查：
  1. 时间轴 lint   —— beats 覆盖无缝隙/重叠、时长一致、字幕行数合法
  2. 布局 lint     —— 关键词 bbox 与主视觉 bbox 相交检测、长词溢出降级检测
  3. 风格档 lint   —— 历史用户反馈沉淀的规则库：字幕配对/引文溯源/动效覆盖/
                     线宽统一/题款统一/字体存在性（每轮反馈→一条自动断言，防复发）
  4. 视觉蒙太奇    —— 每拍起点/中点/终点静帧拼图，人眼 30 秒扫完全片

输出 qc_report.json + montage.png；有 error 退出码 1（可接 CI）。
"""
import os
import re
import json
from PIL import Image, ImageDraw

from . import engine
from .engine import MysticRenderer
from .spec import from_json
from .style import STYLE

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _norm_quote(t):
    """引文对校归一：去标点空白，只留实义字符。"""
    return re.sub(r"[\s，。、；：？！「」『』“”‘’'\"（）()\-—~…·．]", "", t or "")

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
        # 3D 星核动效 bbox：球体 R76 / 星环 R84 / 双星轨道 ~±100（effects3d）
        cy = lay.get("gather_person_cy", L("gather_person_cy", 205))
        return (MW / 2 - 100, cy - 100, MW / 2 + 100, cy + 100)
    if kind == "container":
        # 3D 星系/黑洞 bbox：星系盘 R118、黑洞盘 R112（倾斜后纵向 ~0.81）
        cy = (lay.get("cont_top", L("cont_top", 150)) + lay.get("cont_bot", L("cont_bot", 186))) / 2
        return (MW / 2 - 132, cy - 108, MW / 2 + 132, cy + 108)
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
    """关键词 bbox（与引擎统一版式同步）：所有原语关键词走 kw_x/kw_y/kw_size，
    beat.layout 可覆盖（兼容旧配方的 gather_kw_y 等旧键映射到统一键）。
    原语新增时无需在此登记（版式天然统一）。"""
    if not beat.text:
        return None
    lay = beat.layout or {}
    MW, MH = engine.MW, engine.MH
    kind = beat.kind
    if kind == "keyword":
        x, y, size = MW / 2, MH / 2 - 6, lay.get("big_kw_size", L("big_kw_size", 30))
    else:
        # 统一版式：x 居中（portrait kw_x=null；landscape 回退 MW-84，与引擎一致）
        x = lay.get("kw_x", L("kw_x", "default"))
        if x is None or isinstance(x, (int, float)):
            x = x if x is not None else MW / 2
        else:
            x = MW / 2 if MW <= MH else MW - 84
        y = lay.get("kw_y", L("kw_y", 68))
        size = lay.get("kw_size", L("kw_size", 22))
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


def lint_style(spec):
    """风格档规则库：历史用户反馈沉淀的自动断言。返回 (errors, warnings)。
    每条规则对应一类曾反复出现的用户反馈，新反馈先落为规则再修引擎。"""
    errors, warnings = [], []
    beats = sorted(spec.beats, key=lambda b: b.t)
    body = [b for b in beats if b.kind not in ("cover", "finale")]

    # R1 字体存在性（style.json fonts 节）：字体文件缺失 → 全片回退毛笔体，必须阻断
    fdir = os.path.join(_ROOT, "")
    for key in ("kai", "brush_fallback"):
        p = os.path.join(fdir, STYLE["fonts"][key])
        if not os.path.exists(p):
            errors.append(f"[字体] 风格档字体缺失: {STYLE['fonts'][key]}（回退字体不可接受）")

    # R2 字幕配对（每帧=一句原文+一句解释）：只约束「原文配对体」。
    # 判据：配方声明了 chapter 且 subtitle_mode≠narrative。
    # 自由叙事配方（chapter=None 或显式 narrative）字幕本来就是叙事文案，
    # 逐拍报「非§原文配对」是噪音——直接跳过，只在配对体里按配置升 error/warn。
    pairing_on = (bool(getattr(spec, "chapter", 0))
                  and getattr(spec, "subtitle_mode", "pair") != "narrative")
    hard = STYLE.get("qc", {}).get("subtitle_pairing", "error") == "error"
    ch = None
    if getattr(spec, "chapter", 0):
        kj = os.path.join(_ROOT, "data", "daoist", "daodejing.json")
        if os.path.exists(kj):
            db = json.load(open(kj, encoding="utf-8"))
            ch = next((c for c in db["chapters"] if c.get("no") == spec.chapter), None)
    for i, b in enumerate(beats):
        if not pairing_on:
            break
        if b.kind in ("cover", "finale") or not b.caption:
            continue
        lines = b.caption.split("\n")
        if not lines[0].startswith("\u00a7") or len(lines) < 2 or not lines[1].strip():
            msg = f"beat{i}({b.kind}) 字幕非「§原文+释义」配对: {b.caption[:30]!r}"
            (errors if hard else warnings).append(msg)
            continue
        if ch:  # R3 引文溯源：原文/释义必须逐字出自数据（防策划夹带私货；释义可多行）
            orig_n, gloss_n = _norm_quote(lines[0][1:]), _norm_quote("\n".join(lines[1:]))
            if orig_n and orig_n not in _norm_quote(ch.get("original", "")):
                errors.append(f"beat{i} 原文句不在数据 original 中: {lines[0][1:]!r}")
            if gloss_n and gloss_n not in _norm_quote(ch.get("gloss_ref", "")):
                errors.append(f"beat{i} 释义句不在数据 gloss_ref 中: {lines[1]!r}")

    # R4 动效覆盖（反馈：有的页面有动效有的没有）：正文拍禁用纯关键词镜头
    if STYLE.get("qc", {}).get("body_keyword_warn", True):
        for i, b in enumerate(beats):
            if b.kind == "keyword":
                warnings.append(f"beat{i} 为纯关键词镜头，无动效主体——正文拍每帧必有动效（keyword 仅限过渡/金句）")

    # R5 线宽统一（反馈：线条粗细不一致）：全片显式 asset_slim 必须唯一
    slims = {b.layout.get("asset_slim") for b in beats if (b.layout or {}).get("asset_slim") is not None}
    if len(slims) > 1:
        warnings.append(f"asset_slim 全片出现多个值 {sorted(slims)}——线稿线宽应统一（风格档 asset_norms.slim={STYLE['asset_norms']['slim']}）")

    # R7 动效风格统一（2026-12-07 用户反馈「中间那块风格不统一，什么都有」）：
    # 正文拍主视觉必须走 effects3d 粒子形态（visual_language.forms）；
    # 血脉类具象原语（tree/heart/meridian/overflow）只允许在无 chapter 的叙事配方中使用
    vl = STYLE.get("motion", {}).get("visual_language", {})
    _PARTICLE_KINDS = {"gather", "container", "armillary", "flow", "hook"}
    _LINEAGE_KINDS = set(vl.get("lineage_primitives", []))
    if vl and getattr(spec, "chapter", 0):
        for i, b in enumerate(beats):
            if b.kind in _LINEAGE_KINDS:
                warnings.append(f"beat{i}({b.kind}) 为血脉具象原语，不在统一粒子形态库——"
                                f"道德经正文拍应改用 gather/container/armillary/flow/hook 粒子形态")

    # R6 题款统一（反馈：整个项目缺统一性）：正文拍应配全片统一题款
    if len(body) > 2 and not getattr(spec, "side_text", ""):
        warnings.append("配方无顶层 side_text——正文拍缺全片统一竖排题款（如「道经·第一章」）")

    # R8 废弃布局键：统一关键词版式上线后引擎只读 kw_x/kw_y/kw_size，
    # 旧配方的 tree_kw_y / gather_kw_size 之类已无人读取——写了不生效，最容易骗人
    # （策划以为调过位置，实际关键词仍在默认槽）。抓到就提示改用统一键。
    dead = re.compile(r"^(?!big_)[a-z]+_(?:kw_x|kw_y|kw_size)$")
    for i, b in enumerate(beats):
        for k in (b.layout or {}):
            if dead.match(k):
                warnings.append(f"beat{i}({b.kind}) 布局键 {k} 已废弃且不生效"
                                f"（统一版式只读 kw_x/kw_y/kw_size）")

    return errors, warnings


def lint_recipe(spec, portrait=True):
    """时间轴 + 布局 + 风格档静态检查。返回 (errors, warnings)。"""
    errors, warnings = [], []
    # 风格档规则库（历史反馈断言）前置：规则不过不浪费渲染
    se, sw = lint_style(spec)
    errors.extend(se)
    warnings.extend(sw)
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
        if len(b.caption.split("\n")) > STYLE["subtitle"]["max_lines"]:
            warnings.append(f"beat{i}({b.kind}) 字幕超过 {STYLE['subtitle']['max_lines']} 行，底部空间可能不够")
        for ln in b.caption.split("\n"):
            if len(ln) > 22:
                warnings.append(f"beat{i}({b.kind}) 字幕单行 {len(ln)} 字偏长（建议≤22）")
    covered = sum(b.dur for b in beats)
    tail = spec.duration - max(b.t + b.dur for b in beats)
    if tail > 0.2:
        warnings.append(f"片尾 {tail:.1f}s 无 beat 覆盖（黑屏收尾）")
    # 3. 动效重复检测（观感雷同是反馈最多的问题）
    from collections import Counter
    kc = Counter(b.kind for b in beats)
    for k, c in kc.items():
        if c >= 4:
            tip = "（可配 layout.kw_variant: frame/ink/column 轮换，或不指定自动轮换）" if k == "keyword" \
                else "（建议换用其他原语，参考 tools/match_effects.py 的语义推荐）"
            warnings.append(f"原语 {k} 用了 {c} 次，动效观感雷同 {tip}")
    for i in range(len(beats) - 1):
        a, b = beats[i], beats[i + 1]
        if a.kind != b.kind:
            continue
        # 同原语但 style/素材显著不同（如 flow rings vs fork、gather 聚「道」vs 聚「名」）不算雷同
        style_keys = ("flow_style", "armillary_style")

        def _asset_id(bb):
            if bb.layout.get("person_text"):
                return "char:" + bb.layout["person_text"]
            return bb.layout.get("person_asset")

        if any(a.layout.get(k) and b.layout.get(k) and a.layout.get(k) != b.layout.get(k) for k in style_keys):
            continue
        if a.kind == "gather" and _asset_id(a) != _asset_id(b):
            continue
        warnings.append(f"beat{i} 与 beat{i+1} 连用同原语 {a.kind}，切镜后画面几乎一样")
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


def run_qc(recipe_path, portrait=True, montage_path=None, report_path=None,
           skip_montage=False):
    """完整 QC。返回 dict 报告；errors 非空时 exit code 应为 1。
    skip_montage=True 时只跑静态 lint，适合批量筛查/每日体检。"""
    with open(recipe_path, encoding="utf-8") as f:
        spec = from_json(json.load(f))
    errors, warnings = lint_recipe(spec, portrait=portrait)
    montage_file = None
    if not errors and not skip_montage:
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
