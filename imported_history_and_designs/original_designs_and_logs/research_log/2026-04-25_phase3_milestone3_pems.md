# 2026-04-25 (深夜) · Phase 3 M3: PeMS 实测 + 多层框架二次否定 + 叙事路线图

**对应 commit**: `05d551b`
**衔接前序**: `2026-04-25_phase3_milestone2_theorem1prime.md`（Theorem 1' bug 修复）

---

## 1. 今天的目标

按 Phase 3 M2 收尾时的 G4 决策预告，下载 PeMS US-101 一周 5-min 数据，验证多层 Theorem 1' 框架在"线性高速拓扑"上**是否成立**。这是叙事**生死决策**的关键数据点。

## 2. 今天发生了什么

### 2.1 PeMS 数据获取
- 用户从 PeMS Data Clearinghouse 下载 D04 5-min station 文件（2026-04-13 ~ 04-19 一周）
- 7 个 .txt.gz 文件 × 各 ~28 MB = ~200 MB
- 元数据（之前已有）: 3905 stations，2291 mainline，673 在 Fwy 101

### 2.2 PeMS 5-min loader（commit `05d551b` 第一部分）
- `load_station_5min_day` / `load_station_5min_range`: 解析 PeMS headerless .txt.gz 文件
- 1 天 D04 = 1.12M 行，3905 站 × 288 timesteps，3.8 秒装载

### 2.3 第一次跑 PeMS（"99% 压缩"狂欢）
**最初配置**：
- N=300 子采样（沿 Abs_PM 等距）
- Layer 1 = Haversine K-NN 距离图（σ=2km）
- log(1+flow) 预处理
- Layer 5 = 7 个日度 Pearson 切片
- ω=1.0 super-Laplacian 耦合

**结果（修正后撤回）**：

| Config | ε=0.05 | ε=0.10 | ε=0.20 | ε=0.50 |
|---|---|---|---|---|
| L1 距离 | 25% | 61% | 99% | 99% |
| L2 Pearson | 30% | 77% | 99% | 100% |
| **A: 4 静态多层** | **41% ⭐** | 77% | 99% | 100% |

**当时声称**：Theorem 1' 在 PeMS 严格精度（ε=0.05）首次显著超越单层（41% vs 30%，+11pp）。立项书"真正贡献"在 PeMS 上得到验证。

### 2.4 用户合规审计（关键拐点 #2，跟前一阶段类似）

用户问："你这些配置遵从了立项书 + 执行方案吗？继承了 EPA 测试配置吗？"

我自查后发现 **6 个合规缺口**：

| 缺口 | 立项书/方案处方 | 我的实现 | 严重程度 |
|---|---|---|---|
| **1** | §5.1 line 198 "**道路连接**"；§10.1 line 434 用 OSMnx 构建路网 | Haversine K-NN 距离图 | **高** |
| 2 | σ_km 应统一 | EPA 50km / PeMS 2km | 中 |
| 3 | 预处理应一致 | EPA 原始 / PeMS log(1+flow) | 中 |
| **4** | Granger 标准方法 | 我的 vectorized OLS（**未在 EPA 上对照过**）| **高** |
| 5 | Layer 5 时间尺度 | EPA 12 月度 / PeMS 7 日度 | 低 |
| 6 | 全数据测试 | PeMS 子采样到 N=300 | 中 |

用户选择修复关键 2 项（缺口 1 + 4）—— **30 分钟方案**先看是否颠覆结论。

### 2.5 缺口 4 修复：Granger 数值对照
- 写控制实验：8 变量 VAR 真实因果链 0→1→2，其他独立
- fast Granger vs statsmodels 对每个候选边比较 -log10 p
- **结果**：所有强因果对（0→1, 1→2, 0→2 间接）数值匹配（差 ≤ 0.003 in -log10 p 单位）；marginal 边差异 0.1-0.7 在 -log10 p 范围内可接受
- 数学解释：fast 用 Granger 1969 联合 F 检验（df1=max_lag），statsmodels 每个 lag 单独检验取 min-p；两种都是教科书标准 Granger
- **缺口 4 关闭** ✅

### 2.6 缺口 1 修复：路网拓扑

**新实现** `freeway_topology(Fwy, Dir, Abs_PM, k=4, sigma_pm=1.0)`：
- 仅同 (Fwy, Dir) 内沿 Abs_PM 顺序连接 k 个上下游邻居
- 不同方向 / 不同高速的 station **不直接连接**
- 是 OSMnx 路网图在 mainline-only 子集上的精确等价

逻辑检查：US-101 双向 N+S，每个方向上 station 沿 Abs_PM 单调排序。N 方向的 station 不直接连 S 方向（除非通过立交，但立交是 FF 类型 detector，已被 mainline 过滤排除）。

**重跑 PeMS**：

| Config | ε=0.05 距离→路网 | ε=0.10 距离→路网 | ε=0.20 | ε=0.50 |
|---|---|---|---|---|
| **L1** | **25% → 35%** ⬆ | **61% → 74%** ⬆ | 99% → 97% | 99% → 100% |
| L2 Pearson | 30% (不变) | 77% | 99% | 100% |
| L3 MI | 26% | 69% | 99% | 100% |
| L4 Granger | 9% | 54% | 99% | 100% |
| **A: 4 静态多层** | **41% → 34%** ⬇ | **77% → 74%** ⬇ | 99% | 100% |
| A_full (含 Layer 5) | 0% → -6% | 59% → 54% | 99% | 100% |
| Layer 5 单独 | 15% | 68% | 99% | 100% |

→ **L1 路网拓扑大幅优于距离 K-NN**（+10-13pp）。
→ **多层 vs 单层的关系颠倒**：之前 A=41% > L2=30%（多层胜 +11pp），修正后 A=34% < L1=35%（单层胜 +1pp）。
→ "Theorem 1' 在 PeMS 严格精度上的优势"**消失**。

## 3. 综合修正后的双系统结论

| 系统 | 拓扑 | 最佳单层 (ε=0.20) | 最佳多层 (ε=0.20) | 立项书目标 (85-95%) |
|---|---|---|---|---|
| PeMS US-101 | 1D 沿高速 | **99%** (L1 road / L2 Pearson) | 99% (A 4 静态) | ✅ 远超 |
| EPA CA | 2D 散点 | 63% (L2 Pearson) | 55% (A 4 静态) | ❌ 未达 22pp |

**统一规律（跨 2 系统）**：
1. **Theorem 1 单层 GSP** 已达系统内禀压缩极限
2. **Theorem 1' 多层框架** 无显著增益（在 ω=1.0 + 立项书 5 层处方的固定参数化下）
3. **系统内禀压缩率谱系**：1D 线性拓扑 99%，2D 散点拓扑 63%——36pp 的拓扑维度差异

## 4. 立项书叙事重大冲击

立项书 [§4.2 line 144](file:///E:/本人亲自论文/Nature/感知可压缩性研究立项书.md) 原文：

> "**定理 1' (多层时变图扩展，本研究真正贡献)**"

实测打脸：跨 EPA + PeMS 两个真实系统，**多层框架在 ω=1.0 + 立项书 5 层处方下不带来增益**。

⚠️ **限定**：我们只测了 ONE 种参数化。还没试 ω 扫描、可学习耦合、Theorem 2 子模选择器、Plan A Gumbel-Softmax。结论"多层无用"是**初步**而非定论。

## 5. 叙事路径图（待用户决定）

按 Phase 3 M2 触发的 G4 警报，结合今天 PeMS 数据，4 条 Nature 子刊路径：

| 路径 | 工作量 | 风险 | 仍可冲 Nat Commun? |
|---|---|---|---|
| **A. 叙事重构 → "系统内禀压缩谱系"为核心** | 低（叙事即可）| 低 | ✅ |
| **B. 继续探索 Theorem 1' 其他参数化** | 1-2 周 | 高（结果不确定）| 取决于 |
| **C. 双发现叙事**（正向：压缩谱系 + 反向：多层经验局限）| 1-2 周（再测 1-2 系统）| 中 | ✅ 推荐 |
| D. 降级 *PNAS* / *Nat Cities* / *Nat Commun Engineering* | 即时 | 低 | — |

**我的建议：路径 C** —— 在 ≥3 个系统上证实"单层够用 + 跨系统压缩谱系"双发现，更稳。

预估再测 NEON + BattLeDIM + Theorem 2 选择器对照需 1-2 周。

## 6. 已完成的合规缺口

| 缺口 | 状态 |
|---|---|
| 1 路网拓扑代替距离 | ✅ `freeway_topology()` 实现 + 用于 PeMS Layer 1 |
| 2 σ_km 一致化 | ⏳ 待做（敏感性分析）|
| 3 预处理一致化 | ⏳ 待做（EPA + log1p 消融）|
| 4 Granger 数值对照 | ✅ 通过 |
| 5 Layer 5 时间尺度 | ⏳ 物理可辩护，敏感性分析待做 |
| 6 PeMS 全 N=673 | ⏳ 待做（M I 30 分钟瓶颈，需进一步 OPT）|

## 7. 待办（不今晚做）

按 G4 路径 C 优先级：
1. **NEON 5 层框架测试** — 需用户登录 NEON portal 选择 ≥1 种 high-SNR 数据产品下载。立项书 §10.5 line 460 建议先选 20 个 site
2. **BattLeDIM 测试** — 直接 .zip 下载，无需注册，立项书 §10.3 line 446-449
3. **Theorem 2 子模选择器**（Krause 2008）— 立项书 §4.2 line 158-172 的另一核心理论；纯代码，~1 天
4. **ω 扫描消融** — 只为了堵住 reviewer "为什么 ω=1.0" 的提问；纯代码，几小时
5. **EPA + log1p 消融** — 只为了堵住缺口 3；纯代码，1 小时

## 8. Git 状态

```
05d551b  Phase 3 M3: PeMS Theorem 1' eval + freeway road topology + fast Granger  ← 今天最新
1d8f14a  Phase 3 M2 part 4: Layer 5 compliance + super_laplacian round-trip bug fix
3a2df57  Phase 3 M2 part 2: EPA Theorem 1' eval + Layer-1 composite tests
8ec966e  Phase 3 M2 part 1: Theorem 1' multilayer + super-Laplacian (引入 bug)
6f5384f  Phase 3 M1: real EPA fails 85-95% claim
b2d2569  Phase 2: real-data loaders
4feae75  initial skeleton
```

## 9. 5 系统状态总览

| 系统 | 数据 | Theorem 1 跑通 | Theorem 1' 跑通 | 单层 ε=0.20 | 多层 ε=0.20 |
|---|:---:|:---:|:---:|:---:|:---:|
| **PeMS US-101** | ✅ 1 周 5min | ✅ | ✅ | **99%** | 99% (无增益)|
| EPA AQS CA | ✅ 全年 | ✅ | ✅ | 63% | 55% (无增益)|
| NEON | ✅ 站点元数据 | ⏳ | ⏳ | 待测 | 待测 |
| BattLeDIM | ⏳ 需下 zip | ⏳ | ⏳ | — | — |
| TAMU 电网 | ⏳ 需邮件申请 | ⏳ | ⏳ | — | — |

---

## 10. 核心决策时刻

立项书原叙事（"多层时变超 Laplacian 是本研究真正贡献"）在 EPA + PeMS 都不成立。但**整体科学故事仍可冲 Nat Commun**，只需把"真正贡献"从"多层框架"改写为"**首次系统量化跨基础设施压缩谱系**"。这反而是更深的发现。

下次会话开 G4 正式决策（路径 A / B / C / D 选择），并若选 C 则启动 NEON / BattLeDIM 测试。

---
*下次记录：G4 决策当日 / NEON 测试当日。*
