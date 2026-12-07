# -*- coding: utf-8 -*-
"""effects3d.py · 三维粒子动效引擎（numpy 点云 + 透视投影 + PIL 渲染）。

科技感动效母题（用户 2026-12-06 反馈：线条线稿动效差，要三维/球体/星空）：
  fibonacci_sphere  —— 星核球体点云（斐波那契均匀球面，Three.js Points 同款构造）
  spiral_galaxy     —— 对数螺旋星系盘（差速旋转 + 高斯盘厚）
  blackhole_disk    —— 黑洞吸积盘（开普勒角速度 ω∝r^-1.5，粒子坠入视界后重生）
  starfield         —— 星空底纹（确定性星点 + 缓漂 + 闪烁）

选型说明：Three.js/Matplotlib 这类三方渲染器要么依赖窗口环境、要么风格不符；
本管线是纯逐帧渲染，故采用与 Three.js Points 同构的 numpy 向量化点云 +
透视投影 + 引擎既有 bloom 泛光后期——零新依赖、确定性、可 QC。

几何与投影在本模块，绘制由 engine 调 draw_cloud（颜色/辉光语言归引擎统一）。
"""
import math

import numpy as np


# ---------------------------------------------------------------- 点云构造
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


def ring_cloud(n=300, r=1.0, thickness=0.06, tilt_spread=0.10, seed=2):
    """倾斜星环点云：主环带 + 高斯厚度（土星环式）。"""
    rng = np.random.default_rng(seed)
    th = rng.random(n) * 2 * math.pi
    rr = r * (1 + rng.normal(0, thickness, n))
    x = rr * np.cos(th)
    z = rr * np.sin(th)
    y = rng.normal(0, tilt_spread * r, n)
    pts = np.stack([x, y, z], axis=1)
    lum = rng.random(n)
    return pts, lum


def spiral_galaxy(n=560, arms=2, rmax=1.0, seed=3):
    """对数螺旋星系盘：2~3 臂缠绕 + 盘厚高斯，返回点云与半径（差速旋转用）。"""
    rng = np.random.default_rng(seed)
    t = rng.random(n) ** 0.65                      # 内密外疏
    r = t * rmax
    arm = rng.integers(0, arms, n)
    theta0 = arm * (2 * math.pi / arms)
    wind = 2.6                                     # 缠绕圈数
    theta = theta0 + t * wind * 2 * math.pi + rng.normal(0, 0.18, n)
    x = r * np.cos(theta)
    z = r * np.sin(theta)
    y = rng.normal(0, 0.05 * rmax, n)              # 盘厚
    pts = np.stack([x, y, z], axis=1)
    lum = 0.35 + 0.65 * (1 - t)                    # 核区更亮
    return pts, lum, r


def blackhole_disk(n=520, rmax=1.0, seed=4):
    """黑洞吸积盘：粒子半径/初相位/开普勒角速度（内快外慢）。"""
    rng = np.random.default_rng(seed)
    t = rng.random(n)
    r = (0.28 + 0.72 * t ** 0.8) * rmax
    th0 = rng.random(n) * 2 * math.pi
    w = 1.0 / np.maximum(r, 0.05) ** 1.5           # ω ∝ r^-1.5
    return r, th0, w


def orbital_rings(n=400, r=1.0, seed=5):
    """双环交叉轨道粒子（浑天仪升级形态）：两个不同平面（X 交叉，非嵌套）的
    同心环带。返回 (pts, lum, ring_id) 逐环独立旋转。
    关键：环 2 额外绕 Y 预旋 1.05rad，投影呈 X 交叉（原子轨道感），
    避免同轴嵌套叠成同心圆。"""
    rng = np.random.default_rng(seed)
    n1, n2 = int(n * 0.58), n - int(n * 0.58)
    th1 = rng.random(n1) * 2 * math.pi
    th2 = rng.random(n2) * 2 * math.pi
    r1 = r * (1 + rng.normal(0, 0.028, n1))
    r2 = r * 0.64 * (1 + rng.normal(0, 0.038, n2))
    ring1 = np.stack([r1 * np.cos(th1), rng.normal(0, 0.022 * r, n1), r1 * np.sin(th1)], axis=1)
    ring2 = np.stack([r2 * np.cos(th2), r2 * np.sin(th2) * 0.30, r2 * np.sin(th2)], axis=1)
    c2, s2 = math.cos(1.05), math.sin(1.05)
    x2, z2 = ring2[:, 0].copy(), ring2[:, 2].copy()
    ring2[:, 0] = x2 * c2 - z2 * s2
    ring2[:, 2] = x2 * s2 + z2 * c2
    pts = np.concatenate([ring1, ring2])
    lum = rng.random(n)
    rid = np.concatenate([np.zeros(n1), np.ones(n2)])
    return pts, lum, rid


def stream_band(n=420, r=1.0, seed=6):
    """粒子流束（导流/涟漪升级形态）：粒子沿多条同心椭圆带分布，
    相位随半径递进（差速），入场时由内向外涌出。返回 (pts, lum, phase)。"""
    rng = np.random.default_rng(seed)
    rr = rng.random(n) ** 0.6 * r
    th = rng.random(n) * 2 * math.pi
    x = rr * np.cos(th)
    z = rr * np.sin(th)
    y = rng.normal(0, 0.06 * r, n)
    pts = np.stack([x, y, z], axis=1)
    lum = 0.4 + 0.6 * (1 - rr / r)
    return pts, lum, rr / r


def bridge_pair(n=300, gap=1.0, r=0.34, seed=7):
    """双核 + 能量桥粒子（硬抢/对流升级形态）：两团星核粒子云 + 中间桥带粒子，
    桥带粒子密度两端高中间低（能量转移意象）。
    返回 (left, left_lum, right, right_lum, bridge, bridge_lum)。"""
    rng = np.random.default_rng(seed)
    n_core = n // 3
    left, ll = fibonacci_sphere(n_core, r=r, seed=seed)
    right, rl = fibonacci_sphere(n_core, r=r, seed=seed + 1)
    left[:, 0] -= gap
    right[:, 0] += gap
    nb = n - 2 * n_core
    t = rng.random(nb)
    bx = (t * 2 - 1) * gap
    density_weight = 1 - 0.6 * np.sin(t * math.pi)          # 两端密中间疏
    by = rng.normal(0, 0.07, nb) * density_weight
    bz = rng.normal(0, 0.07, nb) * density_weight
    bridge = np.stack([bx, by, bz], axis=1)
    bl = rng.random(nb) * 0.7 + 0.2
    return left, ll, right, rl, bridge, bl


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


def draw_cloud(d, sx, sy, depth, lum, SS=1, base_size=1.6,
               color=(212, 175, 55), hi=(255, 232, 168), alpha=1.0):
    """点云绘制：每粒子双层（大而淡的光晕 + 小而亮的核）——科技感辉光点；
    近大远小、近亮远暗，lum 高分位粒子用亮色（星点高光）。"""
    n = len(sx)
    near = (1.0 - depth) * 0.75 + 0.25             # 近=1 远=0.25
    a = (near * 225 * alpha).astype(int).clip(0, 255)
    sz = np.maximum(1, (base_size * (0.6 + near * 0.85))).astype(int)
    hi_mask = lum > 0.88                           # 确定性亮星
    for i in range(n):
        if a[i] <= 8:
            continue
        col = hi if hi_mask[i] else color
        al = int(min(255, a[i] * (1.25 if hi_mask[i] else 1.0)))
        x, y = int(sx[i] * SS), int(sy[i] * SS)
        s = int(sz[i] * SS)
        h = int(s * 2.6)                            # 外圈光晕
        d.ellipse((x - h, y - h, x + h, y + h), fill=col + (max(4, al // 6),))
        d.ellipse((x - s, y - s, x + s, y + s), fill=col + (al,))
