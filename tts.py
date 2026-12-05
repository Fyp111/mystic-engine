# -*- coding: utf-8 -*-
"""TTS：优先 edge-tts 真人级语音（免费、需联网），失败回退 macOS say（离线零 Token）。

角色音色：
  阿问（柴犬·好奇急脾气）= zh-CN-YunxiaNeural（少年音·活泼可爱）
  阿答（橘猫·靠谱主讲）  = zh-CN-XiaoxiaoNeural（女声·温暖清晰）

每句先转 mp3 → 转 wav，再按 beat.t0 排到音轨时间轴，ffmpeg 混音。
可用环境变量 PIXEL_DUO_TTS=say 强制走离线 say，=edge 强制 edge。
"""
import os
import subprocess
import tempfile
import wave
import asyncio

EDGE_VOICE = {"ask": "zh-CN-YunxiaNeural", "ans": "zh-CN-XiaoxiaoNeural"}
EDGE_RATE = {"ask": "+12%", "ans": "+0%"}
SAY_VOICE = {"ask": "Meijia", "ans": "Tingting"}
SAY_RATE = {"ask": 190, "ans": 168}

_HAS_EDGE = False
try:
    import edge_tts as _et
    _HAS_EDGE = True
except ImportError:
    pass


def backend():
    mode = os.environ.get("PIXEL_DUO_TTS", "auto").lower()
    if mode == "say":
        return "say"
    if mode == "edge":
        return "edge"
    return "edge" if _HAS_EDGE else "say"


def _edge_synth(text, who, out_mp3):
    voice = EDGE_VOICE.get(who, EDGE_VOICE["ans"])
    rate = EDGE_RATE.get(who, "+0%")
    try:
        asyncio.run(_et.Communicate(text=text, voice=voice, rate=rate).save(out_mp3))
    except TypeError:
        asyncio.run(_et.Communicate(text=text, voice=voice).save(out_mp3))


def _say(text, who, out_aiff):
    cmd = ["say", "-v", SAY_VOICE.get(who, "Tingting"),
           "-r", str(SAY_RATE.get(who, 170)), "-o", out_aiff,
           text.replace('"', '\\"')]
    r = subprocess.run(cmd, capture_output=True, timeout=60)
    if r.returncode != 0:
        raise RuntimeError(f"say 失败: {r.stderr.decode(errors='ignore')[:120]}")


def _to_wav(src, wav):
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", src,
                    "-ar", "44100", "-ac", "1", wav], check=True,
                   capture_output=True, timeout=60)


def _wav_ok(path):
    try:
        with wave.open(path, "rb") as w:
            return w.getnframes() > 100
    except Exception:
        return False


def compose(beats, out_wav, total, tmpdir=None):
    """把每句台词合成到一条 total 秒的音轨。beats: [(t0,who,text),...]"""
    own = tmpdir is None
    td = tempfile.mkdtemp(prefix="pixel-duo-tts-") if own else tmpdir
    mode = backend()
    print(f"  TTS 引擎: {mode}" + ("（edge-tts 真人语音）" if mode == "edge" else "（say 离线兜底）"), flush=True)
    segs = []
    for i, (t0, who, text) in enumerate(beats):
        if not text.strip():
            continue
        wav = os.path.join(td, f"s{i:03d}.wav")
        try:
            if mode == "edge":
                raw = os.path.join(td, f"s{i:03d}.mp3")
                _edge_synth(text, who, raw)
                if os.path.getsize(raw) < 1500:
                    continue
                _to_wav(raw, wav)
            else:
                raw = os.path.join(td, f"s{i:03d}.aiff")
                _say(text, who, raw)
                if os.path.getsize(raw) < 2000:
                    continue
                _to_wav(raw, wav)
            if _wav_ok(wav):
                segs.append((t0, wav))
        except Exception as e:
            if mode == "edge":  # 该句 edge 失败 → say 兜底
                try:
                    aiff = os.path.join(td, f"s{i:03d}_fb.aiff")
                    _say(text, who, aiff)
                    _to_wav(aiff, wav)
                    if _wav_ok(wav):
                        segs.append((t0, wav))
                        continue
                except Exception:
                    pass
            print(f"  [tts跳过] {i}: {str(e)[:60]}", flush=True)
    if not segs:
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
                        "-i", "anullsrc=r=44100:cl=mono", "-t", f"{total:.2f}",
                        out_wav], check=True, capture_output=True)
        return out_wav
    inputs, filters = [], []
    for i, (t0, wav) in enumerate(segs):
        inputs += ["-i", wav]
        delay = int(t0 * 1000)
        filters.append(f"[{i}:a]adelay={delay}|{delay}[d{i}]")
    mix = "".join(f"[d{i}]" for i in range(len(segs)))
    filters.append(f"{mix}amix=inputs={len(segs)}:duration=longest:normalize=0,"
                   f"atrim=0:{total:.2f}[out]")
    cmd = ["ffmpeg", "-y", "-v", "error"] + inputs + [
        "-filter_complex", ";".join(filters), "-map", "[out]",
        "-ar", "44100", "-ac", "1", out_wav]
    subprocess.run(cmd, check=True, capture_output=True, timeout=180)
    return out_wav
