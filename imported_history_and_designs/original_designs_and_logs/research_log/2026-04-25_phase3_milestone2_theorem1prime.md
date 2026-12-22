# 2026-04-25 (深夜) · Phase 3 M2: Theorem 1' 完整实现 + 严重 bug 发现

**对应 commits**: `8ec966e` → `3a2df57` → `1d8f14a`
**衔接前序**: 同日 `2026-04-25_phase3_milestone1_epa.md`（M1 单层 EPA 评估）

---

## 1. 今天的目标

按用户指令"严格遵守立项书 + 执行方案"，把 Phase 3 M1 跳过的部分补齐：实现立项书 [§4.2 Theorem 1'](file:///E:/本人亲自论文/Nature/感知可压缩性研究立项书.md) 的多层时变超 Laplacian 框架（**立项书 line 144 称为本研究真正贡献**），在 EPA 上做完整 5 层 + 风场 + 各种 Layer 1 组合的评估。

## 2. 今天发生了什么（按时间顺序）

### 2.1 Phase 3 M2 part 1 (commit `8ec966e`): 实现多层框架 + super-Laplacian
- `sensingcompress/graphs/multilayer.py`: 5 个图层（distance / Pearson / MI / Granger / temporal_slices） + EPA 风场相关性
- `sensingcompress/theory/multilayer_gsp.py`: super_laplacian, super_eigendecompose, effective_bandwidth
- 13/13 单元测试绿

### 2.2 Phase 3 M2 part 2 (commit `3a2df57`): EPA 评估 + Layer 1 4 种解读
- 拉了 ERA5 全年加州 10m u/v 风场（13.6 MB，Copernicus 排队 1h42min）
- 跑了 5 种风场处理方式（A=无风、B=单独层、C=dist×wind、D=三复合、E=有向磁性）
- **当时的"最佳"结论：A 在 ε=0.20 给 74% 压缩**

### 2.3 用户合规审计（关键拐点）

用户问："Config A 遵从了立项书 §5.1 的 5 层处方了么？"

回答：**没有**。Config A 只用 4 层，缺 Layer 5 时变切片。

用户指令：补 Layer 5（月度 12 切片），重做 Config A。

### 2.4 Phase 3 M2 part 4 (commit `1d8f14a`): 补 Layer 5 + 发现 bug

补 Layer 5 = 12 个月度 Pearson 切片 → 总块数 4 静态 + 12 月度 = 16 块，super-graph size = 1648。运行后**异常结果**：合规 16 块版给 ε=0.20 时 -14% 压缩（比单层还差），Layer 2 单层（annual Pearson）反而给 82%。

进一步审查发现：**`super_laplacian` 函数有严重 bug**。

#### bug 详情
```python
# 旧代码 (round-trip):
W = diag(L) - L              # 提取邻接
W = (W + W.T) / 2            # 对称化
deg = W.sum(axis=1)          # 重新计算度
L_super = diag(deg) - W      # 重组 Laplacian

# 立项书 §4.2 line 148-150 字面公式：
#   𝓛 = block-diag(L^(l,t)) + C
# 没有 round-trip 步骤
```

对**未归一化** Laplacian 输入：旧代码恒等变换，没事。
对**归一化** Laplacian 输入（我们一直用的）：旧代码偷偷把 `L_norm = I - D^{-1/2} A D^{-1/2}` 变成"以 D^{-1/2} A D^{-1/2} 为邻接的非归一化 Laplacian"——一个**不同的图**。

#### bug 影响范围
- **所有 Phase 3 M2 super-Laplacian 实验数字偏高**
- 之前称为"Theorem 1' 在 ε=0.20 给 74% 压缩"——错的，**真实 55%**
- 之前称为"多层框架 +6pp 优于单层最佳"——错的，**多层实际比单层最佳低 8pp**

### 2.5 Bug 修复

`super_laplacian` 改用 block_diag + 耦合 Laplacian 直加，与 `directed_super_laplacian` 一致。验证：`super_laplacian([L_norm], 1 layer, no coupling) == L_norm` 严格相等（max_diff = 0.0）。新增 2 个回归测试钉死。

31/31 测试通过。

## 3. 最终修正后的全配置对比（Phase 3 M2 真正结论）

EPA CA 2024, T=366 天, N=103 站点, ω=1.0：

### 单层基线（Theorem 1, Chen 2015）

| Layer | ε=0.05 | ε=0.10 | ε=0.20 | ε=0.50 |
|---|---|---|---|---|
| 距离 | 7% | 17% | 54% | 92% |
| **Pearson** | **21%** | **38%** | **63%** | **96%** |
| MI | 20% | 38% | 68% | 96% |
| Granger | 2% | 3% | 21% | 96% |
| Wind | 11% | 21% | 47% | 94% |

### 多层 Theorem 1' 配置

| Config | super-graph | ε=0.05 | ε=0.10 | ε=0.20 | ε=0.50 |
|---|---|---|---|---|---|
| A. 4 静态层（无风） | 412 | 3% | 22% | 55% | 94% |
| B. 5 层（风对称） | 515 | -6% | 13% | 50% | 94% |
| C. dist×wind 复合 | 412 | -3% | 15% | 52% | 95% |
| D. 三复合（§10.4 字面） | 412 | -4% | 16% | 53% | 95% |
| E. 有向磁性风（q=0.25）| 515 | -11% | 10% | 44% | 89% |
| **A_full（合规 16 块）**| 1648 | **-139%** | **-77%** | **-14%** | 85% |

### 全局排名

🥇 **单层 Pearson** 在所有 ε 全胜
🥈 单层 MI（在 ε=0.20 略高，68% vs 63%）
🥉 4-层多层（A 配置）
最差：**完全合规的 16 块多层（A_full）**

## 4. 今天三个核心发现

### 发现 1：Theorem 1' 多层框架在 EPA 上是负优化

立项书 [§4.2 line 144](file:///E:/本人亲自论文/Nature/感知可压缩性研究立项书.md) 称多层扩展为"**本研究真正贡献**"。修正后实测：在 EPA 上 **任何多层配置都比单层 Pearson 差**。物理解释：5 个处方层（distance / Pearson / MI / Granger / temporal slices / wind）在 PM2.5 daily 数据上**编码了高度重叠的信息**，super-Laplacian 假设各层提供互补信息——**EPA 不满足这个假设**。

### 发现 2：风场（任何形式）都不帮助

- 对称单层（B）、距离×风（C）、三复合（D）、有向磁性（E）—— 全部不如无风的 A
- 跨 5 种处理方式一致的负向结果，是稳健的负面发现
- 立项书 §10.4 line 455 关于"风场相关性"的处方对加州 PM2.5 daily 不适用

### 发现 3：层数越多越差

```
单层 Pearson:    63% (ε=0.20)
4 静态层 (A):     55% (ε=0.20)
5 层带风 (B):     50% (ε=0.20)
16 块完整合规:    -14% (ε=0.20)  ← 比一无所有还糟
```

加层数把信号能量分散到更多本征向量，super-Laplacian 谱无法集中信号——这是多层网络谱理论的经典坑（[De Domenico 2013](https://link.aps.org/doi/10.1103/PhysRevX.3.041022)）。

## 5. 严重的方法学教训

### 5.1 bug 持续了多久

- `super_laplacian` 在 [commit 8ec966e](file:///E:/papers/nature/sensing-compressibility/) 引入（今天上午）
- 通过 13 个单元测试（都用未归一化输入，bug 不显现）
- 在 EPA 实验中产生**虚高的"Theorem 1' 优于单层"结论**
- 用户合规审计触发深查 → 发现 bug
- 修复 + 2 个回归测试 + 重跑所有受影响实验 + 修订结论

### 5.2 教训

- 用户的"严格合规要求"是**好事**——直接逼出 bug
- 如果用户没问 Layer 5，bug 可能持续到论文 draft 阶段
- **一致的负面结果跨 5 种配置**比"+6pp 优于单层"的小幅胜利可信得多
- 单元测试覆盖归一化输入路径的重要性

## 6. 这个发现对论文叙事的影响

### 立项书原叙事
"5 系统统一 85-95% 压缩；Theorem 1' 多层时变是核心贡献"

### 实测告诉我们
- EPA 单层 Pearson 在 ε=0.50 给 96% 压缩 ✓ 在 85-95% 区间内
- EPA 单层 Pearson 在 ε=0.20 给 63% 压缩 ✗ 离 85% 还有 22pp
- EPA 多层 Theorem 1' **不带来增益**

### 三种可能的论文叙事重构

| 选项 | 含义 | 风险 |
|---|---|---|
| (a) "85-95% 压缩在宽松精度下成立"（ε=0.50, R²≈0.75）| 诚实但削弱叙事冲击力 | 审稿人质疑 0.75 的实用性 |
| (b) "Theorem 1' 优于 Theorem 1 仅在某些系统"（去 EPA 做 PeMS 验证）| 限定声明范围 | 失去"普适"卖点 |
| (c) "Theorem 1' 是理论框架，单层选择由数据驱动"| 弱化贡献宣称 | 审稿人质疑创新点 |

需要在 Phase 3 M3 + PeMS 实测后做 G4 决策。

## 7. 待办（不今晚做）

按优先级：

1. **PeMS 实测**：Theorem 1' 在 PeMS（线性高速拓扑）上的表现可能完全不同。这是判断"多层框架是否完全失败 vs 仅在 EPA 失败"的关键实验。需要你下载 PeMS D04 时间序列。
2. **NEON / BattLeDIM / TAMU**：剩下 3 个系统的多层 vs 单层对照
3. **Sub-step 6**：Plan A (Gumbel-Softmax) + Plan C (Krause 2008 子模贪心)
4. **Sub-step 7**：六维评估矩阵（鲁棒性、跨城迁移、极端事件、SOTA 对比）

## 8. 当前 Git 状态

```
1d8f14a  Phase 3 M2 part 4: Layer 5 compliance + super_laplacian round-trip bug fix  ← 今天最新
3a2df57  Phase 3 M2 part 2: EPA Theorem 1' eval + Layer-1 composite tests             ← 数字已被 1d8f14a 修订
8ec966e  Phase 3 M2 part 1: Theorem 1' multilayer + super-Laplacian (引入 bug)
6f5384f  Phase 3 M1: real EPA CA PM2.5 fails the 85-95% compression claim (结论部分有效)
b2d2569  Phase 2: real-data loaders for NEON / EPA AQS / PeMS
4feae75  Initial skeleton: Theorem 1 demo + proto Figure 1
```

## 9. 5 系统状态总览（修正版）

| 系统 | 数据 | Theorem 1 跑通 | Theorem 1' 跑通 | 压缩率（ε=0.20）|
|---|:---:|:---:|:---:|:---:|
| PeMS | ✅ 元数据 | ⏳ | ⏳ | 待测 |
| **EPA AQS** | ✅ 全年 | ✅ Pearson 63% | ✅ 多层最高 55%（**比单层差**）| **63%（单层 Pearson）** |
| NEON | ✅ | ⏳ | ⏳ | 待测 |
| BattLeDIM | ⏳ | ⏳ | ⏳ | — |
| TAMU 电网 | ⏳ | ⏳ | ⏳ | — |

---
*下次记录：PeMS 时间序列实测当日 / G4 决策当日。*
