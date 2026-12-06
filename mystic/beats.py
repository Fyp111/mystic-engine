# -*- coding: utf-8 -*-
"""beats.py · BGM 卡点检测（scipy/numpy，无 librosa 依赖）。

谱通量（正差分求和）→ find_peaks 找强拍 → 自相关估 BPM。
被两条命令共用：
  mystic beats audio/bgm.m4a --bpm 162        # 只打印/导出 beat_times
  mystic sync  recipes/x.json --bgm a.m4a     # 切点吸附强拍 + 回写配方

算法与 audio-beat-storyboard 工作流一致：FFT 幅度谱的帧间正差分作为
onset envelope，高斯平滑后 find_peaks（height/distance/prominence）。
"""
import os
import subprocess
import tempfile

import numpy as np
from scipy.io import wavfile
from scipy.signal import find_peaks


def _decode_wav(audio, seconds=None, sr=44100):
    """ffmpeg 解码为单声道 wav，返回 (sr, y[-1..1])。"""
    tmp = tempfile.mkdtemp(prefix="mystic-beats-")
    wav = os.path.join(tmp, "a.wav")
    cmd = ["ffmpeg", "-y", "-v", "error", "-i", audio, "-ac", "1", "-ar", str(sr)]
    if seconds:
        cmd += ["-t", str(seconds)]
    cmd.append(wav)
    subprocess.run(cmd, check=True, capture_output=True)
    _, y = wavfile.read(wav)
    y = y.astype(float) / (np.abs(y).max() or 1)
    return sr, y


def onset_envelope(y, sr, hop=512, win=1024, smooth_sigma=1.5):
    """谱通量 onset envelope：每 hop 采样一个点的能量增长曲线。"""
    n = (len(y) - win) // hop
    if n < 8:
        raise ValueError("音频太短，无法检测节拍")
    frames = np.array([y[i * hop:i * hop + win] for i in range(n)])
    spec = np.abs(np.fft.rfft(frames * np.hanning(win), axis=1))
    # 谱通量：先取正差分（能量增长）再求和。
    # 注意顺序不能反——若先 sum 再 maximum，沿轴求和会望远镜抵消成
    # (末频点-首频点)，恒近零（这是旧 cmd_beats 检测不到拍子的根因）。
    flux = np.maximum(np.diff(spec, axis=1), 0).sum(axis=1)
    # 高斯平滑（σ≈1.5 帧 ≈ 17ms），抑制抖动毛刺
    radius = int(3 * smooth_sigma)
    xs = np.arange(-radius, radius + 1)
    kernel = np.exp(-xs ** 2 / (2 * smooth_sigma ** 2))
    kernel /= kernel.sum()
    return np.convolve(flux, kernel, mode="same")


def estimate_bpm(flux, sr, hop, lo=60, hi=180):
    """自相关估 BPM，限制在 [lo, hi]；同时对 2 倍/一半 BPM 做校验避免倍频错。"""
    fps = sr / hop
    f = flux - flux.mean()
    if f.std() < 1e-9:
        return 0.0
    ac = np.correlate(f, f, "full")[len(f) - 1:]
    ac /= ac[0] or 1
    lo_lag, hi_lag = int(fps * 60 / hi), max(int(fps * 60 / lo), 4)
    lo_lag = max(1, min(lo_lag, hi_lag - 1))
    seg = ac[lo_lag:hi_lag]
    if not len(seg):
        return 0.0
    lag = lo_lag + int(np.argmax(seg))
    bpm = 60.0 * fps / lag
    # 倍频校验：2x 与 0.5x 的自相关若更强则修正
    for mult in (2.0, 0.5):
        b2 = bpm * mult
        if lo <= b2 <= hi:
            lag2 = int(round(fps * 60 / b2))
            if lo_lag <= lag2 < hi_lag and ac[lag2] > ac[lag] * 1.1:
                bpm = b2
    return round(bpm, 1)


def detect(audio, bpm=None, height=0.28, seconds=None,
           hop=512, win=1024, min_gap=0.15):
    """检测强拍。返回 (beat_times, bpm)。

    bpm 传入时用 60/bpm 限制峰间距（一拍一峰）；否则先自相关估计。
    seconds 截取时长（None=整段）。min_gap 为峰最小间隔（秒）。
    """
    sr, y = _decode_wav(audio, seconds=seconds)
    flux = onset_envelope(y, sr, hop=hop, win=win)
    if not bpm:
        bpm = estimate_bpm(flux, sr, hop)
    max_dist = max(1, int(60.0 / bpm * sr / hop)) if bpm else int(0.4 * sr / hop)
    peaks, _ = find_peaks(flux, height=height, distance=max_dist)
    times = [round(float(p) * hop / sr, 2) for p in peaks]
    # 兜底：峰太密时按 min_gap 贪心抽稀
    thinned = []
    for t in times:
        if not thinned or t - thinned[-1] >= min_gap:
            thinned.append(t)
    return thinned, float(bpm or 0.0)


def snap_to_beats(times, beats, tol=1.2, min_dur=2.5, total=None):
    """把镜头切点吸附到最近强拍。

    times: 配方 beats[].t 列表（升序，times[0]=0 保持不动）
    beats: 强拍时间列表
    tol:   最大吸附距离（秒）
    min_dur: 吸附后镜头最短时长
    total: 全片时长（末镜 dur = total - 末镜 t）

    返回 (新 t 列表, [(旧, 新, 偏移), ...])。吸附不合法的切点保持原值。
    """
    if not beats:
        return list(times), []
    new = [0.0] + [t for t in times[1:]]
    moves = []
    for i in range(1, len(times)):
        t0 = times[i]
        cand = min(beats, key=lambda b: abs(b - t0))
        if abs(cand - t0) > tol:
            continue
        prev, nxt = new[i - 1], (new[i + 1] if i + 1 < len(times) else total)
        dur = (nxt - cand) if nxt is not None else None
        if dur is not None and dur < min_dur:
            continue
        if abs(cand - t0) < 0.01:
            new[i] = round(t0, 2)
            continue
        new[i] = round(float(cand), 2)
        moves.append((t0, new[i], new[i] - t0))
    return new, moves
