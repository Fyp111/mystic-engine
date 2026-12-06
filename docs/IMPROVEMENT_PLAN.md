# 完善规划（IMPROVEMENT_PLAN.md）

> 2026-12-06 全面体检后的 bug 修复记录 + 开源 UI 资源调研 + 流水线演进规划。

## 一、本次体检与修复（已完成）

全链路验证：`compile` ✅ → 三配方 QC ✅ → 6s 端到端试渲染 ✅（1080×1920、180 帧、文字锐利）。

| # | 严重度 | 问题 | 修复 |
|---|--------|------|------|
| 1 | 高 | **成片模糊**：图层在 `MW*SS(2)` 合成后 LANCZOS **放大**到 `MW*SCALE(4)`，超采样失效 | `SS = SCALE`，合成即输出分辨率，resize 退化为恒等 |
| 2 | 高 | **TTS 永远找不到**：`_try_tts` 项目根多算一层 dirname | 改为两层 dirname，并校验 tts.py 确实在项目根 |
| 3 | 高 | **QC 关键词 bbox 错位**：所有原语按 `hook_kw_x` 估 x，与引擎实际位置不符（gather 居中、container 回退 kw_x 等） | qc `_keyword_box` 按原语逐一登记引擎同款 x/y/size 默认值，并写明「新增原语必须同步登记」 |
| 4 | 中 | `_bowl_profile` 缓存 key 不含 x0/x1，同宽不同位置会串缓存 | key 加入 `round(x0), round(x1)` |
| 5 | 中 | `MysticRenderer` 不排序 beats，直接构造 Recipe 乱序时命中错误镜头 | `__init__` 里自行 `sorted` |
| 6 | 中 | `from mystic import MW` 拿到过期快照 | 移除导出，注释说明统一用 `engine.MW` |
| 7 | 低 | 临时目录泄漏、ffmpeg BrokenPipe 无兜底、`json.load(open())` 句柄 | try/except 清理 + with-open 全部改掉 |

验证：确定性（同 t 双渲染逐像素一致）✅、乱序 beats ✅、tts 发现 ✅。
代价：全片渲染约 11-12 分钟（SS=2→4，像素 4 倍），QC 蒙太奇约 12s——可接受，后续可按层分级采样优化。

## 二、开源 UI/视觉资源调研（GitHub 开放资源）

与本项目「PIL 逐帧 + 线稿染色」架构的对接方式：**借鉴设计语言 + 引入可商用矢量资产**，不直接复用前端组件代码。

| 资源 | 许可 | 对接价值 |
|------|------|----------|
| [shuimo-design/shuimo-ui](https://github.com/shuimo-design/shuimo-ui)（399★） | MIT | 水墨风设计语言：印章、水墨笔触、留白节奏，可做 HUD 装饰元素参考 |
| [@rainlotus97/ui](https://www.pkgstats.com/pkg:@rainlotus97/ui)（仙侠风组件库） | 开源 | **高度对口**：XPlayerHud 顶栏布局、XCultivationPanel 玉青→鎏金 270° 进度环（可直接照抄进能量条）、Atlas+9-slice 资产组织方式、透明线稿资产 |
| [enhaopang-dot/chinese-patterns](https://github.com/enhaopang-dot/chinese-patterns) | MIT（78 个矢量纹样） | **即取即用**：回纹/云纹/火焰纹/宝相花 SVG，可直接走既有「SVG→vtracer→alpha 蒙版」资产管线，给背景与 HUD 加装饰边框 |
| decadeUI（无名杀修仙 UI，285★） | GPL-3.0 | 仅作视觉参考（角标、.realm 徽章布局），**注意 GPL 传染性，不复制代码/资产** |

### 免费可商用 BGM/音效渠道（渲染层 --bgm 用）

- **FreePD / Pixabay Music**：CC0，免署名免注册——首选
- **Incompetech**：CC-BY 4.0，标来源可商用（官网有制式署名文本）
- **爱给网 / 耳聆网 / 淘声网**：国内站，国风音效/BGM 多，逐条核对授权标签
- ⚠️ 约定：入库时在配方 JSON 记 `bgm_source` 字段，保留授权截图/链接，防 Content ID 误伤

## 三、流水线演进规划（按优先级）

### P0 · 新资产生产线（把调研资源变现）
1. 从 chinese-patterns 取 5-10 个纹样（云纹/火焰纹/回纹）→ `tools/import_pattern.py` 走 SVG→蒙版管线 → `assets/`
2. 背景暗金底叠加低透明度云纹水印层（`_bg` 一次性预渲染，零帧成本）
3. 能量条参考 XCultivationPanel 改为鎏金进度环（可选 layout 开关）

### P1 · 渲染性能（SS=4 代价回收）
1. **分层采样**：纯粒子层（雨/束/尘）用 SS=2 绘制，文字/HUD 层用 SS=4——模糊只发生在粒子层，视觉无损
2. `_bg` 与静态装饰层缓存复用，不再每帧重建
3. `--fps 24` 实测画质档位（抖音竖屏 24fps 足够）

### P2 · 流程固化（「一份 JSON + 一条命令」闭环）
1. `mystic new <选题>`：从模板生成配方骨架（12 拍占位 + QC 友好默认值）
2. `mystic make` 默认 `--portrait`，与 `qc` 命令默认对齐（当前 make 默认横屏，易踩坑）
3. CI：`python -m mystic qc recipes/*.json` 全配方门控，errors≥1 即红
4. 临时目录已修复泄漏，但 `_mux_audio` 成功路径的 tmp 目录仍在——渲染成功后统一 `shutil.rmtree`

### P3 · 内容侧
1. 配方新增 `bgm_source`/`narration` 元数据字段（spec 层 3 行改动）
2. 旁白 `--voice` 链路已修通，下一期实拍验证 edge-tts→say 兜底
3. 选题库沉淀到 vault 知识库（知识沉淀双链约定）

## 四、遗留（不阻塞）
- qc 树形标签贴边、关键词宽度估算只按 CJK（ASCII 过度缩号）、横屏 5 行字幕可能画出画布外——均为低危，QC 有 warning 兜底
- 资料库检索本次无相关沉淀（返回空），本文件即为第一份体检档案
