# 迭代体检记录

## 2026-12-08 每日体检

**体检**
- `python -m mystic qc recipes/` 初检 9/11 通过；两份“道德经叙事体”配方的字幕被逐字对校规则误判为 ERROR（共 20 条）。
- 静帧抽查 lingmai t=3/15/30/33/60s：主视觉、题款、字幕整体清晰；发现 30s 金句「抽走的不止灵气」贴右侧竖排题款和金框，视觉拥挤。

**本轮修复**
1. `qc` 子命令支持目录批量 lint（跳过蒙太奇，避免体检生成几十张大图）；单文件行为不变。
2. `Recipe` 新增顶层 `subtitle_mode`（`pair`/`narrative`）：叙事字幕配方显式声明后跳过逐字溯源断言，保留章号风格与动效校验；道可道/上善若水两份配方已标注。逐字对校规则未削弱。
3. `_p_keyword` 横排金句在有 `side_text` 时预留右侧题款槽（缩字号 + 左移 6% 画布），修复金句与题款/金框拥挤；小样本 t=33 复核通过。
4. README / RECIPE_GUIDE 补充目录质检与 `subtitle_mode` 用法。

**回归**：全配方 QC 11/11 通过（0 ERROR）；lingmai 单配方 QC 通过并生成蒙太奇。
**遗留**：黄金帧基线 `output/golden/ch01_plan` 与当前引擎存在 9 帧漂移（最差 18.7%），已用未改动的 HEAD 版本复测确认是**存量漂移**，非本轮引入；本轮不更新基线、不带病强推，待下轮逐帧确认是视觉升级还是回归后再决定是否 `--update`。

## 2026-12-09 每日体检

**体检**
- `python -m mystic qc recipes/`：12/12 通过，0 ERROR；WARN 由 123 条降到 40 条。
- 静帧目检：xueyun（3/8/14/20/40/55s）、mozong 37s、ch01/ch02 plan 全帧对比。
- **发现三类真问题**：①叙事配方逐拍报「字幕非§原文配对」是纯误报（每份 12–14 条噪音，淹没真警告）；②`tree_kw_y/heart_kw_y/gather_kw_size` 这类「原语前缀+kw_*」旧键在统一版式后已无人读取，配方里写的位置静默失效；③血脉之树 `tree_top:92` 时，顶标「明渠：天给」被顶部关键词压住（xueyun beat1/2、mozong beat7）。

**本轮修复**
1. `qc.py` R2：只对「声明 chapter 且 subtitle_mode≠narrative」的配对体做字幕配对校验；自由叙事配方直接跳过，不再逐拍刷警告（违例仍按 `qc.subtitle_pairing` 配置升 error）。
2. `qc.py` 新增 R8：扫描 `*_kw_x/kw_y/kw_size` 废弃布局键并告警——这类键写了不生效，最容易骗人（策划以为调过位置）。
3. 数据清理：daode01_daoke(12)、mozong(7)、qiyun(4)、xueyun(7) 共 30 个废弃键全部删除（保留仍生效的 `big_kw_y/big_kw_size`），按各文件原缩进回写，diff 仅删除行。
4. xueyun beat1/2、mozong beat7 `tree_top:92 → 102`：顶标下移到 88，关键词底约 79，重叠消除。
5. `docs/RECIPE_GUIDE.md`：三段式 y 区改准（kw_y 默认 68、<60 压金框）；layout 参数去掉 `*_kw_*` 旧键、补废弃说明与 tree_top ≥102 的推导。
6. **上轮遗留收口**：黄金帧 ch01_plan/ch02_plan 的 9/7 帧漂移，逐帧对比确认是「粒子引擎 v2」把实心发光圆盘换成粒子环（更精致、无错位糊化），属视觉升级；已 `--update` 重建基线，5 份基线现全部 0.0% 无回归。

**回归**：全配方 12/12（0 ERROR）；5 份黄金帧全部「无视觉回归」；xueyun 8/14s、mozong 37s 静帧复核关键词与顶标不再重叠。
**遗留**
- 三份叙事配方（mozong/qiyun/xueyun）仍缺顶层 `side_text` 竖排题款（WARN）；加题款会改变右侧留白与金句排布，需单独一轮做视觉方案。
- xueyun/mozong/qiyun 各 3 支纯 keyword 收尾拍（beat9–11）连排，观感偏静；属内容节奏问题，非渲染缺陷。
