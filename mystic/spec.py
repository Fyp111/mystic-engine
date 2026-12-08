# -*- coding: utf-8 -*-
"""玄幻概念图解 · 数据层（纯数据，不依赖 PIL）。

配方（recipe）描述一条"概念图解动画"：
  - header：左上角固定栏目名（整片不变）
  - beats：一串镜头，每拍一个主视觉原语 + 关键词 + 字幕
  - 不变骨架由引擎提供（暗金底/人形轮廓/粒子语言/版式），配方只声明"变变量"

这跟 diagram-flow 的核心洞察一致：固定模板 + 变量替换，而非每句 AI 生图。
"""
from dataclasses import dataclass, field

# 玄幻色板（暗金主色 / 紫魔气 / 红警示）
MYSTIC = {
    "gold": (255, 214, 92),
    "gold_dim": (176, 146, 62),
    "violet": (186, 148, 255),
    "violet_dim": (120, 96, 176),
    "red": (255, 126, 120),
    "red_dim": (150, 62, 62),
    "cyan": (140, 214, 246),
    "ink": (244, 242, 235),
    "sub": (168, 164, 196),
    "bg": (10, 10, 20),
    "grid": (26, 25, 42),
}

# 主视觉原语
KINDS = ("cover",    # 封面：宣纸+枯笔圆相+标题逐笔书写（右起竖排）——首拍独占
    "tree", "heart", 
    "gather",     # 粒子汇聚成焦点（开场钩子）
    "armillary",  # 浑天仪/罗盘线稿运转（替代粒子雨的钩子，无粒子）
    "container",  # 水池/容器容量比喻（浅池溢走 / 深池积攒）
    "hook",       # 紫色钩子把金线从一人拽向另一人（硬抢）
    "meridian",   # 发光人体经络剖面 + 腰腹空腔（运池）
    "overflow",   # 放大的紫色人体剖面 + 浅池标注（装不下）
    "flow",       # 金色粒子流沿轨迹导流（改道）
    "keyword",    # 纯大字关键词镜头（过渡/金句）
    "finale",     # 结尾回环拍：81 章位次星盘 + 品牌落款（参考「朝元」）
)


@dataclass
class Beat:
    t: float
    dur: float
    kind: str = "keyword"
    text: str = ""            # 中央关键词
    color: str = "gold"       # 关键词/主视觉色
    caption: str = ""         # 底部字幕（单字符串或 "\n" 分隔两行）
    mode: str = ""            # 原语变体：container=shallow|deep, hook=grab|fail 等
    seed: int = 7
    note: str = ""            # 该拍的讲解注记（写稿用，不渲染）
    layout: dict = field(default_factory=dict)  # 该拍专属布局参数（注入 L()，优先级最高）


@dataclass
class Recipe:
    title: str = ""
    header: str = ""          # 左上角固定栏目名
    duration: float = 0.0
    beats: list = field(default_factory=list)
    bpm: float = 0.0          # 背景音乐 BPM（用于卡点律动）
    beat_times: list = field(default_factory=list)  # 强拍时间点数组（秒）
    hud_label: str = ""       # 左侧能量条文字标签（默认无：标签与主体脱节显乱，用户反馈 2026-12-06）
    side_text: str = ""      # 右侧竖排题款（如「道经·第一章」）：全片统一，引擎自动注入正文拍
    chapter: int = 0         # 经典章号（道德经第 N 章）：QC 引文溯源校验用，无则跳过
    subtitle_mode: str = "pair"  # pair=原文+释义逐字对校；narrative=自由叙事字幕（仍可用 chapter 做风格校验）

    def validate(self):
        if not self.beats:
            raise ValueError("recipe 没有 beats")
        for b in self.beats:
            if b.kind not in KINDS:
                raise ValueError(f"未知原语 kind: {b.kind}")
        if self.duration <= 0:
            self.duration = max(b.t + b.dur for b in self.beats)
        return True


def from_json(data):
    beats = []
    for b in data.get("beats", []):
        kwargs = {k: v for k, v in b.items() if k in Beat.__dataclass_fields__}
        # 类型规整
        kwargs["t"] = float(kwargs.get("t", 0))
        kwargs["dur"] = float(kwargs.get("dur", 3))
        kwargs["seed"] = int(kwargs.get("seed", 7))
        beats.append(Beat(**kwargs))
    beats.sort(key=lambda b: b.t)
    r = Recipe(
        title=data.get("title", ""),
        header=data.get("header", ""),
        duration=float(data.get("duration", 0.0)),
        beats=beats,
        bpm=float(data.get("bpm", 0.0)),
        beat_times=[float(x) for x in data.get("beat_times", [])],
        hud_label=str(data.get("hud_label", "")),
        side_text=str(data.get("side_text", "")),
        chapter=int(data.get("chapter", 0)),
        subtitle_mode=str(data.get("subtitle_mode", "pair")),
    )
    r.validate()
    return r
