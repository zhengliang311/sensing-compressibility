# 2026-05-09 · Phase 4 M22: Plan A-Lite (Gumbel-Softmax + BLUE) 服务器实验完成；MST-T 路径推迟到独立技术论文

**衔接前序**：`2026-05-07_phase4_milestone21_pems_l2_d4567_server_validated.md`（M21 PeMS L2 +43.6pp，9 数据点 N-scaling 完成）
**对应 commits**：本日 M22 commit
**服务器**：`server3112080`（远程 Windows Server, 16 cores, 32 GB RAM, **NVIDIA RTX 2080 8 GB CUDA 11.4**, miniconda3 Python 3.13）

---

## 1. 一句话头条

**Plan A-Lite（立项书 §5.4 主线，简化版：Gumbel-TopK + 软 BLUE 替代未训的 MST-T）**在 9 系统上服务器验证完成；**在 PeMS（traffic）系列与 Plan B/C 持平（差 0.5–3pp），但在 TAMU voltage（低秩信号）上灾难性失败（N=10000 时 R²_unsel 比 random 低 50pp）**。决定**停 Plan A 这条线**，把 MST-T 路径推迟到独立的**技术性论文（T-ITS / TR-C，立项书 §0.2 line 58）**；NCOMMS 主论文走 **B+C 双算法对比**路线。

---

## 2. Plan A-Lite 实现概况

### 设计选择：BLUE backbone vs MST-T backbone

立项书 §5.4 原版 Plan A 是**两阶段**：
1. 阶段 1：训 MST-T（GAT + Transformer，立项书 §5.3 模块 C，**5 个月工程量**）→ frozen f_θ
2. 阶段 2：在 frozen f_θ 上端到端训 Gumbel 选择器 p_φ(S)

我们的"Plan A-Lite"**跳过阶段 1**，直接用闭式解 BLUE 当 reconstruction backbone：

```
soft_BLUE(X, U_r, m) = U_r (U_r^T diag(m²) U_r + ε I)^{-1} U_r^T diag(m²) X^T
                       (m ∈ [0,1]^N is the soft selection mask)
```

并采用：
- **Plackett-Luce 风格 Gumbel 软 top-k**（带直通梯度估计器）
- **温度退火** τ: 1.0 → 0.05（几何）
- **基予 Sigma 顶谱** U_r（r = min(N-1, T-1, 1500)）
- **5 seeds best-of**（取最高硬评估 R²）
- **Adam lr=5e-2, 6000 steps**

### 服务器化部署技术点

- 服务器原本只装 CPU PyTorch（`torch 2.11+cpu`），用 `install_torch_cuda.bat` 装了 `torch 2.7.1+cu118`
- CUDA 11.8 wheels 与 Driver 472.47（=CUDA 11.4 native）兼容（PyTorch CUDA Toolkit minor-version compatibility）
- RTX 2080 8.6 GB 内存对所有 9 系统够用（最大占用 N=10000 时 ~1.5 GB）
- SSH 分离仍然走 `ssh server 'wrapper.bat' & sleep 30 && kill ssh` 的文件句柄继承法（`wmic process call create` 用户级仍被拒）

### 总运行时间
- Phase-1（4 大系统 GPU）：**588.6 min (9.81 hr)**
- Phase-2（6 小系统 CPU 4 + GPU 2）：**430.8 min (7.18 hr)**
- **总计 17 hr** 服务器时间

---

## 3. 关键结果：跨 9 系统 Plan A vs Plan B/C 对比

### R²_unsel @ ε=0.05（k_frac=0.05）

| 系统 | N | mi_greedy | gsp_qr_pivot | **Plan A** | random | Δ vs mi_greedy |
|---|---|---|---|---|---|---|
| EPA CA | 103 | 0.551 | 0.556 | 0.504 | 0.396 | **-4.8pp** |
| EPA US 2024 | 807 | 0.653 | 0.697 | 0.640 | 0.616 | -1.3pp |
| EPA US 18-24 | 689 | 0.578 | 0.602 | 0.494 | 0.524 | -8.4pp |
| PeMS L0 | 673 | 0.957 | 0.953 | 0.951 | 0.951 | **-0.5pp** ✅ |
| PeMS L1 | 2291 | 0.971 | 0.965 | 0.962 | 0.963 | -0.9pp ✅ |
| PeMS L2 | 5295 | 0.980 | 0.976 | 0.946 | 0.972 | -3.4pp |
| TAMU load | 1125 | 0.985 | 0.984 | 0.957 | 0.950 | -2.9pp |
| **TAMU voltage 2k** | 2000 | 0.387 | 0.399 | **0.365** | **0.389** | -2.2pp（注：random 反超 Plan A）|
| **TAMU voltage 10k** | 10000 | 0.366 | 0.370 | **0.236** | **0.369** | **-13.0pp** ❌ |

### R²_unsel @ ε=0.20（更显失败）

| 系统 | mi_greedy | **Plan A** | random | Δ vs mi_greedy |
|---|---|---|---|---|
| TAMU voltage 2k | 0.481 | **0.409** | **0.500** | **random 反超** |
| **TAMU voltage 10k** | 0.923 | **0.420** | 0.917 | **-50.4pp（灾难性）** |
| PeMS L0/L1/L2 | 0.98+ | 0.97-0.98 | 0.97 | -0.6 ~ -1.7pp（平稳） |

### 失败模式分析

**TAMU voltage 信号低秩到极致**（多层 Theorem 1' ε=0.05 = 93.9% 对 N=10k）：
- 有效维度仅约 600（在 N=10000 中）
- 少数高杠杆位置至关重要
- **5 seeds 全部收敛到同一个差解**（R² = 0.235±0.0005）→ 不是随机问题，而是优化器**系统性收敛到 saddle point**
- **anti-optimization**：Plan A 比 random 还差 → 优化器找到了"训练损失低但测试重构差"的解

### 解释
BLUE 是线性的、与谱基同构。**Plan A 配 BLUE backbone 等价于在 Sigma 谱基上搜主元位置**——而那正是 Plan B QR-pivot 在做的事。**没有 MST-T 的非线性表达力，Plan A 的"端到端可微优化"对 Plan B 没有任何信息增益**，反而被多余的 Gumbel 噪声拖累。

立项书 §5.3 的设计是对的：**Plan A 必须配 MST-T 才有意义**——MST-T 提供非线性条件重构 f_θ(X_S)，让 Gumbel 选择器能够探索"sensors 选哪一组能让 NN 把信号补全得好"这个真正非平凡的优化目标。

---

## 4. 决策：停 Plan A 这条线

### 走向

| 论文 | 内容 | 时间表 |
|---|---|---|
| **Nature Communications 主论文**（当前路线）| Theorem 1' + 9 数据点 N-scaling + α=0.79 + B/C 双算法 + 经济/CO₂ | 接下来 4-6 周 |
| **T-ITS / TR-C 技术论文**（立项书 §0.2 line 58）| MST-T 完整版（GAT + Transformer + curriculum + Optuna 200）+ Plan A 端到端可微选择 + 跨城市迁移 | NCOMMS 投稿后 2-3 个月 |

这跟立项书 §0.2 milestone M5（月 12 投技术论文）+ M10（月 24 投 Nature）的两篇论文规划**严格一致**。

### 保留 Plan A 代码 + 数据

| 资产 | 路径 | 用途 |
|---|---|---|
| 核心模块 | `sensingcompress/selection/gumbel.py` | 后续 MST-T 论文复用 |
| 评估脚本 | `scripts/stage2_gumbel_evaluate.py` | 评估 API 可直接接入 MST-T |
| 服务器部署器 | `scripts/make_server_bundle_plan_a.py` | 部署模板 |
| CSV 合并器 | `scripts/aggregate_plan_a_results.py` | 未来一键合并入 stage2_summary |
| 服务器原始结果 | `figures/stage2_plan_a/` (31 文件) | 9 系统的 .pkl + .pdf + .png + 6 logs |
| 主 stage2_summary.csv | `figures/stage2/stage2_summary.csv` | **撤回 Plan A 54 行**，保持 264 行 B/C 干净基线 |

未来 MST-T 做完后，重跑 `aggregate_plan_a_results.py` 就能一键合并回主 CSV。

---

## 5. 立项书六维评估的当前状态（M21 收尾时 → M22 决策后）

| 维度 | M21 状态 | M22 决策后 |
|---|---|---|
| ① 核心可压缩性 | ✅ Stage 1 9 系统完成 | ✅ 不变 |
| ② 理论 vs 实证 | ✅ Figure 2 | ✅ 不变 |
| ③ 鲁棒性（传感器随机失效） | ❌ 未做 | 🔧 **下一步 P0** |
| ④ 跨城市迁移 | ❌ 未做 | 🔧 **下一步 P1**（PeMS D4→D7）|
| ⑤ 极端事件适应性 | ❌ 未做 | 📝 Discussion 提一下 |
| ⑥ vs 8-10 SOTA | ⚠️ 仅 4 个（mi_greedy / entropy_greedy / gsp_qr_pivot / random）| 📝 NCOMMS 用现有 4 个，Discussion 提"future work add more SOTA"|

---

## 6. 数据资产清单（M22 提交）

```
sensingcompress/selection/
  gumbel.py                                # NEW Gumbel-TopK + soft-BLUE 模块
  __init__.py                              # 暴露 GumbelTrainConfig 等

scripts/
  stage2_gumbel_evaluate.py                # NEW 评估驱动
  make_server_bundle_plan_a.py             # NEW 服务器 bundle
  aggregate_plan_a_results.py              # NEW 9 系统 .pkl → CSV 合并器

figures/stage2_plan_a/                     # NEW 9 系统 Plan A 服务器原始结果
  *_gumbel_curve.{pdf,pkl,png}             # 9 系统各 3 文件
  stage2_summary_gumbel.csv                # 仅 TAMU 10k 6 行 (driver overwrite bug)
  logs/plan_a_*.log                        # 6 个 phase-1/2 日志

figures/stage2/stage2_summary.csv          # 撤回 Plan A 54 行回到 264 行 B/C 基线

research_log/2026-05-09_..._milestone22_plan_a_lite_deferred.md  # 本日志
```

**不进 git**（`/data/` 被 .gitignore 拦）：
- 服务器 bundle tarball `data/server_bundles/plan_a.tar.gz`

---

## 7. M22 commit 范围

```
git add sensingcompress/selection/gumbel.py
git add sensingcompress/selection/__init__.py
git add scripts/stage2_gumbel_evaluate.py
git add scripts/make_server_bundle_plan_a.py
git add scripts/aggregate_plan_a_results.py
git add figures/stage2_plan_a/
git add figures/stage2/stage2_summary.csv  # 撤回 merge（小改动）
git add research_log/2026-05-09_phase4_milestone22_plan_a_lite_deferred.md
git commit -m "M22: Plan A-Lite (Gumbel + BLUE) preliminary; defer MST-T to separate technical paper"
```

---

## 8. 接下来路线（P0 → 投稿）

| 优先级 | 任务 | 工程量 | 论文影响 |
|---|---|---|---|
| 🔥 P0 | 鲁棒性实验（传感器 10/20/30% 失效）| 1-2 天 | 立项书 E③，审稿人必问 |
| 🔥 P0 | PeMS D4→D7 跨城市迁移 | 3-5 天 | 立项书 E④ |
| 📝 P1 | Manuscript draft v1（Methods + Results + Discussion）| 2-3 周 | 投稿主体 |
| 📝 P1 | Figures 终稿 polish + Extended Data 整理 | 1 周 | 投稿配套 |
| 📤 投稿 | NCOMMS 提交 | — | M10 立项书目标 |

**预计 4-6 周到投稿**。
