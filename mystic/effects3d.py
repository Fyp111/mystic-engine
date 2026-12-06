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
