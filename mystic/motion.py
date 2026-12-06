# -*- coding: utf-8 -*-
"""motion.py · 统一动效系统（2026-12-06 开源库集成版）。

三个开源体系的曲线公式零依赖移植（公式为公开数学，实现自写，规避 GPL 传染）：
  1. Penner 缓动全表      —— 公式源 easings.net（30 条标准曲线，in/out/inout 全族）
  2. Manim rate_functions —— MIT，非标准节奏（smooth/rush/there_and_back 等）
  3. Remotion spring      —— MIT，物理阻尼谐振子（已移植，保留）

在曲线之上是统一「动效语言」层（风格统一的核心，全片一处配置）：
  stage()   —— 统一入场/退场时序：所有拍共用同一 enter/exit 节奏，消除硬切
  breathe() —— 统一呼吸频率：全片循环动效同一基准频率（style.json motion.breathe_hz）
  drift()   —— 确定性伪噪声漂移（叠加正弦，供粒子/星点有机运动）

用法：配方 layout 可写 {"ease": "ease_out_back"} 按拍选曲线；
      全片默认曲线/频率在 style.json "motion" 节，改风格只改那里。
"""
import json
import math
import os

_DIR = os.path.dirname(os.path.abspath(__file__))


def _load_motion_cfg():
    try:
        with open(os.path.join(_DIR, "style.json"), encoding="utf-8") as f:
            return dict(json.load(f).get("motion", {}))
    except Exception:
        return {}

MOTION = dict({
    "enter_curve": "spring",        # 统一入场曲线（关键词/字幕/主体）
    "exit_curve": "ease_in_quad",   # 统一退场曲线（拍尾淡出，吸入下一拍）
    "exit_dur": 0.25,               # 统一退场时长（秒）
    "breathe_hz": 0.5,              # 统一呼吸基准频率（Hz）
    "stagger": 0.12,                # 统一逐行/逐字错峰间隔（秒）
}, **_load_motion_cfg())

# ---------------------------------------------------------------- Penner 全表
# 公式源：https://easings.net（Robert Penner 缓动方程），p 已 clamp 到 [0,1]。

def linear(p):
    return p

def _cl(p):
    return max(0.0, min(1.0, p))

# --- Sine ---
def ease_in_sine(p):    return 1 - math.cos(_cl(p) * math.pi / 2)
def ease_out_sine(p):   return math.sin(_cl(p) * math.pi / 2)
def ease_in_out_sine(p):return -(math.cos(math.pi * _cl(p)) - 1) / 2

# --- Quad ---
def ease_in_quad(p):    return _cl(p) ** 2
def ease_out_quad(p):   return 1 - (1 - _cl(p)) ** 2
def ease_in_out_quad(p):
    p = _cl(p)
    return 2 * p * p if p < 0.5 else 1 - (-2 * p + 2) ** 2 / 2

# --- Cubic ---
def ease_in_cubic(p):   return _cl(p) ** 3
def ease_out_cubic(p):  return 1 - (1 - _cl(p)) ** 3
def ease_in_out_cubic(p):
    p = _cl(p)
    return 4 * p ** 3 if p < 0.5 else 1 - (-2 * p + 2) ** 3 / 2

# --- Quart ---
def ease_in_quart(p):   return _cl(p) ** 4
def ease_out_quart(p):  return 1 - (1 - _cl(p)) ** 4
def ease_in_out_quart(p):
    p = _cl(p)
    return 8 * p ** 4 if p < 0.5 else 1 - (-2 * p + 2) ** 4 / 2

# --- Quint ---
def ease_in_quint(p):   return _cl(p) ** 5
def ease_out_quint(p):  return 1 - (1 - _cl(p)) ** 5
def ease_in_out_quint(p):
    p = _cl(p)
    return 16 * p ** 5 if p < 0.5 else 1 - (-2 * p + 2) ** 5 / 2

# --- Expo ---
def ease_in_expo(p):
    p = _cl(p)
    return 0 if p == 0 else 2 ** (10 * p - 10)
def ease_out_expo(p):
    p = _cl(p)
    return 1 if p == 1 else 1 - 2 ** (-10 * p)
def ease_in_out_expo(p):
    p = _cl(p)
    if p in (0.0, 1.0):
        return p
    return 2 ** (20 * p - 10) / 2 if p < 0.5 else (2 - 2 ** (-20 * p + 10)) / 2

# --- Circ ---
def ease_in_circ(p):
    p = _cl(p)
    return 1 - math.sqrt(max(0.0, 1 - p * p))
def ease_out_circ(p):
    p = _cl(p)
    x = p - 1
    return math.sqrt(max(0.0, 1 - x * x))
def ease_in_out_circ(p):
    p = _cl(p)
    if p < 0.5:
        return (1 - math.sqrt(1 - 4 * p * p)) / 2
    return (math.sqrt(-((2 * p - 2) ** 2) + 4) + 1) / 2

# --- Back ---
_C1, _C3 = 1.70158, 2.70158
def ease_in_back(p):
    p = _cl(p)
    return _C3 * p ** 3 - _C1 * p ** 2
def ease_out_back(p):
    p = _cl(p)
    return 1 + _C3 * (p - 1) ** 3 + _C1 * (p - 1) ** 2
def ease_in_out_back(p):
    p = _cl(p)
    c2 = _C1 * 1.525
    if p < 0.5:
        return ((2 * p) ** 2 * ((c2 + 1) * 2 * p - c2)) / 2
    return ((2 * p - 2) ** 2 * ((c2 + 1) * (p * 2 - 2) + c2) + 2) / 2

# --- Elastic ---
def ease_in_elastic(p):
    p = _cl(p)
    if p in (0.0, 1.0):
        return p
    return -(2 ** (10 * p - 10)) * math.sin((p * 10 - 10.75) * (2 * math.pi / 3))
def ease_out_elastic(p):
    p = _cl(p)
    if p in (0.0, 1.0):
        return p
    return 2 ** (-10 * p) * math.sin((p * 10 - 0.75) * (2 * math.pi / 3)) + 1
def ease_in_out_elastic(p):
    p = _cl(p)
    if p in (0.0, 1.0):
        return p
    if p < 0.5:
        return -(2 ** (20 * p - 10) * math.sin((20 * p - 11.125) * (2 * math.pi / 9))) / 2
    return (2 ** (-20 * p + 10) * math.sin((20 * p - 11.125) * (2 * math.pi / 9))) / 2 + 1

# --- Bounce ---
def _bounce_out_raw(p):
    n1, d1 = 7.5625, 2.75
    if p < 1 / d1:
        return n1 * p * p
    if p < 2 / d1:
        p -= 1.5 / d1
        return n1 * p * p + 0.75
    if p < 2.5 / d1:
        p -= 2.25 / d1
        return n1 * p * p + 0.9375
    p -= 2.625 / d1
    return n1 * p * p + 0.984375

def ease_out_bounce(p):  return _bounce_out_raw(_cl(p))
def ease_in_bounce(p):   return 1 - _bounce_out_raw(1 - _cl(p))
def ease_in_out_bounce(p):
    p = _cl(p)
    if p < 0.5:
        return (1 - _bounce_out_raw(1 - 2 * p)) / 2
    return (1 + _bounce_out_raw(2 * p - 1)) / 2

# ------------------------------------------------- Manim 非标准节奏（MIT 移植）
def smooth(p):
    """ease_in_out（smoothstep）：首尾慢中间快。"""
    p = _cl(p)
    return p * p * (3 - 2 * p)

def rush_from(p):
    """Manim rush_from：猛然启动后滑行减速。"""
    return 1 - (1 - _cl(p)) ** 2

def rush_into(p):
    """Manim rush_into：缓慢蓄力后冲线。"""
    p = _cl(p)
    return p * p

def there_and_back(p):
    """Manim there_and_back：去而复返（0→1→0）。"""
    p = _cl(p)
    return 1 - abs(2 * p - 1) ** 3

def wobble(p):
    """弹性过冲（旧版手调曲线，与 ease_out_back 同族；保留兼容）。"""
    p = _cl(p)
    return 1 + 2.2 * (p - 1) ** 3 + 1.2 * (p - 1) ** 2

def pulse(p):
    """单峰脉冲（sin 包络）：中点最强、首尾归零。"""
    return math.sin(_cl(p) * math.pi) ** 2

def bounce_out(p):
    """落地反弹（旧名 → Penner ease_out_bounce）。"""
    return ease_out_bounce(p)

# ---------------------------------------------------------------- spring（MIT）
def spring(p, damping=11.0, stiffness=110.0, mass=1.0, duration=0.9):
    """阻尼弹簧（移植 Remotion spring / Reanimated 2）。

    物理谐振子模型：ζ<1 时天然过冲回弹，比手调 wobble 更有"活的"质感。
    p∈[0,1] 归一化进度；duration 把弹簧收敛过程映射到 p 全程。
    """
    if p <= 0:
        return 0.0
    if p >= 1:
        return 1.0
    zeta = damping / (2 * math.sqrt(stiffness * mass))
    omega0 = math.sqrt(stiffness / mass)
    t = p * duration
    if zeta < 1:                                   # 欠阻尼：过冲回弹
        omega1 = omega0 * math.sqrt(1 - zeta * zeta)
        env = math.exp(-zeta * omega0 * t)
        x = -env * (math.cos(omega1 * t) + (zeta * omega0 / omega1) * math.sin(omega1 * t))
        return max(0.0, 1.0 + x)
    return 1.0 - (1.0 + omega0 * t) * math.exp(-omega0 * t)   # 临界/过阻尼

# ---------------------------------------------------------------- 统一动效语言
def stage(local, dur, exit_dur=None):
    """统一拍内时序：返回 (enter, exit, progress)。

    enter —— 入场进度（0→1，spring 曲线）：所有拍共用同一节奏
    exit  —— 退场进度（1→0）：拍尾 exit_dur 秒淡出，吸入下一拍（消除硬切）
    progress —— 拍内主进度（线性），供主体动效全程推进
    """
    exit_dur = MOTION["exit_dur"] if exit_dur is None else exit_dur
    enter = min(1.0, local / 0.45)
    exit_ = max(0.0, min(1.0, (dur - local) / exit_dur))
    return enter, exit_, max(0.0, min(1.0, local / max(1e-6, dur)))

def breathe(t, hz=None, amp=1.0):
    """统一呼吸：全片循环动效同一基准频率（style.json motion.breathe_hz）。

    返回以 1 为中心的调制因子 [1-amp, 1+amp]。hz 是基准频率的倍率
    （深碗 0.6 倍、闪烁 1.8 倍……语义变化允许，基准频率全片统一）。
    """
    hz = MOTION["breathe_hz"] if hz is None else hz
    return 1.0 + amp * math.sin(2 * math.pi * hz * t)

def drift(t, seed=0.0):
    """确定性伪噪声漂移：三个不同频率正弦叠加，输出 [-1,1] 左右的有机晃动。"""
    return (math.sin(t * 1.7 + seed * 12.9) * 0.5
            + math.sin(t * 0.9 + seed * 7.3) * 0.3
            + math.sin(t * 3.1 + seed * 3.7) * 0.2)


RATE_FUNCS = {
    "linear": linear, "smooth": smooth,
    # Penner 全表
    "ease_in_sine": ease_in_sine, "ease_out_sine": ease_out_sine, "ease_in_out_sine": ease_in_out_sine,
    "ease_in_quad": ease_in_quad, "ease_out_quad": ease_out_quad, "ease_in_out_quad": ease_in_out_quad,
    "ease_in_cubic": ease_in_cubic, "ease_out_cubic": ease_out_cubic, "ease_in_out_cubic": ease_in_out_cubic,
    "ease_in_quart": ease_in_quart, "ease_out_quart": ease_out_quart, "ease_in_out_quart": ease_in_out_quart,
    "ease_in_quint": ease_in_quint, "ease_out_quint": ease_out_quint, "ease_in_out_quint": ease_in_out_quint,
    "ease_in_expo": ease_in_expo, "ease_out_expo": ease_out_expo, "ease_in_out_expo": ease_in_out_expo,
    "ease_in_circ": ease_in_circ, "ease_out_circ": ease_out_circ, "ease_in_out_circ": ease_in_out_circ,
    "ease_in_back": ease_in_back, "ease_out_back": ease_out_back, "ease_in_out_back": ease_in_out_back,
    "ease_in_elastic": ease_in_elastic, "ease_out_elastic": ease_out_elastic, "ease_in_out_elastic": ease_in_out_elastic,
    "ease_in_bounce": ease_in_bounce, "ease_out_bounce": ease_out_bounce, "ease_in_out_bounce": ease_in_out_bounce,
    # Manim 非标准 + 兼容旧名
    "rush_from": rush_from, "rush_into": rush_into,
    "there_and_back": there_and_back, "wobble": wobble, "pulse": pulse,
    "bounce_out": ease_out_bounce, "spring": spring,
}

DEFAULT = "ease_out_cubic"  # 与引擎 legacy ease() 行为一致，向后兼容


def get(name, default=None):
    if not name:
        return RATE_FUNCS[default or DEFAULT]
    return RATE_FUNCS.get(name, RATE_FUNCS[default or DEFAULT])
