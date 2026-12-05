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
import random
import os
from PIL import Image, ImageDraw, ImageFont, ImageFilter

from .spec import MYSTIC

# ===== 画布常量（自包含，不依赖其他引擎）=====
SCALE = 4     # 逻辑坐标 → 输出像素（480×270 → 1920×1080 / 270×480 → 1080×1920）
SS = 2        # 超采样倍率（抗锯齿）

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
PORTRAIT = dict(
    header_x=14, header_y=10, header_ul_end=104, header_ul_y=26, page_x_off=14, page_y=11,
    bar_x=22, bar_y0=112, bar_y1=250,          # 竖屏能量条：左侧偏上，缩短
    sub_size=13, sub_gap=19, sub_bottom=54,     # 字幕：底部留白更多
    kw_x=None, kw_y=150, kw_size=26,            # 关键词：顶部中央（x=None=居中）
    gather_funnel_y=86, gather_person_cy=300, gather_person_scale=1.55, gather_kw_y=150, gather_kw_size=24,
    cont_wave_y=120, cont_rain_y0=126, cont_rain_h=90, cont_rain_spread=118,
    cont_top=268, cont_bot=320, cont_cw=176, cont_kw_y=150, cont_kw_size=24,
    pair_off=64, pair_cy=292,                   # 双人间距收窄（竖屏窄）
    hook_kw_x=None, hook_kw_y=152, hook_kw_size=24,
    merid_cy=280, merid_scale=1.6, merid_kw_y=152, merid_kw_size=24,
    overflow_cy=272, overflow_scale=2.15, overflow_kw_y=150, overflow_kw_size=25,
    person_asset="assets/meditator-front/person_alpha.png",  # 正面打坐线稿资产（vtracer）
    container_asset="assets/container/container_alpha.png",   # 宽口浅碗容器线稿资产
    tree_asset="assets/bloodline/bloodline_tree_alpha.png",  # 血脉之树
    heart_asset="assets/bloodline/blood_heart_alpha.png",    # 心脏
    funnel_asset="assets/funnel/funnel_alpha.png",            # 青铜漏斗线稿资产
    flow_kw_y=152, flow_kw_size=24,
    big_kw_size=38,
    funnel_fw=56, funnel_sx=84,
)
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

# 霞鹜文楷（书法感，配修仙风）
_FONT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "fonts")
_KAI = os.path.join(_FONT_DIR, "LXGWWenKai-Medium.ttf")
_kai_cache = {}


def _kai(size):
    key = size
    if key in _kai_cache:
        return _kai_cache[key]
    f = None
    if os.path.exists(_KAI):
        try:
            f = ImageFont.truetype(_KAI, int(size * SS))
        except OSError:
            pass
    if f is None:
        f = _fallback_font(size)
    _kai_cache[key] = f
    return f


def _mix(c1, c2, t):
    """颜色线性插值。"""
    return tuple(int(c1[i] * (1 - t) + c2[i] * t) for i in range(3))


def ease(p):
    p = max(0.0, min(1.0, p))
    return 1 - (1 - p) ** 3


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
    return img


# ---------- 发光绘制 ----------
def _glow_text_layer(text, xy, font, color, glow=7):
    layer = Image.new("RGBA", (MW * SS, MH * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.text((int(xy[0] * SS), int(xy[1] * SS)), text, font=font, fill=color + (255,), anchor="mm")
    return layer.filter(ImageFilter.GaussianBlur(glow))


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


def _paste_person_asset(line, glow, cx, cy, scale, color, p=1.0):
    """人形资产按 scale 染色贴入 line/glow 两层；p<1 自顶向下描摹式显现。

    与程序化人形垂直对齐：头顶约 cy-56*s，盘腿底 cy+37*s（总高约 93*s）。"""
    mask = _person_mask()
    if mask is None:
        return
    target_h = max(8, int(93 * scale * SS))
    w = max(8, int(mask.width * target_h / mask.height))
    m = mask.resize((w, target_h), Image.LANCZOS)
    if p < 1.0:
        m = m.crop((0, 0, w, max(2, int(target_h * ease(p)))))
    px = int(cx * SS - w / 2)
    py = int((cy + 37 * scale) * SS) - target_h
    tint = Image.new("RGBA", m.size, _mix(color, (255, 255, 255), 0.18) + (0,))
    tint.putalpha(m.point(lambda v: min(255, int(v * 1.2))))
    line.alpha_composite(tint, (px, py))
    g = Image.new("RGBA", m.size, color + (0,))
    g.putalpha(m.point(lambda v: int(v * 0.8)))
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


def _paste_mask(line, glow, mask, rect, color, line_a=1.2, glow_a=0.7, fit="rect", anchor_y="top"):
    """把 alpha 蒙版拉伸到 rect（MW/MH 逻辑坐标）并染色，贴入 line/glow 两层。

    fit="width"：只取 rect 宽度，高度按蒙版原始比例换算（不压扁）；
    anchor_y 决定 top 对齐 rect 上沿还是 bottom 对齐 rect 下沿。"""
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
    m = mask.resize((w, h), Image.LANCZOS)
    px = int(x0 * SS)
    tint = Image.new("RGBA", m.size, _mix(color, (255, 255, 255), 0.18) + (0,))
    tint.putalpha(m.point(lambda v: min(255, int(v * line_a))))
    line.alpha_composite(tint, (px, py))
    if glow is not None:
        g = Image.new("RGBA", m.size, color + (0,))
        g.putalpha(m.point(lambda v: int(v * glow_a)))
        glow.alpha_composite(g, (px, py))


def _person_layers(cx, cy, scale, color, core_color, core=0.5, p=1.0, meridian=False, corrupt=False):
    """打坐人形：优先矢量资产（正面线稿运行时染色+发光），否则回退程序化侧面人形。"""
    line = Image.new("RGBA", (MW * SS, MH * SS), (0, 0, 0, 0))
    glow = Image.new("RGBA", (MW * SS, MH * SS), (0, 0, 0, 0))
    use_asset = _person_mask() is not None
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

    # ---- 漂浮符文（原片：圆圈带横线）----
    rnd = random.Random(int(cx * 10 + cy))
    for i in range(4):
        ang = rnd.uniform(0, 2 * math.pi)
        rad = (30 + rnd.random() * 20) * s
        rx, ry = cx + math.cos(ang) * rad, cy - 10 * s + math.sin(ang) * rad * 0.7
        rr, rc = 3.5 * s, _mix(c, (255, 255, 255), 0.4)
        gd.ellipse((int((rx - rr) * SS), int((ry - rr) * SS), int((rx + rr) * SS), int((ry + rr) * SS)), outline=c + (140,), width=max(2, int(1.5 * SS)))
        ld.ellipse((int((rx - rr) * SS), int((ry - rr) * SS), int((rx + rr) * SS), int((ry + rr) * SS)), outline=rc + (200,), width=max(1, int(SS)))
        ld.line([(int((rx - rr) * SS), int(ry * SS)), (int((rx + rr) * SS), int(ry * SS))], fill=rc + (180,), width=max(1, int(SS)))

    glow = glow.filter(ImageFilter.GaussianBlur(7))
    return line, glow


# ---------- 顶部漏斗 + 光雨 ----------
# ---------- 容器轮廓实测（水贴碗壁的关键） ----------
_BOWL_PROFILE = {}


def _bowl_profile(mask, x0, x1, y_bot, H):
    """扫描容器 alpha 蒙版，逐行实测碗壁左右边缘（逻辑坐标）。

    mask 顶行=碗口、底行=碗底。返回 (ys, lefts, rights) 等长数组，
    ys 升序（碗口→碗底）。结果按 mask+几何缓存。"""
    key = (mask.size, round(x1 - x0), round(y_bot), round(H, 2))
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
        # 漏斗资产：按原始比例贴图（不压扁），宽口顶对齐 rim_y
        _paste_mask(line, glow, fm, (cx - fw, rim_y, cx + fw, tip_y + 18), color,
                    glow_a=0.55, fit="width", anchor_y="top")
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
    layers.append(glow.filter(ImageFilter.GaussianBlur(4)))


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
        gd.line(draw_pts, fill=color + (110,), width=5 * SS)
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
    r = 4 + 14 * math.sin(p * math.pi)
    gd.ellipse((int((cx - r) * SS), int((cy - r) * SS), int((cx + r) * SS), int((cy + r) * SS)), fill=color + (160,))
    for i in range(44):
        ang = rnd.uniform(0, 2 * math.pi)
        dist = (8 + rnd.random() * 46) * e
        x, y = cx + math.cos(ang) * dist, cy + math.sin(ang) * dist
        cc = _mix(color, GOLD_L, rnd.random() * 0.5)
        ld.line([(int(x * SS), int(y * SS)), (int((x + math.cos(ang) * 4) * SS), int((y + math.sin(ang) * 4) * SS))],
                fill=cc + (220,), width=max(1, SS))
    layers.append(line)
    layers.append(glow.filter(ImageFilter.GaussianBlur(5)))


# ---------- UI 组件 ----------
def _ui_header(layers, spec, idx, total):
    layer = Image.new("RGBA", (MW * SS, MH * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    hx, hy = L("header_x", 12), L("header_y", 8)
    d.text((int(hx * SS), int(hy * SS)), spec.header, font=_kai(10), fill=GOLD + (225,))
    d.line([(int(hx * SS), int((hy + 15) * SS)), (int(L("header_ul_end", 90) * SS), int((hy + 15) * SS))],
           fill=GOLD + (170,), width=max(1, SS))
    if total:
        d.text((int((MW - L("page_x_off", 14)) * SS), int(L("page_y", 9) * SS)), f"{idx+1:02d}/{total:02d}",
               font=_kai(9), fill=_mix(GOLD, INK, 0.3) + (175,), anchor="ra")
    layers.append(layer)


def _ui_energy_bar(layers, value, label="气运"):
    """右侧流光柱：竖排金字 + 细渐变光条 + 顶部光珠（替代旧卡尺）。"""
    layer = Image.new("RGBA", (MW * SS, MH * SS), (0, 0, 0, 0))
    glow = Image.new("RGBA", (MW * SS, MH * SS), (0, 0, 0, 0))
    d, gd = ImageDraw.Draw(layer), ImageDraw.Draw(glow)
    x = L("bar_x", MW - 18)
    y0, y1 = L("bar_y0", 96), L("bar_y1", 210)
    # 竖排金色小字
    for i, ch in enumerate(label):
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
    layers.append(glow.filter(ImageFilter.GaussianBlur(3)))
    layers.append(layer)


def _ui_keyword(layers, text, color=GOLD, x=None, y=None, size=22, pulse=0.0):
    if not text:
        return
    # 防溢出：长文本按画布宽自适应缩字号（竖屏 270 宽尤其需要，避免金句被裁）
    max_w = MW * 0.88
    est_w = len(text) * size * 1.02          # 中文字宽≈字号，留 2% 余量
    if est_w > max_w:
        size = max(12, int(max_w / (len(text) * 1.02)))
    # 竖屏：x=L("kw_x")=None 时居中；横屏默认右上 MW-84
    if x is None:
        x = MW / 2 if L("kw_x", "default") is None else L("kw_x", MW - 84)
    if y is None:
        y = L("kw_y", 66)
    beat_boost = globals().get("_BEAT_PULSE", 0.0)
    layers.append(_glow_text_layer(text, (x, y), _kai(size), color, glow=7 + 4 * beat_boost))
    layer = Image.new("RGBA", (MW * SS, MH * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    bright = _mix(color, (255, 255, 255), 0.2 + 0.25 * pulse + 0.2 * beat_boost)
    d.text((int(x * SS), int(y * SS)), text, font=_kai(size), fill=bright + (255,), anchor="mm")
    layers.append(layer)


def _ui_subtitle(layers, caption):
    if not caption:
        return
    lines = caption.split("\n")
    layer = Image.new("RGBA", (MW * SS, MH * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    f = _kai(L("sub_size", 12))
    gap = L("sub_gap", 16)
    y0 = MH - L("sub_bottom", 34) - (len(lines) - 1) * gap
    for i, ln in enumerate(lines):
        x, y = MW / 2, y0 + i * gap
        d.text((int(x * SS), int(y * SS)), ln, font=f, fill=(4, 4, 8, 210), anchor="mm",
               stroke_width=int(3 * SS), stroke_fill=(4, 4, 8, 230))
        d.text((int(x * SS), int(y * SS)), ln, font=f, fill=INK + (245,), anchor="mm")
    layers.append(layer)


def _ui_wave_divider(layers, y, seed):
    layer = Image.new("RGBA", (MW * SS, MH * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    rnd = random.Random(seed)
    pts = []
    for x in range(0, MW + 1, 8):
        yy = y + math.sin(x * 0.08 + rnd.random() * 0.1) * 3
        pts.append((int(x * SS), int(yy * SS)))
    d.line(pts, fill=GOLD + (105,), width=max(1, SS))
    layers.append(layer)


# ---------- 原语 ----------
def _p_gather(layers, beat, p):
    cx = MW / 2
    _funnel_rain(layers, cx, L("gather_funnel_y", 60), p, beat.seed)
    pcy = L("gather_person_cy", 150)
    line, glow = _person_layers(cx, pcy, L("gather_person_scale", 1.2), GOLD, GOLD, core=0.3 + 0.3 * ease(p), p=p)
    layers += [glow, line]
    _ui_keyword(layers, beat.text, col(beat.color, GOLD), x=MW / 2, y=L("gather_kw_y", 108),
                size=L("gather_kw_size", 19), pulse=p)


def _p_container(layers, beat, p):
    deep = beat.mode == "deep"
    _ui_wave_divider(layers, L("cont_wave_y", 58), beat.seed)
    rnd = random.Random(beat.seed)
    layer = Image.new("RGBA", (MW * SS, MH * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    rain_y0, rain_h, spread = L("cont_rain_y0", 60), L("cont_rain_h", 62), L("cont_rain_spread", 130)
    for i in range(38):
        x = rnd.uniform(MW / 2 - spread, MW / 2 + spread)
        f = ((rnd.random() + p) % 1.0)
        y = rain_y0 + f * rain_h
        d.line([(int(x * SS), int(y * SS)), (int(x * SS), int((y + 5) * SS))], fill=GOLD + (180,), width=SS)
    layers.append(layer)
    cw, cx, top, bot = L("cont_cw", 150), MW / 2, L("cont_top", 150), L("cont_bot", 186)
    cm = _asset_mask(L("container_asset", ""))
    cl = Image.new("RGBA", (MW * SS, MH * SS), (0, 0, 0, 0))
    cg = Image.new("RGBA", (MW * SS, MH * SS), (0, 0, 0, 0))
    cd = ImageDraw.Draw(cl)
    if cm is not None:
        # 池容器资产：按原始比例贴图（不压扁），碗底对齐 bot
        bowl_rect = (cx - cw / 2 - 6, top - 10, cx + cw / 2 + 6, bot + 2)
        _paste_mask(cl, cg, cm, bowl_rect, GOLD, fit="width", anchor_y="bottom")
        bowl_top = bot + 2 - (cw + 12) * cm.height / cm.width  # 实际口沿 y
        prof = _bowl_profile(cm, bowl_rect[0], bowl_rect[2], bot + 2, bot + 2 - bowl_top)
    else:
        prof = None
        bowl_top = top
        cont = [(cx - cw / 2, top), (cx - cw / 2, bot - 12), (cx - cw / 2 + 12, bot),
                (cx + cw / 2 - 12, bot), (cx + cw / 2, bot - 12), (cx + cw / 2, top)]
        cd.line([(int(x * SS), int(y * SS)) for x, y in cont], fill=GOLD + (205,), width=2 * SS)
    # 液面：优先实测碗壁（蒙版逐行扫描），水位涨到哪里、水面就贴到哪里
    level = bot - 10 - (30 if deep else 12) * ease(p)
    meas = _bowl_width_at(prof, level) if prof else None
    if meas:
        lx, rx = meas
        inset = 2.0                                  # 向内缩：贴内壁、不压碗壁墨线
        hw = max(8.0, (rx - lx) / 2 - inset)
        bcx = (lx + rx) / 2                          # 该水位处的碗横向中心
    else:
        t = max(0.08, min(1.0, (bot - level) / max(1e-3, (bot - bowl_top))))
        hw = cw / 2 * (t ** 0.45) * 0.94
        bcx = cx
    # 碗内水体：从液面到碗底逐行按实测碗壁填充（水完全贴合碗形）
    if prof:
        y = level
        while y <= bot - 2:
            row = _bowl_width_at(prof, y)
            if row:
                fl, fr = row[0] + 2.0, row[1] - 2.0
                if fr > fl:
                    cd.line([(int(fl * SS), int(y * SS)), (int(fr * SS), int(y * SS))],
                            fill=_mix(GOLD, (255, 240, 200), 0.3) + (26,), width=SS)
            y += 1.0
    else:
        fill_pts = [(bcx - hw, level), (bcx + hw, level), (bcx + hw * 0.55, bot - 3), (bcx - hw * 0.55, bot - 3)]
        cd.polygon([(int(x * SS), int(y * SS)) for x, y in fill_pts], fill=_mix(GOLD, (255, 240, 200), 0.3) + (26,))
    # 水面：微波动多段线（随时间轻漾），两端锚在实测碗壁上 + 星光点
    wl = Image.new("RGBA", (MW * SS, MH * SS), (0, 0, 0, 0))
    wgd = ImageDraw.Draw(wl)
    seg = max(14, int(hw * 2 * SS / 2))
    pts = []
    for i in range(seg + 1):
        xx = bcx - hw + (2 * hw) * i / seg
        yy = level + math.sin(i * 0.55 + p * 7.0) * 0.8 + math.sin(i * 1.7 - p * 4.0) * 0.4
        pts.append((int(xx * SS), int(yy * SS)))
    wgd.line(pts, fill=GOLD_L + (235,), width=max(1, int(1.6 * SS)))
    # 水面与碗壁的交接点：小亮斑（水贴壁的视觉提示）
    for sx in (bcx - hw, bcx + hw):
        wgd.ellipse((int((sx - 1.5) * SS), int((level - 1.5) * SS), int((sx + 1.5) * SS), int((level + 1.5) * SS)),
                    fill=(255, 246, 214, 235))
    for px, py in pts[::4]:  # 水面星光点
        wgd.ellipse((px - SS, py - SS, px + SS, py + SS), fill=(255, 244, 210, 200))
    layers.append(cg.filter(ImageFilter.GaussianBlur(5)))
    layers.append(cl.filter(ImageFilter.GaussianBlur(2)))
    layers.append(cl)
    layers.append(wl.filter(ImageFilter.GaussianBlur(1.2)))
    layers.append(wl)
    if not deep and p > 0.4:
        bl = Image.new("RGBA", (MW * SS, MH * SS), (0, 0, 0, 0))
        bd = ImageDraw.Draw(bl)
        for i in range(16):
            side = -1 if i % 2 else 1
            x = cx + side * (hw + (p - 0.4) * 22 * rnd.random())
            y = level - rnd.random() * 12
            bd.ellipse((int(x * SS), int(y * SS), int((x + 2) * SS), int((y + 2) * SS)), fill=GOLD + (180,))
        layers.append(bl)
    _ui_keyword(layers, beat.text, GOLD, y=L("cont_kw_y", 66), size=L("cont_kw_size", 21), pulse=p)


def _person_pair(layers, beat, p, left_core, right_core, left_color=GOLD, right_color=VIOLET, right_corrupt=True):
    off = L("pair_off", 96)
    a, b, cy = MW / 2 - off, MW / 2 + off, L("pair_cy", 142)
    for cx, cc, core, corrupt in ((a, left_color, left_core, False), (b, right_color, right_core, right_corrupt)):
        line, glow = _person_layers(cx, cy, 1.0, cc, GOLD if not corrupt else RED, core=core, p=p, corrupt=corrupt)
        layers += [glow, line]
    return a, b, cy


def _p_hook(layers, beat, p):
    a, b, cy = _person_pair(layers, beat, p, 0.9 * (1 - 0.4 * ease(p)), 0.2 + 0.5 * ease(p))
    pts = [(a + 8, cy - 14), (a + 36, cy - 36), (MW / 2, cy - 24), (b - 36, cy - 38), (b - 8, cy - 14)]
    _beam(layers, pts, p, beat.seed, color=GOLD, density=26)
    hook = [(b + 18, cy - 56 - 16 * p), (b - 10, cy - 66 - 16 * p), (a + 26, cy - 54 - 8 * p)]
    _beam(layers, hook, min(1, p * 1.4), beat.seed + 1, color=VIOLET, density=12, dots=False)
    if p > 0.55:
        _burst(layers, b - 6, cy - 30, (p - 0.55) / 0.45, beat.seed + 2, color=VIOLET)
    _ui_keyword(layers, beat.text, col(beat.color, VIOLET), x=L("hook_kw_x", 96), y=L("hook_kw_y", 60),
                size=L("hook_kw_size", 21), pulse=p)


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
    _ui_keyword(layers, beat.text, col(beat.color, RED), x=L("hook_kw_x", 96), y=L("merid_kw_y", 60),
                size=L("merid_kw_size", 21), pulse=p)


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
    _ui_keyword(layers, beat.text, col(beat.color, CYAN), x=L("hook_kw_x", 90), y=L("overflow_kw_y", 58),
                size=L("overflow_kw_size", 22), pulse=p)


def _p_flow(layers, beat, p):
    a, b, cy = _person_pair(layers, beat, p, 0.4 * (1 - ease(p)), 0.9 * ease(p),
                            right_color=GOLD, right_corrupt=False)
    pts = [(a + 8, cy - 14), (a + 34, cy - 42), (MW / 2, cy - 22), (b - 34, cy - 44), (b - 8, cy - 14)]
    _beam(layers, pts, p, beat.seed, color=GOLD, density=34)
    _ui_keyword(layers, beat.text, col(beat.color, GOLD), x=L("hook_kw_x", 96), y=L("flow_kw_y", 60),
                size=L("flow_kw_size", 21), pulse=p)


def _p_keyword(layers, beat, p):
    _ui_keyword(layers, beat.text, col(beat.color, GOLD), x=MW / 2, y=MH / 2 - 6,
                size=L("big_kw_size", 30), pulse=p)
    rnd = random.Random(beat.seed)
    ly = Image.new("RGBA", (MW * SS, MH * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(ly)
    for i in range(28):
        x = rnd.uniform(40, MW - 40)
        y = rnd.uniform(60, MH - 60) + p * 20
        d.ellipse((int(x * SS), int(y * SS), int((x + 1.4) * SS), int((y + 1.4) * SS)), fill=GOLD + (140,))
    layers.append(ly)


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
        _paste_mask(line, glow, tm, (cx - w / 2, mid_y - half_h, cx + w / 2, mid_y + half_h), GOLD,
                    glow_a=0.45)
    else:
        ld = ImageDraw.Draw(line)
        ld.line([(int(cx * SS), int(top * SS)), (int(cx * SS), int(bot * SS))], fill=GOLD + (200,), width=2 * SS)
    ly = Image.new("RGBA", (MW * SS, MH * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(ly)
    trunk_y = bot - 6
    # 三代渠宽标尺：刻度线量在根系上，标签统一放右列（避根丛）
    root_top = top + (bot - top) * 0.52
    lab_x = cx + (bot - top) * 0.72
    for i, (gen, width) in enumerate((("祖 10", 40), ("父 5", 20), ("孙 2.5", 10))):
        y = root_top + 8 + i * 24
        d.line([(int(cx * SS), int(y * SS)), (int((cx + width) * SS), int(y * SS))],
               fill=(255, 130, 130, 200), width=SS)
        d.line([(int((cx + width) * SS), int(y * SS)), (int(lab_x * SS), int(y * SS))],
               fill=(255, 130, 130, 100), width=SS)
        d.text((int((lab_x + 3) * SS), int(y * SS)), gen, font=_kai(9), fill=INK + (225,), anchor="lm")
    d.text((int(cx * SS), int((top - 14) * SS)), "明渠：天给", font=_kai(9), fill=GOLD_L + (225,), anchor="mm")
    d.text((int(cx * SS), int((bot + 12) * SS)), "暗渠：血脉", font=_kai(9), fill=(255, 130, 130, 225), anchor="mm")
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
    _ui_keyword(layers, beat.text, col(beat.color, GOLD), x=L("hook_kw_x", 92), y=L("tree_kw_y", 54),
                size=L("tree_kw_size", 21), pulse=p)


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
        _paste_mask(line, glow, hm, (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2), cc,
                    line_a=1.35, glow_a=0.8)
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
    _ui_keyword(layers, beat.text, cc, x=L("hook_kw_x", 92), y=L("heart_kw_y", 54),
                size=L("heart_kw_size", 22), pulse=p)


PRIMS = {
    "gather": _p_gather, "container": _p_container, "hook": _p_hook,
    "meridian": _p_meridian, "overflow": _p_overflow, "flow": _p_flow, "keyword": _p_keyword,
    "tree": _p_tree, "heart": _p_heart,
}


class MysticRenderer:
    def __init__(self, spec):
        self.spec = spec
        self._base = _bg()
        self._beats = sorted(spec.beat_times)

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
        global _BEAT_PULSE, _BEAT_LAYOUT
        _BEAT_PULSE = self._pulse_at(t)
        scale = SCALE if scale is None else scale
        layers = []
        active, idx = None, 0
        for i, b in enumerate(self.spec.beats):
            if b.t <= t < b.t + b.dur:
                active, idx = b, i
                break
        _BEAT_LAYOUT = dict(getattr(active, "layout", None) or {}) if active else {}
        try:
            if active:
                p = (t - active.t) / max(1e-6, active.dur)
                fn = PRIMS.get(active.kind)
                if fn:
                    fn(layers, active, p)
            _ui_header(layers, self.spec, idx, len(self.spec.beats))
            if active:
                # 金句镜头为全屏独占画面，跳过能量条避免与大字重叠
                if active.kind != "keyword":
                    bar = 0.3 + 0.5 * (idx / max(1, len(self.spec.beats) - 1))
                    _ui_energy_bar(layers, bar)
                _ui_subtitle(layers, active.caption)
        finally:
            _BEAT_LAYOUT = {}
        out = self._base.convert("RGBA")
        for ly in layers:
            out = Image.alpha_composite(out, ly)
        return out.convert("RGB").resize((MW * scale, MH * scale), Image.LANCZOS)
