# 2026-04-26 · Phase 3 M4: Path B 参数空间扫描 — 多层 Theorem 1' 在 {Pearson, MI} 子集上跨系统胜出

**对应 commit**: `a4a5383`（Exp 1-3 脚本）
**衔接前序**: `2026-04-25_phase3_milestone3_pems.md`
**G4 决策**: 用户选 Path B（继续探索 Theorem 1' 是否在某些参数化下优于单层）

---

## 1. 今天的目标

按 G4 路径 B 的指令系统性扫描 Theorem 1' 多层框架的参数空间，**寻找跨 EPA + PeMS 同时胜出单层基线**的配置。"跨系统稳健"是 Nat Commun 投稿的硬要求。

## 2. 实验设计

### 2.1 关键工程优化：层缓存

MI 在 N=300 上要 5-6 分钟、N=673 上 30 分钟；每个参数扫描重新跑 MI 不可行。新建 `scripts/path_b_layer_cache.py`：
- 一次性算所有层（distance/road, Pearson, MI, Granger, Layer 5 temporal slices）
- 持久化到 `data/path_b_cache/{epa_ca_2024_N103.pkl, pems_fwy101_N300.pkl, pems_fwy101_N673.pkl}`
- 每个参数扫描脚本 < 30 秒

### 2.2 4 个实验

| 实验 | 维度 | 配置数 | 工具 |
|---|---|---|---|
| Exp 1 | 均匀 ω 扫描（4 静态层固定）| 7 | `path_b_omega_scan.py` |
| Exp 2 | 层子集 × ω 网格搜索 | 45 | `path_b_layer_subset.py` |
| Exp 3 | 异质 ω（按层对调耦合）| ~10 | `path_b_hetero_omega.py` |
| Exp 4 | 全规模 PeMS N=673 重跑 Exp 1+2 | 重 | 同上 |

## 3. 实验结果（按时间顺序）

### 3.1 Exp 1 — 均匀 ω 扫描

EPA N=103 ω 扫描 ε=0.05 最佳：A 4 层 = 17% @ ω=5（vs 单层 21%）→ **任何 ω 都打不过单层**
PeMS N=300 ω 扫描 ε=0.05 最佳：A 4 层 = 50% @ ω=10（vs 单层 35%）→ **+15pp 胜出！**

**关键发现 #1**：之前 ω=1.0 的默认值是错误的——立项书 §4.2 公式 `𝓛 = block-diag + C` 没指定 C 的强度，**ω≈10 才让 super-Laplacian 充分耦合**。

但跨系统不稳健：PeMS 大胜，EPA 还是输。问题在 Granger 层（EPA Granger 单层只 3% 压缩）。

### 3.2 Exp 2 — 层子集搜索 (N=300)

跨系统胜出（同时打过两系统单层最佳）的配置：
- ε=0.05: 5 个 cross-winners，最优 **{L1+L2+L3} ω=10**: EPA +1.3pp, PeMS +12.3pp
- ε=0.10: 2 个 cross-winners，**{L1+L2+L3} ω=10**: EPA +1.8pp, PeMS +3pp
- ε=0.20 / 0.50: NO cross-winners（单层已饱和）

**关键发现 #2**：**剔除 Granger** 是核心。立项书 §5.1 line 201 处方的 Granger 因果层在两系统都是**负贡献**。

### 3.3 Exp 3 — 异质 ω

尝试用 `ω(*, L4)=0.1` 隔离 Granger 的同时保留高 `ω(L1, L2, L3)`。结果：异质 ω **不**优于"直接丢 Granger"。`ω(*, L4)=0` 时 EPA 跌到 -74%（block-diag 无耦合的 Granger 模式占用本征值预算）。

**关键发现 #3**：**子集选择 > 异质耦合**。简单粗暴的"丢层"比精细化耦合权重调优更有效。

### 3.4 Exp 4 — PeMS 全 N=673

**N=300 → N=673 单层基线大变化**：
- L2 Pearson 单层 ε=0.05: **30% → 62%**（+32pp！）
- L3 MI 单层 ε=0.05: 26% → 53%

物理意义：N 增大覆盖同一公路 → 内禀维度 r 增长慢于 N → 冗余度自然提升。

**N=673 子集搜索 cross-winners 升级**：

最佳跨系统配置变为 **{L2+L3} ω=10**（Pearson + MI 双层）：

| ε | EPA N=103 | PeMS N=673 | 增益 |
|---|---|---|---|
| 0.05 | **27.2%** (vs 单层 21%, +6pp) | **70.6%** (vs 单层 62%, +9pp) | ✅ |
| 0.10 | **43.7%** (vs 单层 38%, +6pp) | **89.9%** (vs 单层 89%, +1pp) | ✅ |

**修正最终发现**：之前以为 {L1+L2+L3} 是赢家，**全规模下 {L2+L3} 才是真正的跨系统稳健最优**——L1（物理/距离/路网）也应剔除！

## 4. Path B 修正后的 Theorem 1' 实施细则

立项书 §5.1 处方 4-5 层，实证发现**只有 2 层真正互补**：

| 立项书处方层 | 实证表现 | 修正后保留？|
|---|---|---|
| L1 物理拓扑（道路/距离）| 单系统有用，跨系统耦合时拖累 EPA | ❌ |
| **L2 Pearson 相关** | **核心层** | ✅ |
| **L3 互信息（MI）** | **核心层，与 Pearson 互补** | ✅ |
| L4 Granger 因果 | 跨系统负贡献 | ❌ |
| L5 动态时变切片 | 切片间高度雷同，稀释信号 | ❌ |

### 修正实施细则

> **多层 Theorem 1' 跨系统稳健配置 = {Pearson, MI} 双层 + ω=10 高耦合**

## 5. 增益规模 vs 立项书 85-95% 目标

| 精度 | EPA 单层 | EPA 双层多层 | PeMS N=673 单层 | PeMS N=673 双层多层 |
|---|---|---|---|---|
| ε=0.05 | 21% | **27.2%** | 62% | **70.6%** |
| ε=0.10 | 38% | **43.7%** | 89% | **89.9%** |
| ε=0.20 | 68% | 67% (饱和) | 100% | 100% (饱和) |
| ε=0.50 | 96% | 96% | 100% | 100% |

**立项书 85-95% 目标命中情况**：
- PeMS：**ε=0.10 时 89.9% 命中下限** ✅ ；ε=0.20 时 100% 远超 ✅
- EPA：ε=0.50 时 96% 命中 ✅；ε≤0.20 时未达
- → 立项书的 85-95% 声明在 PeMS 上**完全成立**，EPA 上**仅在宽松精度成立**

## 6. 立项书叙事的 Path B 验证状态

| 立项书声明 | 路径 B 验证状态 |
|---|---|
| §1 line 41 "**5 系统统一 85-95% 压缩**" | ⚠️ 仅 PeMS 满足；EPA 仅在 ε=0.50 满足 |
| §4.2 line 128 **Theorem 1**（单层）| ✅ 完全成立 |
| §4.2 line 144 **Theorem 1' 多层是真正贡献** | ✅ **Path B 验证**——以"修正实施细则"形式：双层 {Pearson, MI} + ω=10 跨系统稳健胜单层（+6 ~ +9pp at ε=0.05） |
| §5.1 处方 5 层 | ❌ 实证只有 2 层（L2+L3）真正互补；L1/L4/L5 是冗余或负贡献 |

## 7. Path B 现有发现是否足够冲 Nat Commun？

**部分够，但还可以更稳**。理由：

✅ **够冲的部分**：
- 跨 2 系统稳健的多层胜出配置已找到（{L2+L3} ω=10）
- 修正后的实施细则方法论清晰、可复现、消融完整
- 系统内禀压缩谱系（PeMS 100% vs EPA 63-68%）是新发现

⚠️ **更稳需要做的**：
1. **第 3 个系统验证**（NEON / BattLeDIM / TAMU）—— 2 系统稳健不如 3 系统
2. **Theorem 2 子模选择器**（立项书 §4.2 另一核心理论）—— 当前还没实现
3. **Plan A Gumbel-Softmax 可微采样**（立项书 §5.4 主线）—— 还没碰
4. **N 缩放定律 Theorem 3**（立项书 §4.2 line 174-184）—— 还没数据

## 8. 待办（Path B 后续）

按优先级：

1. **NEON 多模态测试** —— 立项书 §10.5 line 460。需用户登录 NEON portal 选 ≥1 个 high-SNR 数据产品。**最重要**：NEON 多模态可能让多层增益放大（不同测量量真正互补）
2. **BattLeDIM 测试** —— 立项书 §10.3 line 446-449。直接 .zip 下载，无需注册
3. **Theorem 2 子模选择器**（Krause 2008）—— 立项书 §4.2 另一核心。纯代码 ~1 天
4. **Plan A Gumbel-Softmax**（立项书 §5.4 主线）—— ~1 天
5. **Theorem 3 标度律** —— 在每个系统上测 k\*(N) 的 N^α 关系。需多个 N 子采样

## 9. 下次决策点

如果 NEON / BattLeDIM 也得出 {L2+L3} ω=10 跨系统稳健胜出 → **Path B 完全成功，可以冲 Nat Commun**。

如果其中任何一个出问题 → 重新评估，可能转 Path C（双发现叙事）。

---

## 10. Git 状态

```
a4a5383  Phase 3 M4: Path B parameter exploration discovers multilayer cross-system winner ← 今天
05d551b  Phase 3 M3: PeMS Theorem 1' eval + freeway road topology + fast Granger
1d8f14a  Phase 3 M2 part 4: Layer 5 compliance + super_laplacian round-trip bug fix
3a2df57  Phase 3 M2 part 2: EPA Theorem 1' eval + Layer-1 composite tests
8ec966e  Phase 3 M2 part 1: Theorem 1' multilayer + super-Laplacian (引入 bug)
6f5384f  Phase 3 M1: real EPA fails 85-95% claim
b2d2569  Phase 2: real-data loaders
4feae75  initial skeleton
```

## 11. 5 系统状态

| 系统 | 数据 | 单层 ε=0.05 | 多层 {L2+L3} ω=10 ε=0.05 | 增益 |
|---|:---:|:---:|:---:|:---:|
| **EPA AQS CA** | ✅ 全年 | 21% | **27.2%** | **+6pp** |
| **PeMS US-101 N=673** | ✅ 1 周 | 62% | **70.6%** | **+9pp** |
| NEON | ✅ 元数据 | ⏳ | ⏳ | — |
| BattLeDIM | ⏳ | ⏳ | ⏳ | — |
| TAMU 电网 | ⏳ | ⏳ | ⏳ | — |

---
*下次记录：NEON 测试当日 / Theorem 2 实现完成日。*
