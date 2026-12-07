# 统一动效形态库（MOTION_FORMS）

> 2026-12-07 风格统一落地。回应反馈：「中间那块风格不统一，什么都有，很难看，效果还不好」。

## 核心原则：形态可变，粒子语言不变

调研三个独立来源得到同一结论（详见文末）：

- GitHub **Starflow**：同一批星星贯穿 galaxy→rails→cursor→knot，形态变、粒子语言不变
- 抖音 **particle-form-morph**：一个粒子引擎跑 8 种形态（球/环/双螺旋/黑洞/折叠/纠缠…），三套色板
- GitHub **awesome-libs 2026**：风格一致 = JSON 预设统一 + 确定性逐帧可复现 + lint/snapshot 守门

因此本项目**不引入新渲染库**（Three.js 等依赖窗口环境，与逐帧渲染管线不符），
而是把 `effects3d.py` 粒子引擎确立为正文拍唯一视觉语言：

| 统一项 | 值 | 来源 |
|---|---|---|
| 渲染 | `fx3d.draw_cloud` 双层辉光点（外晕+亮核，近大远小） | 引擎既有 |
| 色板 | 熔金 `draw_cloud(color=金, hi=亮金)`，亮星只作小面积高光 | style.json asset_norms |
| 运动 | motion.py 统一曲线（spring 入场 / ease_in_quad 退场 / 0.5Hz 呼吸） | style.json motion 节 |
| 几何 | 单位坐标建模 + `project(scale=物理半径)` 透视投影 | effects3d.py |
| 密度 | 正文形态 400±100 粒子铺 60~90px 半径（参考 gather 成功手感） | 实测调优 |

## 形态 × 语义映射表

| 形态 | 原语 kind | 语义 | 构造函数 |
|---|---|---|---|
| 星核球体 | gather | 聚焦/开场 | `fibonacci_sphere` |
| 倾斜星环 | gather | 环转/周期 | `ring_cloud` |
| 双星互绕 | gather | 对立统一 | `fibonacci_sphere` ×2 |
| 螺旋星系 | container | 生发/涌出 | `spiral_galaxy` |
| 黑洞吸积盘 | container(deep) | 深不可测/归藏 | `blackhole_disk` |
| 双环交叉轨道 | armillary | 仪器/运转/规则 | `orbital_rings` |
| 罗盘线稿 | armillary(style=luopan) | 方位/堪舆（**保留特例**：刻度语义粒子无法替代，且线稿工整与封面书法同语言） | 引擎线稿 |
| 粒子涟漪星盘 | flow(style=rings) | 扩散/回响/传播 | `stream_band` |
| 太极+粒子涟漪 | flow(style=fork) | 同出异名 | 资产 + `stream_band` |
| 粒子流束/桥 | flow(默认) / hook | 导流/硬抢/转移 | `bridge_pair` |

血脉类具象原语（`tree/heart/meridian/overflow`）为魔宗叙事专属，不参与道德经配方
（QC R7 对带 `chapter` 的配方自动告警）。

## 新增形态的方法（流程）

1. 在 `effects3d.py` 加一个构造函数：返回 `(pts[N,3] 单位坐标, lum[N])`，
   需要分组旋转再加一个 id 数组（参考 `orbital_rings` 的 ring_id）
2. 在 `engine.py` 的原语函数里走统一路径：`_center_halo → _fx_starfield → rotate → project(scale=物理半径) → draw_cloud`
3. **参数换算**：先想好物理像素（如环半径 60px），再定 `scale`；粒子密度按面积估算
   （60px 半径 ≈ 400 粒；堆成实心球一定是 scale 给小了 5~10 倍）
4. 在 `style.json → motion.visual_language.forms` 登记形态名和语义
5. 静帧验证 3 个时刻（入场 30% / 中段 60% / 收尾 90%）确认有结构感、无实心团块

## 反面清单（每次调参必查）

- ❌ 两环同轴嵌套不同俯仰 → 投影叠成同心圆/鬼脸——环间必须预旋呈 X 交叉
- ❌ 爆闪/高光画大实心椭圆 → 白块感——亮核半径 ≤8px + 外圈薄晕 + outline 光环
- ❌ 核粒子半径 <15px 还塞上百粒子 → 糊成一坨
- ❌ 桥/束粒子 alpha <0.8 → 断桥感
- ❌ 同 kind 显式写死 kw_variant → 画面雷同（QC R7' 已拦）

## 出处

- Starflow: https://github.com/Win-Hao/starflow （三轴 starflow.js 引擎，OpenAI Astra 同构）
- awesome-libs: jairotorregrosa/jaiskills `motion-design/references/awesome-libs.md`（2026-09 校验）
- 抖音模板：MotionGit `particle-form-morph-v1`（深黑底+星云+拖尾泛光+绕轴旋转，8 形态）
- 抖音运营反面证据：单条视频动态效果 >3 种会被推荐降权——「什么都有」不只是审美问题
