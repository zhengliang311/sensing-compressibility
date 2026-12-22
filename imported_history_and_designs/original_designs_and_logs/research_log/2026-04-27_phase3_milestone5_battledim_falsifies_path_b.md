# 2026-04-27 · Phase 3 M5: BattLeDIM 数据**证伪**Path B"通用 {L2+L3} ω=10 胜出"假设

**衔接前序**: `2026-04-26_phase3_milestone4_path_b.md` (§9 下次决策点)
**G4 决策回放**: 用户选 Path B；昨日得出 EPA + PeMS 两系统稳健 winner = {L2+L3} ω=10
**今日触发条件**: "NEON/BattLeDIM/TAMU 都先做下"

---

## 1. 今天做了什么

按昨日 §8 待办优先级：BattLeDIM 直接 .zip 下载，无需注册，是 3 个待测系统中最快可落地的。

工程：
- 新建 `sensingcompress/data/loaders/battledim.py`：解析 EPANET INP（[COORDINATES]、[PIPES] 块）+ SCADA CSV (sep=';', decimal=',')
- 新建 `scripts/path_b_battledim_cache.py`：T 105120 → 2016 (stride 52，与 PeMS 周窗口同量级)；Layer 1 = 沿管道 Dijkstra 测地距离 K-NN（fallback 欧氏）
- 跑通 `path_b_omega_scan.py` 与 `path_b_layer_subset.py` 在 BattLeDIM N=33 上

## 2. BattLeDIM 实证结果

### 2.1 ω 扫描（4 静态层）

| ε | 单层最佳 | 4 层 A 最佳 | 增益 |
|---|---|---|---|
| 0.05 | **88%** (L3 MI) | 79% (ω=0.1) | **−9pp** ❌ |
| 0.10 | **91%** (L3 MI) | 88% (ω=10) | −3pp |
| 0.20 | **97%** (L2/L3) | 97% | tie |
| 0.50 | **97%** (L1/L2/L3) | 97% | tie |

**与 EPA 失败模式相同**：BattLeDIM 静态 4 层 A 跨配置都打不过单层。

### 2.2 层子集搜索（昨日 winner 子集 + ω=10）

| ε | EPA 单层 | EPA {L2+L3} ω=10 | PeMS N=673 单层 | PeMS {L2+L3} ω=10 | **BattLeDIM 单层** | **BattLeDIM {L2+L3} ω=10** |
|---|:-:|:-:|:-:|:-:|:-:|:-:|
| 0.05 | 21.4% | **27.2%** ✅+6 | 62.4% | **70.6%** ✅+8 | **87.9%** | 84.8% ❌**−3** |
| 0.10 | 37.9% | **43.7%** ✅+6 | 89.0% | **89.9%** ✅+1 | **90.9%** | 87.9% ❌**−3** |
| 0.20 | 68.0% | 66.0% ❌ | 99.9% | 99.7% ≈ | 97.0% | 96.9% ≈ |
| 0.50 | 96.1% | 96.1% ≈ | 99.9% | 99.9% ≈ | 97.0% | 96.9% ≈ |

**脚本自身的判定**："NO multilayer subset beats single-layer on all systems" 在 ε ∈ {0.05, 0.10, 0.20, 0.50} 中**任何一个 ε 上**都不成立。

### 2.3 各系统的"私人最优"层子集（按 ε=0.05）

| 系统 | 最优单层 | 最优多层 | 多层增益 |
|---|---|---|---|
| BattLeDIM N=33 | **L3 MI 单层 88%** | {L2+L3} ω=1.0 → 84.8% | **−3pp（多层有害）** |
| EPA N=103 | L2 Pearson 21.4% | {L2+L3} ω=5/10 → 27.2% | +6pp |
| PeMS N=673 | L2 Pearson 62.4% | {L2+L3+L4} ω=5/10 → 73.7% | +11pp（含 Granger）|

**关键观察**：
1. BattLeDIM **单层 MI 已经 88%，几乎饱和**；任何多层耦合只会引入噪声。
2. PeMS 在 N=673 全规模下，**Granger 反转为正贡献** → 最优变为 {L2+L3+L4}（昨日的 N=300 结论被改写）。
3. 三系统的"私人最优"完全不同 → **不存在跨系统统一的多层配置**。

## 3. Path B "通用胜出"假设的证伪结论

按昨日 §9 决策点：
> "如果其中任何一个出问题 → 重新评估，可能转 Path C（双发现叙事）。"

**BattLeDIM = 出问题。Path B "通用 {L2+L3} ω=10" 假设证伪。**

但这不是一个完全的负面结果——以下三点仍有强叙事价值：

### 3.1 仍然立得住的发现

1. **EPA + PeMS 两系统稳健的 +6~+11pp 多层增益是真**（BattLeDIM 不破坏这一点）
2. **系统-适配多层选择是新发现**：
   - 高度结构化稀疏网络（管网 / 1D 公路）→ 单/双层就饱和
   - 中度结构化空间网络（城市-地区站点）→ 双层 (Pearson + MI) 互补显著
   - 物理流网络（公路 + 流向）→ 三层 (Pearson + MI + Granger) 最优
3. **Theorem 1' 多层框架本身有效**——只是"通用配置"不存在；存在的是**系统-自适应配置**
4. **N 规模改变最优层组**：PeMS N=300 时 Granger 是噪声，N=673 时 Granger 转为信号 → "采样密度决定哪些层信息可被提取"

### 3.2 立项书叙事的状态修正

| 立项书声明 | 今日 3 系统验证 |
|---|---|
| §1 line 41 "5 系统 85-95% 压缩" | ⚠️ ε=0.20 时 PeMS 100%、BattLeDIM 97%、EPA 68%；ε=0.05 时仅 BattLeDIM 88%；**普适性命中需 ε≥0.20** |
| §4.2 Theorem 1（单层）| ✅ 三系统都成立 |
| §4.2 Theorem 1' "多层是真正贡献" | ⚠️ 修正为：**多层在 EPA/PeMS 上有显著增益（+6~+11pp at ε=0.05），但在 BattLeDIM 上有害（饱和系统多层化引入噪声）** |
| §5.1 处方 5 层 | ❌ 实证：每系统的"必要层"不同；通用处方不存在 |

## 4. 修正后的 Path B 实施细则（v2）

> **多层 Theorem 1' 的实证版本是 system-adaptive：**
> - 单层已饱和系统（如 BattLeDIM 管网，单层 ≥ 85%）→ 用单层
> - 中度结构化系统（EPA, PeMS at moderate N）→ {Pearson + MI} 双层 ω=5~10
> - 高密度采样的物理流系统（PeMS at full N）→ {Pearson + MI + Granger} 三层 ω=5~10
> - L1（物理拓扑）和 L5（temporal slices）在 3 个系统上都不是最优层

## 5. 决策选项 — 用户选

### Option A: 转 Path C 双发现叙事（推荐）
**叙事**："多层 Theorem 1' **不**是通用工具；它是一个**系统饱和度的诊断器**"——通过测试 +Δ(多层) 是否为正，可以判断系统是否已被单层耗尽。
- 优点：负结果转正叙事；3 系统已足够；NEON / TAMU 不再是"必须等"
- 缺点：远离立项书 §1 的"普适 85-95% 压缩"主线，需要重写 abstract / Figure 1
- 工作量：~1 周写作 + 1 个补充实验（system saturation diagnostic）

### Option B: 继续 NEON + TAMU 验证 4-5 系统
**叙事**：守住 Path B，但弱化为"多层在 4/5 系统上有正增益"。
- 优点：贴近立项书原叙事
- 缺点：BattLeDIM 已是反例；多 1-2 个系统也回不到"通用 winner"
- 工作量：NEON pull + eval ~2 天；TAMU 等邮件 3-7 天

### Option C: 弱化为"多层在中等结构化系统上有效"
**叙事**：明确范围限定 EPA + PeMS 两类（"non-saturated structural systems"）。
- 优点：诚实；3 系统数据已支撑
- 缺点：投 Nat Commun 的"普适"门槛偏低
- 工作量：~3 天写作

## 6. 推荐：Option A
- 把负结果重述为"system saturation diagnostic"，对应一个新的 Figure：3 系统的"单层增益梯度 Δρ(L=1→L=k\*)"
- 可解释 BattLeDIM = 已耗尽，EPA/PeMS = 未耗尽
- 配合 Theorem 2（子模选择器）讲"为何不耗尽的系统能被多层选择器选出更好的子集"
- 维持立项书 §4.2 Theorem 1' 的核心，但把 §1 line 41 的"通用 85-95%"改为"普适存在 + 系统依赖的多层增益"

---

## 7. Git / 文件状态

```
新增：
  sensingcompress/data/loaders/battledim.py
  scripts/path_b_battledim_cache.py
  data/path_b_cache/battledim_2019_N33.pkl  (~6 MB)
  figures/path_b_layer_subset/subset_results.csv  (3 系统 45 行)
  figures/path_b_omega_scan/3sys_results.csv
```

未 commit。等用户在 §5 三选一后再 commit。

---
*下次记录：用户决策 A/B/C 之后。*
