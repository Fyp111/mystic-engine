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
import shutil
import subprocess
import tempfile

from .spec import from_json
from .engine import MysticRenderer, set_canvas, SCALE
from . import engine
from . import qc as qcmod
from . import beats as beatsmod
from . import golden as goldenmod


_W = {}   # 渲染 worker 进程的共享状态（每进程一份 renderer + 缓存）


def _auto_jobs():
    """自动并行度：优先用性能核数（实测 4P+4E 的机器上 8 worker 反而比 4 慢 20%，
    能效核渲染太慢 + 缓存复制翻倍），无性能核信息则用 逻辑核-1，上限 8。"""
    try:
        out = subprocess.run(["sysctl", "-n", "hw.perflevel0.physicalcpu"],
                             capture_output=True, text=True, timeout=3)
        n = int(out.stdout.strip())
        if n > 0:
            return min(n, 8)
    except Exception:
        pass
    return min((os.cpu_count() or 4) - 1, 8)


def _worker_init(spec_dict, canvas_mode):
    """渲染 worker 初始化：子进程各自 set_canvas + 建渲染器（进程隔离，无共享可变状态）。"""
    engine.set_canvas(canvas_mode)
    _W["renderer"] = MysticRenderer(from_json(spec_dict))


def _worker_frame(args):
    """渲染第 i 帧 → RGB 字节。frame(t) 是纯函数（随机源全部 beat.seed 播种），
    与串行渲染逐字节一致，imap 保序拼装即可。"""
    i, fps = args
    return _W["renderer"].frame(i / fps).tobytes()


def _ffmpeg_encode(spec, renderer, path, fps, preset="medium", crf=17, jobs=0):
    total = spec.duration
    vw, vh = engine.MW * SCALE, engine.MH * SCALE
    tmp = tempfile.mkdtemp(prefix="mystic-")
    n_frames = int(total * fps)
    try:
        raw = os.path.join(tmp, "video.mp4")
        cmd = ["ffmpeg", "-y", "-v", "error",
               "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{vw}x{vh}",
               "-r", str(fps), "-i", "-", "-an",
               "-c:v", "libx264", "-preset", preset, "-crf", str(crf),
               "-pix_fmt", "yuv420p", raw]
        print(f"  渲染 {n_frames} 帧 @ {fps}fps ...", flush=True)
        p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        try:
            if jobs is None:
                jobs = _auto_jobs()
            if jobs > 1 and n_frames >= 90:
                # 并行渲染：frame(t) 纯函数且逐字节确定 → 进程池渲染、主进程按序喂 ffmpeg。
                # 生产者线程 + 有界队列做流水线：渲染第 N+1 块时 ffmpeg 在消化第 N 块，
                # 否则"渲块→写块"串行震荡，编码期 worker 全闲置（实测浪费 ~30% 时间）。
                import multiprocessing as mp
                import threading
                import queue as _queue
                chunk = max(8, jobs * 4)
                spec_dict = {"title": spec.title, "header": spec.header,
                             "duration": spec.duration, "bpm": spec.bpm,
                             "beat_times": spec.beat_times, "hud_label": spec.hud_label,
                             "beats": [{"t": b.t, "dur": b.dur, "kind": b.kind, "text": b.text,
                                        "color": b.color, "caption": b.caption, "mode": b.mode,
                                        "seed": b.seed, "layout": b.layout} for b in spec.beats]}
                ctx = mp.get_context("spawn")
                blocks = _queue.Queue(maxsize=2)      # 上限 2 块 × chunk×6MB，防内存积压

                def _produce():
                    try:
                        with ctx.Pool(jobs, initializer=_worker_init,
                                      initargs=(spec_dict, ("portrait" if engine.MH > engine.MW
                                                            else "landscape"))) as pool:
                            for start in range(0, n_frames, chunk):
                                blocks.put(pool.map(_worker_frame,
                                                    [(i, fps) for i in range(start, min(start + chunk, n_frames))]))
                    finally:
                        blocks.put(None)

                th = threading.Thread(target=_produce, daemon=True)
                th.start()
                done = 0
                while True:
                    block = blocks.get()
                    if block is None:
                        break
                    for data in block:
                        p.stdin.write(data)
                    done += len(block)
                    print(f"    {done / fps:5.1f}/{total:.0f}s", flush=True)
                th.join()
            else:
                for i in range(n_frames):
                    p.stdin.write(renderer.frame(i / fps).tobytes())
                    if i % (fps * 3) == 0:
                        print(f"    {i / fps:5.1f}/{total:.0f}s", flush=True)
        finally:
            p.stdin.close()
        if p.wait() != 0:
            raise RuntimeError("ffmpeg 视频编码失败")
        return tmp, raw
    except Exception:
        shutil.rmtree(tmp, ignore_errors=True)   # 失败时清掉临时目录
        raise


def _try_tts():
    """可选旁白：项目根 tts.py（edge-tts 封装）；找不到则返回 None。"""
    import importlib
    # cli.py 在 <项目根>/mystic/ 下，两层 dirname 即项目根（多一层会永远找不到 tts.py）
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if root not in sys.path:
        sys.path.insert(0, root)
    try:
        mod = importlib.import_module("tts")
        if not os.path.isfile(os.path.join(root, "tts.py")):
            return None  # 只认项目根的 tts.py，避免误 import 同名第三方包
        return mod.compose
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
    with open(args.recipe, encoding="utf-8") as f:
        spec = from_json(json.load(f))
    renderer = MysticRenderer(spec)
    print(f"  recipe: {spec.title} | {len(spec.beats)} beats | {spec.duration}s", flush=True)
    tmp, raw = _ffmpeg_encode(spec, renderer, args.out, args.fps, jobs=getattr(args, "jobs", 0))
    _mux_audio(tmp, raw, spec, bgm=args.bgm, voice=args.voice, out=args.out)


def cmd_qc(args):
    """单配方或整目录质检。目录模式批量 lint 所有 *.json（跳过 *_qc 产物），
    只渲染代表性静帧，避免每日体检一次生成几十张蒙太奇。"""
    path = args.recipe
    if os.path.isdir(path):
        recipes = sorted(
            os.path.join(path, f) for f in os.listdir(path)
            if f.endswith(".json") and not f.endswith(".spec.json")
        )
        if not recipes:
            print(f"  目录内无配方 JSON: {path}")
            sys.exit(1)
        print(f"  批量 QC: {len(recipes)} 份配方 | {path}")
        failures = []
        for r in recipes:
            report = qcmod.run_qc(r, portrait=not args.landscape,
                                  skip_montage=True)
            tag = "OK" if report["passed"] else "FAIL"
            print(f"  [{tag}] {os.path.basename(r)} | {report['beats']} beats "
                  f"| {len(report['errors'])} errors / {len(report['warnings'])} warnings")
            for e in report["errors"]:
                print(f"      [ERROR] {e}")
            if not report["passed"]:
                failures.append(os.path.basename(r))
        print(f"  批量结论: {len(recipes) - len(failures)}/{len(recipes)} 通过")
        if failures:
            print(f"  未通过: {', '.join(failures)}")
            sys.exit(1)
        return
    report = qcmod.run_qc(path, portrait=not args.landscape,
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
    # 内容审核门控（合规红线/叙事结构/统一美观）：FAIL 阻断出片
    import subprocess as _sp
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    r2 = _sp.run([sys.executable, os.path.join(root, "tools", "content_qc.py"),
                  "--recipe", args.recipe], capture_output=True, text=True)
    print(r2.stdout.strip())
    if r2.returncode != 0:
        print("  内容审核未过，阻断出片（修完 FAIL 项再试）")
        sys.exit(1)
    ns = argparse.Namespace(recipe=args.recipe, out=args.out, bgm=args.bgm,
                            voice=args.voice, portrait=args.portrait, fps=args.fps,
                            jobs=getattr(args, "jobs", 0))
    cmd_render(ns)
    # 可选：出片后黄金帧回归检查（防引擎改动破坏既有视觉）
    if getattr(args, "golden", False):
        rep = goldenmod.run_golden(args.recipe, portrait=args.portrait)
        print(f"  黄金帧: {rep['mode']} | "
              f"{'✅ 无回归' if rep['passed'] else '❌ ' + str(rep.get('regressions')) + ' 帧回归（--update 建基线）'}")


def cmd_preview(args):
    mode = "portrait" if args.portrait else "landscape"
    set_canvas(mode)
    with open(args.recipe, encoding="utf-8") as f:
        spec = from_json(json.load(f))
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
    """BGM 强拍检测（谱通量 find_peaks + BPM 自相关），输出 JSON 可粘进配方。"""
    times, bpm = beatsmod.detect(args.audio, bpm=args.bpm, height=args.height,
                                 seconds=args.seconds)
    print(json.dumps({"bpm": bpm, "count": len(times), "beat_times": times},
                     ensure_ascii=False))
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(times, f)


def cmd_sync(args):
    """音乐卡点同步：强拍检测 → 镜头切点吸附 → beat_times/bpm 回写配方。"""
    with open(args.recipe, encoding="utf-8") as f:
        data = json.load(f)
    beats_json = data["beats"]
    beats_json.sort(key=lambda b: b["t"])
    total = float(data.get("duration") or max(
        b["t"] + b["dur"] for b in beats_json))
    print(f"  检测强拍: {args.bgm} (≤{total:.0f}s) ...", flush=True)
    times, bpm = beatsmod.detect(args.bgm, bpm=args.bpm or data.get("bpm") or None,
                                 height=args.height, seconds=total)
    print(f"  BPM: {bpm:.0f} | 强拍 {len(times)} 个", flush=True)
    ts = [float(b["t"]) for b in beats_json]
    new_ts, moves = beatsmod.snap_to_beats(
        ts, times, tol=args.tol, min_dur=args.min_dur, total=total)
    for old, new, off in moves:
        print(f"    切点 {old:6.2f}s → {new:6.2f}s ({off:+.2f}s)", flush=True)
    kept = sum(1 for i in range(1, len(ts)) if abs(ts[i] - new_ts[i]) < 0.01)
    print(f"  吸附 {len(moves)}/{len(ts) - 1} 个切点（{kept} 个原本就在拍上）", flush=True)
    # 回写：t 吸附，dur 重算保持无缝覆盖
    for i, b in enumerate(beats_json):
        b["t"] = round(new_ts[i], 2)
        nxt = new_ts[i + 1] if i + 1 < len(new_ts) else total
        b["dur"] = round(max(0.5, nxt - new_ts[i]), 2)
    data["bpm"] = bpm
    data["beat_times"] = times
    if not args.bgm_only:
        out = args.out or args.recipe
        with open(out, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        print(f"  配方已回写: {out}", flush=True)


def cmd_story(args):
    """一键出片：策划表 → 配对校验 → 语义配方 → QC门控渲染 → 黄金帧回归。"""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if root not in sys.path:
        sys.path.insert(0, root)
    from tools import plan_chapter as pc
    from tools import build_recipe as br
    from .style import STYLE
    from . import golden as goldenmod

    # 1. 定位策划表：传章号则用 data/daoist/plan_chN.json；无则先跑策划器生成初稿
    if str(args.plan).isdigit():
        no = int(args.plan)
        plan_path = os.path.join(root, "data", "daoist", f"plan_ch{no}.json")
        if not os.path.exists(plan_path):
            print(f"  无策划表 {plan_path}，先用策划器生成自动对齐初稿（须复核）...")
            pc.plan(no)
    else:
        plan_path = args.plan
        no = int(json.load(open(plan_path, encoding="utf-8"))["chapter"])

    # 2. 配对强制校验：每句原文/释义逐字出自数据（防夹带私货）
    plan_doc = json.load(open(plan_path, encoding="utf-8"))
    data = json.load(open(os.path.join(root, "data", "daoist", "daodejing.json"), encoding="utf-8"))
    ch = next(c for c in data["chapters"] if c.get("no") == no)
    errs = pc.verify_pairs(ch, [(b["original"], b["gloss"]) for b in plan_doc["beats"]])
    if errs:
        for e in errs:
            print(f"  [ERROR] 配对校验失败: {e}")
        sys.exit(1)
    print(f"  ✓ 配对校验：{len(plan_doc['beats'])} 组原文/释义逐字出自数据")

    # 3. 建语义配方（像素参数由风格档预设推导）
    recipe_path = os.path.join(root, "recipes", f"ch{no:02d}_story.json")
    br.build(no, out_path=recipe_path)

    # 4. QC 门控渲染（复用 make：风格档 lint + 内容审核 + 渲染）
    bgm = args.bgm
    if not bgm:
        rel = STYLE.get("audio", {}).get("bgm_default", "")
        if rel and os.path.exists(os.path.join(root, rel)):
            bgm = os.path.join(root, rel)
    ns = argparse.Namespace(recipe=recipe_path, out=args.out, bgm=bgm,
                            voice=args.voice, portrait=args.portrait, fps=args.fps,
                            jobs=args.jobs, skip_montage=args.skip_montage)
    cmd_make(ns)

    # 5. 黄金帧回归：已建基线则检查，未建则首次写入
    rep = goldenmod.run_golden(recipe_path, update=not os.path.isdir(
        os.path.join(root, STYLE.get("qc", {}).get("golden_dir", "output/golden"),
                     f"ch{no:02d}_story")), portrait=args.portrait)
    print(f"  黄金帧: {rep['mode']} | {'✅ ' + ('基线已建' if rep['mode'] == 'baseline' else '通过') if rep['passed'] else '❌ 回归 ' + str(rep.get('regressions')) + ' 帧'}")


def cmd_golden(args):
    rep = goldenmod.run_golden(args.recipe, update=args.update, tol=args.tol,
                               portrait=not args.landscape)
    print(f"  黄金帧: {rep['mode']} | 基线目录 {rep.get('dir', '—')}")
    if rep["mode"] == "check":
        for r in rep.get("rows", []):
            print(f"    {r['frame']}: {r.get('diff_pct', '—')}% {r.get('verdict', r.get('note', ''))}")
        print(f"  最差帧变化 {rep['worst_pct']}%（容差 {rep['tol_pct']}%）| "
              f"{'✅ 无视觉回归' if rep['passed'] else '❌ ' + str(rep['regressions']) + ' 帧回归'}")
    elif rep["mode"] == "baseline":
        print(f"  已写入 {rep['frames']} 帧基线")
    if not rep["passed"]:
        sys.exit(1)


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
    p.add_argument("-j", "--jobs", type=int, default=0,
                   help="并行渲染进程数（默认自动 min(CPU, 8)；传 1 走串行）")
    p.set_defaults(fn=cmd_render)

    p = sub.add_parser("make", help="QC 门控渲染：质检通过才出片")
    p.add_argument("recipe")
    p.add_argument("-o", "--out", required=True)
    p.add_argument("--bgm")
    p.add_argument("--voice", action="store_true")
    p.add_argument("--portrait", action="store_true")
    p.add_argument("--fps", type=int, default=30)
    p.add_argument("-j", "--jobs", type=int, default=0,
                   help="并行渲染进程数（默认自动 min(CPU, 8)；传 1 走串行）")
    p.add_argument("--skip-montage", action="store_true")
    p.add_argument("--golden", action="store_true", help="出片后跑黄金帧回归检查")
    p.set_defaults(fn=cmd_make)

    p = sub.add_parser("beats", help="BGM 强拍检测 → beat_times")
    p.add_argument("audio")
    p.add_argument("--bpm", type=float)
    p.add_argument("--height", type=float, default=0.28)
    p.add_argument("--seconds", type=float)
    p.add_argument("--out")
    p.set_defaults(fn=cmd_beats)

    p = sub.add_parser("sync", help="音乐卡点：切点吸附强拍 + beat_times 回写配方")
    p.add_argument("recipe")
    p.add_argument("--bgm", required=True)
    p.add_argument("--bpm", type=float, help="不传则自动估计")
    p.add_argument("--height", type=float, default=0.28)
    p.add_argument("--tol", type=float, default=1.2, help="最大吸附距离秒数")
    p.add_argument("--min-dur", type=float, default=2.5, help="吸附后镜头最短时长")
    p.add_argument("--out", help="不传则原地回写配方")
    p.add_argument("--bgm-only", action="store_true", help="只检测打印，不改配方")
    p.set_defaults(fn=cmd_sync)

    p = sub.add_parser("story", help="一键出片：策划表 → 配方 → QC门控 → 成片 → 黄金帧")
    p.add_argument("plan", help="策划表路径或章号（如 1 → data/daoist/plan_ch1.json）")
    p.add_argument("-o", "--out", required=True)
    p.add_argument("--bgm", help="不传则用风格档 audio.bgm_default")
    p.add_argument("--voice", action="store_true")
    p.add_argument("--portrait", action="store_true")
    p.add_argument("--fps", type=int, default=30)
    p.add_argument("-j", "--jobs", type=int, default=0)
    p.add_argument("--skip-montage", action="store_true")
    p.set_defaults(fn=cmd_story)

    p = sub.add_parser("golden", help="黄金帧基线：像素级视觉回归（--update 建基线）")
    p.add_argument("recipe")
    p.add_argument("--update", action="store_true")
    p.add_argument("--tol", type=float, help="变化像素占比容差%%（默认 style.json qc.golden_diff_pct）")
    p.add_argument("--landscape", action="store_true")
    p.set_defaults(fn=cmd_golden)

    args = ap.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
