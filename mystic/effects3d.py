# -*- coding: utf-8 -*-
"""effects3d.py · 三维粒子动效引擎 v2（2026-12-07 发光/运动逻辑重构）。

本版吸收成熟实现的三个核心机制（用户反馈：发光与动效「逻辑不对」）：
  1. 发光 = ManimGL true_dot.wgsl 的径向幂衰减（alpha *= pow(1-r, glow)）
     预渲染软边光斑 sprite，替代实心椭圆硬边（硬边 = 之前发光难看的直接原因）
  2. 粒子运动 = 时间解析函数 f(t)：公转/流动/发射/坠入都是粒子自己在线运动，
     不是静态点云整体旋转；拖尾 = f(t-k·dt) 回溯（解析函数可直接回溯）
  3. 形态即语义：能量桥不再画线，光带 = 沿路径流动的粒子 + 亮度包络
     （出发亮→中段弱→到达亮脉冲），流动方向即能量方向

几何与投影在本模块，绘制由 engine 调 draw_cloud（颜色语言归引擎统一）。
构造函数带模块级缓存（同一拍内逐帧重复构造 → 零成本复用）。
"""
import math

import numpy as np
from PIL import Image

_MEMO = {}


def _memo_key(fn, args):
    return (fn.__name__,) + tuple(
        a.tobytes() if isinstance(a, np.ndarray) else a for a in args)


def _cached(fn):
    def wrapper(*args, **kwargs):
        k = (fn.__name__,) + tuple(
            a.tobytes() if isinstance(a, np.ndarray) else a for a in args) \
            + tuple(sorted(kwargs.items()))
        if k not in _MEMO:
            _MEMO[k] = fn(*args, **kwargs)
        return _MEMO[k]
    return wrapper


# ---------------------------------------------------------------- 点云构造
@_cached
def fibonacci_sphere(n=420, r=1.0, jitter=0.0, seed=1):
    """斐波那契球面均匀点云：黄金角分布，无重叠条纹（球体动效标准构造）。"""
    rng = np.random.default_rng(seed)
    i = np.arange(n) + 0.5
    phi = np.arccos(1 - 2 * i / n)                 # 极角均匀
    theta = math.pi * (1 + 5 ** 0.5) * i           # 方位角黄金角序列
    x = np.cos(theta) * np.sin(phi)
    y = np.cos(phi)
    z = np.sin(theta) * np.sin(phi)
    pts = np.stack([x, y, z], axis=1) * r
    if jitter:
        pts = pts + rng.normal(0, jitter, pts.shape)
    lum = rng.random(n)                            # 每粒子亮度（确定性亮星分布）
    return pts, lum


@_cached
def sphere_cloud(n=420, seed=1):
    """球面流动点云：斐波那契球 + 每粒子自转轴与角速度（表面流）。
    粒子绕各自随机轴缓慢旋进 → 球面星光「活」起来，而非点云整体硬转。"""
    rng = np.random.default_rng(seed)
    pts, lum = fibonacci_sphere(n, 1.0, 0.02, seed)
    axes = rng.normal(size=(n, 3))
    axes /= np.linalg.norm(axes, axis=1, keepdims=True)
    omegas = rng.uniform(0.10, 0.30, n) * rng.choice((-1.0, 1.0), n)
    return pts, lum, axes, omegas


@_cached
def ring_orbit(n=300, seed=2):
    """星环轨道参数：每粒子 (半径, 初相位)，差速公转 ω∝r^-1.2（内快外慢）。"""
    rng = np.random.default_rng(seed)
    rr = 1 + rng.normal(0, 0.07, n)
    th0 = rng.random(n) * 2 * math.pi
    lum = rng.random(n)
    y = rng.normal(0, 0.06, n)
    w = 0.42 / np.maximum(rr, 0.1) ** 1.2
    return rr, th0, y, lum, w


@_cached
def spiral_galaxy_orbit(n=560, arms=2, seed=3):
    """星系轨道参数：对数螺旋臂初相位 + 开普勒差速（粒子真实绕行）。"""
    rng = np.random.default_rng(seed)
    t = rng.random(n) ** 0.65                      # 内密外疏
    r = t
    arm = rng.integers(0, arms, n)
    theta0 = arm * (2 * math.pi / arms) + t * 2.6 * 2 * math.pi + rng.normal(0, 0.18, n)
    lum = 0.30 + 0.42 * (1 - t)                    # 核区稍亮（避免中心过曝成白球）
    w = 0.30 / np.maximum(r, 0.08) ** 1.5          # ω ∝ r^-1.5
    y = rng.normal(0, 0.05, n)                     # 盘厚
    return r, theta0, y, lum, w


@_cached
def blackhole_disk(n=520, rmax=1.0, seed=4):
    """黑洞吸积盘：粒子半径/初相位/开普勒角速度（内快外慢）。"""
    rng = np.random.default_rng(seed)
    t = rng.random(n)
    r = (0.28 + 0.72 * t ** 0.8) * rmax
    th0 = rng.random(n) * 2 * math.pi
    w = 1.0 / np.maximum(r, 0.05) ** 1.5           # ω ∝ r^-1.5
    return r, th0, w


@_cached
def orbital_rings(n=400, r=1.0, seed=5):
    """双环交叉轨道参数（浑天仪形态）：两环不同平面（X 交叉），
    每粒子 (环id, 半径, 初相位)，公转时逐环差速 + 反向。"""
    rng = np.random.default_rng(seed)
    n1, n2 = int(n * 0.58), n - int(n * 0.58)
    rr = np.concatenate([r * (1 + rng.normal(0, 0.028, n1)),
                         r * 0.64 * (1 + rng.normal(0, 0.038, n2))])
    th0 = rng.random(n) * 2 * math.pi
    lum = rng.random(n)
    rid = np.concatenate([np.zeros(n1), np.ones(n2)])
    return rr, th0, lum, rid


@_cached
def stream_emitter(n=420, seed=6):
    """粒子发射参数（涟漪/涌出形态）：粒子从中心周期性涌出，
    u=(u0+v·t)%1 为生命进度：半径= u·R，角度=θ0+u·缠绕，亮度=sin(u·π)。"""
    rng = np.random.default_rng(seed)
    u0 = rng.random(n)
    v = rng.uniform(0.10, 0.20, n)
    th0 = rng.random(n) * 2 * math.pi
    lum = 0.5 + 0.5 * rng.random(n)
    y = rng.normal(0, 0.05, n)
    return u0, v, th0, lum, y


@_cached
def bridge_stream(n=300, seed=7):
    """能量桥流动参数：粒子沿路径 u∈[0,1] 循环流动（左核→右核），
    u 决定位置（含螺旋摆动）与亮度包络；barrier 截断 = 「被闸住」语义。"""
    rng = np.random.default_rng(seed)
    u0 = rng.random(n)
    v = rng.uniform(0.10, 0.16, n)
    phi = rng.random(n) * 2 * math.pi              # 螺旋摆动初相
    amp = rng.uniform(0.5, 1.0, n)                 # 摆幅
    lum = 0.45 + 0.55 * rng.random(n)
    return u0, v, phi, amp, lum


# ---------------------------------------------------------------- 运动演化
def sphere_flow(pts, axes, omegas, t):
    """球面流：每粒子绕自身随机轴 Rodrigues 旋进（向量化）。"""
    c = np.cos(omegas * t)[:, None]
    s = np.sin(omegas * t)[:, None]
    dot = (axes * pts).sum(axis=1, keepdims=True)
    return pts * c + np.cross(axes, pts) * s + axes * dot * (1 - c)


def orbit_pos(rr, th0, w, t):
    """平面轨道演化：θ = θ0 + ω·t（真实公转）。返回 (x, z)。"""
    th = th0 + w * t
    return rr * np.cos(th), rr * np.sin(th)


def evolve_bridge(u0, v, phi, amp, t, gap=0.75, barrier=1.0):
    """能量桥流动演化：u=(u0+v·t)%1 沿路径左→右循环。
    返回 (pts, bright)：pts 单位坐标（x∈[-gap,gap]，摆动 y/z），
    bright 亮度包络 = 出发亮 + 到达脉冲 + 中段弱（能量转移逻辑可视化）。
    barrier<1 时越过闸口的粒子暗淡（被闸住/不敢为）。"""
    u = (u0 + v * t) % 1.0
    x = (u * 2 - 1) * gap
    wob = np.sin(u * 2 * math.pi * 1.5 + phi) * 0.10 * amp
    wob2 = np.cos(u * 2 * math.pi * 1.1 + phi * 1.3) * 0.10 * amp
    pts = np.stack([x, wob, wob2], axis=1)
    # 亮度包络：离开左核亮、中段收敛、到达右核脉冲
    launch = np.exp(-((u - 0.02) / 0.14) ** 2) * 0.85
    arrival = np.exp(-((u - 0.98) / 0.14) ** 2) * 1.30
    bright = 0.52 + launch + arrival
    if barrier < 1.0:                              # 被闸住：闸口外暗淡堆积
        bright = bright * np.where(u > barrier, 0.12, 1.0)
    return pts, bright


def evolve_stream(u0, v, th0, y0, t, rmax=1.0):
    """涟漪/涌出演化：u=(u0+v·t)%1，半径= u·rmax（从中心周期涌出），
    角度随 u 缠绕（星盘差速感），亮度=sin(u·π)（生命弧线）。"""
    u = (u0 + v * t) % 1.0
    r = u * rmax
    th = th0 + u * 2.2
    pts = np.stack([r * np.cos(th), y0 * (0.4 + u), r * np.sin(th)], axis=1)
    bright = np.sin(u * math.pi)
    return pts, bright


def trail_times(t, dt=0.07, k=2):
    """拖尾时间序列：[t, t-dt, t-2dt]（解析运动可直接回溯）。"""
    return [t - i * dt for i in range(k + 1)]


# ---------------------------------------------------------------- 变换与投影
def rotate(pts, ry=0.0, rx=0.0):
    """绕 Y 轴自转 + 绕 X 轴俯仰（numpy 向量化，返回副本）。"""
    out = pts.copy()
    c, s = math.cos(ry), math.sin(ry)
    x, z = out[:, 0].copy(), out[:, 2].copy()
    out[:, 0] = x * c - z * s
    out[:, 2] = x * s + z * c
    if rx:
        c2, s2 = math.cos(rx), math.sin(rx)
        y, z = out[:, 1].copy(), out[:, 2].copy()
        out[:, 1] = y * c2 - z * s2
        out[:, 2] = y * s2 + z * c2
    return out


def project(pts, cx, cy, scale=1.0, fov=3.2):
    """透视投影：返回 (屏幕x, 屏幕y, 深度0近1远, 透视因子)。"""
    z = np.maximum(pts[:, 2] + fov, 0.4)
    k = fov / z
    sx = cx + pts[:, 0] * scale * k
    sy = cy - pts[:, 1] * scale * k
    depth = np.clip(pts[:, 2] / 2.2 + 0.5, 0.0, 1.0)
    return sx, sy, depth, k


# ---------------------------------------------------------------- 发光绘制
_SPRITES = {}


def _glow_sprite(half, tint=(212, 175, 55), alpha=1.0):
    """软边光斑 sprite（ManimGL true_dot.wgsl 同构）：
    alpha(r) = 0.55·(1-r)^2.6 + 0.9·exp(-r²·6)   ——幂衰减光晕 + 高斯亮核
    相比实心椭圆：无硬边，重叠处自然增亮（配合引擎 bloom 泛光）。"""
    half = max(2, int(half))
    a_q = max(1, min(20, int(alpha * 20)))          # alpha 量化缓存
    key = (half, tint, a_q)
    if key in _SPRITES:
        return _SPRITES[key]
    m = 2 * half + 1
    ax = (np.arange(m) - half) / half
    xx, yy = np.meshgrid(ax, ax)
    r = np.sqrt(xx * xx + yy * yy).clip(0.0, 1.0)
    prof = 0.55 * (1 - r) ** 2.6 + 0.9 * np.exp(-r * r * 6.0)
    a = (prof * a_q / 20.0 * 255).clip(0, 255).astype(np.uint8)
    rgba = np.zeros((m, m, 4), np.uint8)
    rgba[..., 0] = tint[0]
    rgba[..., 1] = tint[1]
    rgba[..., 2] = tint[2]
    rgba[..., 3] = a
    spr = Image.fromarray(rgba, "RGBA")
    _SPRITES[key] = spr
    return spr


def draw_cloud(layer, sx, sy, depth, lum, SS=1, base_size=1.8,
               alpha=1.0, color=(212, 175, 55), hi=(255, 236, 180)):
    """点云发光绘制：每粒子一枚软边光斑 sprite（近大远小、近亮远暗）。
    layer 为 PIL RGBA Image（直接 paste，无硬边）；
    lum 高分位粒子用亮色高光（确定性亮星）。
    拖尾由调用方对 f(t-k·dt) 的投影结果以低 alpha 再调本函数实现。"""
    n = len(sx)
    near = (1.0 - depth) * 0.75 + 0.25             # 近=1 远=0.25
    sz = base_size * (0.6 + near * 0.85) * SS      # 核半径（超采样像素）
    br = near * alpha * (0.40 + 0.75 * lum)
    hi_mask = lum > 0.88
    for i in range(n):
        a = br[i] * (1.25 if hi_mask[i] else 1.0)
        if a < 0.04:
            continue
        spr = _glow_sprite(sz[i] * 2.4, hi if hi_mask[i] else color, min(1.0, a))
        x, y = int(sx[i] * SS), int(sy[i] * SS)
        m = spr.size[0]
        layer.paste(spr, (x - m // 2, y - m // 2), spr)
