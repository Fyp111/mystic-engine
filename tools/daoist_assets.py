#!/usr/bin/env python3
"""daoist_assets.py — 道家主题 SVG 素材 → 引擎 alpha 蒙版资产。

输入：data/daoist/patterns/ 下的 SVG（chinese-patterns MIT + game-icons CC BY 3.0）
输出：assets/daoist/<slug>/<slug>_alpha.png（白=实体，L 模式蒙版，引擎 _asset_mask 直接吃）
      + data/daoist/assets.json 登记清单（来源/许可/用途）

栅格化：resvg-py（arm64 纯 wheel，真 RGBA alpha，无 cairo 依赖）。
用法：python3 tools/daoist_assets.py
"""
import io
import json
import os
import shutil
import sys

import resvg_py
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "data", "daoist", "patterns")
OUT = os.path.join(ROOT, "assets", "daoist")
MANIFEST = os.path.join(ROOT, "data", "daoist", "assets.json")

# slug → (文件, 类别, 来源, 用途建议)
ASSETS = {
    "cloud_a":  ("han58_云纹.svg",  "云纹", "chinese-patterns(MIT)", "背景流动云层 / 气机隐喻"),
    "cloud_b":  ("han59_云纹.svg",  "云纹", "chinese-patterns(MIT)", "大场面云海"),
    "cloud_c":  ("han60_云纹.svg",  "云纹", "chinese-patterns(MIT)", "单朵祥云（关键词旁装饰）"),
    "cloud_d":  ("han61_云纹.svg",  "云纹", "chinese-patterns(MIT)", "繁密云纹底纹"),
    "cloud_e":  ("han62_云纹.svg",  "云纹", "chinese-patterns(MIT)", "小云点缀"),
    "cloud_f":  ("han66_云纹.svg",  "云纹", "chinese-patterns(MIT)", "卷云（水流比喻伴生）"),
    "cloud_g":  ("han67_云纹.svg",  "云纹", "chinese-patterns(MIT)", "连片云纹"),
    "cloud_h":  ("han70_云纹.svg",  "云纹", "chinese-patterns(MIT)", "简约云纹"),
    "fret_a":   ("han33_回字纹.svg", "回字纹", "chinese-patterns(MIT)", "HUD 边框 / 印章底纹"),
    "fret_b":   ("han36_回字纹.svg", "回字纹", "chinese-patterns(MIT)", "标题栏装饰"),
    "shou":     ("han56_寿字纹.svg", "寿字纹", "chinese-patterns(MIT)", " longevity 主题印章（备用）"),
    "yinyang":  ("delapouite_yin-yang.svg", "图标", "game-icons(CC BY 3.0, delapouite)", "平衡/转化（阴阳）"),
    "lotus":    ("lorc_lotus.svg", "图标", "game-icons(CC BY 3.0, Lorc)", "清净/坐忘"),
    "dragon_orb": ("delapouite_dragon-orb.svg", "图标", "game-icons(CC BY 3.0, delapouite)", "内丹/道丹"),
    "wheel_fortune": ("caro-asercion_tarot-10-wheel-of-fortune.svg", "图标", "game-icons(CC BY 3.0, caro-asercion)", "命数/运化"),
    # ---- 项目自有手绘线稿（CC0）----
    "ripple":  ("ripple.svg", "自绘线稿", "项目自有(CC0)", "涟漪：话语出口散成环（道可道篇 flow 拍）"),
    "fork":    ("fork.svg",   "自绘线稿", "项目自有(CC0)", "一源两流：有无同出而异名（flow 拍）"),
    "taiji_line": ("taiji_line.svg", "自绘线稿", "项目自有(CC0)", "太极描边线稿（gather 拍人物位替换）"),
    "lotus_line": ("lotus_line.svg", "自绘线稿", "项目自有(CC0)", "莲花描边线稿（有名·万物之母）"),
    # ==== 2026-12-06 扩充批：纹样（chinese-patterns MIT）====
    "corner_a": ("han01_角点符号.svg", "角点", "chinese-patterns(MIT)", "HUD 四角角饰"),
    "corner_b": ("han05_角点符号.svg", "角点", "chinese-patterns(MIT)", "标题框角饰"),
    "corner_c": ("han10_角点符号.svg", "角点", "chinese-patterns(MIT)", "数据面板角饰"),
    "corner_d": ("han15_角点符号.svg", "角点", "chinese-patterns(MIT)", "印章角饰"),
    "corner_fret_a": ("han19_回纹角点.svg", "回纹角点", "chinese-patterns(MIT)", "全屏边框角"),
    "corner_fret_b": ("han25_回纹角点.svg", "回纹角点", "chinese-patterns(MIT)", "子面板角"),
    "fret_c": ("han37_回字纹.svg", "回字纹", "chinese-patterns(MIT)", "分隔条纹样"),
    "fret_d": ("han42_回字纹.svg", "回字纹", "chinese-patterns(MIT)", "边条底纹"),
    "fret_e": ("han47_回字纹.svg", "回字纹", "chinese-patterns(MIT)", "角框连接纹"),
    "fret_f": ("han51_回字纹.svg", "回字纹", "chinese-patterns(MIT)", "连续边框纹"),
    "fu": ("han55_福字纹.svg", "福字纹", "chinese-patterns(MIT)", "福字印章（金句落款）"),
    "shou_b": ("han57_寿字纹.svg", "寿字纹", "chinese-patterns(MIT)", "摄生章印章（第二枚）"),
    "cloud_i": ("han63_云纹.svg", "云纹", "chinese-patterns(MIT)", "卷云（气机上升）"),
    "cloud_j": ("han65_云纹.svg", "云纹", "chinese-patterns(MIT)", "如意云头"),
    "cloud_k": ("han69_云纹.svg", "云纹", "chinese-patterns(MIT)", "流云横带"),
    "cloud_l": ("han72_云纹.svg", "云纹", "chinese-patterns(MIT)", "团云"),
    "cloud_m": ("han75_云纹.svg", "云纹", "chinese-patterns(MIT)", "散云"),
    "beast": ("han78_动物.svg", "动物纹", "chinese-patterns(MIT)", "动物纹样（异志/神兽旁注）"),
    # ==== 2026-12-06 扩充批：道家主题图标（game-icons CC BY 3.0）====
    "enlightenment": ("enlightenment.svg", "图标", "game-icons(CC BY 3.0, lorc)", "开悟/顿悟瞬间"),
    "meditation": ("meditation.svg", "图标", "game-icons(CC BY 3.0, lorc)", "坐忘/静坐"),
    "candle_flame": ("candle-flame.svg", "图标", "game-icons(CC BY 3.0, lorc)", "烛火/微明"),
    "droplets": ("droplets.svg", "图标", "game-icons(CC BY 3.0, lorc)", "水滴（上善若水）"),
    "waves": ("waves.svg", "图标", "game-icons(CC BY 3.0, lorc)", "波浪（水喻季主打）"),
    "wave_crest": ("wave-crest.svg", "图标", "game-icons(CC BY 3.0, lorc)", "浪头（激流/勇退）"),
    "heavy_rain": ("heavy-rain.svg", "图标", "game-icons(CC BY 3.0, lorc)", "天雨（天地不仁/甘雨）"),
    "wind_hole": ("wind-hole.svg", "图标", "game-icons(CC BY 3.0, lorc)", "风穴（橐龠比喻）"),
    "mirror_mirror": ("mirror-mirror.svg", "图标", "game-icons(CC BY 3.0, lorc)", "玄鉴/心镜"),
    "teapot": ("teapot.svg", "图标", "game-icons(CC BY 3.0, lorc)", "茶壶（冲虚/空杯）"),
    "tied_scroll": ("tied-scroll.svg", "图标", "game-icons(CC BY 3.0, lorc)", "束卷（典籍）"),
    "scroll_unfurled": ("scroll-unfurled.svg", "图标", "game-icons(CC BY 3.0, lorc)", "展卷（读经）"),
    "book_cover": ("book-cover.svg", "图标", "game-icons(CC BY 3.0, lorc)", "经书"),
    "broadsword": ("broadsword.svg", "图标", "game-icons(CC BY 3.0, lorc)", "兵事章主视觉"),
    "bamboo": ("bamboo.svg", "图标", "game-icons(CC BY 3.0, lorc)", "竹（虚心/有节）"),
    "sunbeams": ("sunbeams.svg", "图标", "game-icons(CC BY 3.0, lorc)", "天光（大道如光）"),
    "night_sky": ("night-sky.svg", "图标", "game-icons(CC BY 3.0, lorc)", "夜空（玄之又玄）"),
    "leaf_swirl": ("leaf-swirl.svg", "图标", "game-icons(CC BY 3.0, lorc)", "落叶随风（希言自然）"),
    "sprout": ("sprout.svg", "图标", "game-icons(CC BY 3.0, lorc)", "新芽（万物生长）"),
    "seedling": ("seedling.svg", "图标", "game-icons(CC BY 3.0, delapouite)", "幼苗（复归其根）"),
    "bridge": ("bridge.svg", "图标", "game-icons(CC BY 3.0, lorc)", "桥（渡/有无之间）"),
    "ink_swirl": ("ink-swirl.svg", "图标", "game-icons(CC BY 3.0, lorc)", "水墨旋（混沌初开）"),
    "quill_ink": ("quill-ink.svg", "图标", "game-icons(CC BY 3.0, lorc)", "笔墨（著述/自产释文）"),
    "peaks": ("peaks.svg", "图标", "game-icons(CC BY 3.0, lorc)", "群山（山喻）"),
    "stone_block": ("stone-block.svg", "图标", "game-icons(CC BY 3.0, lorc)", "石（朴/大巧若拙）"),
    "field": ("field.svg", "图标", "game-icons(CC BY 3.0, lorc)", "田（无为之治）"),
    "stone_tower": ("stone-tower.svg", "图标", "game-icons(CC BY 3.0, lorc)", "塔楼（九层之台）"),
    # ==== 2026-12-06 扩充批：塔罗/天象/丹炉（game-icons CC BY 3.0，缓存复用）====
    "tarot_star": ("tarot_star.svg", "图标", "game-icons(CC BY 3.0, caro-asercion)", "星（希望/天象）"),
    "tarot_moon": ("tarot_moon.svg", "图标", "game-icons(CC BY 3.0, caro-asercion)", "月（盈亏/阴晴）"),
    "tarot_sun": ("tarot_sun.svg", "图标", "game-icons(CC BY 3.0, caro-asercion)", "日（阴阳之阳）"),
    "tarot_hermit": ("tarot_hermit.svg", "图标", "game-icons(CC BY 3.0, caro-asercion)", "隐士（独处/守静）"),
    "magic_potion": ("magic_potion.svg", "图标", "game-icons(CC BY 3.0, delapouite)", "丹药（文学设定口径，禁现实功效）"),
    "fire_shrine": ("fire_shrine.svg", "图标", "game-icons(CC BY 3.0, delapouite)", "火坛（炉火）"),
    "moon_orbit": ("moon_orbit.svg", "图标", "game-icons(CC BY 3.0, delapouite)", "月轨（周行不殆）"),
    "falling_star": ("falling_star.svg", "图标", "game-icons(CC BY 3.0, delapouite)", "流星（天垂象）"),
    "floating_ghost": ("floating_ghost.svg", "图标", "game-icons(CC BY 3.0, delapouite)", "魂魄（庄子魂魄意象）"),
    # ==== 2026-12-06 扩充批：项目自有手绘线稿（CC0）====
    "enso": ("enso.svg", "自绘线稿", "项目自有(CC0)", "一笔圆（道/无心，关键词底衬）"),
    "bagua": ("bagua.svg", "自绘线稿", "项目自有(CC0)", "八卦镜示意（术数文化符号，禁宗教阐释）"),
    "gourd": ("gourd.svg", "自绘线稿", "项目自有(CC0)", "葫芦（一葫藏世界）"),
    "mountain": ("mountain.svg", "自绘线稿", "项目自有(CC0)", "远山三层（山喻背景横幅）"),
    "tripod": ("tripod.svg", "自绘线稿", "项目自有(CC0)", "三足鼎（守中/鼎炉）"),
    "water_lines": ("water_lines.svg", "自绘线稿", "项目自有(CC0)", "水波三叠（水喻横幅装饰）"),
    "lingmai": ("lingmai.svg", "自绘线稿", "项目自有(CC0)", "地脉网络：主脉、支脉与末梢（灵脉枯竭篇 tree 拍）"),
    "cave_contract": ("cave_contract.svg", "自绘线稿", "项目自有(CC0)", "洞府法契：门庭、契印与四处产权支路（洞府产权篇 tree 拍）"),
    # ==== 2026-12-06 罗盘/八卦扩充批 ====
    # -- game-icons 图标（luma）--
    "astrolabe": ("gi_astrolabe.svg", "图标", "game-icons(CC BY 3.0, caro-asercion)", "星盘（天运/浑天仪伴生）"),
    "aztec_calendar": ("gi_aztec-calendar-sun.svg", "图标", "game-icons(CC BY 3.0, delapouite)", "圆形历盘刻度（罗盘感装饰）"),
    "sundial": ("gi_sundial.svg", "图标", "game-icons(CC BY 3.0, Lorc)", "日晷（时序/天时）"),
    "compass": ("gi_compass.svg", "图标", "game-icons(CC BY 3.0, Lorc)", "罗盘（方位/抉择）"),
    "radial_balance": ("gi_radial-balance.svg", "图标", "game-icons(CC BY 3.0, Lorc)", "辐射平衡盘（中庸/守中）"),
    "pentacle": ("gi_pentacle.svg", "图标", "game-icons(CC BY 3.0, skoll)", "星芒圈（星象装饰，非五芒崇拜）"),
    "pentagram_rose": ("gi_pentagram-rose.svg", "图标", "game-icons(CC BY 3.0, Lorc)", "玫瑰星纹（装饰性）"),
    "orbit": ("gi_orbit.svg", "图标", "game-icons(CC BY 3.0, skoll)", "轨道环（天体运行）"),
    "orbital": ("gi_orbital.svg", "图标", "game-icons(CC BY 3.0, Lorc)", "轨道盘（周天）"),
    "orbital_rays": ("gi_orbital-rays.svg", "图标", "game-icons(CC BY 3.0, Lorc)", "轨道辐射（气机布散）"),
    "polar_star": ("gi_polar-star.svg", "图标", "game-icons(CC BY 3.0, delapouite)", "北极星（居其所而众星共之）"),
    "galaxy": ("gi_galaxy.svg", "图标", "game-icons(CC BY 3.0, delapouite)", "星旋（大道周行）"),
    "crystal_ball": ("gi_crystal-ball.svg", "图标", "game-icons(CC BY 3.0, Lorc)", "占卜球（术数文化符号）"),
    "incense": ("gi_incense.svg", "图标", "game-icons(CC BY 3.0, Lorc)", "一炷香（静坐/计时意象）"),
    "rune_stone": ("gi_rune-stone.svg", "图标", "game-icons(CC BY 3.0, Lorc)", "符石（符箓文化示意）"),
    "multi_directions": ("gi_multi-directions.svg", "图标", "game-icons(CC BY 3.0, delapouite)", "八方指向（趋吉避凶）"),
    "orb_direction": ("gi_orb-direction.svg", "图标", "game-icons(CC BY 3.0, Lorc)", "定向罗盘球"),
    # -- 自绘线稿（CC0）：易学核心符号 --
    "taiji": ("taiji.svg", "自绘线稿", "项目自有(CC0)", "太极双鱼图（阴阳互抱）"),
    "trig_qian": ("trig_qian.svg", "自绘线稿", "项目自有(CC0)", "乾卦☰（天）"),
    "trig_dui": ("trig_dui.svg", "自绘线稿", "项目自有(CC0)", "兑卦☱（泽）"),
    "trig_li": ("trig_li.svg", "自绘线稿", "项目自有(CC0)", "离卦☲（火/日）"),
    "trig_zhen": ("trig_zhen.svg", "自绘线稿", "项目自有(CC0)", "震卦☳（雷）"),
    "trig_xun": ("trig_xun.svg", "自绘线稿", "项目自有(CC0)", "巽卦☴（风/木）"),
    "trig_kan": ("trig_kan.svg", "自绘线稿", "项目自有(CC0)", "坎卦☵（水/月）"),
    "trig_gen": ("trig_gen.svg", "自绘线稿", "项目自有(CC0)", "艮卦☶（山）"),
    "trig_kun": ("trig_kun.svg", "自绘线稿", "项目自有(CC0)", "坤卦☷（地）"),
    "hexa_tai": ("hexa_tai.svg", "自绘线稿", "项目自有(CC0)", "泰卦䷊（天地交泰）"),
    "hexa_pi": ("hexa_pi.svg", "自绘线稿", "项目自有(CC0)", "否卦䷋（天地不交）"),
    "hexa_jiji": ("hexa_jiji.svg", "自绘线稿", "项目自有(CC0)", "既济卦䷾（水火既济）"),
    "hexa_weiji": ("hexa_weiji.svg", "自绘线稿", "项目自有(CC0)", "未济卦䷿（火水未济）"),
    "luopan": ("luopan.svg", "自绘线稿", "项目自有(CC0)", "风水罗盘多层盘（二十四山+八宫+天池指针）"),
    "luoshu": ("luoshu.svg", "自绘线稿", "项目自有(CC0)", "洛书九宫点阵（戴九履一）"),
    "hetu": ("hetu.svg", "自绘线稿", "项目自有(CC0)", "河图点阵（生数成数圈点）"),
}


def _outline(alpha, band):
    """剪影 → 线稿：alpha - erosion(alpha) 取内轮廓环带（宽 band px）。
    自适应：粗块变描边轮廓，宽 < 2*band 的细笔画自动保留实形（钢笔线稿感）。"""
    import numpy as np
    a = np.asarray(alpha, dtype=bool)
    er = a
    for _ in range(band):
        p = np.pad(er, 1, constant_values=False)
        er = p[1:-1, 1:-1] & p[:-2, 1:-1] & p[2:, 1:-1] & p[1:-1, :-2] & p[1:-1, 2:]
    out = a & ~er
    return Image.fromarray((out * 255).astype("uint8"), "L")


def svg_to_mask(svg_path, size=1024, mode="alpha"):
    import numpy as np
    """SVG → L 蒙版（白=实体）。mode：alpha=透明底取 alpha 通道；luma=黑底白图形取亮度（含轮廓化统一线稿）。"""
    with open(svg_path, encoding="utf-8") as f:
        svg = f.read()
    png = resvg_py.svg_to_bytes(svg_string=svg, width=size)
    rgba = Image.open(io.BytesIO(bytes(png))).convert("RGBA")
    if mode == "luma":
        # game-icons：满幅不透明黑块 + 白色图形 → 图形在亮度里
        alpha = rgba.convert("L")
        alpha = alpha.point(lambda v: 255 if v > 40 else 0)
        alpha = _outline(alpha, 12)          # 2026-12-06 风格统一：剪影图标全部轮廓化为线稿
    else:
        alpha = rgba.getchannel("A")
        alpha = alpha.point(lambda v: 255 if v > 40 else 0)  # 二值化去噪
        arr = np.asarray(alpha, dtype=bool)                  # 高覆盖率纹样（角点/回纹/福寿章）同样轮廓化统一
        if arr.mean() > 0.35:
            alpha = _outline(alpha, 10)
    bbox = alpha.getbbox()
    if bbox:
        alpha = alpha.crop(bbox)
    if alpha.width == 0 or alpha.height == 0:
        raise ValueError(f"渲染结果为空: {svg_path}")
    # 等比缩进 size 画布，居中
    s = min(size / alpha.width, size / alpha.height)
    nw, nh = max(1, int(alpha.width * s)), max(1, int(alpha.height * s))
    alpha = alpha.resize((nw, nh), Image.LANCZOS)
    canvas = Image.new("L", (size, size), 0)
    canvas.paste(alpha, ((size - nw) // 2, (size - nh) // 2))
    return canvas


def main():
    os.makedirs(OUT, exist_ok=True)
    cache = os.path.join(os.path.dirname(ROOT), "抖音收藏夹内容提取", "AssetPipeline", "cache", "mystic-deco")
    manifest = []
    ok, fail = 0, []
    for slug, (fname, cat, src, use) in ASSETS.items():
        if fname.startswith(("han",)):
            svg = os.path.join(SRC, fname)
        else:
            svg = os.path.join(SRC, fname)          # 本地下载的游戏图标
            if not os.path.exists(svg):
                svg = os.path.join(cache, fname)    # 回退 AssetPipeline 缓存
        if not os.path.exists(svg):
            fail.append(f"{slug}: 缺源 {fname}")
            continue
        try:
            mode = "luma" if "game-icons" in src else "alpha"
            mask = svg_to_mask(svg, mode=mode)
            d = os.path.join(OUT, slug)
            os.makedirs(d, exist_ok=True)
            mask.save(os.path.join(d, f"{slug}_alpha.png"))
            shutil.copy(svg, os.path.join(d, f"{slug}_lines.svg"))
            cov = sum(1 for v in mask.getdata() if v) / (mask.width * mask.height)
            manifest.append({"slug": slug, "category": cat, "source": src, "use": use,
                             "file": f"assets/daoist/{slug}/{slug}_alpha.png",
                             "coverage": f"{cov:.1%}"})
            ok += 1
            print(f"  ✅ {slug}  实体覆盖率 {cov:.1%}")
        except Exception as e:
            fail.append(f"{slug}: {str(e)[:60]}")
    with open(MANIFEST, "w", encoding="utf-8") as f:
        json.dump({"_meta": "道家素材资产清单（引擎用 alpha 蒙版）", "assets": manifest},
                  f, ensure_ascii=False, indent=2)
    print(f"\n完成 {ok}/{len(ASSETS)} → {OUT}")
    if fail:
        print("失败：\n  " + "\n  ".join(fail))
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
