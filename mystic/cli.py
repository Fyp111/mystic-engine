# -*- coding: utf-8 -*-
"""mystic 流水线 CLI：preview / qc / render / make / beats。

用法：
  python -m mystic preview recipes/xueyun.json --times 1 6 20     # 静帧预览拼图
  python -m mystic qc recipes/xueyun.json                          # 自动质检（lint+蒙太奇+报告）
  python -m mystic render recipes/xueyun.json -o out.mp4 --bgm bgm.m4a
  python -m mystic make   recipes/xueyun.json -o out.mp4 --bgm bgm.m4a   # QC通过才渲染
  python -m mystic beats audio/bgm.m4a --bpm 162                   # 强拍检测 → beat_times

流水线：配方 JSON → [QC门控] → frame(t) 纯函数逐帧 → ffmpeg → MP4（+BGM/旁白）。
渲染全程本地零 Token；改选题只改 JSON，渲染代码一行不动。
"""
import os
import sys
import json
import argparse
import subprocess
import tempfile

from .spec import from_json
from .engine import MysticRenderer, set_canvas
from . import engine
from . import qc as qcmod

SCALE = 4


def _ffmpeg_encode(spec, renderer, path, fps, preset="veryfast"):
    total = spec.duration
    vw, vh = engine.MW * SCALE, engine.MH * SCALE
    tmp = tempfile.mkdtemp(prefix="mystic-")
    raw = os.path.join(tmp, "video.mp4")
    cmd = ["ffmpeg", "-y", "-v", "error",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{vw}x{vh}",
           "-r", str(fps), "-i", "-", "-an",
           "-c:v", "libx264", "-preset", preset, "-pix_fmt", "yuv420p", raw]
    print(f"  渲染 {int(total*fps)} 帧 @ {fps}fps ...", flush=True)
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for i in range(int(total * fps)):
        p.stdin.write(renderer.frame(i / fps).convert("RGB").tobytes())
        if i % (fps * 3) == 0:
            print(f"    {i/fps:.0f}/{total:.0f}s", flush=True)
    p.stdin.close()
    if p.wait() != 0:
        raise RuntimeError("ffmpeg 视频编码失败")
    return tmp, raw


def _try_tts():
    """可选旁白：项目根 tts.py（edge-tts 封装）；找不到则返回 None。"""
    import importlib
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    if root not in sys.path:
        sys.path.insert(0, root)
    try:
        return importlib.import_module("tts").compose
    except Exception:
        return None


def _mux_audio(tmp, raw, spec, bgm=None, voice=False, out=None):
    total = spec.duration
    audio = None
    if bgm:
        audio = os.path.join(tmp, "bgm.wav")
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", bgm, "-t", f"{total:.2f}",
                        "-af", f"afade=t=out:st={max(0, total-1.5):.2f}:d=1.5,volume=0.85",
                        "-ac", "2", "-ar", "44100", audio], check=True, capture_output=True)
        print(f"  BGM 音轨: {total:.0f}s", flush=True)
    elif voice:
        narration = [(b.t + 0.15, "ans", b.caption.replace("\n", " "))
                     for b in spec.beats if b.caption]
        if narration:
            compose = _try_tts()
            if compose is None:
                print("  [WARN] 无可用 TTS 模块，跳过旁白", flush=True)
                return
            audio = os.path.join(tmp, "voice.wav")
            compose(narration, audio, total, tmpdir=tmp)
    if audio:
        final = os.path.join(tmp, "final.mp4")
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", raw, "-i", audio,
                        "-c:v", "copy", "-c:a", "aac", "-shortest", final],
                       check=True, capture_output=True)
        raw = final
    os.replace(raw, out)
    print(f"  成片: {out}", flush=True)


def cmd_render(args):
    mode = "portrait" if args.portrait else "landscape"
    w, h = set_canvas(mode)
    print(f"  画布: {mode} {w}x{h} → {w*SCALE}x{h*SCALE}", flush=True)
    spec = from_json(json.load(open(args.recipe)))
    renderer = MysticRenderer(spec)
    print(f"  recipe: {spec.title} | {len(spec.beats)} beats | {spec.duration}s", flush=True)
    tmp, raw = _ffmpeg_encode(spec, renderer, args.out, args.fps)
    _mux_audio(tmp, raw, spec, bgm=args.bgm, voice=args.voice, out=args.out)


def cmd_qc(args):
    report = qcmod.run_qc(args.recipe, portrait=not args.landscape,
                          montage_path=args.montage, report_path=args.report)
    print(f"  QC: {report['recipe']} | {report['beats']} beats | {report['duration']}s")
    for e in report["errors"]:
        print(f"  [ERROR] {e}")
    for w in report["warnings"]:
        print(f"  [WARN]  {w}")
    if report["montage"]:
        print(f"  蒙太奇: {report['montage']}")
    print(f"  结论: {'✅ 通过' if report['passed'] else '❌ 未通过'}")
    if not report["passed"]:
        sys.exit(1)


def cmd_make(args):
    """QC 门控渲染：质检不过不出片。"""
    report = qcmod.run_qc(args.recipe, portrait=args.portrait)
    print(f"  QC: {len(report['warnings'])} warnings / {len(report['errors'])} errors")
    if not report["passed"]:
        for e in report["errors"]:
            print(f"  [ERROR] {e}")
        sys.exit(1)
    if not args.skip_montage and report["montage"]:
        print(f"  蒙太奇: {report['montage']}")
    ns = argparse.Namespace(recipe=args.recipe, out=args.out, bgm=args.bgm,
                            voice=args.voice, portrait=args.portrait, fps=args.fps)
    cmd_render(ns)


def cmd_preview(args):
    mode = "portrait" if args.portrait else "landscape"
    set_canvas(mode)
    spec = from_json(json.load(open(args.recipe)))
    renderer = MysticRenderer(spec)
    from PIL import Image
    PW, PH = (360, 640) if engine.MH > engine.MW else (640, 360)
    ims = [renderer.frame(t).convert("RGB").resize((PW, PH)) for t in args.times]
    canvas = Image.new("RGB", (PW * 2, PH * ((len(ims) + 1) // 2)), (10, 10, 20))
    for i, im in enumerate(ims):
        canvas.paste(im, ((i % 2) * PW, (i // 2) * PH))
    path = args.out or "preview.png"
    canvas.save(path)
    print(f"  预览拼图: {path}")


def cmd_beats(args):
    """BGM 强拍检测（scipy 谱通量 find_peaks），输出 JSON 片段可粘进配方。"""
    import numpy as np
    from scipy.io import wavfile
    from scipy.signal import find_peaks
    wav = os.path.join(tempfile.mkdtemp(prefix="mystic-beats-"), "a.wav")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", args.audio, "-ac", "1",
                    "-ar", "44100", "-t", str(args.seconds), wav],
                   check=True, capture_output=True)
    sr, y = wavfile.read(wav)
    y = y.astype(float) / (np.abs(y).max() or 1)
    hop, win = 512, 1024
    n = (len(y) - win) // hop
    frames = np.array([y[i * hop:i * hop + win] for i in range(n)])
    spec_mag = np.abs(np.fft.rfft(frames * np.hanning(win), axis=1))
    flux = np.diff(spec_mag, axis=1).sum(axis=1)
    flux = np.maximum(flux, 0)
    if args.bpm:
        max_dist = int(60.0 / args.bpm * sr / hop)  # 一拍内只取一个峰
    else:
        max_dist = 512
    peaks, _ = find_peaks(flux, height=args.height, distance=max_dist)
    times = [round(float(p) * hop / sr, 2) for p in peaks]
    print(json.dumps({"bpm": args.bpm, "count": len(times), "beat_times": times},
                     ensure_ascii=False))
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(times, f)


def main():
    ap = argparse.ArgumentParser(prog="mystic", description="玄幻概念图解视频引擎（零 Token）")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("preview", help="指定时刻静帧预览拼图")
    p.add_argument("recipe")
    p.add_argument("--times", nargs="+", type=float, default=[1, 5, 10])
    p.add_argument("--out")
    p.add_argument("--portrait", action="store_true")
    p.set_defaults(fn=cmd_preview)

    p = sub.add_parser("qc", help="自动质检：lint + 蒙太奇 + 报告")
    p.add_argument("recipe")
    p.add_argument("--montage")
    p.add_argument("--report")
    p.add_argument("--landscape", action="store_true")
    p.set_defaults(fn=cmd_qc)

    p = sub.add_parser("render", help="渲染 MP4（--bgm 卡点 / --voice 旁白）")
    p.add_argument("recipe")
    p.add_argument("-o", "--out", required=True)
    p.add_argument("--bgm")
    p.add_argument("--voice", action="store_true")
    p.add_argument("--portrait", action="store_true")
    p.add_argument("--fps", type=int, default=30)
    p.set_defaults(fn=cmd_render)

    p = sub.add_parser("make", help="QC 门控渲染：质检通过才出片")
    p.add_argument("recipe")
    p.add_argument("-o", "--out", required=True)
    p.add_argument("--bgm")
    p.add_argument("--voice", action="store_true")
    p.add_argument("--portrait", action="store_true")
    p.add_argument("--fps", type=int, default=30)
    p.add_argument("--skip-montage", action="store_true")
    p.set_defaults(fn=cmd_make)

    p = sub.add_parser("beats", help="BGM 强拍检测 → beat_times")
    p.add_argument("audio")
    p.add_argument("--bpm", type=float)
    p.add_argument("--height", type=float, default=0.28)
    p.add_argument("--seconds", type=float, default=80)
    p.add_argument("--out")
    p.set_defaults(fn=cmd_beats)

    args = ap.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
