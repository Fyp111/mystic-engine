# -*- coding: utf-8 -*-
"""黄金帧基线（golden frames）：像素级视觉回归检查，防"改一处坏三处"。

原理：每拍中点渲染一帧作为基线 PNG（output/golden/<配方名>/），
后续任何引擎/风格改动后重渲同帧与基线逐像素比对——
变化像素占比超阈值（style.json qc.golden_diff_pct）即判定视觉回归。

用法：
  python -m mystic.cli golden recipes/ch01_plan.json --update   # 建/更新基线
  python -m mystic.cli golden recipes/ch01_plan.json            # 回归检查
  python -m mystic.cli make ... --golden                        # 出片后自动回归检查
"""
import os
import json

import numpy as np
from PIL import Image

from .engine import MysticRenderer, set_canvas
from .spec import from_json
from .style import STYLE

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _frames(spec, renderer):
    """每拍中点 → [(标签, PIL.Image)]。中点最稳定（入场/出场动画已完成）。"""
    out = []
    for i, b in enumerate(spec.beats):
        t = b.t + b.dur * 0.5
        out.append((f"b{i:02d}_{t:.1f}s", renderer.frame(t).convert("RGB")))
    return out


def _diff_pct(a, b, thr):
    """变化像素占比(%)：任一通道差 > thr 记为变化。"""
    x = np.asarray(a, dtype=np.int16)
    y = np.asarray(b, dtype=np.int16)
    changed = (np.abs(x - y).max(axis=2) > thr).mean()
    return float(changed * 100.0)


def run_golden(recipe_path, update=False, tol=None, portrait=True):
    """黄金帧建基线 / 回归检查。返回 dict 报告；回归时 passed=False。"""
    qcfg = STYLE.get("qc", {})
    tol = tol if tol is not None else float(qcfg.get("golden_diff_pct", 0.6))
    thr = int(qcfg.get("golden_pix_thr", 24))
    base_dir = os.path.join(_ROOT, qcfg.get("golden_dir", "output/golden"),
                            os.path.splitext(os.path.basename(recipe_path))[0])
    set_canvas("portrait" if portrait else "landscape")
    with open(recipe_path, encoding="utf-8") as f:
        spec = from_json(json.load(f))
    renderer = MysticRenderer(spec)
    frames = _frames(spec, renderer)

    if update:
        os.makedirs(base_dir, exist_ok=True)
        for name, im in frames:
            im.save(os.path.join(base_dir, name + ".png"))
        return {"recipe": recipe_path, "mode": "baseline", "frames": len(frames),
                "dir": base_dir, "passed": True}

    if not os.path.isdir(base_dir):
        return {"recipe": recipe_path, "mode": "missing",
                "note": f"无基线目录 {base_dir}——先 --update 建基线", "passed": True}

    rows, worst = [], 0.0
    for name, im in frames:
        p = os.path.join(base_dir, name + ".png")
        if not os.path.exists(p):
            rows.append({"frame": name, "note": "基线缺帧（新增拍？--update 重建）"})
            continue
        ref = Image.open(p).convert("RGB")
        if ref.size != im.size:
            im = im.resize(ref.size)
        pct = _diff_pct(ref, im, thr)
        worst = max(worst, pct)
        rows.append({"frame": name, "diff_pct": round(pct, 3),
                     "verdict": "OK" if pct <= tol else "REGRESSION"})
    regressions = [r for r in rows if r.get("verdict") == "REGRESSION"]
    return {"recipe": recipe_path, "mode": "check", "tol_pct": tol, "pix_thr": thr,
            "dir": base_dir, "rows": rows, "worst_pct": round(worst, 3),
            "regressions": len(regressions), "passed": not regressions}
