# 2026-05-07 · Phase 4 M21: PeMS L2（D4+D5+D6+D7 全 mainline N=5,295）服务器验证 +43.6pp 增益 — 9 数据点 N-scaling 完成

**衔接前序**：`2026-05-05_phase4_milestone20_tamu_n10000_server_validated.md`（M20 TAMU N=10,000 +87.5pp）
**对应 commits**：M20 figures + 本日 M21 figures 待提交
**服务器**：`server3112080`（远程 Windows Server, 16 cores, 32 GB RAM, miniconda3 Python 3.13）

---

## 1. 一句话头条

**PeMS L2（D4 Bay Area + D5 Central Coast + D6 Central Valley + D7 Los Angeles 共 4 加州 districts 的 mainline 检测器，N=5,295）多层 Theorem 1' 在 ε=0.05 上达到 ρ=97.3%，比单层 53.7% 高 +43.6pp**——比 L1（N=2,291 +37.5pp）增益再放大 1.16×，比 L0（N=673 +11pp）放大 4×。论文 N-scaling 故事的**第 9 个数据点 + PeMS 路网三级 N=673→2,291→5,295 全部就位**。

---

## 2. 服务器化部署 — 沿用 M17/M18/M19/M20 方案

### 关键技术点（无新增）
1. **wrapper.bat 重定向 `1>runlog.txt 2>runlog.err`** —— 文件句柄 inheritance，SSH 断不影响
2. **SSH-detach 三连**：`Start-Process` ❌（仍挂在 SSH 会话）→ `wmic process call create` ❌（用户级权限被拒）→ **`ssh server 'wrapper.bat'` + 30s 后主动 kill SSH 客户端** ✓（孤儿但活的 python 子进程继续读写文件）
3. **BELOW_NORMAL_PRIORITY_CLASS 用户级失败**（ok=0），与用户其他 NORMAL 进程平等共享 16 核

### 最终运行时间（PeMS L2 N=5,295）
| 步骤 | 耗时 |
|---|---|
| Step 1 cache build（5 层 W：拓扑 KNN + Pearson + KSG MI + Granger + 7 日切片） | **2,078.1 min (34.6 hr)** — MI 是瓶颈，与用户进程共享 CPU 拖慢 |
| Step 2 layer-subset (45 configs) | 208.2 min (3.5 hr) |
| Step 3 ω scan (10 configs) | 64.6 min (1.1 hr) |
| Step 4 hetero ω | 89.2 min (1.5 hr) |
| Step 5 Plan C greedy + entropy + random | 109.4 min (1.8 hr) |
| Step 6 Plan B GSP QR-pivot | 19.7 min (0.3 hr) |
| **总计** | **2,569.3 min (42.8 hr)** |

注：Step 1 占 81%，N=5,295 KSG MI 比 N=2,291 (L1) 慢约 6.5×，与 O(N² log N) 复杂度估计一致。

### 启动 / 监控命令
```bash
# 启动（SSH-detach 30s 触发）
ssh server3112080 'wrapper.bat' &
SSH_PID=$!
sleep 30
kill $SSH_PID

# 监控
ssh server3112080 'powershell -Command "Get-Content tamu_n10000_run\pems_l2\runlog.txt -Tail 20"'
```

---

## 3. PeMS L2 Stage 1 多层 Theorem 1' 结果

### 单层 baseline（4 层独立各算）
| 层 | comp@0.05 | comp@0.10 | comp@0.20 | comp@0.50 |
|---|---|---|---|---|
| L1 沿走廊 K-NN 拓扑 | **53.7%** ⭐ | 79.6% | 97.1% | 98.4% |
| L2 Pearson | 6.7% | **83.8%** ⭐ | 99.2% | 99.98% |
| L3 MI (KSG) | 17.3% | 78.1% | 98.1% | 99.9% |
| L4 Granger | 3.8% | 83.3% | **99.9%** ⭐ | 99.98% |

### 多层最佳（穷举 15 子集 × 3 ω = 45 配置）
| ε | 单层最佳 | 多层最佳 | 增益 |
|---|---|---|---|
| **0.05** | **53.7%** (L1) | **97.3%** ({L1+L2+L4} ω=1) | **+43.6pp** 🔥 |
| **0.10** | 83.8% (L2) | 99.6% ({L1+L2+L4} ω=1) | +15.8pp |
| 0.20 | 99.9% (L4) | 99.98% (饱和) | +0.1pp |
| 0.50 | 99.98% | 99.98% | 饱和 |

### 关键观察
1. **赢家 {L1+L2+L4} ω=1 与 L1 不同**：L1（N=2,291）赢家是 {L2+L4} ω=10。L2 加上 L1 拓扑层（沿走廊 K-NN）后再赢，因为加州 4 districts 走廊跨越 1,000 km 多，物理拓扑信号在大尺度上更有用。
2. **MI 层（L3）在 PeMS 系列继续不被选中**：与 L0/L1 一致，KSG MI 在路网交通流场上没有提供独立信息——Granger（线性时延因果）+ Pearson（瞬时相关）+ 走廊拓扑已经足够。
3. **ω=1 全胜**：L0 是 ω=10 偏好，L1 是 ω=10，L2 改为 ω=1。N 越大，层间耦合需越弱以避免压制单层信号。

### Stage 2 reconstruction（Plan B + Plan C）
| 算法 | k=265(0.05) | k=530(0.10) | k=1059(0.20) | k=2648(0.50) |
|---|---|---|---|---|
| mi_greedy (Plan C) | 0.980 | 0.988 | **0.995** | 1.000 |
| entropy_greedy | 0.976 | 0.987 | 0.996 | 1.000 |
| gsp_qr_pivot (Plan B) | 0.976 | 0.985 | 0.994 | 0.997 |
| random | 0.973 | 0.980 | 0.988 | 0.999 |

R²_unsel @ k/N=0.20 已经达到 0.99+，与 Stage 1 多层上界一致。

---

## 4. 9 数据点 N-scaling 总览

| 系统 | N | T | 单层最佳 ε=0.05 | 多层最佳 ε=0.05 | 增益 |
|---|---|---|---|---|---|
| EPA CA       | 103   | 365  | 21.0% | 27.0% | +6pp |
| EPA US 2024  | 807   | 366  | 17.0% | 27.0% | +10pp |
| EPA US 18-24 | 689   | 2557 | 21.0% | 27.0% | +6pp |
| PeMS US-101 (L0) | 673   | 2016 | 62.0% | 73.0% | +11pp |
| PeMS D4 (L1) | 2291  | 2016 | 54.6% | 92.1% | +37.5pp |
| **PeMS D4-D7 (L2)** | **5295** | **2016** | **53.7%** | **97.3%** | **+43.6pp** 🔥 |
| TAMU load    | 1125  | 2016 | 14.0% | 41.0% | +27pp |
| TAMU voltage 2k | 2000  | 2016 | 12.0% | 69.0% | +57pp |
| TAMU voltage 10k | 10000 | 2016 | 6.4%  | 93.9% | +87.5pp |

### PeMS 路网内部对比（同口径、同窗口、同超参）
- L0（US-101 only N=673）：73.0% / +11pp
- L1（D4 mainline N=2,291）：92.1% / +37.5pp
- L2（D4+D5+D6+D7 mainline N=5,295）：97.3% / +43.6pp

PeMS 路网 8× 节点扩张带来 +33pp 增益，**单调上升、N-scaling 严格成立**。

---

## 5. 论文图表更新

### Figure 1 — universality plot
- STAGE1 += `("PeMS D4-D7 (L2)", 5295, 2016, (0.537,0.838,0.999,1.000), (0.973,0.996,1.000,1.000))`
- COLORS += `"PeMS D4-D7 (L2)": "#313695"`（最深蓝，区别于 L0/L1 浅/中蓝）
- MARKERS += `"PeMS D4-D7 (L2)": "h"`（六边形）
- panel_b name_map += `("pems", "d4d5d6d7_mainline_L2", 5295): "PeMS D4-D7 (L2)"`
- 9 数据点幂律拟合自动重算

### Figure 2 — theory ↔ empirical
- SYSTEMS += L2 行，cache `pems_l2_d4567_N5295.pkl`
- panel (b) sys_key += `(pems, d4d5d6d7_mainline_L2, 5295)`
- panel (c) multilayer-vs-single bar 9 行齐全

### Figure 4 — 经济与 CO₂（无变化）
- PeMS loop ratio @ ε=0.20 仍为 1.000（L1 已饱和）→ Figure 4 不需重算

### figures_per_system.py — 新增 pems_l2 系统卡
- `extent=[-124.5, -114.0, 32.0, 42.5]`（CA 全境，覆盖 4 districts 走廊）
- `cache=pems_l2_d4567_N5295.pkl`
- panel_a_map 中 `pems_l2` 加入 `("pems", "pems_l1", "pems_l2")` 分支
- 输出 **figure_system_pems_L2.{pdf,png}**

---

## 6. 数据资产清单（M21 提交）

```
data/path_b_cache/
  pems_l2_d4567_N5295.pkl                         # 406 MB, 5-layer cache (server pulled)

scripts/
  pems_l2_d4d5d6d7_cache.py                       # NEW — L2 cache build
  make_server_bundle_pems_l2.py                   # NEW — bundle assembler
  figure1_universality.py                         # +1 row, +1 color, +1 marker, +1 name_map
  figure2_theory_empirical.py                     # +1 SYSTEMS row, +1 sys_key, +1 panel_c row
  figures_per_system.py                           # +1 system entry, +1 panel_a branch

figures/path_b_layer_subset/run_logs/
  subset_results_pems_l2_d4567.csv                # 45 configs
  pems_l2_logs/                                   # 6 step logs

figures/stage2/
  stage2_summary.csv                              # MERGED 264 rows (+24 PeMS L2)

figures/stage2_pems_l2/                           # server-side stage2 output
  stage2_summary.csv
  pems_l2_d4567_N5295_greedy_curve.{pdf,png,pkl}
  pems_l2_d4567_N5295_gsp_curve.{pdf,png,pkl}

figures/
  figure1_universality.{pdf,png}                  # 9 points
  figure2_theory_empirical.{pdf,png}              # 9 systems
  figure_system_pems_L2.{pdf,png}                 # NEW per-system card
```

---

## 7. 下一步（M22 起）

1. **Plan A — Gumbel-Softmax + MST-T**：方法论最大缺口，未做
2. **PeMS L3 全加州 12 districts**（N≈15k）：需要再下载 D1/D2/D3/D8/D10/D11/D12 8 个 districts 的元数据 + 7-day 数据
3. **论文 draft**：以现有 9 点 + 5 系统 figures 起草 Methods + Results + 经济/CO₂

---

## 8. M21 commit 范围

```
git add scripts/pems_l2_d4d5d6d7_cache.py
git add scripts/make_server_bundle_pems_l2.py
git add scripts/figure1_universality.py
git add scripts/figure2_theory_empirical.py
git add scripts/figures_per_system.py
git add data/path_b_cache/pems_l2_d4567_N5295.pkl
git add figures/path_b_layer_subset/run_logs/subset_results_pems_l2_d4567.csv
git add figures/path_b_layer_subset/run_logs/pems_l2_logs/
git add figures/stage2/stage2_summary.csv
git add figures/stage2_pems_l2/
git add figures/figure1_universality.{pdf,png}
git add figures/figure2_theory_empirical.{pdf,png}
git add figures/figure_system_pems_L2.{pdf,png}
git add research_log/2026-05-07_phase4_milestone21_pems_l2_d4567_server_validated.md
git commit -m "M21: PeMS L2 (D4+D5+D6+D7 mainline N=5295) server-validated +43.6pp at ε=0.05; 9-point N-scaling complete"
```
