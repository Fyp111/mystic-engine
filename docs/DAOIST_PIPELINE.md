# 道家思想内容流水线（DAOIST_PIPELINE.md）

> 2026-12-06 转向道家赛道后建的完整流程拆解。定位：**哲学思想 + 文学 + 民俗文化知识**（过审安全口径见 lexicon.json，禁宗教教义阐释）。

## 一、内容库（已建）

```
data/daoist/
├── daodejing.json   道德经 81 章全量：公版原文 + 自产释文（精做8章 + 73章骨架待补）
│                    + gloss_ref 参考译文 81 章全量（2026-12-07 简书整理稿按章导入，
│                      tools/daodejing_import.py；原文经公版逐字对校，异体字/衍字以公版为准）
│                    每章字段：no/pian/title/original/gloss/gloss_ref/keywords/primitives/visual/shot
├── laozi_raw.json   开源公版缓存（chinese-ancient-text，jsDelivr）
├── zhuangzi_raw.json / 列子_raw.json / 周易_raw.json   第二梯队（寓言/阴阳）
├── import/          简书批次原文缓存（6 个 md，按章分批抓取）
├── patterns/        SVG 源素材（chinese-patterns MIT + game-icons CC BY 3.0 + 自绘 CC0）
└── assets.json      资产登记清单（112 项，含覆盖率；06 扩充批 +60、07 罗盘八卦批 +33）
```

**2026-12-06 扩充批**（60 项，全程开源素材/自绘，零 AI 生图）：
- 纹样：角点 ×4 / 回纹角点 ×2 / 回字纹 ×4 / 福字纹 / 寿字纹② / 云纹 ×5 / 动物纹（chinese-patterns）
- 图标：水喻组（droplets/waves/wave-crest/heavy-rain/teapot/wind-hole）、经卷组（tied-scroll/scroll-unfurled/book-cover/quill-ink）、
  天象组（tarot_star/moon/sun/hermit、moon-orbit、falling-star、night-sky、sunbeams）、修养组（enlightenment/meditation/candle-flame/mirror-mirror）等
  （game-icons CC BY 3.0）
- 自绘线稿 CC0 ×6：`enso`（一笔圆）/ `bagua`（八卦镜示意）/ `gourd`（葫芦）/ `mountain`（远山三层）/ `tripod`（三足鼎）/ `water_lines`（水波三叠）
- 全量预览蒙太奇：`python3 - <<'EOF'` 脚本见 session，产物 `output/daoist_assets_preview.png`（每次扩充后建议重出）

释文**全部自产**，无第三方版权；补释文时按章精做，写入 `gloss` 字段并标 `gloss_status: 精做`。
`gloss_ref` 是第三方参考译文（简书整理稿），**只作精做时的改写参考，不直接上片**；
选题优先级更新：优先挑已有 `gloss_ref` 的章（翻译参照现成），精做时改写降重。

## 二、六步流水线

```
① 选题    → data/daoist/daodejing.json 挑章（优先 gloss_status=精做 / 主题=水喻）
② 取文    → original 公版原文直引（零版权风险）；释文用 gloss 或按 gloss_status 自产
③ 取图    → assets/daoist/ 蒙版资产（resvg 管线，见下）+ concepts.json 比喻映射
④ 动效    → mystic/motion.py 动效预设，配方按拍 layout: {"ease": "bounce_out"}
⑤ 配方    → recipes/daodeXX.json（header 用白名单栏目名「道家思想图解」）
⑥ 校验出片 → tools/db_build.py（无遗漏+过审双门）→ mystic make（QC 门控渲染）
```

### ③ 图片素材管线（Unlimited-SVG 线路）

```
找图（开源库优先，AI 生图兜底）
  → SVG（chinese-patterns 直下 / 位图走 AssetPipeline/image_to_svg_asset.py vtracer 矢量化）
  → resvg-py 栅格化（arm64 纯 wheel，无 cairo 依赖）
  → alpha 蒙版 1024²（game-icons 用 luma 模式：白图形=实体；patterns 用 alpha 通道）
  → assets/daoist/<slug>/<slug>_alpha.png  → 引擎 _asset_mask 直读
```

新素材入库：SVG 放 `data/daoist/patterns/`，`tools/daoist_assets.py` 的 ASSETS 表加一行，跑脚本即完成（蒙版+登记清单自动化）。

### ④ 动效预设（motion.py，选型=移植 Manim rate_functions）

调研结论：Remotion/Motion Canvas 是 TS 生态不引入；Manim 的缓动曲线与本项目 frame(t) 纯函数同源，移植 9 条曲线零依赖：

| preset | 性格 | 适用 |
|---|---|---|
| `ease_out_cubic`（默认） | 先快后缓 | 兼容 legacy，所有镜头 |
| `smooth` | 首尾慢中间快 | 匀稳推进 |
| `rush_from` / `rush_into` | 猛启动 / 蓄力冲 | 爆发 / 悬念 |
| `there_and_back` | 去而复返 | 试探又缩回 |
| `bounce_out` | 落地反弹 | 大字砸落 |
| `wobble` | 弹性过冲 | 开闸放水 |
| `pulse` | 单峰脉冲 | 强拍一闪 |

配方按拍 `"layout": {"ease": "bounce_out"}`；引擎 `ease()` 委托当前拍曲线，确定性不变（回归已验证）。

## 三、合规口径（道家赛道专用）

1. **只做哲学，不做宗教**：话术锚定『道家思想/老庄/哲学/原文』；禁『道教讲经/丹道/符箓/传道』（lexicon biofix_rules）
2. **原文直引公版**（zero 版权风险）；释文自产
3. 栏目名白名单：**道家思想图解** / 老庄哲学图鉴 / 道德经拆解局
4. 每期简介固定话术：本系列为哲学思想与传统文化解读，不涉及现实指导

## 四、首期样片（已产出）

`recipes/daode08_shuishan.json`：道德经第八章「上善若水」，11 拍 66s。
原文直引 + 自产释文；水喻与玄幻系列（气运=水）同构联动；db_build 全绿 + QC 通过。
渲染：`python -m mystic make recipes/daode08_shuishan.json -o output/daode08.mp4 --portrait`

## 五、选题储备（按库自动分类）

- 水喻 7 章（8/32/36/61/66/78…）——首季主打，与既有视觉语言零成本复用
- 摄生 7 章（10/50/55/59…）——**按"摄生=养身思想史"讲，禁现实养生建议**
- 兵事 9 章 / 治世 37 章——讲哲学不讲权谋实操
- 庄子寓言（鲲鹏/梦蝶/庖丁）——第二季度，天然适合图解

## 六、封面与字体（2026-12-07 起）

1. **封面原语 `cover`**：首拍独占（无 HUD/能量条/字幕）。宣纸底（程序化纹理确定性）→ 枯笔圆相（0~0.30）
   → 标题**逐笔书写**（0.30~0.90，右起竖排、恒速行笔、写完一字再一字）→ 落款 + 朱印（0.88~1）。
   layout 参数：`cover_sub` 落款 / `cover_seal_text` 印文（2×2 回文序）/ `cover_cols` 每列字数 /
   `cover_size` 字号 / `cover_enso_r|dx|cy` 圆相 / `cover_dx` 标题横偏 / `cover_seal_dx|y` 印位。
2. **笔顺数据**：hanzi-writer-data（MIT）→ `data/strokes/<字>.json`，预取：
   `python3 tools/strokes_fetch.py 道德经` 或 `--recipe recipes/xx.json`（自动取所有 cover 拍标题）。
   缺字回退整字淡入（笔字重叠加粗），渲染保持零网络。
3. **全局字体统一为毛笔楷书**（马善政 OFL，同封面参考图风格）：`engine._kai()` 优先 `_BRUSH`，
   字幕/栏目/标签/小字全部跟随；文楷回退。`·` 需走 `_brush_sane()`（U+00B7→U+2022）。
4. 实测坑：印章 rotate(expand) 必须贴回全幅画布（图层尺寸一致性）；书写笔顺坐标为字心局部系，
   落笔须加槽位偏移；封面落款须画在独立图层并 append（画在已合成图层上无效）。

## 七、armillary 仪器线稿原语（2026-12-06）

`gather` 的粒子雨（漏斗落运）按需求退役，开场钩子改用 `armillary`——纯线稿仪器运转，零粒子：

1. **浑天仪（默认）**：外子午环（正圆+24 内侧短刻度）+ 斜赤道环（0.64R/0.20R 斜 18°，独立反转）+
   内轨道（0.34R 正圆+双星点沿环跑）+ 中心地体（暗芯亮边）+ 上下极轴（分段避开地体）+ 底座叉柱。
   三环依次描线渐显，刻度/星点各自恒速运转。
2. **罗盘变体**：`"armillary_style": "luopan"`——静外盘（两圈+二十四山径向刻度+八方正刻）+
   旋转内盘（48 细刻度缓转）+ 天池指针（南红北白菱形，±9° 缓摆）。
3. layout：`armillary_cy/r/dx`、`armillary_kw_y/kw_size`（回退 gather_kw_*）。已接入
   daode01_daoke.json（2 拍）与 qiyun.json（2 拍），QC 通过；`gather` 代码保留未删。
4. 实测坑：参数化环线必须 `k*2π/N`（写成 `k*π/N` 只画半圆弧、环糊成月牙）；环刻度贴内侧
   不压环线；倾斜扁椭圆的投影高度含 `rx·sin(tilt)` 项，想视觉更扁要同时调 tilt。

## 八、罗盘/八卦扩充批（2026-12-06 晚，+33 项 → 112）

1. **game-icons 图标 17 个**（CC BY 3.0，jsDelivr）：astrolabe 星盘 / compass 罗盘 / sundial 日晷 /
   aztec_calendar 历盘 / polar_star 极星 / orbit·orbital·orbital_rays 轨道系 / galaxy / pentacle·
   pentagram_rose 星纹 / crystal_ball 占卜球 / incense 香 / rune_stone 符石 / multi_directions·
   orb_direction 指向系 / radial_balance。
2. **自绘易学核心符号 16 个**（CC0，程序化生成 SVG）：
   - `taiji` 太极双鱼；**八经卦** `trig_qian/dui/li/zhen/xun/kan/gen/kun`（三爻，初爻在下，爻序校验通过）；
   - **重卦** `hexa_tai 泰 / hexa_pi 否 / hexa_jiji 既济 / hexa_weiji 未济`（六爻，交泰/水火主题直配水喻季）；
   - `luopan` 风水罗盘（外缘+二十四山+八宫+内盘细刻+天池指针，双层描边）；`luoshu` 洛书九宫点阵；
   - `hetu` 河图圈点（生数白圈/成数实点）。
3. 全部登记 ASSETS 表并构建蒙版（112/112 成功），蒙太奇逐格核图通过（output/daoist_bagua_batch.png）。
   用途提示：卦象爻线适合 keyword/cover 底衬与「翻转/变爻」动画素材；罗盘/河洛适合术数选题封面。

## 九、素材风格统一（2026-12-06 深夜）

全库 112 项统一为**线稿风格**（此前 game-icons 剪影块状、自绘描边、纹样实心混在一起）：

1. **剪影图标轮廓化**：`tools/daoist_assets.py` 新增 `_outline()`——alpha − erosion(alpha) 取内轮廓
   环带（luma 图标 band=12@1024）。自适应特性：粗块变描边、宽 <2×band 的细笔画自动保留实形
   （钢笔线稿感）。57 个 game-icons 图标全部线稿化。
2. **纹样自动轮廓化**：alpha 模式覆盖率 >35% 的项（角点/回纹角/福寿字章）同样轮廓化（band=10），
   福寿章变空心字章；云纹/回字纹线条类不受影响。
3. **自绘线稿线宽归一**：按 viewBox 等比映射到 1024 画布 ≈22px 基准——120→2.8、240→5.5、480→10.5；
   卦爻 rect 高度统一 3.0@120（≈25px@1024）。luopan/luoshu/hetu 由 2-4 提到 10.5 后层次清晰。
4. 重建 112/112 成功；daode08 QC 复跑通过（现有配方无 asset 引用，风格切换零影响）。
   核对图：output/daoist_style_check.png、全库蒙太奇 output/daoist_assets_unified.png。

### 九（补）、素材渲染规范（引擎层强制）

`engine.py` 常量区新增 **ASSET_*** 渲染规范（单一事实来源，逐拍不得自定义）：

| 常量 | 值 | 含义 |
|---|---|---|
| `ASSET_COLOR` | GOLD | 素材统一色（贴图/人形/装饰/线稿原语）；GOLD_L 仅限星点等小高光 |
| `ASSET_LINE_A` | 1.0 | 线稿亮度倍率（不再有 0.8~1.35 的散乱提亮） |
| `ASSET_GLOW_A` | 0.55 | 统一光晕强度 |
| `ASSET_TINT_W` | 0.15 | 统一高光混白比例 |

- `_paste_mask` / `_paste_person_asset` 默认值全部取规范常量；5 处调用点清空各自覆盖参数；
  `_paste_mask` 支持 `glow=None`（无光晕层）。
- `armillary` 线稿颜色改固定 `ASSET_COLOR`（不再跟拍色）。拍子的**内容色**（keyword 大字、
  语义标注线、紫钩紫池）不受此规范约束——那是叙事设计，素材层才是统一对象。
- 线宽链路：构建管线 22px@1024 基准 → 画面线宽随素材显示尺寸等比（不可避免但可控）。
- 三配方 QC 复跑全绿；对比图 output/style_uniform_check.png。
