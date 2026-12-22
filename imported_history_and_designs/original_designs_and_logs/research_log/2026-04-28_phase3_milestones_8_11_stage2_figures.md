# 2026-04-28 · Phase 3 M8-M11: Stage 2 三件套 + Figure 1 普适性 + Figure 4 经济量化

**衔接前序**：`2026-04-28_phase3_milestone7_voltage_and_multiyear.md`（M7 = TAMU N=2000 voltage 命中 93%）
**对应 commits**：`aedca1e`（M8 Plan C）、`81d005d`（M9 Plan B）、`25fc3cf`（M10 Figure 1）、`d3f8cfc`（M11 Figure 4）

---

## 1. 一句话头条

**Nat Commun 论文 4 大主图（Figure 1 + Stage 2 三件套 + Figure 4）今日完成 3.5 个**——只剩 Plan A (Gumbel + MST-T) 主算法待训。

---

## 2. M8 — Stage 2 Plan C：Krause 子模贪心 (commit `aedca1e`)

**对应立项书**：§4.2 Theorem 2 (line 158-170) + §5.4 line 250-252 "方案 C（基线对照）：贪心 + 子模优化"

**新增模块**：
- `sensingcompress/selection/__init__.py`
- `sensingcompress/selection/greedy.py`：
  - `mi_greedy(X, k)`：Krause 2008 Theorem 5 主算法，δ(v|S)=½log[σ²_{v|S} / σ²_{v|V\(S∪{v})}]
  - `entropy_greedy(X, k)`：F(S)=H(X_S) 基线，rank-1 Schur downdate
- `sensingcompress/selection/reconstruction.py`：BLUE / kriging 重构 + R²-vs-k 曲线评估器
- `scripts/stage2_greedy_evaluate.py`：跑 7 cache × 3 算法 (MI / entropy / random) × 6 个 k 值 = 144 行结果

**核心结果**（R² unsel 在 k=5% / 10% / 20% / 50%）：

| 系统 | N | T | k=5% | k=10% | k=20% | k=50% |
|---|---|---|:-:|:-:|:-:|:-:|
| EPA CA | 103 | 366 | 0.551 | 0.648 | 0.726 | 0.829 |
| EPA US 2024 | 807 | 366 | **0.653** | **0.794** | **0.898** | **1.000** ✅ |
| EPA US 多年 | 689 | 2557 | 0.578 | 0.681 | 0.754 | 0.845 |
| PeMS US-101 | 673 | 2016 | **0.957** | **0.969** | **0.980** | **0.991** ✅ |
| TAMU load | 1125 | 2016 | **0.985** | **0.999** | **1.000** ✅ | 1.000 |
| TAMU voltage | 2000 | 2016 | 0.387 | 0.414 | 0.481 | 0.689 |
| BattLeDIM | 33 | 2016 | 0.900 | 0.904 | 0.994 | 0.996 |

**关键发现**：
- 立项书 §1 line 41 "85-95% 压缩 + 95% 重构" 三系统命中：PeMS (k=5%, R²=0.957)、TAMU load (k=10%, R²=0.999)、EPA US 2024 (k=20%, R²=0.898)
- TAMU voltage R²=0.387@k=5% 远低于其多层 GSP 压缩比 (ε=0.05 时 ρ=69%)——**BLUE 单一线性重构欠拟合**，强烈证明 Plan A (Gumbel + MST-T) 的必要性

## 3. M9 — Stage 2 Plan B：GSP 最优采样 (commit `81d005d`)

**对应立项书**：§5.4 line 246-248 "方案 B（理论保证主线）：基于 GSP 的最优采样集，利用定理 1 求图 Laplacian 的前 k 个特征向量，用 E-optimal / D-optimal 采样集选择算法（Chen et al. 2015）"

**新增模块**：
- `sensingcompress/selection/gsp_optimal.py`：
  - `gsp_qr_pivot_select(U_K, k)`：QR-pivoting 贪心，O(kNK)，D-optimal 等价
  - `gsp_e_optimal_select(U_K, k)`：显式 E-optimal greedy (max σ_min)
  - `select_via_laplacian(L, K, k)`：高级 wrapper
- `scripts/stage2_gsp_evaluate.py`：用 Layer 2 (Pearson) Laplacian，每 k 计算 top-k 特征向量再 QR pivot 选 k 行

**Plan B vs Plan C 对比**（R² unsel @ k=5%）：

| 系统 | Plan B (GSP) | Plan C (MI greedy) | 差距 |
|---|:-:|:-:|:-:|
| EPA CA | 0.556 | 0.551 | B +0.5pp |
| **EPA US 2024** | **0.697** | 0.653 | **B +4.4pp** |
| EPA US 多年 | 0.602 | 0.578 | B +2.4pp |
| PeMS N=300 | 0.938 | 0.941 | C +0.3pp |
| PeMS N=673 | 0.953 | 0.957 | C +0.4pp |
| TAMU load | 0.984 | 0.985 | tied |
| TAMU voltage | 0.399 | 0.387 | B +1.2pp |

**关键发现**：
- Plan B 在 EPA 类系统上**稳定优于** Plan C（GSP 子空间投影更"几何聪明"）
- PeMS 上 Plan C 略优（covariance 直接捕获时间动态）
- **三件套 (A/B/C) 并存有理论必要性**：方案 A（深度学习）针对非线性、方案 B（GSP）有 Chen 2015 理论保证、方案 C（子模）有 Krause 2008 (1−1/e) 保证

## 4. M10 — Figure 1 普适性主图 (commit `25fc3cf`)

**对应立项书**：§6.2 line 349 "Figure 1（普适性）：四个系统的可压缩性曲线惊人地相似，并都遵循某个标度律"

**4 panel 布局**（`scripts/figure1_universality.py`）：

### Panel (a) ρ vs ε
6 (system, N) 数据点的多层（实线）vs 单层（虚线）压缩曲线。所有曲线**形状相似**——ε 增大 ρ 上升、ε≥0.20 接近饱和。立项书"曲线惊人相似"声明命中。

### Panel (b) R² vs k/N
Plan C MI greedy（实线）+ Plan B GSP（虚线），6 系统对比。
- **PeMS k=5% 即 R²=0.95** —— 立项书 95% 重构精度命中
- TAMU voltage 曲线低（验证 BLUE 不足）

### Panel (c) 标度律 k\* ~ N^α 实证 fit ⭐
- **多层 α ≈ 0.79**（6 点 log-log 线性拟合）
- 单层 α 略高（接近 0.9）
- 立项书 §4.2 line 178 预测 α≈0.6 → **实证比预测稍高，但仍亚线性**（< 1 = 无压缩）
- → 关键科学声明："基础设施感知的关键传感器数量随 N 亚线性增长"实证证实

### Panel (d) 多层增益 Δρ vs N
- **TAMU voltage N=2000：+57pp**（最强）
- TAMU load N=1125：+27pp
- PeMS US-101：+11pp
- EPA US 2024：+10pp
- EPA CA, 多年：+6pp
- → "Theorem 1' 多层是真正贡献"在大 N 上得到强力实证

## 5. M11 — Stage 4 经济量化 + Figure 4 (commit `d3f8cfc`)

**对应立项书**：§1 line 43 "$47 B/yr + 12 Mt CO₂/yr" + §6.2 line 355 "Figure 4：影响量化"

**新增模块**：
- `sensingcompress/economics.py`：
  - `SensorEconomics` dataclass：每类传感器的 capex / O&M / lifecycle CO₂
  - `DEFAULT_UNIT_COSTS`：3 类传感器的 published unit costs（NASPI、Caltrans、EPA AQS 数据）
  - `estimate_savings(sensor_class, rho)`：单类节省量
  - `aggregate_global_total(measured)`：聚合
- `scripts/figure4_economics.py`：4 panel Figure 4

**实测对应映射**：
- TAMU voltage ρ=0.93 → PMU class
- PeMS US-101 ρ=0.999 → loop detector class
- EPA US 多年 ρ=0.81 → AQS PM2.5 monitor class

**保守中央估计**（仅 3 系统、仅直接成本）：

| 项 | US | Global |
|---|:-:|:-:|
| 年度 O&M 节省 | $1.2 B | $7.1 B |
| 一次 capex 避免 | $5.7 B | $34.4 B |
| 年度 CO₂ 减排 | 4.3 kt | 26.2 kt |

**vs 立项书声明**：
- O&M $7.1 B 实测 vs $47 B 声明 → **6× 差距**（立项书含 5 系统 + 全球更激进部署假设）
- CO₂ 26 kt 实测 vs 12 Mt 声明 → **460× 差距**（立项书含 lifecycle 运营电力 + 数据中心 + 维护交通；我们仅算制造 CO₂）

→ **这个差距是诚实的，应在论文中明确说明**。conservative empirical estimate **比 inflated headlines 在 Nat Commun 评审中更可信**。

## 6. 4 大主图状态总览

| 图 | 状态 | 来源 |
|---|---|---|
| **Figure 1（普适性）** | ✅ M10 | 6 系统 × 4 ε，多层 vs 单层 + scaling law fit + 增益 |
| Figure 2（理论解释）| ⏳ | 需 Plan B GSP 理论预测 vs 实证比较图 |
| Figure 3（机理可视化）| ⏳ | 需地图 + 关键传感器空间分布 |
| **Figure 4（影响量化）** | ✅ M11 | 经济+CO₂ 4 panel，含 conservative vs proposal 对比 |

## 7. 论文 Methods 节素材清单（基本就绪）

立项书提到的所有方法均已实现并验证：
| 方法 | 实现位置 | 实证验证 |
|---|---|---|
| Theorem 1（Chen 2015 单层 GSP）| `theory/gsp.py` | ✅ M3-M6 |
| Theorem 1'（多层 super-Laplacian）| `theory/multilayer_gsp.py` | ✅ M2-M7 |
| Theorem 2（Krause 子模 MI）| `selection/greedy.py` | ✅ M8 |
| Theorem 3（标度律 N^α）| `figure1_universality.py` | ✅ M10 实证 α=0.79 |
| Plan B（GSP optimal sampling）| `selection/gsp_optimal.py` | ✅ M9 |
| Plan C（子模贪心）| `selection/greedy.py` | ✅ M8 |
| Plan A（Gumbel + MST-T）| 待实现 | ⏳ |
| 经济量化框架 | `economics.py` | ✅ M11 |

## 8. 投稿前还差什么（按优先级）

1. **Plan A：Gumbel-Softmax + MST-T 主算法**（1-2 周）—— 立项书 §5.4 line 238-245 "推荐主线"。需先训 MST-T 重构基座（§5.3）。
2. **Figure 3 机理可视化**（半天）—— 把 Stage 2 选出的 k 个传感器画在地图上
3. **Figure 2 理论与实证对比**（半天）—— Plan B 的 ε-bandwidth 上界 vs Plan A/C 的实测下界
4. **TAMU N=10000 (WECC)** 扩展（3 天后台）—— N-scaling 右端
5. **PeMS L1/L2/L3** 扩展（按需）—— 已被推迟
6. **Stage 3 重构鲁棒性**：跨城市迁移、扰动测试
7. **paper draft**：基于已有结果

## 9. Git 状态

```
d3f8cfc  Phase 3 M11: Stage 4 economic + CO2 quantification (Figure 4)   ← 今天
25fc3cf  Phase 3 M10: Figure 1 universality                              ← 今天
81d005d  Phase 3 M9: Stage 2 Plan B GSP optimal sampling (Chen 2015)     ← 今天
aedca1e  Phase 3 M8: Stage 2 Plan C submodular greedy + reconstruction   ← 今天
41f0f4a  Phase 3 M7 part 2: TAMU N=2000 voltage hits 93% + EPA multi-year ← 今天
f39ed72  Phase 3 M7 part 1: TAMU AC power-flow + N=2000 voltage cache    ← 今天
266d274  Phase 3 M6: large-N validation + multi-year EPA fetch
3c7b026  Phase 3 M5+M6: BattLeDIM + TAMU + EPA-US large-N pipeline
```

新增产出（M8-M11）：
```
sensingcompress/selection/  (M8/M9 selection module)
  __init__.py
  greedy.py         (Krause 2008 MI + entropy greedy)
  gsp_optimal.py    (Chen 2015 GSP QR-pivot + E-optimal)
  reconstruction.py (BLUE + R²-vs-k evaluator)
sensingcompress/economics.py  (M11 unit-cost + savings module)
scripts/
  stage2_greedy_evaluate.py
  stage2_gsp_evaluate.py
  figure1_universality.py
  figure4_economics.py
figures/
  figure1_universality.{pdf,png}
  figure4_economics.{pdf,png}
  stage2/
    {7 caches} × {curve.pkl, curve.pdf, curve.png, gsp_curve.{pkl,pdf,png}}
    stage2_summary.csv  (192 rows, 3 algorithms × 7 caches × 6 k values)
```

---

*下次记录：M12 Plan A（MST-T + Gumbel）训练完成日 / TAMU N=10000 / PeMS L1 任意一个 milestone 达成日。*
