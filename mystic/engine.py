# -*- coding: utf-8 -*-
"""玄幻概念图解渲染引擎 V2：纯 Pillow、零 Token、确定性随机。

复刻「域外魔尊讲道·气运篇」的高精致视觉：
  径向暖褐渐变 + 暗角 + 发光打坐人形（莲座/经脉/气运核/符文）
  + 修仙HUD（左上栏目+下划线、左侧气运能量条、右上书法大字）
  + 金色光雨/漏斗 + 紫红魔气光束/爆点 + 底部双行字幕。

V2 升级（2026-12-05）：按原片逐帧细读重做，UI/线稿/特效全面精致化。
不变骨架由引擎提供，配方（mystic_spec）只声明变变量。
"""
import math
import json
import random
import os
from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageFilter

from .spec import MYSTIC
from .style import STYLE, prim_preset
from . import motion as _motion

# ===== 画布常量（自包含，不依赖其他引擎）=====
SCALE = 4     # 逻辑坐标 → 输出像素（480×270 → 1920×1080 / 270×480 → 1080×1920）
SS = SCALE    # 图层绘制倍率：必须 ≥ SCALE，否则 frame() 末尾的 resize 变成放大、超采样失效

_FALLBACK_FONTS = [
    "/System/Library/Fonts/STHeiti Medium.ttc",
    "/System/Library/Fonts/Hiragino Sans GB.ttc",
]
_font_cache = {}


def _fallback_font(size):
    """文楷字体缺失时的系统字体回退。"""
    key = size
    if key in _font_cache:
        return _font_cache[key]
    f = None
    for p in _FALLBACK_FONTS:
        if os.path.exists(p):
            try:
                f = ImageFont.truetype(p, size * SS)
                break
            except OSError:
                continue
    if f is None:
        f = ImageFont.load_default()
    _font_cache[key] = f
    return f

# ===== 画布与布局层（mystic 专属，独立于全局 W/H，不破坏其他 4 套引擎）=====
# 横屏逻辑 480×270 → 1920×1080；竖屏逻辑 270×480 → 1080×1920
MW, MH = 480, 270

# 布局参数：每个坐标走 L(key, 横屏默认值)，横屏零风险；竖屏注入覆盖值重排三段式
# 三段式原则：关键词=顶部 / 人物=中部 / 字幕=底部，从根上消除元素重叠
# 数值源=mystic/style.json portrait_layout（风格档唯一真源），这里仅存键名防缺失回退
PORTRAIT = dict(STYLE["portrait_layout"])
LAYOUT = {}
_BEAT_LAYOUT = {}  # 当前拍专属布局（配方 beat.layout 注入，优先级最高）
def L(key, default):
    if key in _BEAT_LAYOUT:
        return _BEAT_LAYOUT[key]
    return LAYOUT.get(key, default)
def set_canvas(mode):
    global MW, MH, LAYOUT
    if mode == "portrait":
        MW, MH = 270, 480
        LAYOUT = dict(PORTRAIT)
    else:
        MW, MH = 480, 270
        LAYOUT = {}
    return MW, MH

GOLD = (255, 205, 110)
GOLD_L = (255, 238, 190)
VIOLET = (190, 120, 255)
VIOLET_L = (230, 190, 255)
RED = (255, 90, 100)
RED_L = (255, 170, 160)
CYAN = (120, 220, 255)
INK = (245, 240, 228)

# ---------- 素材渲染规范（源自 style.json asset_norms：全项目强制统一，禁止逐拍自定义）----------
# 线宽：蒙版层基准 22px@1024（构建管线 _outline/线宽归一保证），画面线宽随素材显示尺寸等比缩放
# 颜色：素材一律金色（GOLD）；GOLD_L 仅限星点/亮头等小面积高光；亮度/深浅由规范常量统一控制
_NORMS = STYLE["asset_norms"]
# 素材统一色：按名字解析到引擎色板常量（GOLD 等，保持引擎视觉不变）；
# 也可直接给 RGB 数组做全局替换（换主题用）
ASSET_COLOR = (tuple(_NORMS["color"]) if isinstance(_NORMS["color"], list)
               else GOLD if _NORMS["color"] == "gold" else MYSTIC.get(_NORMS["color"], GOLD))
ASSET_LINE_A = _NORMS["line_a"]                   # 线稿亮度倍率：不额外提亮（深浅一致）
ASSET_GLOW_A = _NORMS["glow_a"]                   # 统一光晕强度
ASSET_TINT_W = _NORMS["tint_w"]                   # 统一高光混白比例（略提亮的手法全库一致）
ASSET_SLIM_DEFAULT = int(_NORMS["slim"])          # 全库统一目标线宽(px)：中轴骨架化

# 霞鹜文楷 Medium：正文与大字关键词统一用文楷（同族最协调、笔画均匀锐利、辉光下不发糊）
# 字体路径源自 style.json fonts 节；旧用的马善政毛笔书法已降为回退
_FONT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "")
_KAI = os.path.join(_FONT_DIR, STYLE["fonts"]["kai"])
_BRUSH = os.path.join(_FONT_DIR, STYLE["fonts"]["brush_fallback"])
_kai_cache = {}


def _kai(size):
    """小字正文用霞鹜文楷（小字号下最清晰锐利）；缺失回退书法体。"""
    key = size
    if key in _kai_cache:
        return _kai_cache[key]
    f = None
    for path in (_KAI, _BRUSH):
        if os.path.exists(path):
            try:
                f = ImageFont.truetype(path, int(size * SS))
                break
            except OSError:
                continue
    if f is None:
        f = _fallback_font(size)
    _kai_cache[key] = f
    return f


_brush_cache = {}


def _brush_sane(text):
    """文楷字库「·」(U+00B7) 齐全，无需替换；保留函数以兼容历史调用。"""
    return text


def _brush(size):
    """关键词/大字字体：霞鹜文楷（与正文同族、最清晰协调）；缺失回退书法体。"""
    key = size
    if key in _brush_cache:
        return _brush_cache[key]
    f = None
    for path in (_KAI, _BRUSH):
        if os.path.exists(path):
            try:
                f = ImageFont.truetype(path, int(size * SS))
                break
            except OSError:
                continue
    if f is None:
        f = _fallback_font(size)
    _brush_cache[key] = f
    return f


def _mix(c1, c2, t):
    """颜色线性插值。"""
    return tuple(int(c1[i] * (1 - t) + c2[i] * t) for i in range(3))


def ease(p):
    """缓动：委托给当前拍的动效预设（motion.py，Manim rate_functions 同源）。
    配方用 layout: {"ease": "bounce_out"} 按拍选曲线，默认 ease_out_cubic（legacy 行为）。"""
    return _motion.get(globals().get("_BEAT_RATE"))(p)


def col(name, default=None):
    return MYSTIC.get(name, default or GOLD)


# 节拍脉冲（由 MysticRenderer.frame 每帧更新，原语读取做卡点律动）
_BEAT_PULSE = 0.0


def pulse():
    """当前帧的节拍脉冲强度 0~1（强拍时刻=1，拍间衰减）。"""
    return _BEAT_PULSE


# ---------- 背景：径向暖褐渐变 + 暗角 ----------
def _bg():
    img = Image.new("RGB", (MW * SS, MH * SS), (10, 9, 14))
    px = img.load()
    cx, cy = MW * SS / 2, MH * SS * 0.46
    maxd = math.hypot(cx, cy)
    for y in range(MH * SS):
        for x in range(MW * SS):
            d = math.hypot(x - cx, y - cy) / maxd
            t = min(1.0, d * 1.45)
            # 中心暖褐微光（复刻原片暗棕底），边缘压暗到近黑
            px[x, y] = (int(48 * (1 - t) + 7 * t),
                        int(37 * (1 - t) + 7 * t),
                        int(29 * (1 - t) + 12 * t))
    # 暗角由上方径向渐变承担；原 30 层同心矩形框会造成"回音白边"，已移除
    pd = ImageDraw.Draw(img)
    # 星点（确定性）
    rnd = random.Random(20261118)
    for _ in range(80):
        x, y = rnd.uniform(0, MW) * SS, rnd.uniform(0, MH) * SS
        br = rnd.random()
        c = _mix((20, 18, 26), (150, 140, 130), br * 0.4)
        pd.ellipse((x - 0.6, y - 0.6, x + 0.6, y + 0.6), fill=c)
    # 金光氛围：中央暖金光晕 + 确定性金色光尘（screen 叠加，璀璨不脏）
    halo = Image.new("RGB", img.size, (0, 0, 0))
    hd = ImageDraw.Draw(halo)
    rnd2 = random.Random(20261206)
    cx0, cy0 = MW * SS / 2, MH * SS * 0.40
    hr = MW * SS * 0.72
    hd.ellipse((cx0 - hr, cy0 - hr * 1.15, cx0 + hr, cy0 + hr * 1.15), fill=(26, 19, 9))
    for _ in range(12):                      # 金色光尘斑（集中上半屏）
        bx = rnd2.uniform(0.08, 0.92) * MW * SS
        by = rnd2.uniform(0.06, 0.55) * MH * SS
        br_ = rnd2.uniform(8, 26) * SS
        b = rnd2.uniform(14, 34)
        hd.ellipse((bx - br_, by - br_, bx + br_, by + br_), fill=(int(b * 1.5), int(b), int(b * 0.45)))
    halo = halo.filter(ImageFilter.GaussianBlur(18 * SS))
    img = ImageChops.screen(img, halo)
    return img


# ---------- 发光绘制 ----------
def _paste_bbox(dst, ly):
    """RGBA 图层按内容 bbox 合成到 RGB 底图上。
    动效图层大多只占画面一角，全帧 alpha_composite 是逐像素全图 C 循环（实测 34ms/帧），
    bbox 裁剪后只处理内容区域；paste+mask 的直线混合与对不透明底的 alpha over 数学等价。"""
    bb = ly.getbbox()
    if bb is None:
        return
    region = ly.crop(bb)
    dst.paste(region, bb[:2], region)


def _scale_alpha(ly, k):
    """图层整体 alpha 缩放（统一退场用）：k<1 时按比例压暗透明度，k>=1 原样返回。"""
    if k >= 1.0:
        return ly
    ly.putalpha(ly.getchannel("A").point(lambda v: int(v * k)))
    return ly


def _blur_soft(img, radius):
    """内容感知省算力模糊：只模糊 alpha 内容 bbox 周边（pad=3×radius）的区域，
    大半径(r≥12)再降采样 4 倍、中半径(≥4 且区域大)降采样 2 倍。
    实测：PIL 模糊耗时主要由图像尺寸决定（全帧 r=1.2 也要 40ms），
    而动效图层大多只占画面一小角，裁剪后模糊耗时降为 1/10～1/50。"""
    bbox = img.getbbox()
    if bbox is None:
        return img
    w, h = img.size
    pad = int(radius * 3) + 4
    box = (max(0, bbox[0] - pad), max(0, bbox[1] - pad),
           min(w, bbox[2] + pad), min(h, bbox[3] + pad))
    region = img.crop(box)
    area = region.width * region.height
    k = 4 if radius >= 12 else (2 if radius >= 4 and area > 400_000 else 1)
    if k > 1:
        sw, sh = max(1, region.width // k), max(1, region.height // k)
        region = region.resize((sw, sh), Image.BILINEAR).filter(
            ImageFilter.GaussianBlur(radius / k)).resize((region.width, region.height), Image.BILINEAR)
    else:
        region = region.filter(ImageFilter.GaussianBlur(radius))
    out = img.copy()
    out.paste(region, (box[0], box[1]))
    return out


def _glow_text_layer(text, xy, font, color, glow=7, glow_a=0.9, canvas=None):
    """辉光字层。canvas=(w,h) 像素画布（默认全画布）；xy 为画布内像素坐标。"""
    W, H = canvas or (MW * SS, MH * SS)
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    a = int(255 * glow_a)
    d.text((int(xy[0]), int(xy[1])), text, font=font, fill=color + (a,), anchor="mm")
    return layer.filter(ImageFilter.GaussianBlur(glow))


def _gradient_text_layer(text, xy, font, top_c, bot_c, thick=0.8, canvas=None):
    """渐变金正文：文字转蒙版后贴竖向渐变；同色加粗笔画（清晰饱满，无外描边）。
    canvas=(w,h) 像素画布（默认全画布）；xy 为画布内像素坐标。"""
    size = canvas or (MW * SS, MH * SS)
    mask = Image.new("L", size, 0)
    md = ImageDraw.Draw(mask)
    md.text((int(xy[0]), int(xy[1])), text, font=font, fill=255, anchor="mm",
            stroke_width=max(0, int(thick * SS)))     # 同色加粗，非异色描边
    grad = Image.new("RGB", size)
    gdraw = ImageDraw.Draw(grad)
    h = size[1]
    for yy in range(h):
        t = yy / h
        gdraw.line([(0, yy), (size[0], yy)],
                   fill=tuple(int(top_c[i] * (1 - t) + bot_c[i] * t) for i in range(3)))
    layer = Image.new("RGBA", size, (0, 0, 0, 0))
    layer.paste(grad, (0, 0), mask)
    return layer


# ---------- 打坐人形（精致版）----------
def _bezier(p0, p1, p2, p3=None, n=20):
    """贝塞尔曲线采样：p3=None 为二次，否则三次。返回逻辑坐标点列。"""
    out = []
    for i in range(n + 1):
        t = i / n
        if p3 is None:
            x = (1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t ** 2 * p2[0]
            y = (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t ** 2 * p2[1]
        else:
            x = (1 - t) ** 3 * p0[0] + 3 * (1 - t) ** 2 * t * p1[0] + 3 * (1 - t) * t ** 2 * p2[0] + t ** 3 * p3[0]
            y = (1 - t) ** 3 * p0[1] + 3 * (1 - t) ** 2 * t * p1[1] + 3 * (1 - t) * t ** 2 * p2[1] + t ** 3 * p3[1]
        out.append((x, y))
    return out


# ---------- 人形资产（vtracer 矢量线稿 → alpha 蒙版，运行时染色）----------
_PERSON_MASK = {}


_CHAR_MASK = {}


def _char_mask(text):
    """把汉字（竖排多字）渲染成 alpha 蒙版，供 gather 聚字等动效使用；带缓存。"""
    if text in _CHAR_MASK:
        return _CHAR_MASK[text]
    f = _brush(200)
    imgs = []
    for ch in text:
        bbox = f.getbbox(ch)
        w = int(bbox[2] - bbox[0] + 8 * SS)
        h = int(bbox[3] - bbox[1] + 8 * SS)
        im = Image.new("L", (w, h), 0)
        ImageDraw.Draw(im).text((int(4 * SS - bbox[0]), int(4 * SS - bbox[1])), ch, font=f, fill=255)
        imgs.append(im)
    W = max(im.width for im in imgs)
    H = sum(im.height for im in imgs) + int(6 * SS) * (len(imgs) - 1)
    out = Image.new("L", (W, H), 0)
    y = 0
    for im in imgs:
        out.paste(im, ((W - im.width) // 2, y))
        y += im.height + int(6 * SS)
    _CHAR_MASK[text] = out
    return out


def _beat_asset_mask():
    """当拍聚形蒙版：优先 person_asset 文件，否则 person_text 实时字蒙版。"""
    if L("person_text", ""):
        return _char_mask(L("person_text", ""))
    return _person_mask()


def _person_mask():
    """加载人形 alpha 蒙版（未配置或文件缺失 → None 回退程序化人形）。"""
    rel = L("person_asset", "")
    if not rel:
        return None
    path = rel if os.path.isabs(rel) else os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))), rel)
    if not os.path.exists(path):
        return None
    key = os.path.getmtime(path)
    if key not in _PERSON_MASK:
        _PERSON_MASK[key] = Image.open(path).convert("L")
    return _PERSON_MASK[key]


def _taiji_draw(line, glow, cx, cy, scale, color, p=1.0):
    """程序化标准太极线稿：正圆 + 竖分 S 弧 + 双鱼眼，发丝线规格。
    替换骨架化素材（消除圆环毛刺与残缺鱼眼），入场沿用自顶向下描摹式显现。"""
    th = int(93 * scale * SS)
    box = th + 4 * SS
    lay = Image.new("RGBA", (box, box), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    c = box / 2
    R = th / 2
    lw = max(1, int(1.6 * SS))
    col = _mix(color, (255, 255, 255), ASSET_TINT_W) + (int(255 * ASSET_LINE_A),)
    d.ellipse((c - R, c - R, c + R, c + R), outline=col, width=lw)          # 外圆
    d.arc((c - R / 2, c - R, c + R / 2, c), 90, 270, fill=col, width=lw)    # S 弧上半（左凸）
    d.arc((c - R / 2, c, c + R / 2, c + R), 270, 90, fill=col, width=lw)    # S 弧下半（右凸）
    d.ellipse((c - lw / 2, c - lw / 2, c + lw / 2, c + lw / 2), fill=col)   # 补 S 弧中心衔接
    er = R * 0.16
    for ey in (c - R / 2, c + R / 2):                                       # 双鱼眼
        d.ellipse((c - er, ey - er, c + er, ey + er), outline=col, width=lw)
    if p < 1.0:
        lay = lay.crop((0, 0, box, max(2, int(box * ease(p)))))
    px = int(cx * SS - box / 2)
    py = int((cy + 37 * scale) * SS) - th
    line.alpha_composite(lay, (px, py))
    g = Image.new("RGBA", lay.size, color + (0,))
    g.putalpha(lay.split()[3].point(lambda v: int(v * ASSET_GLOW_A)))
    gb = g.filter(ImageFilter.GaussianBlur(2 * SS))    # 光晕外渗：线稿自带发光
    glow.alpha_composite(gb, (px, py))
    glow.alpha_composite(g, (px, py))


_RESIZE_CACHE = {}


def _mask_resized(m, w, h):
    """蒙版 LANCZOS 缩放缓存：同一拍内尺寸不变，逐帧 resize 是纯重复开销。"""
    key = (id(m), w, h)
    hit = _RESIZE_CACHE.get(key)
    if hit is None:
        hit = m.resize((w, h), Image.LANCZOS)
        if len(_RESIZE_CACHE) > 96:                 # 防膨胀：跨拍后旧尺寸淘汰
            _RESIZE_CACHE.clear()
        _RESIZE_CACHE[key] = hit
    return hit


def _paste_person_asset(line, glow, cx, cy, scale, color, p=1.0):
    """人形资产按 scale 染色贴入 line/glow 两层；p<1 自顶向下描摹式显现。

    与程序化人形垂直对齐：头顶约 cy-56*s，盘腿底 cy+37*s（总高约 93*s）。"""
    rel = L("person_asset", "")
    if not L("person_text", "") and "taiji" in rel:      # 太极走程序化几何（聚字拍除外）
        _taiji_draw(line, glow, cx, cy, scale, color, p)
        return
    mask = _beat_asset_mask()
    if mask is None:
        return
    target_h = max(8, int(93 * scale * SS))
    w = max(8, int(mask.width * target_h / mask.height))
    m = _mask_resized(mask, w, target_h)
    slim = int(L("asset_slim", 0))                # 目标线宽(px)：中轴骨架化（0=不瘦身；风格档 prim_layouts 按原语给默认）
    if slim >= 3:
        m = _slim_thin(m, L("person_asset", "") or "char:" + L("person_text", ""), slim)
    if p < 1.0:
        m = m.crop((0, 0, w, max(2, int(target_h * ease(p)))))
    px = int(cx * SS - w / 2)
    py = int((cy + 37 * scale) * SS) - target_h
    tint = Image.new("RGBA", m.size, _mix(color, (255, 255, 255), ASSET_TINT_W) + (0,))
    tint.putalpha(m.point(lambda v: min(255, int(v * ASSET_LINE_A))))
    line.alpha_composite(tint, (px, py))
    g = Image.new("RGBA", m.size, color + (0,))
    g.putalpha(m.point(lambda v: int(v * ASSET_GLOW_A)))
    gb = g.filter(ImageFilter.GaussianBlur(2 * SS))   # 光晕外渗：线稿自带发光
    glow.alpha_composite(gb, (px, py))
    glow.alpha_composite(g, (px, py))


def _asset_mask(rel):
    """加载通用 alpha 蒙版资产（容器/漏斗等），不存在返回 None。"""
    if not rel:
        return None
    path = rel if os.path.isabs(rel) else os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))), rel)
    if not os.path.exists(path):
        return None
    key = os.path.getmtime(path)
    if key not in _PERSON_MASK:
        _PERSON_MASK[key] = Image.open(path).convert("L")
    return _PERSON_MASK[key]


_SLIM_CACHE = {}


def _slim_thin(m, path_key, target_px):
    """粗笔画线稿 → 均匀细线（中轴骨架 + 圆盘膨胀），保留原细部与圆点核心。
    逐帧调用，结果按（素材路径, 尺寸, 目标线宽）缓存，只算一次。"""
    key = (path_key, m.size, target_px)
    hit = _SLIM_CACHE.get(key)
    if hit is not None:
        return hit
    import numpy as np
    from scipy import ndimage
    from skimage.morphology import medial_axis
    a = np.array(m) > 100
    if a.sum() == 0 or a.sum() == a.size:
        _SLIM_CACHE[key] = m
        return m
    try:
        import numpy as np_
        lab, n = ndimage.label(a)
        sizes = ndimage.sum(a, lab, range(1, n + 1)) if n else []
        # 实心圆点识别（太极鱼眼等）：独立小实心块，按比例缩成小圆点保留
        dot_keep = np_.zeros_like(a)
        line_a = a.copy()
        if n:
            for i in range(1, n + 1):
                sl = ndimage.find_objects(lab)[i - 1]
                bh, bw = sl[0].stop - sl[0].start, sl[1].stop - sl[1].start
                if sizes[i - 1] < 800 and sizes[i - 1] / max(1, bh * bw) > 0.55:
                    comp = lab == i
                    dot_keep |= comp
                    line_a &= ~comp
        if dot_keep.any():
            edt_dot = ndimage.distance_transform_edt(dot_keep)
            D = min(12.0, max(7.0, 0.4 * 2 * float(edt_dot.max())))
            dot_keep &= edt_dot >= D / 2 - 1
        sk, _ = medial_axis(line_a, return_distance=True)
        # 剪毛刺：迭代删除只有一个邻居的骨架端点（长≤10px 的短刺）
        K = np_.ones((3, 3), np_.uint8)
        K[1, 1] = 0
        skw = sk.astype(np_.uint8)
        for _ in range(10):
            nb = ndimage.convolve(skw, K, mode="constant", cval=0)
            ends = skw.astype(bool) & (nb <= 1)
            if not ends.any():
                break
            skw[ends] = 0
        dmap = ndimage.distance_transform_edt(skw == 0)
        keep = (dmap <= target_px / 2.0) | dot_keep
        out = Image.fromarray((keep * 255).astype("uint8"))
    except Exception:
        out = m                                     # 骨架化失败 → 原样回退
    _SLIM_CACHE[key] = out
    return out


def _paste_mask(line, glow, mask, rect, color=None, line_a=None, glow_a=None, fit="rect", anchor_y="top", slim=0, slim_key=""):
    """把 alpha 蒙版拉伸到 rect（MW/MH 逻辑坐标）并染色，贴入 line/glow 两层。
    颜色/亮度/光晕默认走素材渲染规范（ASSET_*）；glow 传 None 表示无光晕层。
    slim>0：MinFilter 侵蚀减细笔画（设备像素，9≈两侧各减 4px），与发丝线统一。

    fit="width"：只取 rect 宽度，高度按蒙版原始比例换算（不压扁）；
    anchor_y 决定 top 对齐 rect 上沿还是 bottom 对齐 rect 下沿。"""
    color = ASSET_COLOR if color is None else color
    line_a = ASSET_LINE_A if line_a is None else line_a
    glow_a = ASSET_GLOW_A if glow_a is None else glow_a
    x0, y0, x1, y1 = rect
    w = max(8, int((x1 - x0) * SS))
    if fit == "width":
        h = max(8, int(w * mask.height / mask.width))
        if anchor_y == "top":
            py = int(y0 * SS)
        else:
            py = int(y1 * SS) - h
    else:
        h = max(8, int((y1 - y0) * SS))
        py = int(y0 * SS)
    m = _mask_resized(mask, w, h)
    if slim >= 3:
        m = _slim_thin(m, slim_key, slim)           # 笔画瘦身成均匀细线，与全局发丝线协调
    px = int(x0 * SS)
    tint = Image.new("RGBA", m.size, _mix(color, (255, 255, 255), ASSET_TINT_W) + (0,))
    tint.putalpha(m.point(lambda v: min(255, int(v * line_a))))
    line.alpha_composite(tint, (px, py))
    if glow is not None:
        g = Image.new("RGBA", m.size, color + (0,))
        g.putalpha(m.point(lambda v: int(v * glow_a)))
        gb = g.filter(ImageFilter.GaussianBlur(2 * SS))   # 光晕外渗：线稿自带发光
        glow.alpha_composite(gb, (px, py))
        glow.alpha_composite(g, (px, py))


def _person_layers(cx, cy, scale, color, core_color, core=0.5, p=1.0, meridian=False, corrupt=False, decor=True):
    """打坐人形：优先矢量资产（正面线稿运行时染色+发光），否则回退程序化侧面人形。
    decor=False：跳过脊柱线与运池核装饰（太极/莲花等道家资产不需要人体装置感）。"""
    line = Image.new("RGBA", (MW * SS, MH * SS), (0, 0, 0, 0))
    glow = Image.new("RGBA", (MW * SS, MH * SS), (0, 0, 0, 0))
    use_asset = _beat_asset_mask() is not None
    if use_asset:
        _paste_person_asset(line, glow, cx, cy, scale, color, p)
    ld, gd = ImageDraw.Draw(line), ImageDraw.Draw(glow)
    c = color
    dim = _mix(c, (10, 9, 14), 0.45)
    s = scale

    def L(pts, col_, w=0.9):
        pxy = [(int(x * SS), int(y * SS)) for x, y in pts]
        ld.line(pxy, fill=_mix(col_, (255, 255, 255), 0.32) + (255,), width=max(2, int((w + 0.5) * SS)), joint="curve")
        gd.line(pxy, fill=col_ + (120,), width=max(4, int((w + 5) * SS)), joint="curve")
        gd.line(pxy, fill=col_ + (210,), width=max(2, int((w + 2) * SS)), joint="curve")

    if not use_asset:
        # ---- 半透明玻璃质感躯干（钟形/水滴，三次贝塞尔）----
        body = []
        body += _bezier((cx, cy - 36 * s), (cx - 14 * s, cy - 34 * s), (cx - 23 * s, cy - 18 * s), (cx - 24 * s, cy - 2 * s), 20)
        body += _bezier((cx - 24 * s, cy - 2 * s), (cx - 26 * s, cy + 14 * s), (cx - 20 * s, cy + 22 * s), (cx, cy + 24 * s), 20)
        body += _bezier((cx, cy + 24 * s), (cx + 20 * s, cy + 22 * s), (cx + 26 * s, cy + 14 * s), (cx + 24 * s, cy - 2 * s), 20)
        body += _bezier((cx + 24 * s, cy - 2 * s), (cx + 23 * s, cy - 18 * s), (cx + 14 * s, cy - 34 * s), (cx, cy - 36 * s), 20)
        ld.polygon([(int(x * SS), int(y * SS)) for x, y in body], fill=_mix(c, (10, 9, 14), 0.84) + (150,))
        L(body, c, 1.1)
        # 内轮廓玻璃反光
        inner = []
        inner += _bezier((cx - 4 * s, cy - 30 * s), (cx - 16 * s, cy - 26 * s), (cx - 18 * s, cy - 10 * s), (cx - 16 * s, cy + 2 * s), 14)
        inner += _bezier((cx - 16 * s, cy + 2 * s), (cx - 14 * s, cy + 14 * s), (cx - 8 * s, cy + 18 * s), (cx, cy + 18 * s), 14)
        inner += _bezier((cx, cy + 18 * s), (cx + 8 * s, cy + 18 * s), (cx + 14 * s, cy + 14 * s), (cx + 16 * s, cy + 2 * s), 14)
        inner += _bezier((cx + 16 * s, cy + 2 * s), (cx + 18 * s, cy - 10 * s), (cx + 16 * s, cy - 26 * s), (cx + 4 * s, cy - 30 * s), 14)
        L(inner, dim, 0.6)

        # ---- 头部（椭圆 + 天眼）----
        hd = [int(v * SS) for v in (cx - 9 * s, cy - 56 * s, cx + 9 * s, cy - 36 * s)]
        ld.ellipse(hd, fill=_mix(c, (10, 9, 14), 0.8) + (155,), outline=_mix(c, (255, 255, 255), 0.38) + (255,), width=max(2, int(1.2 * SS)))
        gd.ellipse(hd, outline=c + (180,), width=max(4, int(4 * SS)))
        ld.ellipse([int((cx - 2 * s) * SS), int((cy - 48 * s) * SS), int((cx + 2 * s) * SS), int((cy - 44 * s) * SS)], fill=GOLD_L + (255,))
        ld.line([(int(cx * SS), int((cy - 47 * s) * SS)), (int(cx * SS), int((cy - 39 * s) * SS))], fill=_mix(c, (255, 255, 255), 0.45) + (230,), width=max(1, int(SS)))

        # ---- 颈部念珠 ----
        for dy in (-35, -32, -29):
            epx = [int(v * SS) for v in (cx - 1.8 * s, cy + dy * s - 1.8 * s, cx + 1.8 * s, cy + dy * s + 1.8 * s)]
            ld.ellipse(epx, fill=_mix(c, (255, 255, 255), 0.35) + (255,))
            gd.ellipse(epx, fill=c + (150,))

        # ---- 脊柱能量线 ----
    # ---- 脊柱能量线 / 气运核：人体装置感装饰，道家资产模式下跳过 ----
    if decor:
        L(_bezier((cx, cy - 29 * s), (cx + 1 * s, cy - 10 * s), (cx - 1 * s, cy + 10 * s), (cx, cy + 20 * s), 16), c, 0.8)

        # ---- 气运核 / 运池（发光椭圆 + 高光 + 中竖线）----
        r = (5 + 9 * core) * s
        cyc = cy - 6 * s
        for k in range(5, 0, -1):
            gd.ellipse((int((cx - r * (1 + k * 0.35)) * SS), int((cyc - r * 1.15 * (1 + k * 0.35)) * SS),
                        int((cx + r * (1 + k * 0.35)) * SS), int((cyc + r * 1.15 * (1 + k * 0.35)) * SS)),
                       fill=core_color + (int(60 / k),))
        ld.ellipse((int((cx - r) * SS), int((cyc - r * 1.15) * SS), int((cx + r) * SS), int((cyc + r * 1.15) * SS)),
                   fill=core_color + (235,), outline=GOLD_L + (255,), width=max(1, int(SS)))
        ld.ellipse((int((cx - r * 0.36) * SS), int((cyc - r * 0.8) * SS), int((cx - r * 0.05) * SS), int((cyc + r * 0.3) * SS)), fill=(255, 255, 255, 95))
        ld.line([(int(cx * SS), int((cyc - r * 0.95) * SS)), (int(cx * SS), int((cyc + r * 0.95) * SS))], fill=(255, 255, 255, 220), width=max(1, int(SS)))

    if not use_asset:
        # ---- 盘腿 / 莲花座 ----
        for k, (w, yoff) in enumerate(((30, 22), (24, 26), (17, 29))):
            petal = _bezier((cx - w * s, cy + yoff * s), (cx - w * 0.5 * s, cy + (yoff + 8) * s),
                            (cx + w * 0.5 * s, cy + (yoff + 8) * s), (cx + w * s, cy + yoff * s), 18)
            L(petal, c if k == 0 else dim, 0.9)
        L(_bezier((cx - 22 * s, cy + 14 * s), (cx - 10 * s, cy + 30 * s), (cx + 10 * s, cy + 30 * s), (cx + 22 * s, cy + 14 * s), 18), dim, 0.8)

        # ---- 手臂（结印）----
        L(_bezier((cx - 16 * s, cy - 24 * s), (cx - 20 * s, cy - 6 * s), (cx - 10 * s, cy + 6 * s), (cx - 2 * s, cy + 8 * s), 12), dim, 0.9)
        L(_bezier((cx + 16 * s, cy - 24 * s), (cx + 20 * s, cy - 6 * s), (cx + 10 * s, cy + 6 * s), (cx + 2 * s, cy + 8 * s), 12), dim, 0.9)

    # ---- 经脉（魔化 / 运池剖面）----
    if meridian or corrupt:
        mc = RED_L if corrupt else VIOLET_L
        L(_bezier((cx, cy - 30 * s), (cx + 2 * s, cy - 10 * s), (cx - 2 * s, cy + 10 * s), (cx, cy + 20 * s), 14), mc, 1)
        for side in (-1, 1):
            br = _bezier((cx, cy - 22 * s), (cx + side * 10 * s, cy - 14 * s), (cx + side * 18 * s, cy - 2 * s), (cx + side * 16 * s, cy + 14 * s), 14)
            L(br, mc, 0.9)
            for f in (0.35, 0.6, 0.85):
                bx, by = br[int(f * len(br))]
                ld.ellipse([int((bx - 1.8) * SS), int((by - 1.8) * SS), int((bx + 1.8) * SS), int((by + 1.8) * SS)], fill=mc + (255,))

    # ---- 漂浮符文（原片：圆圈带横线）——已按用户要求移除，太极/莲花等资产保持纯净 ----

    glow = glow.filter(ImageFilter.GaussianBlur(7))
    return line, glow


# ---------- 顶部漏斗 + 光雨 ----------
# ---------- 容器轮廓实测（水贴碗壁的关键） ----------
_BOWL_PROFILE = {}


def _bowl_profile(mask, x0, x1, y_bot, H):
    """扫描容器 alpha 蒙版，逐行实测碗壁左右边缘（逻辑坐标）。

    mask 顶行=碗口、底行=碗底。返回 (ys, lefts, rights) 等长数组，
    ys 升序（碗口→碗底）。结果按 mask+几何缓存。"""
    key = (mask.size, round(x0), round(x1), round(y_bot), round(H, 2))
    if key in _BOWL_PROFILE:
        return _BOWL_PROFILE[key]
    mw, mh = mask.size
    px = mask.load()
    ys, lefts, rights = [], [], []
    for i in range(mh):
        row = [x for x in range(mw) if px[x, i] > 12]
        if not row:
            continue
        yl = y_bot - H * (1 - (i + 0.5) / mh)   # 蒙版第 i 行 → 逻辑 y
        lx = x0 + (min(row) / mw) * (x1 - x0)
        rx = x0 + ((max(row) + 1) / mw) * (x1 - x0)
        ys.append(yl)
        lefts.append(lx)
        rights.append(rx)
    _BOWL_PROFILE[key] = (ys, lefts, rights)
    return ys, lefts, rights


def _bowl_width_at(prof, y):
    """查逻辑高度 y 处碗壁 (left, right)；超出实测范围返回 None。"""
    import bisect
    ys, lefts, rights = prof
    if len(ys) < 2 or y < ys[0] or y > ys[-1]:
        return None
    i = bisect.bisect_right(ys, y) - 1
    j = min(i + 1, len(ys) - 1)
    t = (y - ys[i]) / max(1e-6, ys[j] - ys[i])
    return lefts[i] + (lefts[j] - lefts[i]) * t, rights[i] + (rights[j] - rights[i]) * t


def _funnel_rain(layers, cx, top_y, p, seed, color=GOLD, density=44):
    """漏斗落运：粒子只从宽口上方落入，在锥内沿壁收窄、从颈管流出落到下方。

    物理规律：每粒子固定横向偏移比 r∈[-1,1]，x = cx + r*span(y)，
    span(y) 随漏斗形状分段收窄——粒子永不越出漏斗轮廓。"""
    line = Image.new("RGBA", (MW * SS, MH * SS), (0, 0, 0, 0))
    glow = Image.new("RGBA", (MW * SS, MH * SS), (0, 0, 0, 0))
    ld, gd = ImageDraw.Draw(line), ImageDraw.Draw(glow)
    fw = L("funnel_fw", 74)
    rim_y = L("funnel_rim_y", top_y - 34)   # 口沿（宽口顶）
    tip_y = L("funnel_tip_y", top_y + 10)   # 锥底（颈口）
    fall_y = L("funnel_fall_y", top_y + 46) # 粒子落定深度
    fm = _asset_mask(L("funnel_asset", ""))
    if fm is not None:
        # 漏斗资产：贴进漏斗区域矩形（宽扁云气带，不遮下方文字），宽口顶对齐 rim_y
        _paste_mask(line, glow, fm, (cx - fw, rim_y, cx + fw, tip_y + 18),
                    fit="rect", anchor_y="top")
    else:
        funnel = [(cx - fw, rim_y), (cx + fw, rim_y), (cx + 14, tip_y), (cx - 14, tip_y)]
        pxy = [(int(x * SS), int(y * SS)) for x, y in funnel + [funnel[0]]]
        ld.line(pxy, fill=color + (160,), width=max(1, SS))
        gd.line(pxy, fill=color + (80,), width=3 * SS)
    neck = max(10, fw * 0.16)

    def span(y):
        """粒子在高度 y 处允许的横向半宽（严格贴合漏斗内壁）。"""
        if y <= rim_y:                      # 口沿附近：贴口宽度（粒子只在口内生成）
            return fw * 0.92
        if y <= tip_y:                      # 锥内：线性收窄到颈宽
            t = (y - rim_y) / max(1e-3, tip_y - rim_y)
            return neck + (fw * 0.95 - neck) * (1 - t)
        return neck + min(8, (y - tip_y) * 0.45)  # 颈下：细流微散

    rnd = random.Random(seed)
    spawn_top = rim_y - 6                   # 粒子只在漏斗口内及以下生成，不侵入标题区
    for i in range(density):
        r = rnd.uniform(-0.96, 0.96)
        speed = rnd.uniform(0.8, 1.15)
        flow = ((rnd.random() + p * 1.15) % 1.0)
        y = spawn_top + (fall_y - spawn_top) * min(1.0, flow * speed)
        s = span(max(y, rim_y))
        x = cx + r * s
        # 流光体：亮头部 + 3 段渐隐尾迹（沿竖直运动方向），替代生硬的点+横杆
        cc = _mix(color, (255, 255, 255), 0.35 + rnd.random() * 0.25)
        tail_len = (4 + 4 * speed) * (0.5 + 0.5 * rnd.random())
        for k, (fa, fl) in enumerate(((70, 0.45), (130, 0.3), (210, 0.25))):
            y1s = y - tail_len * fl - tail_len * 0.45 * k
            y0s = y - tail_len * (fl + 0.45 * k)
            ld.line([(int(x * SS), int(y0s * SS)), (int(x * SS), int(y1s * SS))],
                    fill=cc + (fa,), width=max(1, int((1.4 - 0.25 * k) * SS)))
        ld.ellipse((int(x * SS) - SS, int(y * SS) - SS, int(x * SS) + SS, int(y * SS) + SS), fill=GOLD_L + (230,))
        gd.ellipse((int(x * SS) - 2 * SS, int(y * SS) - 2 * SS, int(x * SS) + 2 * SS, int(y * SS) + 2 * SS), fill=color + (90,))
        if rim_y < y < tip_y:               # 锥内粒子贴壁微光
            gd.ellipse((int(x * SS) - 2 * SS, int(y * SS) - 2 * SS, int(x * SS) + 2 * SS, int(y * SS) + 2 * SS), fill=color + (70,))
    layers.append(line)
    layers.append(glow.filter(ImageFilter.GaussianBlur(6)))


# ---------- 发光光束 ----------
# ---------- 爆点 ----------
# ---------- UI 组件 ----------
# ---------- 原语 ----------
# ---------- 仪器线稿（armillary）：浑天仪 / 风水罗盘，替代粒子雨 ----------
# ---------- 发光光束 ----------
def _smooth_path(pts, steps=10):
    """Catmull-Rom 样条把折线控制点平滑成连续曲线（消除硬拐角）。"""
    if len(pts) < 3:
        return list(pts)
    P = [pts[0]] + list(pts) + [pts[-1]]
    out = []
    for i in range(1, len(P) - 2):
        p0, p1, p2, p3 = P[i - 1], P[i], P[i + 1], P[i + 2]
        for k in range(steps):
            t = k / steps
            t2 = t * t
            t3 = t2 * t
            x = 0.5 * (2 * p1[0] + (-p0[0] + p2[0]) * t
                       + (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t2
                       + (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t3)
            y = 0.5 * (2 * p1[1] + (-p0[1] + p2[1]) * t
                       + (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * t2
                       + (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * t3)
            out.append((x, y))
    out.append(pts[-1])
    return out


def _beam(layers, pts, p, seed, color=VIOLET, density=28, dots=True):
    line = Image.new("RGBA", (MW * SS, MH * SS), (0, 0, 0, 0))
    glow = Image.new("RGBA", (MW * SS, MH * SS), (0, 0, 0, 0))
    ld, gd = ImageDraw.Draw(line), ImageDraw.Draw(glow)
    pts = _smooth_path(pts)
    n = max(2, int(len(pts) * ease(p)))
    draw_pts = [(int(x * SS), int(y * SS)) for x, y in pts[:n]]
    if len(draw_pts) >= 2:
        gd.line(draw_pts, fill=color + (110,), width=3 * SS)
        ld.line(draw_pts, fill=_mix(color, (255, 255, 255), 0.3) + (235,), width=max(1, int(1.5 * SS)))
    if dots and p > 0.2:
        rnd = random.Random(seed)
        for i in range(density):
            f = ((i / density) + p * 1.1) % 1.0
            idx = f * (len(pts) - 1)
            j = min(int(idx), len(pts) - 2)
            t = idx - j
            x = pts[j][0] + (pts[j + 1][0] - pts[j][0]) * t
            y = pts[j][1] + (pts[j + 1][1] - pts[j][1]) * t
            # 流光珠：尺寸沿路径起伏，亮头 + 渐隐短尾（沿切线反方向）
            r = 0.7 + 1.2 * (0.5 + 0.5 * math.sin(f * math.pi * 7 + seed))
            cc = _mix(color, (255, 255, 255), 0.3 + rnd.random() * 0.3)
            if j >= 2:
                x2 = pts[j - 2][0] + (pts[j][0] - pts[j - 2][0]) * 0.4
                y2 = pts[j - 2][1] + (pts[j][1] - pts[j - 2][1]) * 0.4
            else:
                x2, y2 = x - 1.5, y
            ld.line([(int(x2 * SS), int(y2 * SS)), (int(x * SS), int(y * SS))],
                    fill=color + (115,), width=max(1, int(r * SS)))
            ld.ellipse((int((x - r) * SS), int((y - r) * SS), int((x + r) * SS), int((y + r) * SS)), fill=cc + (240,))
            gd.ellipse((int((x - r - 1) * SS), int((y - r - 1) * SS), int((x + r + 1) * SS), int((y + r + 1) * SS)), fill=color + (90,))
    layers.append(line)
    layers.append(glow.filter(ImageFilter.GaussianBlur(6)))


# ---------- 爆点 ----------
def _burst(layers, cx, cy, p, seed, color=VIOLET):
    line = Image.new("RGBA", (MW * SS, MH * SS), (0, 0, 0, 0))
    glow = Image.new("RGBA", (MW * SS, MH * SS), (0, 0, 0, 0))
    ld, gd = ImageDraw.Draw(line), ImageDraw.Draw(glow)
    rnd = random.Random(seed)
    e = ease(p)
    tail = 1.0 - min(1.0, max(0.0, (p - 0.55) / 0.45))   # 拍尾淡出，不再瞬间消失
    r = 4 + 14 * math.sin(p * math.pi)
    gd.ellipse((int((cx - r) * SS), int((cy - r) * SS), int((cx + r) * SS), int((cy + r) * SS)),
               fill=color + (int(160 * tail),))
    for i in range(44):
        ang = rnd.uniform(0, 2 * math.pi)
        dist = (8 + rnd.random() * 46) * e
        x, y = cx + math.cos(ang) * dist, cy + math.sin(ang) * dist
        cc = _mix(color, GOLD_L, rnd.random() * 0.5)
        ld.line([(int(x * SS), int(y * SS)), (int((x + math.cos(ang) * 4) * SS), int((y + math.sin(ang) * 4) * SS))],
                fill=cc + (int(220 * tail),), width=max(1, SS))
    layers.append(line)
    layers.append(glow.filter(ImageFilter.GaussianBlur(5)))


# ---------- UI 组件 ----------
def _ui_header(layers, spec, idx, total):
    layer = Image.new("RGBA", (MW * SS, MH * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    hx, hy = L("header_x", 12), L("header_y", 8)
    d.text((int(hx * SS), int(hy * SS)), _brush_sane(spec.header), font=_kai(10), fill=GOLD + (225,))
    d.line([(int(hx * SS), int((hy + 15) * SS)), (int(L("header_ul_end", 90) * SS), int((hy + 15) * SS))],
           fill=GOLD + (170,), width=max(1, SS))
    if total:
        d.text((int((MW - L("page_x_off", 14)) * SS), int(L("page_y", 9) * SS)), f"{idx+1:02d}/{total:02d}",
               font=_kai(9), fill=_mix(GOLD, INK, 0.3) + (175,), anchor="ra")
    layers.append(layer)


def _ui_energy_bar(layers, value, label=""):
    """流光柱：细渐变光条 + 顶部光珠。标签默认不显示（反馈：文字标签与主体脱节显乱）。"""
    layer = Image.new("RGBA", (MW * SS, MH * SS), (0, 0, 0, 0))
    glow = Image.new("RGBA", (MW * SS, MH * SS), (0, 0, 0, 0))
    d, gd = ImageDraw.Draw(layer), ImageDraw.Draw(glow)
    x = L("bar_x", MW - 18)
    y0, y1 = L("bar_y0", 96), L("bar_y1", 210)
    # 竖排金色小字（仅显式传入 label 时绘制）
    for i, ch in enumerate(_brush_sane(label) if label else []):
        d.text((int(x * SS), int((y0 - 18 + i * 13) * SS)), ch, font=_kai(9),
               fill=GOLD + (215,), anchor="mm")
    # 轨道暗线
    d.line([(int(x * SS), int((y0 + 4) * SS)), (int(x * SS), int(y1 * SS))],
           fill=_mix(GOLD, (10, 9, 14), 0.62) + (130,), width=max(1, SS))
    # 填充：自下而上由暗到亮的渐变双线（模拟圆柱流光）
    fh = (y1 - y0) * max(0.05, value)
    steps = 22
    w_half = 1.3
    for k in range(steps):
        t = k / steps
        ya = y1 - fh * t
        yb = y1 - fh * (k + 1) / steps
        a = int(55 + 175 * t)
        col = _mix(_mix(GOLD, (10, 9, 14), 0.5), GOLD_L, t)
        d.line([(int((x - w_half) * SS), int(ya * SS)), (int((x - w_half) * SS), int(yb * SS))], fill=col + (a,), width=max(1, int(1.2 * SS)))
        d.line([(int((x + w_half) * SS), int(ya * SS)), (int((x + w_half) * SS), int(yb * SS))], fill=col + (a,), width=max(1, int(1.2 * SS)))
        if k > steps * 0.3:
            gd.line([(int(x * SS), int(ya * SS)), (int(x * SS), int(yb * SS))], fill=GOLD + (int(18 + 30 * t),), width=max(2, int(2.6 * SS)))
    # 顶部光珠 + 光晕
    top = y1 - fh
    r = 1.6
    d.ellipse((int((x - r) * SS), int((top - r) * SS), int((x + r) * SS), int((top + r) * SS)), fill=GOLD_L + (240,))
    gd.ellipse((int((x - 3) * SS), int((top - 3) * SS), int((x + 3) * SS), int((top + 3) * SS)), fill=GOLD + (130,))
    layers.append(_blur_soft(glow, 3))
    layers.append(layer)


def _ui_keyword(layers, text, color=GOLD, x=None, y=None, size=22, pulse=0.0, scale=1.0, alpha=1.0,
                max_w=None):
    if not text:
        return
    text = _brush_sane(text)
    # 防溢出：毛笔字实际字宽用 getlength 实测（比字数估算准），超宽自动缩字号
    size = int(size)
    font = _brush(size)
    max_w = max_w if max_w is not None else MW * 0.88
    real_w = font.getlength(text) / SS          # 逻辑像素宽
    if real_w > max_w:
        size = max(12, int(size * max_w / real_w))
        font = _brush(size)
        real_w = font.getlength(text) / SS
    # 竖屏：未指定 kw_x 时居中；横屏默认右上 MW-84；显式 None/数字分别强制居中/定位
    if x is None:
        kw_x = L("kw_x", "default")
        if kw_x is None or isinstance(kw_x, (int, float)):
            x = kw_x if kw_x is not None else MW / 2
        else:
            x = MW / 2 if MW <= MH else MW - 84
    if y is None:
        y = L("kw_y", 68)
    beat_boost = globals().get("_BEAT_PULSE", 0.0)
    # 自动入场（Remotion spring 启发）：调用方未显式指定 alpha/scale 时，
    # 按拍内局部时间给 0.4s 弹性缩放入场 + 0.3s 淡入，消除切镜瞬间的硬蹦。
    # _p_keyword 等自带入场的调用方会显式传 alpha/scale，不受影响。
    local = globals().get("_BEAT_LOCAL")
    if local is not None and alpha >= 1.0 and scale == 1.0:
        ent = _motion.get("spring")(min(1.0, local / 0.4))
        alpha = min(1.0, local / 0.3)
        scale = 0.93 + 0.07 * ent
    # 文字在独立小画布上渲染（辉光模糊只算小图，快且不糊全画面），再贴回全画布。
    # 入场缩放绕小画布中心（=字心）进行，避免全画布缩放导致文字漂移。
    tw = int((real_w + 60) * SS)
    th = int(size * 2.8 * SS)
    tc = (tw // 2, th // 2)                  # 字心 = 小画布中心
    stack = [
        _glow_text_layer(text, tc, font, color, glow=9 + 4 * beat_boost, glow_a=0.22, canvas=(tw, th)),
        _glow_text_layer(text, tc, font, _mix(color, (255, 230, 160), 0.4), glow=4 + 2 * beat_boost, glow_a=0.42, canvas=(tw, th)),
        _gradient_text_layer(text, tc, font, _mix(color, (255, 244, 214), 0.55 + 0.15 * pulse),
                             _mix(color, (120, 78, 20), 0.35), thick=0, canvas=(tw, th)),
    ]
    flat = stack[0]
    for l in stack[1:]:
        flat = Image.alpha_composite(flat, l)
    if alpha < 1.0:
        flat.putalpha(flat.getchannel("A").point(lambda v: int(v * alpha)))
    if scale != 1.0:
        fw, fh = max(1, int(tw * scale)), max(1, int(th * scale))
        flat = flat.resize((fw, fh), Image.LANCZOS)
    canvas = Image.new("RGBA", (MW * SS, MH * SS), (0, 0, 0, 0))
    canvas.paste(flat, (int(x * SS - flat.width / 2), int(y * SS - flat.height / 2)), flat)
    layers.append(canvas)


def _ui_side_text(layers, e=1.0):
    """右侧竖排原文（古籍题款风）：所有拍通用，layout.side_text 启用。
    逐字浮现 + 整体上浮入场。"""
    side = L("side_text", "")
    if not side:
        return
    ly = Image.new("RGBA", (MW * SS, MH * SS), (0, 0, 0, 0))
    sd = ImageDraw.Draw(ly)
    sx = L("side_x", MW - 30)
    sy0 = L("side_y0", 84)
    drift = (1 - e) * 8                      # 入场上浮
    for i, ch in enumerate(side):
        a = int(205 * max(0.0, min(1.0, e * 2.0 - i * 0.07)))
        if a <= 0:
            continue
        sd.text((int(sx * SS), int((sy0 + i * 15 - drift) * SS)), ch, font=_kai(10),
                fill=GOLD_L + (a,), anchor="mm")
    sd.line([(int((sx - 9) * SS), int((sy0 - 8 - drift) * SS)),
             (int((sx - 9) * SS), int((sy0 + len(side) * 15 - drift) * SS))],
            fill=GOLD + (int(115 * e),), width=max(1, SS))
    layers.append(ly)


def _ui_seal(layers, e, sx, sy, char="道", size=15):
    """朱红印章（题款落章）：圆角方章 + 白字，落章式入场（快速盖章 + 微缩定）。"""
    if e <= 0:
        return
    a = int(235 * min(1.0, e * 1.4))
    s_sz = size * (1 + 0.22 * (1 - min(1.0, e)))   # 盖章瞬间略大再收缩
    half = s_sz / 2
    ly = Image.new("RGBA", (MW * SS, MH * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(ly)
    x0, y0 = int((sx - half) * SS), int((sy - half) * SS)
    x1, y1 = int((sx + half) * SS), int((sy + half) * SS)
    d.rounded_rectangle((x0, y0, x1, y1), radius=int(2.5 * SS), fill=(168, 32, 32, a))
    d.rounded_rectangle((x0 + SS, y0 + SS, x1 - SS, y1 - SS), radius=int(1.8 * SS),
                        outline=(240, 225, 210, min(255, a + 20)), width=max(1, SS // 2))
    d.text((int(sx * SS), int(sy * SS)), _brush_sane(char), font=_brush(size * 0.78),
           fill=(246, 238, 226, min(255, a + 15)), anchor="mm")
    layers.append(ly)


def _ui_subtitle(layers, caption, enter=1.0, exit_=1.0):
    """底部字幕。enter/exit∈[0,1]：拍首淡入、拍尾淡出（消除切镜硬切突现）。
    enter<1 时字幕从下方 3px 滑入就位（位移+透明度组合，Remotion stagger 启发）。"""
    if not caption:
        return
    a = min(enter, exit_)
    if a <= 0.01:
        return
    lines = caption.split("\n")
    layer = Image.new("RGBA", (MW * SS, MH * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    f = _kai(L("sub_size", 12))
    gap = L("sub_gap", 16)
    y0 = MH - L("sub_bottom", 92) - (len(lines) - 1) * gap   # 三行字幕整体收进金框内（框底 MH-72）
    y_off = 3.0 * (1.0 - enter)
    local = globals().get("_BEAT_LOCAL")                     # 逐行 stagger：释义行比原文行晚 0.12s 淡入
    for i, ln in enumerate(lines):
        x, y = MW / 2, y0 + i * gap + y_off
        la = a
        if local is not None and local < 1.2:
            la *= min(1.0, max(0.0, (local - i * 0.12) / 0.35))
        # § 前缀 = 原文句（金色），其余 = 释义句（乳白）：每帧「一句原文+一句解释」配对呈现
        orig = ln.startswith("\u00a7")
        if orig:
            ln = ln[1:]
        ln = _brush_sane(ln)
        _sub = STYLE["subtitle"]
        col_ln = tuple(_sub["original_color"]) if orig else tuple(_sub["gloss_color"])
        # 单层浅色字，无描边无加粗：深色底上最清晰（旧的双层深色描边导致发糊）
        d.text((int(x * SS), int(y * SS)), ln, font=f, fill=col_ln + (int(245 * la),), anchor="mm")
    layers.append(layer)


def _ui_wave_divider(layers, y, seed):
    layer = Image.new("RGBA", (MW * SS, MH * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    rnd = random.Random(seed)
    # 避让两侧 HUD：左让开能量条（x<34）、右让开题款列（x>MW-46），分隔线不压 UI
    x0, x1 = (34 if MW <= MH else 0), (MW - 46 if MW <= MH else MW)
    pts = []
    for x in range(int(x0), int(x1) + 1, 8):
        yy = y + math.sin(x * 0.08 + rnd.random() * 0.1) * 3
        pts.append((int(x * SS), int(yy * SS)))
    d.line(pts, fill=GOLD + (105,), width=max(1, SS))
    layers.append(layer)


# ---------- 原语 ----------
def _center_halo(layers, cx, cy, r, e, color=None):
    """中心舞台光晕：主体背后的呼吸金光垫层（全片中心动画统一的光效语言）。
    e∈[0,1] 控制亮度入场，r 为主体视觉半径（晕圈扩到 1.5r）。"""
    color = color or GOLD
    h = Image.new("RGBA", (MW * SS, MH * SS), (0, 0, 0, 0))
    hd = ImageDraw.Draw(h)
    # 轻微呼吸：统一动效语言（motion.breathe，基准频率 style.json motion.breathe_hz）
    _local_h = globals().get("_BEAT_LOCAL") or 0.0
    breathe = _motion.breathe(_local_h, amp=0.05)
    steps = 6
    for i in range(steps, 0, -1):
        f = i / steps                                    # 1=最外圈
        rr = r * (1.5 - 0.5 * f) * breathe
        a = int((6 + 26 * (1 - f)) * e)
        hd.ellipse((int((cx - rr) * SS), int((cy - rr) * SS),
                    int((cx + rr) * SS), int((cy + rr) * SS)), fill=color + (a,))
    layers.append(_blur_soft(h, 5 * SS))


def _fx_starfield(layers, beat, p):
    """星空底纹（3D 拍统一母题）：确定性星点 + 缓慢漂移 + 呼吸闪烁（motion 统一频率）。"""
    import numpy as np
    _local = globals().get("_BEAT_LOCAL") or 0.0
    ly = Image.new("RGBA", (MW * SS, MH * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(ly)
    rng = np.random.default_rng(beat.seed * 7 + 11)
    n = 150
    xs = rng.random(n) * MW
    ys = rng.random(n) * (MH - 150) + 42          # 避开页眉与字幕区
    tw = rng.random(n)                            # 亮度相位（兼作漂移速度差）
    drift = _local * 2.2
    for i in range(n):
        xx = (xs[i] + drift * (0.4 + 0.6 * tw[i])) % MW
        a = int((30 + 66 * tw[i]) * (0.55 + 0.45 * math.sin(2 * math.pi * 0.5 * _local + tw[i] * 6.28)))
        if a <= 6:
            continue
        s = 1 if tw[i] < 0.82 else 2
        col = GOLD_L if tw[i] > 0.9 else GOLD
        d.ellipse((int(xx * SS) - s * SS, int(ys[i] * SS) - s * SS,
                   int(xx * SS) + s * SS, int(ys[i] * SS) + s * SS), fill=col + (min(200, a),))
    layers.append(ly)


def _particle_layer(layers, beat, p, build_fn, cx, cy, scale, base_size=1.9,
                    ry=0.0, rx=0.0, alpha=None):
    """统一粒子层：所有正文原语共用——构造点云→旋转→透视→draw_cloud 辉光点。
    build_fn() 返回 (pts, lum)；新的粒子形态只需在 effects3d 加构造函数即可接入。
    这是「形态可变、视觉语言不变」的核心：颜色/辉光/投影全走这一条路径。"""
    from . import effects3d as fx3d
    _local = globals().get("_BEAT_LOCAL") or 0.0
    layer = Image.new("RGBA", (MW * SS, MH * SS), (0, 0, 0, 0))
    a = min(1.0, p * 3.0) if alpha is None else alpha
    pts, lum = build_fn()
    cur = fx3d.rotate(pts, ry + _local * 0.3, rx)
    sx, sy, dep, _ = fx3d.project(cur, cx, cy, scale=scale)
    fx3d.draw_cloud(layer, sx, sy, dep, lum, SS=SS, base_size=base_size, alpha=a)
    layers.append(layer)
    return layer


# 拖尾权重：本帧 / 前一帧 / 前两帧（解析运动 f(t-k·dt) 直接回溯）
_TRAIL_W = (1.0, 0.40, 0.16)


def _fx_cloud(layers, evolve, cx, cy, scale, base_size=1.8, alpha=1.0,
              ry=0.0, rx=0.0, layer=None, trails=2):
    """统一发光粒子层（2026-12-07 发光/运动逻辑重构）：
    evolve(t) -> (pts, lum) 为时间解析函数（粒子真实流动/公转/发射），
    拖尾 = 对 f(t-k·dt) 以递减 alpha 重绘（运动感来自真实轨迹而非残影贴图）；
    绘制走 effects3d 软边光斑 sprite（ManimGL 径向幂衰减，无硬边）。
    传 layer 则画入既有层（便于同层叠加亮核/轮廓），否则新建层 append。"""
    from . import effects3d as fx3d
    _local = globals().get("_BEAT_LOCAL") or 0.0
    own = layer is None
    if own:
        layer = Image.new("RGBA", (MW * SS, MH * SS), (0, 0, 0, 0))
    for k in range(trails + 1):
        tt = _local - k * 0.07
        pts, lum = evolve(max(0.0, tt))
        cur = fx3d.rotate(pts, ry, rx) if (ry or rx) else pts
        sx, sy, dep, _ = fx3d.project(cur, cx, cy, scale=scale)
        fx3d.draw_cloud(layer, sx, sy, dep, lum, SS=SS,
                        base_size=base_size, alpha=alpha * _TRAIL_W[k])
    if own:
        layers.append(layer)
    return layer


def _p_gather(layers, beat, p):
    """星核动效（3D 粒子）：深空粒子汇聚成自转天体，按同类出现序号轮换三变体：
    星核球体 / 倾斜星环 / 双星互绕。替换旧聚字线稿动效（用户反馈：不要都写字，
    线条动效要科技感；多方比较后选 numpy 点云 + 透视投影，见 effects3d.py）。"""
    import numpy as np
    from . import effects3d as fx3d
    cx = MW / 2
    pcy = L("gather_person_cy", 205)
    _center_halo(layers, cx, pcy, 95, ease(p))
    _fx_starfield(layers, beat, p)
    _local = globals().get("_BEAT_LOCAL") or 0.0
    occ = int(L("_occ", 0)) % 3
    layer = Image.new("RGBA", (MW * SS, MH * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    alpha = min(1.0, p * 3.0)
    if occ == 0:
        # 星核球体：粒子从 1.9R 深空带 stagger 汇聚到球面，入位后每粒子绕
        # 自身随机轴旋进（球面流，表面星光"活"起来）+ 拖尾轨迹
        pts0, lum, axes, om = fx3d.sphere_cloud(500, seed=beat.seed)
        R = 76
        phase = min(1.0, p / 0.55)
        delay = np.random.default_rng(beat.seed + 5).random(len(pts0)) * 0.45
        k = np.clip((phase - delay) / (1.0 - delay), 0, 1)
        ek = (1 - (1 - k) ** 3)

        def evolve(tt, pts0=pts0, lum=lum, axes=axes, om=om, ek=ek, R=R):
            cur = fx3d.sphere_flow(pts0, axes, om, tt)
            cur = cur * (1.9 * (1 - ek) + ek)[:, None]   # 深空→球面汇聚
            return cur, lum

        _fx_cloud(layers, evolve, cx, pcy, scale=R, base_size=1.7,
                  alpha=alpha * 0.85, ry=_local * 0.55, rx=0.28, layer=layer)
        # 轮廓环（球体剪影）：没有 rim 时点云投影呈盘状、看不出球形
        rim_r = R * 1.03
        d.ellipse((int((cx - rim_r) * SS), int((pcy - rim_r) * SS),
                   int((cx + rim_r) * SS), int((pcy + rim_r) * SS)),
                  outline=(255, 232, 168, int(150 * alpha)), width=max(1, int(1.8 * SS)))
        # 核心亮斑：软边光斑（替代实心椭圆，硬边=发光难看主因）
        for hr, ha in ((int(11 * SS), 0.50), (int(5 * SS), 0.95)):
            spr = fx3d._glow_sprite(hr, (255, 244, 214), ha)
            layer.paste(spr, (int(cx * SS) - spr.size[0] // 2,
                              int(pcy * SS) - spr.size[1] // 2), spr)
    elif occ == 1:
        # 倾斜星环：粒子沿轨道真实公转（差速，内快外慢）绕中心亮星
        rr_, th0_, y_, lum, w_ = fx3d.ring_orbit(340, seed=beat.seed + 3)
        R = 84

        def evolve(tt, rr_=rr_, th0_=th0_, y_=y_, lum=lum, w_=w_):
            x, z = fx3d.orbit_pos(rr_, th0_, w_, tt)
            return np.stack([x, y_, z], axis=1), lum

        _fx_cloud(layers, evolve, cx, pcy, scale=R, base_size=2.1,
                  alpha=alpha, rx=0.42, layer=layer)
        d.ellipse((int((cx - 9) * SS), int((pcy - 9) * SS), int((cx + 9) * SS), int((pcy + 9) * SS)),
                  fill=(255, 240, 200, int(225 * alpha)))
    else:
        # 双星互绕：两团星核左右分离（固定布局防重叠），各自球面流 + 同步上下浮动；
        # 双星之间能量以流动粒子传递（光带=流动粒子，不再画线）
        orb = 58
        for sgn_i, sgn in enumerate((0.0, math.pi)):
            ang = _local * 0.5 + sgn
            ox = cx + math.cos(ang) * orb * 0.12 + (orb - 26) * (1 if sgn_i else -1)
            oy = pcy + math.sin(ang * 1.3 + sgn_i * 1.1) * 9
            pts0, lum, axes, om = fx3d.sphere_cloud(230, seed=beat.seed + (3 if sgn_i else 0))

            def evolve(tt, pts0=pts0, lum=lum, axes=axes, om=om, dir_=1 if sgn_i == 0 else -1):
                return fx3d.sphere_flow(pts0, axes, om, tt * dir_), lum

            _fx_cloud(layers, evolve, ox, oy, scale=34, base_size=2.0,
                      alpha=alpha, ry=_local * 0.3, rx=0.35, layer=layer)
            # 星核亮斑 + 外圈柔光晕
            d.ellipse((int((ox - 11) * SS), int((oy - 11) * SS), int((ox + 11) * SS), int((oy + 11) * SS)),
                      fill=(255, 232, 168, int(70 * alpha)))
            d.ellipse((int((ox - 5) * SS), int((oy - 5) * SS), int((ox + 5) * SS), int((oy + 5) * SS)),
                      fill=(255, 244, 214, int(245 * alpha)))
        # 双星之间：能量粒子流（双向对流=交换；光带由流动粒子形成，替代硬线）
        bu0, bv, bphi, bamp, bl = fx3d.bridge_stream(150, seed=beat.seed + 31)
        bgap = 26.0 / 40.0                            # 单位坐标：桥半长 26px @ scale 40

        def evolve_b(tt, bu0=bu0, bv=bv, bphi=bphi, bamp=bamp, bl=bl, bgap=bgap):
            pts, bright = fx3d.evolve_bridge(bu0, bv, bphi, bamp, tt, gap=bgap)
            return pts, bl * bright

        _fx_cloud(layers, evolve_b, cx, pcy, scale=40, base_size=1.6,
                  alpha=alpha * 0.85, layer=layer)
    layers.append(layer)
    _ui_keyword(layers, beat.text, col(beat.color, GOLD), x=None, y=L("kw_y", 68),
                size=L("kw_size", 22), pulse=p)


def _p_container(layers, beat, p):
    """星系动效（3D 粒子）：普通=对数螺旋星系自中心涌出差速旋转（万物生发）；
    deep=黑洞吸积盘坍缩 + 光子环（玄，深不可测）。
    替换旧碗容器线稿（用户反馈：碗去掉，换效果好的三维动效）。kind 名保留，剧本零改动。"""
    import numpy as np
    from . import effects3d as fx3d
    deep = beat.mode == "deep"
    cx = MW / 2
    pcy = (L("cont_top", 150) + L("cont_bot", 186)) / 2
    _center_halo(layers, cx, pcy, 120 if deep else 100, ease(p))
    _fx_starfield(layers, beat, p)
    _local = globals().get("_BEAT_LOCAL") or 0.0
    layer = Image.new("RGBA", (MW * SS, MH * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    alpha = min(1.0, p * 3.0)
    if deep:
        # 黑洞吸积盘：开普勒角速度（内快外慢），半径随入场坍缩 72%，坠入视界即隐没；
        # 中心暗核 + GOLD_L 光子环（引力透镜意象）；粒子真实绕行 + 拖尾
        r0, th0, w = fx3d.blackhole_disk(520, rmax=1.0, seed=beat.seed)
        R = 112
        shrink = 1.0 - 0.72 * ease(min(1.0, p))
        r_t = r0 * shrink

        def evolve(tt, r0=r0, th0=th0, w=w, r_t=r_t):
            th = th0 + tt * w * 1.5
            pts = np.stack([r_t * np.cos(th), np.zeros_like(r_t), r_t * np.sin(th)], axis=1)
            lum = np.clip(1.0 - r0 * 0.55, 0.2, 0.95)   # 越靠内越亮
            return pts, lum

        vis = (r_t > 0.14).astype(float)              # 视界内隐没
        # 盘面垫光晕（椭圆随倾斜投影）：先铺一层暗金盘光，粒子在上面才有吸积盘质感
        d.ellipse((int((cx - R * 0.92) * SS), int((pcy - R * 0.92 * 0.55) * SS),
                   int((cx + R * 0.92) * SS), int((pcy + R * 0.92 * 0.55) * SS)),
                  fill=(120, 92, 40, int(70 * alpha)))

        def evolve_v(tt, r0=r0, th0=th0, w=w, r_t=r_t, vis=vis):
            pts, lum = evolve(tt)
            return pts, lum * vis                      # 视界内隐没并入亮度

        _fx_cloud(layers, evolve_v, cx, pcy, scale=R, base_size=1.7,
                  alpha=alpha, rx=0.66, layer=layer)
        # 暗核：压暗背景再画光子环
        core_r = 30 * (0.4 + 0.6 * ease(min(1.0, p)))
        d.ellipse((int((cx - core_r) * SS), int((pcy - core_r) * SS),
                   int((cx + core_r) * SS), int((pcy + core_r) * SS)), fill=(6, 5, 9, 235))
        ring_r = core_r + 4 + _motion.breathe(_local, hz=0.8, amp=1.2) - 1.0
        d.ellipse((int((cx - ring_r) * SS), int((pcy - ring_r) * SS),
                   int((cx + ring_r) * SS), int((pcy + ring_r) * SS)),
                  outline=(255, 240, 200, int(215 * alpha)), width=max(1, int(1.8 * SS)))
    else:
        # 对数螺旋星系：粒子真实绕行（开普勒差速 ω∝r^-1.5，旋臂自缠绕），
        # 半径扩张 = 万物生发；拖尾扫出星轨感
        gr, gth, gy, lum0, gw = fx3d.spiral_galaxy_orbit(560, arms=2, seed=beat.seed)
        R = 118
        grow = 1 - (1 - min(1.0, p * 1.6)) ** 3

        def evolve(tt, gr=gr, gth=gth, gy=gy, lum0=lum0, gw=gw):
            x, z = fx3d.orbit_pos(gr, gth, gw, tt)
            return np.stack([x, gy, z], axis=1), lum0

        _fx_cloud(layers, evolve, cx, pcy, scale=R * grow, base_size=1.55,
                  alpha=alpha, rx=0.62, layer=layer)
        # 星系核：软边光斑（替代实心椭圆，防过曝白球）
        for hr, ha in ((int(7 * SS), 0.55), (int(3.5 * SS), 0.95)):
            spr = fx3d._glow_sprite(max(2, int(hr)), (255, 244, 214), ha)
            layer.paste(spr, (int(cx * SS) - spr.size[0] // 2,
                              int(pcy * SS) - spr.size[1] // 2), spr)
    layers.append(layer)
    _ui_keyword(layers, beat.text, GOLD, y=L("kw_y", 68), size=L("kw_size", 22), pulse=p)



def _person_pair(layers, beat, p, left_core, right_core, left_color=GOLD, right_color=GOLD, right_corrupt=False):
    off = L("pair_off", 96)
    a, b, cy = MW / 2 - off, MW / 2 + off, L("pair_cy", 142)
    for cx, cc, core, corrupt in ((a, left_color, left_core, False), (b, right_color, right_core, right_corrupt)):
        line, glow = _person_layers(cx, cy, 1.0, cc, GOLD if not corrupt else RED, core=core, p=p, corrupt=corrupt)
        layers += [glow, line]
    return a, b, cy


def _p_hook(layers, beat, p):
    """粒子桥转移（hook 内核 2026-12-07 风格统一）：左核亮 → 粒子沿桥流向右核，
    末端汇聚爆闪——「硬抢/接入」语义保留，视觉归入统一粒子语言。
    配方色跟随 beat.color（魔宗紫保留），默认金色。"""
    import numpy as np
    from . import effects3d as fx3d
    _cname = (beat.color or "gold").lower()
    accent = col(beat.color, GOLD)
    cx, cy = MW / 2, L("pair_cy", 142)
    off = L("pair_off", 96)
    _local = globals().get("_BEAT_LOCAL") or 0.0
    e = ease(p)
    left, ll, axes_l, om_l = fx3d.sphere_cloud(430, seed=beat.seed + 3)
    right, rl, axes_r, om_r = fx3d.sphere_cloud(430, seed=beat.seed + 4)
    layer = Image.new("RGBA", (MW * SS, MH * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    alpha = min(1.0, p * 3.0)
    # 左核随转移渐暗（被抽走），右核渐亮（抢到手）——球面流 + 拖尾
    for pts_c, lum_c, ax_c, om_c, lx, wake, dir_ in (
            (left, ll, axes_l, om_l, cx - off * 0.62, max(0.42, 1.0 - 0.55 * e), 1),
            (right, rl, axes_r, om_r, cx + off * 0.62, max(0.20, e), -1)):

        def evolve(tt, pts_c=pts_c, lum_c=lum_c, ax_c=ax_c, om_c=om_c, dir_=dir_):
            return fx3d.sphere_flow(pts_c, ax_c, om_c, tt * dir_) * 0.30, lum_c

        _fx_cloud(layers, evolve, lx, cy, scale=64, base_size=1.8,
                  alpha=alpha * wake, layer=layer)
    # 能量桥：粒子沿路径流动（真实流动方向=能量方向），亮度包络出发亮/到达脉冲
    bu0, bv, bphi, bamp, bl = fx3d.bridge_stream(430, seed=beat.seed + 9)
    bgap = off * 0.62 / 64.0                       # 单位坐标：核心间距 @ scale 64

    def evolve_b(tt, bu0=bu0, bv=bv, bphi=bphi, bamp=bamp, bl=bl, bgap=bgap):
        pts, bright = fx3d.evolve_bridge(bu0, bv, bphi, bamp, tt, gap=bgap)
        return pts, bl * bright

    _fx_cloud(layers, evolve_b, cx, cy, scale=64, base_size=1.7,
              alpha=alpha, layer=layer)
    if e > 0.85:  # 到达右核的爆闪：小亮核 + 薄光环（不做大面积实心）
        k2 = (e - 0.85) / 0.15
        rx0, rx1 = cx + off * 0.62, cy
        rr0 = 6 + 3 * k2
        d.ellipse((int((rx0 - rr0 * 2.2) * SS), int((rx1 - rr0 * 2.2) * SS),
                   int((rx0 + rr0 * 2.2) * SS), int((rx1 + rr0 * 2.2) * SS)),
                  fill=(255, 232, 168, int(60 * alpha)))
        d.ellipse((int((rx0 - rr0) * SS), int((rx1 - rr0) * SS),
                   int((rx0 + rr0) * SS), int((rx1 + rr0) * SS)),
                  fill=(255, 246, 214, int(235 * alpha)))
        d.ellipse((int((rx0 - rr0 * 2.8) * SS), int((rx1 - rr0 * 2.8) * SS),
                   int((rx0 + rr0 * 2.8) * SS), int((rx1 + rr0 * 2.8) * SS)),
                  outline=(255, 240, 200, int(150 * alpha)), width=max(1, int(1.5 * SS)))
    layers.append(layer)
    _ui_keyword(layers, beat.text, accent, x=None, y=L("kw_y", 68),
                size=L("kw_size", 22), pulse=p)


def _p_meridian(layers, beat, p):
    cx, cy = MW / 2, L("merid_cy", 128)
    line, glow = _person_layers(cx, cy, L("merid_scale", 1.45), RED, RED_L, core=0.15, p=p, meridian=True)
    layers += [glow, line]
    ly = Image.new("RGBA", (MW * SS, MH * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(ly)
    d.ellipse((int((cx - 16) * SS), int((cy - 22) * SS), int((cx + 16) * SS), int((cy + 10) * SS)),
              outline=VIOLET_L + (185,), width=max(1, SS))
    d.line([(int((cx + 16) * SS), int((cy - 6) * SS)), (int((cx + 42) * SS), int((cy - 6) * SS))],
           fill=VIOLET_L + (165,), width=SS)
    d.text((int((cx + 44) * SS), int((cy - 6) * SS)), L("merid_label", "运池"), font=_kai(10), fill=VIOLET_L + (225,), anchor="lm")
    layers.append(ly)
    _ui_keyword(layers, beat.text, col(beat.color, RED), x=None, y=L("kw_y", 68),
                size=L("kw_size", 22), pulse=p)


def _p_overflow(layers, beat, p):
    """装不下：放大的紫色人体剖面 + 浅池标注 + 紫色魔气注入（照原片44s）。"""
    cx, cy = MW / 2, L("overflow_cy", 120)
    ov_scale = L("overflow_scale", 2.1)
    line, glow = _person_layers(cx, cy, ov_scale, VIOLET, GOLD, core=0.28, p=p, meridian=True)
    layers += [glow, line]
    # 浅池标注（引线 + 小字）
    ly = Image.new("RGBA", (MW * SS, MH * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(ly)
    core_y = cy - 6 * ov_scale
    d.ellipse((int((cx - 20) * SS), int((core_y - 14) * SS), int((cx + 20) * SS), int((core_y + 14) * SS)),
              outline=GOLD_L + (200,), width=max(1, SS))
    d.line([(int((cx + 20) * SS), int(core_y * SS)), (int((cx + 52) * SS), int(core_y * SS))],
           fill=GOLD_L + (170,), width=SS)
    d.text((int((cx + 54) * SS), int(core_y * SS)), L("overflow_label", "池子浅"), font=_kai(10), fill=GOLD_L + (225,), anchor="lm")
    layers.append(ly)
    # 紫红魔气从左侧注入
    pts = [(20, cy - 30), (cx - 60, cy - 50), (cx - 30, cy - 10), (cx, core_y)]
    _beam(layers, pts, p, beat.seed, color=VIOLET, density=22)
    _ui_keyword(layers, beat.text, col(beat.color, CYAN), x=None, y=L("kw_y", 68),
                size=L("kw_size", 22), pulse=p)


def _p_flow(layers, beat, p):
    style = L("flow_style", "")
    if style == "rings":
        # 粒子涟漪星盘（2026-12-07 风格统一）：粒子沿同心椭圆带差速旋转、
        # 由内向外涌出——「话语出口，一圈圈荡开」语义保留，视觉归入统一粒子语言
        import numpy as np
        from . import effects3d as fx3d
        cx = MW / 2
        cy = L("flow_rings_cy", 150)
        e = ease(p)
        _center_halo(layers, cx, cy, 66, e)
        _fx_starfield(layers, beat, p)
        _local = globals().get("_BEAT_LOCAL") or 0.0
        # 粒子发射演化：从中心周期性涌出（生命弧线 sin(u·π)），椭圆压扁贴水面感
        u0, v, th0, lum0, y0 = fx3d.stream_emitter(460, seed=beat.seed)
        grow = 0.35 + 0.65 * e

        def evolve(tt, u0=u0, v=v, th0=th0, lum0=lum0, y0=y0):
            pts, bright = fx3d.evolve_stream(u0, v, th0, y0, tt, rmax=1.0)
            pts = pts.copy()
            pts[:, 1] *= 0.34                          # 椭圆压扁（贴水面感）
            return pts, lum0 * bright

        layer = Image.new("RGBA", (MW * SS, MH * SS), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        alpha = min(1.0, p * 3.0)
        _fx_cloud(layers, evolve, cx, cy, scale=84 * grow, base_size=1.6,
                  alpha=alpha, layer=layer)
        # 中心源点：话从这儿出口（小亮核）
        sr = 3.5 + 1.5 * math.sin(p * math.pi)
        d.ellipse((int((cx - sr) * SS), int((cy - sr) * SS), int((cx + sr) * SS), int((cy + sr) * SS)),
                  fill=(255, 246, 214, int(240 * alpha)))
        layers.append(layer)
        _core_ring(layers, cx, cy, 30, e, rings=2)
        _watermark(layers, beat.text, L("kw_size", 22), ease(p))
        _ui_keyword(layers, beat.text, col(beat.color, GOLD), x=None, y=L("kw_y", 68),
                    size=L("kw_size", 22), pulse=p)
        return
    if style == "fork":
        # 道家模式·同出异名：中央太极（描摹入场）+ 左右流光弧线 + 末端涟漪
        cx = MW / 2
        src = L("flow_fork_src", 150)
        drop = L("flow_fork_drop", 90)
        e = ease(p)
        line = Image.new("RGBA", (MW * SS, MH * SS), (0, 0, 0, 0))
        glow = Image.new("RGBA", (MW * SS, MH * SS), (0, 0, 0, 0))
        ld, gd = ImageDraw.Draw(line), ImageDraw.Draw(glow)
        _center_halo(layers, cx, src, 85, e)     # 太极背后呼吸金光
        # 中央太极：金色线稿，入场时由小描摹到位（无与有同出一源）
        ym = _asset_mask("assets/daoist/yinyang/yinyang_alpha.png")
        taiji_w = 130                                  # 主体规格内收：给涟漪留框内空间
        if ym is not None:
            ww = int(taiji_w * (0.72 + 0.28 * e))
            _paste_mask(line, glow, ym, (cx - ww / 2, src - ww / 2, cx + ww / 2, src + ww / 2),
                        GOLD, glow_a=0.55, fit="rect", slim=int(L("flow_fork_slim", 0)),
                        slim_key="assets/daoist/yinyang/yinyang_alpha.png")
        # 同心涟漪：以太极为心一圈圈荡开（同一池水，荡开两道波——无与有同出而异名）
        # 椭圆全部同心居中，最远 rx=120 < 框内界 125，绝不溢出线框
        for k in range(3):                             # 三圈涟漪依次向外传播
            t = min(1.0, max(0.0, e * 1.7 - k * 0.30))
            if t <= 0.02:
                continue
            rx = 70 + 50 * t                           # 半宽：从太极缘向外铺开（≤120）
            ry = (22 + 18 * t) * 0.72                  # 扁椭圆贴水面感
            a = int(225 * (1 - t * 0.5))
            ld.ellipse((int((cx - rx) * SS), int((src - ry) * SS),
                        int((cx + rx) * SS), int((src + ry) * SS)),
                       outline=_mix(GOLD, (255, 244, 210), 0.35) + (a,),
                       width=max(1, int((2.0 - 0.9 * t) * SS)))
            gd.ellipse((int((cx - rx) * SS), int((src - ry) * SS),
                        int((cx + rx) * SS), int((src + ry) * SS)),
                       outline=GOLD + (int(a * 0.5),), width=2 * SS)
            # 波前星光点（左右波峰各一颗，克制）
            for sgn in (-1, 1):
                ld.ellipse((int((cx + sgn * rx - 1.3) * SS), int((src - 1.3) * SS),
                            int((cx + sgn * rx + 1.3) * SS), int((src + 1.3) * SS)),
                           fill=(255, 244, 210, 235))
        layers.append(line)
        layers.append(glow.filter(ImageFilter.GaussianBlur(6)))
        _watermark(layers, beat.text, L("kw_size", 22), ease(p))
        _ui_keyword(layers, beat.text, col(beat.color, GOLD), x=None, y=L("kw_y", 68),
                    size=L("kw_size", 22), pulse=p)
        return
    # 默认分支：粒子流束（2026-12-07 风格统一）——粒子沿通道从左核流向右核，
    # 替换双人线稿金束；两核即收放两端，语义同（导流/对流），视觉归入统一粒子语言
    import numpy as np
    from . import effects3d as fx3d
    cx, cy = MW / 2, L("pair_cy", 142)
    off = L("pair_off", 96)
    _local = globals().get("_BEAT_LOCAL") or 0.0
    e = ease(p)
    left, ll, axes_l, om_l = fx3d.sphere_cloud(430, seed=beat.seed)
    right, rl, axes_r, om_r = fx3d.sphere_cloud(430, seed=beat.seed + 1)
    layer = Image.new("RGBA", (MW * SS, MH * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    alpha = min(1.0, p * 3.0)
    # 左核先亮（源），右核随进度点亮（汇）——球面流 + 拖尾
    for pts_c, lum_c, ax_c, om_c, lx, wake, dir_ in (
            (left, ll, axes_l, om_l, cx - off * 0.62, 1.0, 1),
            (right, rl, axes_r, om_r, cx + off * 0.62, e, -1)):

        def evolve(tt, pts_c=pts_c, lum_c=lum_c, ax_c=ax_c, om_c=om_c, dir_=dir_):
            return fx3d.sphere_flow(pts_c, ax_c, om_c, tt * dir_) * 0.30, lum_c

        _fx_cloud(layers, evolve, lx, cy, scale=64, base_size=1.8,
                  alpha=alpha * wake, layer=layer)
    # 能量桥：粒子沿路径流动（真实流动方向=能量方向）+ 拖尾扫出光带
    bu0, bv, bphi, bamp, bl = fx3d.bridge_stream(430, seed=beat.seed + 7)
    bgap = off * 0.62 / 64.0

    def evolve_b(tt, bu0=bu0, bv=bv, bphi=bphi, bamp=bamp, bl=bl, bgap=bgap):
        pts, bright = fx3d.evolve_bridge(bu0, bv, bphi, bamp, tt, gap=bgap)
        return pts, bl * bright

    _fx_cloud(layers, evolve_b, cx, cy, scale=64, base_size=1.7,
              alpha=alpha * 0.95, layer=layer)
    layers.append(layer)
    _ui_keyword(layers, beat.text, col(beat.color, GOLD), x=None, y=L("kw_y", 68),
                size=L("kw_size", 22), pulse=p)


def _watermark(layers, text, size, e, y=None):
    """巨幅淡金书法水印（清晰低透明度，垫中段增层次；宽度自适应防裁边）。"""
    text = _brush_sane(text)
    cx = MW / 2
    wm_size = size * 1.8
    f_wm = _brush(int(wm_size))
    wpx = f_wm.getlength(text) / SS
    max_wm = MW - 56
    if wpx > max_wm:
        wm_size = max(16.0, wm_size * max_wm / wpx)
        f_wm = _brush(int(wm_size))
    wm = Image.new("RGBA", (MW * SS, MH * SS), (0, 0, 0, 0))
    wd = ImageDraw.Draw(wm)
    wd.text((int(cx * SS), int((y or int(MH * 0.56)) * SS)), text, font=f_wm,
            fill=GOLD + (int(46 + 30 * e),), anchor="mm")
    layers.append(_blur_soft(wm, 1.5 * SS))


def _p_keyword(layers, beat, p):
    cx = MW / 2
    e = ease(p)
    text = beat.text
    size = L("big_kw_size", 30)

    # ---- 变体轮换：同一种金句不再长相雷同 ----
    # frame=国风金框 / ink=金墨晕染 / column=竖排书法；配方可 layout.kw_variant 指定，
    # 不指定时按同类出现序号自动轮换（_occ 由 frame() 注入）——统一语言下的变化，非每拍雷同
    variant = L("kw_variant", None) or ("frame", "ink", "column")[int(L("_occ", 0)) % 3]

    # 诗文上移：大字落在画面上三分之一的黄金焦点区（不再居中压底）
    cy = L("big_kw_y", 68)   # 统一标题槽位
    if variant == "column":
        # 竖排是全屏构图，继续用顶部槽位会把首字顶出画外；默认居中于主视觉区
        cy = L("kw_cy", 200)

    # ---- 巨幅水印字：垫中段填空（宽度自适应防裁边）----
    wm_y = L("wm_y", 270)   # 统一水印槽位

    if variant == "ink":
        # 金墨晕染底斑：暖金墨团在字后缓缓漾开，替代金框的「冷」骨架
        bl = Image.new("RGBA", (MW * SS, MH * SS), (0, 0, 0, 0))
        bd = ImageDraw.Draw(bl)
        rb = random.Random(beat.seed + 53)
        for i in range(5):
            bx = cx + rb.uniform(-72, 72)
            by = cy + rb.uniform(-48, 48)
            br = rb.uniform(26, 54) * (0.55 + 0.45 * min(1.0, e * 1.6))
            cc = (150, 112, 62) if i % 2 else (96, 74, 46)
            bd.ellipse((int((bx - br) * SS), int((by - br * 0.62) * SS),
                        int((bx + br) * SS), int((by + br * 0.62) * SS)),
                       fill=cc + (int(55 * min(1.0, e * 1.8)),))
        layers.append(_blur_soft(bl, 4 * SS))
        _watermark(layers, text, size, e, y=wm_y)
    elif variant == "column":
        _watermark(layers, text, size, e, y=wm_y)
    else:
        _watermark(layers, text, size, e, y=wm_y)


    # ---- 大字本体 ----
    side = L("side_text", "")
    if variant == "column":
        # 竖排书法：右起单列，逐字浮现（自上而下，节奏感与正文横排区分）
        chs = list(_brush_sane(text))
        csz = min(size * 1.35, (MH * 0.58) / max(1, len(chs)))
        cstep = csz * 1.2
        y0 = cy - (len(chs) - 1) * cstep / 2
        for i, ch in enumerate(chs):
            la = max(0.0, min(1.0, e * len(chs) * 1.4 - i * 0.85))
            if la <= 0.01:
                continue
            _ui_keyword(layers, ch, col(beat.color, GOLD), x=cx, y=y0 + i * cstep,
                        size=csz, pulse=p, alpha=la)
        col_bot = y0 + (len(chs) - 1) * cstep
    else:
        # 横排金句：弹性入场（wobble 过冲）+ 淡入
        pop = _motion.get("wobble")(min(1.0, p * 1.35))
        # 有右侧竖排题款时，横排金句须预留右槽，否则长句会压到题款/金框边缘
        reserve = bool(side)
        kw_cx = cx - MW * 0.06 if reserve else cx
        kw_max_w = MW * 0.72 if reserve else None
        _ui_keyword(layers, text, col(beat.color, GOLD), x=kw_cx, y=cy, size=size, pulse=p,
                    scale=0.82 + 0.18 * pop, alpha=min(1.0, p * 2.6), max_w=kw_max_w)
        col_bot = cy + size * 1.1

    # ---- 朱红印章（题款落章位：竖排原文末端；无侧文时落在大字右下）----
    seal_e = max(0.0, e * 1.5 - 0.5)
    if side:
        _ui_seal(layers, seal_e, L("side_x", MW - 30), L("side_y0", 84) + len(side) * 15 + 13,
                 char=L("seal_text", "道"), size=L("seal_size", 13))
    elif variant == "column":
        _ui_seal(layers, seal_e, cx + csz * 0.92, col_bot,
                 char=L("seal_text", "道"), size=L("seal_size", 13))
    else:
        _ui_seal(layers, seal_e, cx + len(text) * size / 2 + 8, cy + 30,
                 char=L("seal_text", "道"), size=L("seal_size", 13))


def _p_tree(layers, beat, p):
    """血脉之树：金冠=天给的明渠，红根=血脉里的暗渠，气运顺干下流。

    数据镜头：根上标三代渠宽（祖10/父5/孙2.5，每代折半）。"""
    tm = _asset_mask(L("tree_asset", ""))
    cx, top, bot = MW / 2, L("tree_top", 96), L("tree_bot", 224)
    line = Image.new("RGBA", (MW * SS, MH * SS), (0, 0, 0, 0))
    glow = Image.new("RGBA", (MW * SS, MH * SS), (0, 0, 0, 0))
    if tm is not None:
        mid_y = (top + bot) / 2
        half_h = (bot - top) / 2
        w = half_h * 2 * tm.width / tm.height
        _paste_mask(line, glow, tm, (cx - w / 2, mid_y - half_h, cx + w / 2, mid_y + half_h))
    else:
        ld = ImageDraw.Draw(line)
        ld.line([(int(cx * SS), int(top * SS)), (int(cx * SS), int(bot * SS))], fill=GOLD + (200,), width=2 * SS)
    ly = Image.new("RGBA", (MW * SS, MH * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(ly)
    trunk_y = bot - 6
    # 分支等级标尺：默认三代渠宽；叙事配方可覆盖标签与宽度（如地脉主/支/末）。
    root_top = top + (bot - top) * 0.52
    lab_x = cx + (bot - top) * 0.72
    scale_rows = L("tree_scale", [("祖 10", 40), ("父 5", 20), ("孙 2.5", 10)])
    for i, (gen, width) in enumerate(scale_rows):
        y = root_top + 8 + i * 24
        d.line([(int(cx * SS), int(y * SS)), (int((cx + width) * SS), int(y * SS))],
               fill=(255, 130, 130, 200), width=SS)
        d.line([(int((cx + width) * SS), int(y * SS)), (int(lab_x * SS), int(y * SS))],
               fill=(255, 130, 130, 100), width=SS)
        d.text((int((lab_x + 3) * SS), int(y * SS)), gen, font=_kai(9), fill=INK + (225,), anchor="lm")
    d.text((int(cx * SS), int((top - 14) * SS)), L("tree_top_label", "明渠：天给"), font=_kai(9), fill=GOLD_L + (225,), anchor="mm")
    d.text((int(cx * SS), int((bot + 12) * SS)), L("tree_bot_label", "暗渠：血脉"), font=_kai(9), fill=(255, 130, 130, 225), anchor="mm")
    layers.append(ly)
    # 气运沿树干下流（金→红渐变粒子，只走主干中线±窄带）
    rnd = random.Random(beat.seed)
    pl = Image.new("RGBA", (MW * SS, MH * SS), (0, 0, 0, 0))
    gd = ImageDraw.Draw(pl)
    for i in range(26):
        flow = ((rnd.random() + p * 1.1) % 1.0)
        y = top + 8 + (bot - top - 12) * flow
        drift = rnd.uniform(-5, 5) * math.sin(flow * math.pi)
        x = cx + drift
        cc = _mix(GOLD, (255, 110, 110), flow)
        gd.ellipse((int((x - 1) * SS), int(y * SS), int((x + 1) * SS), int((y + 3) * SS)),
                   fill=cc + (215,))
    layers.append(pl)
    layers.append(line)
    layers.append(glow.filter(ImageFilter.GaussianBlur(5)))
    _ui_keyword(layers, beat.text, col(beat.color, GOLD), x=None, y=L("kw_y", 68),
                size=L("kw_size", 22), pulse=p)


def _p_heart(layers, beat, p):
    """心脏：随节拍搏动，血运从心底涌出（反噬镜头：红色过曝）。"""
    hm = _asset_mask(L("heart_asset", ""))
    cx, cy = MW / 2, L("heart_cy", 150)
    pulse = _BEAT_PULSE
    scale = L("heart_scale", 1.0) * (1 + 0.06 * pulse)
    h = 74 * scale
    w = h * (hm.width / hm.height) if hm is not None else 60 * scale
    line = Image.new("RGBA", (MW * SS, MH * SS), (0, 0, 0, 0))
    glow = Image.new("RGBA", (MW * SS, MH * SS), (0, 0, 0, 0))
    cc = col(beat.color, RED)
    if hm is not None:
        _paste_mask(line, glow, hm, (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2))
    # 搏动光环（两圈，随拍扩散）
    ly = Image.new("RGBA", (MW * SS, MH * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(ly)
    for k, (rr, a) in enumerate(((h * 0.62 + pulse * 14, 170 - pulse * 90),
                                 (h * 0.85 + pulse * 20, 110 - pulse * 70))):
        a = max(30, int(a))
        d.ellipse((int((cx - rr) * SS), int((cy - rr) * SS), int((cx + rr) * SS), int((cy + rr) * SS)),
                  outline=cc + (a,), width=max(1, int(1.2 * SS)))
    layers.append(ly)
    layers.append(line)
    layers.append(glow.filter(ImageFilter.GaussianBlur(6)))
    _ui_keyword(layers, beat.text, cc, x=None, y=L("kw_y", 68),
                size=L("kw_size", 22), pulse=p)


# ---------- 仪器线稿（armillary）：浑天仪 / 风水罗盘，替代粒子雨 ----------
def _ring_layer(ld, gd, cx, cy, rx, ry, tilt, a0, speed, p, clr, alpha,
                nticks=24, star=True, width=1.5):
    """参数化椭圆环 + 旋转刻度 + 星点：环线静态实线，刻度在环内侧随 speed*p 运转。"""
    ct, st = math.cos(tilt), math.sin(tilt)

    def at(th, rs=1.0):
        x, y = rx * rs * math.cos(th), ry * rs * math.sin(th)
        return cx + x * ct - y * st, cy + x * st + y * ct

    pts = [at(k * 2 * math.pi / 60) for k in range(61)]
    xy = [(int(x * SS), int(y * SS)) for x, y in pts]
    gd.line(xy, fill=clr + (55,), width=2 * SS)
    ld.line(xy, fill=clr + (int(alpha),), width=max(1, int(width * SS)))
    ph = a0 + speed * p * 2 * math.pi
    for k in range(nticks or 0):                  # 短刻度贴环内侧，长短交替（0=不画）
        th = ph + k * 2 * math.pi / nticks
        x1, y1 = at(th, 0.955)
        x2, y2 = at(th, 0.955 - (0.045 if k % 2 == 0 else 0.026))
        ld.line([(int(x1 * SS), int(y1 * SS)), (int(x2 * SS), int(y2 * SS))],
                fill=clr + (int(alpha * 0.7),), width=max(1, SS))
    if star:                                      # 两颗星点沿环运转（亮头 + 微晕）
        for so in (0.0, math.pi):
            th = ph * 1.7 + so
            x, y = at(th)
            gd.ellipse((int((x - 2.6) * SS), int((y - 2.6) * SS),
                        int((x + 2.6) * SS), int((y + 2.6) * SS)), fill=clr + (110,))
            ld.ellipse((int((x - 1.2) * SS), int((y - 1.2) * SS),
                        int((x + 1.2) * SS), int((y + 1.2) * SS)), fill=GOLD_L + (245,))


def _p_armillary(layers, beat, p):
    """双环交叉轨道粒子（浑天仪内核 2026-12-07 升级）：
    与 gather/container 同一套 effects3d 粒子语言——两个互倾环带各自旋转，
    中心亮核 + 呼吸光晕。罗盘变体 armillary_style=luopan 保留（专属语义）。
    布局键 armillary_cy/r/dx 兼容，剧本零改动。"""
    import numpy as np
    from . import effects3d as fx3d
    cx = MW / 2 + L("armillary_dx", 0)
    cy = L("armillary_cy", 170)
    R = L("armillary_r", 60)
    _local = globals().get("_BEAT_LOCAL") or 0.0
    if L("armillary_style", "armillary") == "luopan":
        # 罗盘专属线稿（保留：方位刻度语义粒子无法替代）
        clr = ASSET_COLOR
        fade = int(255 * min(1.0, p / 0.10))
        line = Image.new("RGBA", (MW * SS, MH * SS), (0, 0, 0, 0))
        glow = Image.new("RGBA", (MW * SS, MH * SS), (0, 0, 0, 0))
        ld, gd = ImageDraw.Draw(line), ImageDraw.Draw(glow)
        _center_halo(layers, cx, cy, R * 1.15, ease(p))
        for rr, aa in ((R, 220), (R * 0.78, 170), (R * 0.70, 160)):
            gd.ellipse((int((cx - rr) * SS), int((cy - rr) * SS), int((cx + rr) * SS), int((cy + rr) * SS)),
                       outline=clr + (55,), width=2 * SS)
            ld.ellipse((int((cx - rr) * SS), int((cy - rr) * SS), int((cx + rr) * SS), int((cy + rr) * SS)),
                       outline=clr + (aa,), width=max(2, int(1.5 * SS)))
        for k in range(24):
            th = k * math.pi / 12
            r1, r2 = R * 0.74 if k % 3 == 0 else R * 0.78, R * 0.98
            ld.line([(int((cx + r1 * math.cos(th)) * SS), int((cy + r1 * math.sin(th)) * SS)),
                     (int((cx + r2 * math.cos(th)) * SS), int((cy + r2 * math.sin(th)) * SS))],
                    fill=clr + (190,), width=max(1, SS if k % 3 else 2 * SS))
        ph = p * 2 * math.pi * 0.10
        for k in range(48):
            th = ph + k * math.pi / 24
            ld.line([(int((cx + R * 0.40 * math.cos(th)) * SS), int((cy + R * 0.40 * math.sin(th)) * SS)),
                     (int((cx + R * 0.68 * math.cos(th)) * SS), int((cy + R * 0.68 * math.sin(th)) * SS))],
                    fill=clr + (130,), width=max(1, SS))
        rp = R * 0.26
        gd.ellipse((int((cx - rp) * SS), int((cy - rp) * SS), int((cx + rp) * SS), int((cy + rp) * SS)),
                   outline=clr + (60,), width=2 * SS)
        ld.ellipse((int((cx - rp) * SS), int((cy - rp) * SS), int((cx + rp) * SS), int((cy + rp) * SS)),
                   outline=clr + (200,), width=SS)
        ang = math.radians(-90 + 9 * math.sin(p * math.pi))
        ax, ay = math.cos(ang), math.sin(ang)
        px_, py_ = -ay, ax
        for s, cc in ((1, (255, 238, 190)), (-1, (172, 46, 38))):
            tip = ((cx + s * rp * 0.86 * ax) * SS, (cy + s * rp * 0.86 * ay) * SS)
            mid = ((cx + s * rp * 0.10 * ax) * SS, (cy + s * rp * 0.10 * ay) * SS)
            wd = rp * 0.16 * SS
            ld.polygon([(int(tip[0]), int(tip[1])),
                        (int(mid[0] + px_ * wd), int(mid[1] + py_ * wd)),
                        (int(mid[0] - px_ * wd), int(mid[1] - py_ * wd))], fill=cc + (235,))
        layers += [glow.filter(ImageFilter.GaussianBlur(6)), line]
    else:
        # ---- 双环交叉轨道粒子：两环 X 交叉、各自反向缓转 + 中心小亮核 ----
        _center_halo(layers, cx, cy, R * 1.2, ease(p))
        _fx_starfield(layers, beat, p)
        rr_, th0_, lum, rid = fx3d.orbital_rings(400, r=1.0, seed=beat.seed)
        layer = Image.new("RGBA", (MW * SS, MH * SS), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        alpha = min(1.0, p * 3.0)
        for k in (0, 1):
            sel = rid == k
            # 环 0 正向公转俯仰 0.30；环 1 反向公转俯仰 -0.34（投影保持 X 交叉）
            w_ = 0.55 if k == 0 else -0.48
            sel_r, sel_t = rr_[sel], th0_[sel]

            def evolve(tt, sel_r=sel_r, sel_t=sel_t, lum=lum, sel=sel, w_=w_):
        # 环 1 反向且稍暗但可辨（X 交叉的另一半）
                x, z = fx3d.orbit_pos(sel_r, sel_t, w_, tt)
                return np.stack([x, np.zeros_like(x), z], axis=1), np.maximum(lum[sel], 0.55)

            _fx_cloud(layers, evolve, cx, cy, scale=R * (1.0 if k == 0 else 0.64),
                      base_size=1.8, alpha=alpha, rx=0.30 if k == 0 else -0.34, layer=layer)
        # 中心小亮核（呼吸）：亮点 + 薄晕，不做大面积实心
        cr = 4 + 1.2 * math.sin(p * math.pi)
        d.ellipse((int((cx - cr * 2.2) * SS), int((cy - cr * 2.2) * SS), int((cx + cr * 2.2) * SS), int((cy + cr * 2.2) * SS)),
                  fill=(255, 232, 168, int(55 * alpha)))
        d.ellipse((int((cx - cr) * SS), int((cy - cr) * SS), int((cx + cr) * SS), int((cy + cr) * SS)),
                  fill=(255, 246, 214, int(240 * alpha)))
        layers.append(layer)
    _watermark(layers, beat.text, L("kw_size", 22), ease(p))
    _ui_keyword(layers, beat.text, ASSET_COLOR, x=None, y=L("kw_y", 68),
                size=L("kw_size", 22), pulse=p)


# ---------- 封面（cover）：宣纸底 + 枯笔圆相 + 标题逐笔书写（右起竖排） ----------
# 笔顺数据：hanzi-writer-data（MIT）→ data/strokes/<字>.json（tools/strokes_fetch.py 预取，渲染零网络）
_STROKES_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "strokes")
_STROKE_CACHE = {}
_PAPER = {}


def _char_strokes(ch):
    if ch in _STROKE_CACHE:
        return _STROKE_CACHE[ch]
    data = None
    p = os.path.join(_STROKES_DIR, ch + ".json")
    if os.path.exists(p):
        try:
            with open(p, encoding="utf-8") as f:
                data = json.load(f)
            if not data.get("medians"):
                data = None
        except Exception:
            data = None
    _STROKE_CACHE[ch] = data
    return data


def _char_geom(ch, size):
    """笔顺 medians → 逻辑坐标几何（拟合 size 盒，原点=字心）：[(pts, 弧长), ...]。"""
    data = _char_strokes(ch)
    if not data:
        return None
    med = data["medians"]
    pts_all = [(x, 900 - y) for m in med for (x, y) in m]
    xs = [q[0] for q in pts_all]
    ys = [q[1] for q in pts_all]
    span = max(max(xs) - min(xs), max(ys) - min(ys), 1.0)
    s = size * 0.96 / span
    ox, oy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
    step = max(1.0, size * 0.016)               # 拟点更密：笔画连贯无点阵感
    out = []
    for m in med:
        raw = [((x - ox) * s, (900 - y - oy) * s) for (x, y) in m]
        res = [raw[0]]
        for a, b in zip(raw, raw[1:]):
            seg = math.hypot(b[0] - a[0], b[1] - a[1])
            t = step
            while t < seg:
                r = t / max(1e-6, seg)
                res.append((a[0] + (b[0] - a[0]) * r, a[1] + (b[1] - a[1]) * r))
                t += step
        res.append(raw[-1])
        L = sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(res, res[1:]))
        out.append((res, L))
    return out


def _ink_stamp(d, pts, total, take, r_base, color, alpha, rnd, ox=0.0, oy=0.0):
    """印章式落墨：沿笔顺折线按弧长 take 渐进盖圆点，起笔渐宽/收笔渐细（笔锋）。
    pts 为字心原点局部坐标，(ox, oy) 为字心槽位。
    平滑关键：每段按 0.3*r_base 步长密插值（圆点重叠率 >65%），边缘不呈串珠状。"""
    samples = []
    acc = 0.0
    for i, (x, y) in enumerate(pts):
        if i == 0:
            samples.append((x, y, 0.0))
            continue
        px_, py_ = pts[i - 1]
        seg = math.hypot(x - px_, y - py_)
        n = max(1, int(seg / max(0.10, r_base * 0.3)))
        for k in range(1, n + 1):
            f = k / n
            samples.append((px_ + (x - px_) * f, py_ + (y - py_) * f, acc + seg * f))
        acc += seg
    for x, y, done in samples:
        if done > take:
            break
        f = min(1.0, done / max(1e-6, total))
        env = 0.60 + 0.40 * min(1.0, f / 0.10)
        env *= 1.0 - 0.45 * max(0.0, (f - 0.80) / 0.20)
        rr = r_base * env * (0.92 + 0.16 * rnd.random())
        if rr < 0.3:
            continue
        px, py = (ox + x) * SS, (oy + y) * SS
        d.ellipse((int(px - rr * SS), int(py - rr * SS), int(px + rr * SS), int(py + rr * SS)),
                  fill=color + (alpha,))


def _paper_bg():
    """宣纸底：暖米色径向 + 纸纤维短纹 + 晕渍 + 旧纸边（确定性，全屏一次缓存）。"""
    key = (MW, MH)
    if key in _PAPER:
        return _PAPER[key]
    import numpy as np
    w, h = MW * SS, MH * SS
    gw, gh = 27, 48
    yy, xx = np.mgrid[0:gh, 0:gw]
    cx, cy = gw / 2, gh * 0.46
    d = np.hypot((xx - cx) / cx, (yy - cy) / gh)
    edge = np.clip((d - 0.72) * 2.2, 0, 1)
    base = np.stack([240 - 24 * d - 42 * edge,
                     229 - 28 * d - 48 * edge,
                     205 - 34 * d - 58 * edge], axis=-1).clip(0, 255).astype(np.uint8)
    img = Image.fromarray(base, "RGB").resize((w, h), Image.BILINEAR).convert("RGBA")
    rnd = random.Random(20261207)
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    for _ in range(1200):                       # 纸纤维
        x, y = rnd.uniform(0, w), rnd.uniform(0, h)
        ln = rnd.uniform(6, 30)
        ang = rnd.uniform(-0.18, 0.18)
        c = rnd.choice([(150, 132, 104), (120, 104, 82), (184, 168, 138)])
        ld.line([(x, y), (x + ln * math.cos(ang), y + ln * math.sin(ang))],
                fill=c + (int(rnd.uniform(5, 16)),), width=SS)
    img = Image.alpha_composite(img, layer)
    bl = Image.new("RGBA", (w, h), (0, 0, 0, 0))   # 晕渍
    bd = ImageDraw.Draw(bl)
    for _ in range(9):
        x, y = rnd.uniform(0, w), rnd.uniform(0, h)
        rr = rnd.uniform(40, 130) * SS / 2
        bd.ellipse((x - rr, y - rr, x + rr, y + rr), fill=(150, 128, 96, int(rnd.uniform(5, 13))))
    img = Image.alpha_composite(img, bl.filter(ImageFilter.GaussianBlur(10 * SS)))
    _PAPER[key] = img
    return img


def _p_cover(layers, beat, p):
    """封面：宣纸 + 枯笔圆相（0~0.30）→ 标题逐笔书写（0.30~0.90，右起竖排、
    恒速行笔：一笔一画写完一个字再下一个字）→ 落款 + 朱印（0.88~1）。
    layout：cover_sub 落款 / cover_seal_text 印文 / cover_cols 每列字数 /
    cover_size 字号 / cover_enso_dx 圆相横偏 / cover_dx 标题横偏。"""
    ink = (46, 40, 35)
    # ---- 底：不再用亮宣纸（与正片暗金风格割裂），复用引擎暗金底 + 金尘氛围 ----
    gl = Image.new("RGBA", (MW * SS, MH * SS), (0, 0, 0, 0))
    gd = ImageDraw.Draw(gl)
    rndg = random.Random(beat.seed + 7)
    for i in range(52):
        fx, fy0 = rndg.uniform(0.06, 0.94), rndg.uniform(0.05, 0.95)
        fy = (fy0 - p * 0.05) % 1.0              # 缓缓上浮的金尘
        rr = rndg.uniform(0.5, 1.7)
        a = int(rndg.uniform(35, 115) * (0.5 + 0.5 * math.sin((p * 2.2 + i * 1.7))))
        gd.ellipse(((fx * MW - rr) * SS, (fy * MH - rr) * SS,
                    (fx * MW + rr) * SS, (fy * MH + rr) * SS), fill=GOLD + (max(0, a),))
    layers.append(gl.filter(ImageFilter.GaussianBlur(0.8 * SS)))

    # ---- 枯笔圆相：从右上起笔逆时针一整圈，收笔处飞白渐细 ----
    cx = MW / 2 + L("cover_enso_dx", 10)
    cyc = L("cover_enso_cy", MH * 0.46)
    R = L("cover_enso_r", 106)
    sweep = 320 * min(1.0, max(0.0, (p - 0.02) / 0.30))
    layer = Image.new("RGBA", (MW * SS, MH * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    rnd = random.Random(beat.seed + 101)
    A0 = -75.0
    n = int(sweep / 1.5)
    for i in range(n):
        ang = math.radians(A0 - i * 1.5)
        f = i / max(1, n)
        wr = (7.0 - 4.2 * f) * (0.88 + 0.24 * rnd.random())
        if f > 0.55 and rnd.random() < 0.09:    # 枯笔飞白
            continue
        x = cx + R * math.cos(ang)
        y = cyc + R * math.sin(ang) * 1.05
        rr = wr * SS
        d.ellipse((int(x * SS - rr), int(y * SS - rr), int(x * SS + rr), int(y * SS + rr)),
                  fill=GOLD + (int(150 + 70 * math.sin(f * math.pi)),))
    fr_a2 = layer.split()[3].point(lambda v: int(v * 0.5))          # 辉光减半防雾
    fr_glow = Image.merge("RGBA", (*layer.split()[:3], fr_a2))
    layers.append(fr_glow.filter(ImageFilter.GaussianBlur(2.4 * SS)))   # 金圈辉光
    layers.append(layer.filter(ImageFilter.GaussianBlur(0.3 * SS)))     # 较锐主体

    # ---- 标题：右起竖排逐笔书写（恒速行笔，写完一个字再下一个字）----
    text = _brush_sane(beat.text)
    chars = list(text)
    n = len(chars)
    max_per_col = max(1, L("cover_cols", 4))
    col_n = (n + max_per_col - 1) // max_per_col
    size = L("cover_size", 0)
    if size <= 0:
        size = min(48.0, (MH * 0.52) / max(1, min(n, max_per_col)))
    step = size * 1.32
    cols = []                                     # 每列字符列表（右→左）
    rest = list(chars)
    for _ in range(col_n):
        cols.append(rest[:max_per_col])
        rest = rest[max_per_col:]
    tcy = L("cover_text_cy", MH * 0.46)
    x_right = MW / 2 + (col_n - 1) * step / 2 + L("cover_dx", -6)
    slots = []                                    # 书写顺序槽位：(ch, x, y)
    for ci, colchars in enumerate(cols):
        sx = x_right - ci * step
        y0 = tcy - (len(colchars) - 1) * step / 2
        for ri, ch in enumerate(colchars):
            slots.append((ch, sx, y0 + ri * step))

    q = min(1.0, max(0.0, (p - 0.26) / 0.52))     # 提前至 78% 完成，留末段定格（3字封面末字不再发暗）
    q = q * q * (3 - 2 * q)                       # smoothstep：起收笔柔，中段匀速
    gink = (255, 214, 130)                        # 金漆（正片同色系）
    # 沿用原笔顺时长做逐字浮现节奏；笔画本身改为霞鹜文楷细体直出（无描边、无毛笔墨团）
    geoms = []
    for ch, _, _ in slots:
        g = _char_geom(ch, size)
        geoms.append((ch, g, sum(L for _, L in g) if g else size * 2.2))
    total = sum(gl for _, _, gl in geoms)
    pen = q * total
    wl = Image.new("RGBA", (MW * SS, MH * SS), (0, 0, 0, 0))
    wd = ImageDraw.Draw(wl)
    start = 0.0
    for (ch, (sx, sy), (ch2, g, gl)) in zip([s[0] for s in slots],
                                            [(s[1], s[2]) for s in slots], geoms):
        frac = min(1.0, max(0.0, (pen - start) / gl))
        start += gl
        if frac <= 0.02:
            continue
        wd.text((int(sx * SS), int(sy * SS)), ch, font=_brush(size),
                fill=gink + (int(235 * frac),), anchor="mm")
    wl_a = wl.split()[3].point(lambda v: int(v * 0.5))   # 光晕减半：避免光雾包裹笔画
    wl_glow = Image.merge("RGBA", (*wl.split()[:3], wl_a))
    layers.append(wl_glow.filter(ImageFilter.GaussianBlur(2.2 * SS)))   # 金字辉光
    layers.append(wl)                                    # 字体本身锐利，主体不再模糊

    # ---- 落款 + 朱印 ----
    tail = min(1.0, max(0.0, (p - 0.82) / 0.16))   # 提前到 p=0.82：落款有足够展示时间
    if tail > 0.02:
        tail_e = ease(tail)
        tl = Image.new("RGBA", (MW * SS, MH * SS), (0, 0, 0, 0))
        td = ImageDraw.Draw(tl)
        sub = L("cover_sub", "")
        if sub:
            td.text((int(MW / 2 * SS), int(MH * 0.80 * SS)), _brush_sane(sub),
                    font=_brush(L("cover_sub_size", 13)), fill=GOLD_L + (int(235 * tail_e),), anchor="mm")
            layers.append(tl)
        seal_text = L("cover_seal_text", "")
        if seal_text:
            s_txt = [c for c in seal_text if "\u3400" <= c <= "\u9fff"]
            s_sz = L("cover_seal_s", 25)
            sl = Image.new("RGBA", (s_sz * SS * 2, s_sz * SS * 2), (0, 0, 0, 0))
            sd = ImageDraw.Draw(sl)
            pad = int(s_sz * 0.14 * SS)
            half = s_sz * SS
            sd.rectangle((half - s_sz * SS / 2, half - s_sz * SS / 2,
                          half + s_sz * SS / 2, half + s_sz * SS / 2),
                         fill=(186, 50, 40, int(245 * tail_e)),
                         outline=(130, 28, 22, int(245 * tail_e)), width=SS)
            sd.rectangle((half - s_sz * SS / 2 + pad // 2, half - s_sz * SS / 2 + pad // 2,
                          half + s_sz * SS / 2 - pad // 2, half + s_sz * SS / 2 - pad // 2),
                         outline=(238, 232, 220, int(220 * tail_e)), width=max(1, SS))
            f_seal = _brush(max(8, int(s_sz * 0.36)))
            k = len(s_txt)
            if k == 4:                            # 2×2（右上起，传统回文序）
                order = [(s_txt[0], 1, -1), (s_txt[1], -1, -1), (s_txt[2], 1, 1), (s_txt[3], -1, 1)]
            else:                                 # 其余字数：竖排单列
                order = [(c, 0, (j - (k - 1) / 2)) for j, c in enumerate(s_txt)]
            for c, gx, gy in order:
                sd.text((half + gx * s_sz * SS * 0.24, half + gy * s_sz * SS * 0.24), c,
                        font=f_seal, fill=(242, 236, 224, int(240 * tail_e)), anchor="mm")
            sl = sl.rotate(-3, resample=Image.BICUBIC, expand=True)
            full = Image.new("RGBA", (MW * SS, MH * SS), (0, 0, 0, 0))
            scx = (MW / 2 + L("cover_seal_dx", 34)) * SS
            scy = L("cover_seal_y", MH * 0.705) * SS
            full.alpha_composite(sl, (int(scx - sl.width / 2), int(scy - sl.height / 2)))
            layers.append(full)


# ---------- 参考片复用件（源自「朝元」中国神谱位次图视频分析） ----------

_CHAPTERS = None


def _chapter_titles():
    """81 章标题（数据驱动，供文字墙/星图使用）。"""
    global _CHAPTERS
    if _CHAPTERS is None:
        try:
            chs = json.load(open("data/daoist/daodejing.json")).get("chapters", [])
            _CHAPTERS = [c.get("title", "") for c in chs]
        except Exception:
            _CHAPTERS = []
    return _CHAPTERS


_TEXT_WALL = None
_WM_MASK = None


def _wm_mask():
    """水印清洁区遮罩（2026-12-06 反馈：水印压住 HUD/字幕/题款，画面显脏）。
    顶部 HUD 区全清，底部字幕区/右侧题款列/左侧能量条大幅压暗，中部主视觉区保留。
    缓存一次（遮罩与 drift 无关）。"""
    global _WM_MASK
    if _WM_MASK is None:
        import numpy as np
        W, H = MW * SS, MH * SS
        ys = np.arange(H, dtype=np.float32) / SS          # 逻辑 y
        xs = np.arange(W, dtype=np.float32) / SS          # 逻辑 x
        vy = np.clip((ys - 128.0) / 42.0, 0.05, 1.0)      # 顶部 HUD 区（页眉/关键词/题款首段）全清→渐入
        vy = np.minimum(vy, np.where(ys < 340, 1.0,
                       np.clip(1.0 - (ys - 340.0) / 40.0 * 0.72, 0.28, 1.0)))  # 字幕区压到 28%
        vx = np.clip(1.0 - (xs - (MW - 70.0)) / 18.0 * 0.7, 0.3, 1.0)           # 右侧题款列压到 30%
        vx = np.minimum(vx, np.where(xs > 30, 1.0, 0.5))                        # 左侧能量条压半
        m = (vy[None, :] * vx[:, None] * 255.0).astype(np.uint8)
        _WM_MASK = Image.fromarray(m, "L")
    return _WM_MASK


def _text_wall(layers, drift=0.0):
    """典籍文字墙底纹：81 章关键词铺满背景，极低透明度暗金小字缓慢横移视差。
    只用关键词、不用章名（反馈：章名如「第N章」混在水印里像错位的 UI 文字）。
    缓存一次、逐帧取窗口。"""
    global _TEXT_WALL
    if _TEXT_WALL is None:
        words = []
        try:
            data = json.load(open("data/daoist/daodejing.json"))
            for c in data.get("chapters", []):
                words += (c.get("keywords") or [])
        except Exception:
            pass
        if not words:
            words = ["道可道非常道", "无名天地之始", "玄之又玄", "众妙之门"]
        W2 = MW * 2
        H2 = MH + 40
        wall = Image.new("RGBA", (int(W2 * SS), int(H2 * SS)), (0, 0, 0, 0))
        wd = ImageDraw.Draw(wall)
        f = _kai(11)
        rnd = random.Random(314159)
        y = 14.0
        while y < H2 - 10:
            x = rnd.uniform(-30, 40)
            while x < W2 - 60:
                w = words[rnd.randrange(len(words))]
                wd.text((int(x * SS), int(y * SS)), w, font=f,
                        fill=GOLD + (int(rnd.uniform(9, 20)),))   # 反馈降噪：原 15-32 偏亮抢主体
                x += f.getlength(w) / SS + rnd.uniform(10, 30)
            y += rnd.uniform(27, 42)
        _TEXT_WALL = wall
    off = int((drift % 1.0) * MW * SS)
    tile = _TEXT_WALL.crop((off, 0, off + MW * SS, int(MH * SS)))
    tile.putalpha(ImageChops.multiply(tile.getchannel("A"),
                                      _wm_mask().crop((off, 0, off + MW * SS, int(MH * SS)))))
    layers.append(tile)


def _core_ring(layers, cx, cy, R, e, rings=3):
    """参考片核心视觉：多层倾斜透视金环 + 环上刻度 + 中心亮核十字星芒。"""
    line = Image.new("RGBA", (MW * SS, MH * SS), (0, 0, 0, 0))
    glow = Image.new("RGBA", (MW * SS, MH * SS), (0, 0, 0, 0))
    d, g = ImageDraw.Draw(line), ImageDraw.Draw(glow)
    rnd = random.Random(777)
    for k in range(rings):
        tilt = rnd.uniform(0.18, 0.44)              # 椭圆压扁率（透视倾斜）
        rot = math.radians(rnd.uniform(-40, 40))
        rr = R * (1.0 - k * 0.22)
        ca, sa = math.cos(rot), math.sin(rot)
        pts = []
        for i in range(73):
            a = 2 * math.pi * i / 72
            x0, y0 = rr * math.cos(a), rr * math.sin(a) * tilt
            pts.append((cx + x0 * ca - y0 * sa, cy + x0 * sa + y0 * ca))
        d.line([(int(px * SS), int(py * SS)) for px, py in pts],
               fill=_mix(GOLD, GOLD_L, 0.4) + (int(210 * e),), width=max(1, int(1.4 * SS)))
        g.line([(int(px * SS), int(py * SS)) for px, py in pts],
               fill=GOLD + (int(70 * e),), width=3 * SS)
        for i in range(0, 36, 2):                    # 环上短刻度
            a = 2 * math.pi * i / 36
            x0, y0 = rr * math.cos(a), rr * math.sin(a) * tilt
            x1, y1 = (rr + 6) * math.cos(a), (rr + 6) * math.sin(a) * tilt
            d.line([(int((cx + x0 * ca - y0 * sa) * SS), int((cy + x0 * sa + y0 * ca) * SS)),
                    (int((cx + x1 * ca - y1 * sa) * SS), int((cy + x1 * sa + y1 * ca) * SS))],
                   fill=GOLD + (int(150 * e),), width=SS)
    cr = R * 0.10                                    # 中心亮核：多层辉光 + 星芒
    for rr_, aa in ((cr * 2.6, 60), (cr * 1.4, 130), (cr * 0.6, 235)):
        g.ellipse((int((cx - rr_) * SS), int((cy - rr_) * SS),
                   int((cx + rr_) * SS), int((cy + rr_) * SS)),
                  fill=(255, 244, 214, int(aa * e)))
    for ang, ln in ((0, 2.4), (90, 2.4), (45, 1.2), (135, 1.2)):
        dx, dy = math.cos(math.radians(ang)), math.sin(math.radians(ang))
        d.line([(int((cx - dx * cr * ln) * SS), int((cy - dy * cr * ln) * SS)),
                (int((cx + dx * cr * ln) * SS), int((cy + dy * cr * ln) * SS))],
               fill=(255, 246, 220, int(200 * e)), width=max(1, int(0.8 * SS)))
    layers.append(_blur_soft(glow, 4 * SS))
    layers.append(line.filter(ImageFilter.GaussianBlur(0.6 * SS)))


def _ui_frame(layers, e):
    """国风金框（全局）：静态边框 + 四角角标（用户要求：不要描摹动画）。
    框内界 x∈[10,260] / y∈[44,444]（270×480 逻辑系）——所有动画元素不得越出。"""
    fr_a = 165
    fr = Image.new("RGBA", (MW * SS, MH * SS), (0, 0, 0, 0))
    fd = ImageDraw.Draw(fr)
    x0, y0, x1, y1 = 10, 44, MW - 10, MH - 36          # 底边收紧（原 MH-72 间距过大）
    fd.rectangle((int(x0 * SS), int(y0 * SS), int(x1 * SS), int(y1 * SS)),
                 outline=GOLD + (fr_a,), width=max(1, SS))
    tick = 9                                            # 四角 L 形加粗角标
    for corner in ((x0, y0, 1, 1), (x1, y0, -1, 1), (x0, y1, 1, -1), (x1, y1, -1, -1)):
        ex, ey, sx, sy = corner
        fd.line([(int(ex * SS), int(ey * SS)), (int((ex + sx * tick) * SS), int(ey * SS))],
                fill=GOLD_L + (230,), width=2 * SS)
        fd.line([(int(ex * SS), int(ey * SS)), (int(ex * SS), int((ey + sy * tick) * SS))],
                fill=GOLD_L + (230,), width=2 * SS)
    layers.append(fr)


def _p_finale(layers, beat, p):
    """结尾回环拍（参考「朝元」收尾）：81 章位次星盘 + 品牌落款。
    黑盘双环 + 81 章点逐圈点亮（当前章金亮带引线标注）+ 中央透视环组亮核 +
    下方衬线层级落款（大字 / 分隔线 / 小注）。"""
    e = ease(p)
    cx = MW / 2
    cy = L("finale_cy", int(MH * 0.355))
    R = L("finale_r", 104)
    disc = Image.new("RGBA", (MW * SS, MH * SS), (0, 0, 0, 0))
    dd = ImageDraw.Draw(disc)
    dd.ellipse((int((cx - R) * SS), int((cy - R) * SS), int((cx + R) * SS), int((cy + R) * SS)),
               fill=(12, 11, 16, 215))
    for rr_, aa, wd_ in ((R, 200, 2), (R * 0.86, 120, 1)):
        dd.ellipse((int((cx - rr_) * SS), int((cy - rr_) * SS), int((cx + rr_) * SS), int((cy + rr_) * SS)),
                   outline=GOLD + (int(aa * e),), width=max(1, int(wd_ * SS)))
    for i in range(72):                              # 外环刻度带
        a = 2 * math.pi * i / 72
        x0, y0 = cx + (R * 0.93) * math.cos(a), cy + (R * 0.93) * math.sin(a)
        x1, y1 = cx + R * math.cos(a), cy + R * math.sin(a)
        dd.line([(int(x0 * SS), int(y0 * SS)), (int(x1 * SS), int(y1 * SS))],
                fill=GOLD + (int(90 * e),), width=SS)
    layers.append(disc)
    chs = _chapter_titles()
    n = max(1, len(chs))
    dots = Image.new("RGBA", (MW * SS, MH * SS), (0, 0, 0, 0))
    dd2 = ImageDraw.Draw(dots)
    lit = min(n, int(n * e * 1.15))
    for i in range(n):
        ring, pos = i % 3, i // 3
        rr_ = R * (0.42 + 0.19 * ring)
        a = 2 * math.pi * (pos / 27.0) + (0.12 if ring % 2 else 0.0)
        x, y = cx + rr_ * math.cos(a), cy + rr_ * math.sin(a)
        if i == 0:                                   # 当前章：金亮 + 引线 + 标签
            ux, uy = math.cos(a), math.sin(a)
            dd2.ellipse((int((x - 3) * SS), int((y - 3) * SS), int((x + 3) * SS), int((y + 3) * SS)),
                        fill=(255, 246, 214, 245))
            dd2.line([(int(x * SS), int(y * SS)),
                      (int((x + ux * 15) * SS), int((y + uy * 15) * SS))],
                     fill=GOLD_L + (170,), width=SS)
            dd2.text((int((x + ux * 19) * SS), int((y + uy * 19) * SS)), "第一章",
                     font=_kai(12), fill=GOLD_L + (int(235 * e),),
                     anchor="lm" if ux >= 0 else "rm")
        elif i < lit:
            dd2.ellipse((int((x - 1.6) * SS), int((y - 1.6) * SS), int((x + 1.6) * SS), int((y + 1.6) * SS)),
                        fill=GOLD + (int(150 + 60 * e),))
        else:
            dd2.ellipse((int((x - 1.1) * SS), int((y - 1.1) * SS), int((x + 1.1) * SS), int((y + 1.1) * SS)),
                        fill=GOLD + (int(55 * e),))
    layers.append(dots)
    _core_ring(layers, cx, cy, R * 0.30, e, rings=2)
    # 落款：大字 + 分隔线（中点圆点）+ 小注 —— 参考片片尾衬线层级
    t_size = L("finale_t_size", 34)
    ty = L("finale_ty", int(MH * 0.61))
    tl = Image.new("RGBA", (MW * SS, MH * SS), (0, 0, 0, 0))
    td = ImageDraw.Draw(tl)
    td.text((int(cx * SS), int(ty * SS)), _brush_sane(beat.text), font=_brush(t_size),
            fill=GOLD_L + (int(245 * e),), anchor="mm")
    ly2 = ty + t_size * 0.95
    for sgn in (-1, 1):
        td.line([(int((cx + sgn * 26) * SS), int(ly2 * SS)),
                 (int((cx + sgn * 96) * SS), int(ly2 * SS))],
                fill=GOLD + (int(150 * e),), width=SS)
    td.ellipse((int((cx - 1.5) * SS), int((ly2 - 1.5) * SS), int((cx + 1.5) * SS), int((ly2 + 1.5) * SS)),
               fill=GOLD_L + (int(220 * e),))
    td.text((int(cx * SS), int((ly2 + 18) * SS)), L("finale_sub", "八十一章 · 今启第一章"),
            font=_kai(12), fill=GOLD + (int(200 * e),), anchor="mm")
    layers.append(tl)


_TRANS_HALO = None


def _transition_halo():
    """穿越式转场光晕（中央金晕，拍边界处淡入淡出）。缓存一次。"""
    global _TRANS_HALO
    if _TRANS_HALO is None:
        h = Image.new("RGBA", (int(MW * SS), int(MH * SS)), (0, 0, 0, 0))
        hd = ImageDraw.Draw(h)
        hcx, hcy = MW * SS / 2, MH * SS * 0.44
        maxr = math.hypot(MW * SS, MH * SS) * 0.62
        steps = 16
        for i in range(steps, 0, -1):
            rr_ = maxr * i / steps
            aa = int(90 * (1 - i / steps) ** 1.5)
            hd.ellipse((hcx - rr_, hcy - rr_, hcx + rr_, hcy + rr_), fill=(255, 232, 180, aa))
        _TRANS_HALO = h
    return _TRANS_HALO


def _bloom_pass(img):
    """动画层亮部泛光：提取金色高光→大半径模糊→screen 叠回。
    让线条/环组自带柔和光晕（参考片光感），只作用于动画层，字幕/标题不受影响。"""
    rgb = img.convert("RGB")
    lum = rgb.convert("L")
    # 亮部掩码：只取高亮（金色主线条），阈值以上线性展开
    bright = lum.point(lambda v: int(255 * max(0.0, (v - 150) / 105.0)))
    bright = _blur_soft(bright, 2.5 * SS)
    glow = Image.new("RGB", rgb.size, (0, 0, 0))
    glow.paste(rgb, (0, 0), bright)                      # 只取亮部颜色做光晕
    glow = glow.point(lambda v: int(v * 0.55))           # 强度收敛，不糊不刺眼
    return ImageChops.screen(rgb, glow)                  # 返回 RGB：底图已是 RGB，省一次回转


PRIMS = {
    "gather": _p_gather, "container": _p_container, "hook": _p_hook,
    "meridian": _p_meridian, "overflow": _p_overflow, "flow": _p_flow, "keyword": _p_keyword,
    "tree": _p_tree, "heart": _p_heart, "cover": _p_cover, "armillary": _p_armillary,
    "finale": _p_finale,
}


class MysticRenderer:
    def __init__(self, spec):
        self.spec = spec
        self._base = _bg()
        self._beats = sorted(spec.beat_times)
        self._sorted = sorted(spec.beats, key=lambda b: b.t)  # 不依赖外部已排序

    def _pulse_at(self, t):
        """最近强拍的衰减脉冲：强拍=1，间隔内指数衰减。"""
        if not self._beats:
            return 0.0
        import bisect
        i = bisect.bisect_right(self._beats, t) - 1
        if i < 0:
            return 0.0
        dt = t - self._beats[i]
        if dt < 0 or dt > 0.6:
            return 0.0
        return math.exp(-dt * 5.0)

    def frame(self, t, scale=None):
        global _BEAT_PULSE, _BEAT_LAYOUT, _BEAT_LOCAL
        _BEAT_PULSE = self._pulse_at(t)
        scale = SCALE if scale is None else scale
        layers, ui_layers = [], []      # 动画层（吃 bloom 光效）/ UI 层（保持锐利）
        active, idx = None, 0
        for i, b in enumerate(self._sorted):
            if b.t <= t < b.t + b.dur:
                active, idx = b, i
                break
        _BEAT_LAYOUT = {**prim_preset(active.kind),
                        **(dict(getattr(active, "layout", None) or {}) if active else {})}
        # 全片统一题款：配方顶层 side_text 自动注入正文拍（cover/finale 全屏独占不注入）
        if (active and active.kind not in ("cover", "finale")
                and "side_text" not in _BEAT_LAYOUT
                and getattr(self.spec, "side_text", "")):
            _BEAT_LAYOUT["side_text"] = self.spec.side_text
        if active:
            # 同类原语出现序号（自动变体轮换用）：同类第 N 次出现 → _occ=N
            _BEAT_LAYOUT["_occ"] = sum(1 for b in self._sorted[:idx] if b.kind == active.kind)
        globals()["_BEAT_RATE"] = (_BEAT_LAYOUT.get("ease") if isinstance(_BEAT_LAYOUT.get("ease"), str) else None)
        _BEAT_LOCAL = (t - active.t) if active else None   # 拍内局部时间（秒），供入场/字幕过渡
        try:
            if active:
                p = (t - active.t) / max(1e-6, active.dur)
                # 典籍文字墙底纹（参考片复用）：除封面外全拍通用，极低透明度不抢主体
                if _BEAT_LAYOUT.get("text_wall", True) and active.kind != "cover":
                    _text_wall(layers, drift=active.t * 0.11 + p * 0.05)
                fn = PRIMS.get(active.kind)
                if fn:
                    fn(layers, active, p)
                _ui_side_text(ui_layers, ease(p))    # 右侧竖排原文：全拍通用（古籍题款风）
                if active.kind != "cover":
                    _ui_frame(ui_layers, ease(p))    # 国风金框：全拍通用（用户要求每帧有框）
            if active and active.kind == "cover":
                pass                              # 封面全屏独占：无 HUD / 能量条 / 字幕
            elif active and active.kind == "finale":
                # 结尾回环拍：只留字幕（关注引导），无 HUD/能量条
                _ui_subtitle(ui_layers, active.caption,
                             enter=min(1.0, (t - active.t) / 0.45),
                             exit_=min(1.0, (active.t + active.dur - t) / 0.3))
            else:
                _ui_header(ui_layers, self.spec, idx, len(self._sorted))
                if active and active.kind != "keyword":
                    # 金句镜头为全屏独占画面，跳过能量条避免与大字重叠
                    bar = 0.3 + 0.5 * (idx / max(1, len(self._sorted) - 1))
                    _ui_energy_bar(ui_layers, bar, label=getattr(self.spec, "hud_label", ""))
                _ui_subtitle(ui_layers, active.caption if active else None,
                             enter=min(1.0, (t - active.t) / 0.45) if active else 1.0,
                             exit_=min(1.0, (active.t + active.dur - t) / 0.3) if active else 1.0)
        finally:
            _BEAT_LAYOUT = {}
            globals()["_BEAT_RATE"] = None
            _BEAT_LOCAL = None
        # 统一退场（motion 统一动效语言）：拍尾动画层整体淡出，吸入下一拍，消除硬切
        if active:
            exit_e = max(0.0, min(1.0, (active.t + active.dur - t) / float(_motion.MOTION["exit_dur"])))
            if exit_e < 1.0:
                k = _motion.get(_motion.MOTION["exit_curve"])(exit_e)
                if k < 1.0:
                    layers = [_scale_alpha(ly, k) for ly in layers]
        out = self._base.copy()                      # RGB 底图：省去整帧 RGBA 转换/回转
        for ly in layers:
            _paste_bbox(out, ly)
        # 全局动画光效：亮部泛光（封面跳过，保住标题锐度）
        if active and active.kind != "cover":
            out = _bloom_pass(out)
        for ly in ui_layers:
            _paste_bbox(out, ly)
        # 穿越式转场光晕（参考片镜头推进感）：拍边界 ±0.3s 内中央金晕淡入淡出
        if t > 0.4:
            edges = []
            for b in self._sorted:
                edges += [b.t, b.t + b.dur]
            d_edge = min((abs(t - e_) for e_ in edges), default=99.0)
            if d_edge < 0.3:
                fade = 1 - d_edge / 0.3
                h = _transition_halo()
                r_, g_, b_, al = h.split()
                halo = Image.merge("RGBA", (r_, g_, b_, al.point(lambda v: int(v * fade))))
                out.paste(halo, (0, 0), halo)          # 不透明底上 paste-mask 与 alpha_composite 等价
        # 全局节拍冲击：强拍瞬间叠一层低透明度暖光闪（指数衰减，α≤20/255 不刺眼）
        pulse = _BEAT_PULSE
        if pulse > 0.02:
            flash = Image.new("RGBA", out.size, (255, 238, 200, int(20 * pulse)))
            out.paste(flash, (0, 0), flash)
        out = out.convert("RGB")                        # scale==SCALE：同尺寸 resize 是无效重采样，跳过
        if scale != SCALE:
            out = out.resize((MW * scale, MH * scale), Image.LANCZOS)
        return out
