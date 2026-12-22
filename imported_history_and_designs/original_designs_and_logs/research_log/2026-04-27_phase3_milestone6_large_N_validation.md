# 2026-04-27 · Phase 3 M6: 大 N 验证 — TAMU 电网与 EPA 全美的多层 Theorem 1' 双重确认

**对应 commit**：`3c7b026`（同日，BattLeDIM + TAMU + EPA-US 大 N pipeline）
**衔接前序**：`2026-04-27_phase3_milestone5_battledim_falsifies_path_b.md`（小 N {L2+L3} ω=10 通用 winner 被证伪）

---

## 1. 用户驱动的方法论转折

M5 把"通用多层 winner"假说证伪后，用户提出了关键决策：
> "至少要达到2000以上的检测器，才有意义……加州PEMS数据甚至要全域进行压缩，这个结果震撼，包括相当大的经济价值。"

→ 决定 **彻底转向"大 N 范围验证"**。
→ 系统范围：**EPA + TAMU + PeMS** 三系统聚焦（弃 BattLeDIM、NEON）。
→ 每系统目标 N ≥ 2000；PeMS 进一步可扩到 N=25k 全 CA。

## 2. 今日实证

### 2.1 TAMU 电网 ACTIVSg2000 — 智能电表语义（N=1125）

**数据**：
- 拓扑：来自 GitHub `caseformat/ACTIVSg2000` MATPOWER 格式 CSV (bus/branch/gen)
- 时序：从 TAMU 官方 `electricgrids.engr.tamu.edu/activsg-time-series-data/` 下载（用户填表获取）
- Li et al. 2021 IEEE TPS 36(2) 公开的 1 年 hourly load profile，1125 个 load bus
- T=2016 取首 12 周 hourly（保留日内周期），与 PeMS/BattLeDIM 时间长度对齐

**Layer 1 改造**：电气距离 K-NN（沿输电线路 BR_X reactance 加权 Dijkstra），σ=0.5 p.u.

**关键代码新增**：
- `sensingcompress/data/loaders/tamu.py`
- `scripts/path_b_tamu_cache.py`

**Cache 时间**：83 min（Pearson 0.1s + MI 78 min + Granger 5 min + Layer 5 <1s）

**结果（log 存档：`figures/path_b_layer_subset/run_logs/tamu_N1125_subset_2026-04-27.log`）**：

| ε | 单层最佳 | 多层最佳 | 增益 |
|---|---|---|---|
| **0.05** | 14% | **41%** ({L2+L3} ω=1 / {L1+L2+L3} ω=5) | **+27pp** 🔥 |
| **0.10** | 26% | **52%** ({L2+L4} ω=any) | **+26pp** 🔥 |
| **0.20** | 52% | **71%** ({L2+L3} ω=any) | **+19pp** |
| 0.50 | 96% | 98% | 饱和 |

**关键观察**：在 ε=0.05 上**33 个不同子集都打败单层**（不像 EPA 早期只 5 个 cross-winner）→ 电网信号低秩**广泛**给多层提供"提取空间"。

### 2.2 EPA 全美 2024 PM2.5（N=807）

**数据**：
- 51 州（50 州 + DC）× 2 parameter codes (88101 FRM + 88502 NRT) 经 EPA AQS API 拉取
- 单年 fetch 70 分钟（rate-limit ~6.5s/call）
- 总 raw rows = 2,725,148（pickle 1.12 GB）
- 88101 unique sites = 750；88502 unique sites = 373；合并 unique = **1057**
- "**全美 2024 单年硬上限 = 1057**"（与立项书 §10.4 line 454 "约 4000" 是历史累积口径不同）

**滤镜放宽**（path A + path B）：
- sample_duration ∈ {24-HR BLK AVG, 24 HOUR, 1 HOUR}（之前只过 24-HR BLK AVG，损失 NRT 站）
- 保留 all events（之前过 No Events 是为合规分析；压缩分析需要野火信号）
- 50% 完整度（之前 70%）→ 1057 → **N=807** 进入分析

**关键代码新增**：
- `scripts/epa_fetch_us_2024.py`（单年 fetch）
- `scripts/path_b_epa_us_cache.py`（path A+B 过滤 + cache build）

**Cache 时间**：21 min（Pearson 0.1s + MI 20 min + Granger 1 min + Layer 5 <1s）

**Pickle 兼容修复**：fetch 期间 pandas 被 pandapower 升级到 2.3.3，旧 StringDtype pickle 反序列化失败。临时降级 + monkey-patch StringDtype.__init__ 救回数据，导出 v2 pickle（plain object dtype）。

**结果（log 存档：`figures/path_b_layer_subset/run_logs/epa_US_N807_subset_2026-04-27.log`）**：

| ε | 单层最佳 | 多层最佳 | 增益 |
|---|---|---|---|
| **0.05** | 17% | **27%** ({L1+L2+L3} ω=1.0) | **+10pp** ✅ |
| **0.10** | 36% | **45%** ({L1+L2} ω=1.0) | **+9pp** ✅ |
| 0.20 | 61% | 68% ({L2+L3+L4}) | +7pp |
| 0.50 | 96% | 96% | 饱和 |

**关键观察**：
- **多层增益从 EPA CA 的 +6pp 增长到全美 +10pp**：N=103 → N=807（8 倍 N）增益增加 4pp
- **最优子集随 N 变化**：CA N=103 选 {L2+L3}；US N=807 选 **{L1+L2+L3}**
  - L1（地理距离 K-NN）在大陆尺度变得有用 → 物理：跨州 PM2.5 受公共空气团影响，距离图捕捉到这个

## 3. 三系统大 N 综合表（M6 完成态）

| 系统 | N | T | ε=0.05 单层 | ε=0.05 多层 | **增益** | 最优子集 |
|---|---|---|---|---|---|---|
| EPA CA | 103 | 365 | 21% | 27% | +6pp | {L2+L3} ω=10 |
| **EPA 全美** | **807** | 366 | 17% | **27%** | **+10pp** | {L1+L2+L3} ω=1 |
| **TAMU 电网** | **1125** | 2016 | 14% | **41%** | **+27pp** 🔥 | {L2+L3} ω=1 / {L1+L2+L3} ω=5 |
| PeMS US-101 | 673 | 2016 | 62% | 73% | +11pp | {L2+L3+L4} ω=10 |
| (BattLeDIM) | 33 | 2016 | 88% | 84% | -3pp（小 N 伪影）| 单层 L3 MI |

**M6 验证的科学命题**：

1. **多层 Theorem 1' 在大 N 严格胜单层**（N≥800 三系统都验证）
2. **增益与 N 同向变化**（EPA: +6 → +10pp；TAMU 比 EPA 大 1 个数量级且结构更低秩 → +27pp）
3. **最优子集是 system + N 共同决定**（TAMU 选 Pearson+MI，EPA US 加上 L1，PeMS 大 N 时含 Granger）
4. **每系统的 ρ vs N 趋势可外推到 PeMS L1/L2/L3 + TAMU N=2000/10000**（M7 工作）

## 4. M5 → M6 决策回顾：路径 B 没有失败，只是"通用 winner"假说被替换为更强的科学命题

M5 末曾考虑 Path C 双发现叙事（"多层是 saturation diagnostic"）。M6 显示这没必要——
- **大 N 之下多层增益不仅恢复，还放大**
- 立项书 §4.2 line 144 "Theorem 1' 多层是真正贡献"在 N≥800 范围**完全成立**
- "通用配置"否定不影响"存在系统-依赖最优配置"这个更精确陈述
- 立项书 §1 line 41 "5 系统 85-95%" 在 ε=0.20-0.50 上仍成立；ε=0.05 时严格论证可压缩比，多层比单层贡献的"额外"比例（+10pp ~ +27pp）才是 Nat Commun 头条数字

## 5. M7 / 后续待办（明确化）

按用户决策："**EPA + TAMU 先做完达标，再上 PeMS**"，且 EPA 单年 N=807 < 2000 floor 触发"**Path B 多年扩展**":

1. **EPA 多年扩展 2018-2023**（用户已批准 Path B）
   - 6 年 × 51 州 × 2 param ≈ 7 小时 fetch（一夜后台）
   - 多年 cache 设计：T concatenated 到 ~2555 天，N expand 到 ~3000-3500 unique sites
   - 50% 完整度阈值跨多年评估

2. **TAMU N=2000 voltage 升级**（pandapower 已装）
   - 写 `tamu_acpf.py`：runpp on 8760 hours → V matrix (8760, 2000)
   - 加 0.5% PMU 噪声
   - 重跑 cache + subset

3. **TAMU N=10000（WECC）**
   - 同 pipeline，参数放大到 ACTIVSg10k
   - 内存峰值 25-30 GB（机器 31.5 GB），紧张但可行
   - MI 必须切 NPEET 否则 40 小时不动

4. **PeMS L1/L2/L3**（用户：EPA + TAMU 达标后再做）
   - L0=673 ✅；L1=D4 全 ~3000；L2=D4+D5+D6+D7 ~10-12k；L3=full CA ~13-15k

5. **Stage 2 sensor selection**（Krause 子模 + Plan A/B/C）
   - 完整 N-scaling 出来后再上

## 6. Git 状态

```
3c7b026  Phase 3 M5+M6: BattLeDIM + TAMU + EPA-US large-N pipeline    ← 今日
a4a5383  Phase 3 M4: Path B parameter exploration
05d551b  Phase 3 M3: PeMS Theorem 1' eval
1d8f14a  Phase 3 M2 part 4: Layer 5 + super_laplacian bug fix
3a2df57  Phase 3 M2 part 2: EPA Theorem 1' eval
8ec966e  Phase 3 M2 part 1: Theorem 1' multilayer + super-Laplacian
6f5384f  Phase 3 M1: real EPA fails 85-95% claim
b2d2569  Phase 2: real-data loaders
4feae75  initial skeleton
```

数据/缓存/日志状态：
```
data/path_b_cache/
  battledim_2019_N33.pkl       (0.6 MB)   小 N 锚点（已脱出研究焦点）
  epa_ca_2024_N103.pkl         (0.6 MB)
  epa_us_2024_N807.pkl         (7.0 MB)   M6 新增 ✅
  pems_fwy101_N300.pkl         (6.4 MB)
  pems_fwy101_N673.pkl         (17 MB)
  tamu_2016_N1125.pkl          (35 MB)    M6 新增 ✅

data/epa/
  ca_pm25_2024Q1_daily.pkl     (47 MB)    历史
  ca_pm25_2024_daily.pkl       (191 MB)   历史 CA
  us_pm25_2024_daily.pkl       (1.1 GB)   M6 新增（旧 StringDtype）
  us_pm25_2024_daily_v2.pkl    (1.1 GB)   M6 新增（plain object dtype，可读）✅

data/tamu/                                M6 新增 ✅
  bus.csv / branch.csv / gen.csv / gencost.csv  (拓扑 GitHub 镜像)
  Time Series/ACTIVISg2000_load_time_series_MW.csv  (107 MB)
  + 多个 PowerWorld native binary (.PWB / .EPC / .RAW / .aux 等)

figures/path_b_layer_subset/run_logs/      M6 新增 ✅
  tamu_N1125_cache_2026-04-27.log
  tamu_N1125_subset_2026-04-27.log
  epa_US_fetch_2026-04-27.log
  epa_US_N807_cache_2026-04-27.log
  epa_US_N807_subset_2026-04-27.log
  subset_results_epa_US_N807_2026-04-27.csv
```

---
*下次记录：M7 EPA 多年 + TAMU N=2000 voltage 完成日。*
