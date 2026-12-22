# Sensing compressibility 项目暂停检查点

时间：2026-09-11 10:56:43 +08:00

性质：内部复现与重启记录，不属于论文正文或电子补充材料。

恢复记录：用户于 2026-09-12 明确恢复项目。规范仓库、保留工作树、仅在
node001--node007 进行科学计算以及投稿语言边界继续适用；本文件以下内容保留为恢复前
基线，恢复后的增量状态记录在统一执行方案与资产盘点中。

## 1. 暂停决定与不变约束

因当前 GPT 套餐流量不足，项目从本检查点起暂停。所有并行子任务已停止；本轮没有访问
远端、没有启动、重试或干预 node001--node007 上的科学计算，也没有生成新的科学结果。

恢复时首先核验：

- 当前目录与 `git rev-parse --show-toplevel` 均必须解析到
  `D:\FFFFFFFFFFFFFFF\NaturePaper_SensorCompress\sensing-compressibility`；
- 保留全部用户已有修改与未跟踪资产，不得 reset、checkout、clean、删除、覆盖；
- 不得向 `E:\papers\nature` 写文件；
- 科学计算仍只允许在 node001--node007 上运行，node007 优先用于 GPU/Transformer；
- 未重新取得远端实时证据前，不得依据历史队列快照启动任务；
- V10k 不并发，不使用 `--force`；
- 论文与补充材料继续只使用 sensing compressibility、多层谱投影、谱能量、图低频
  子空间、传感器布设、Transformer、状态重构、可迁移性和韧性等科学表述。本文所用
  身份、哈希、运行边界和审定状态只属于内部复现记录。

## 2. 科学状态

- TAMU V10k 累计 `82.37608784754572%` 仍是 **PROVISIONAL**，排除出投稿证据；
- 10 个历史超残差父区间仍未通过 `1e-7` 重认证；
- 当前统一定义下正式 Stage 2 仍为 `0/18`；
- 没有正式 observation-indexed prediction artifact、retention--service bundle 或最小充分
  布设规模结果；
- 没有新的 Transformer 训练或推理；
- 本轮本地合同与测试工作不改变上述科学状态，也不构成论文结果。

## 3. 已形成且可继续复核的候选

### 3.1 Validation-curve bundle 文件发布器 A

当前磁盘身份：

| 文件 | 字节数 | SHA-256 |
|---|---:|---|
| `scripts/revision/stage2_validation_curve_resample_bundle_file_driver.py` | 87,352 | `2a7549d6a40a5f8e5f514645730dda717a974616e30cf94ee88f45ab131ce401` |
| `tests/test_stage2_validation_curve_resample_bundle_file_driver.py` | 44,475 | `7e70b863a87f8d41ccaa3b66d7c526c7618c326b3bb30f3279f0036af73e3b86` |

独立只读审计未发现 P0/P1：POSIX 正式路径在 hard-link 后重新以 no-follow 打开 canonical
路径，复核 inode、长度、SHA-256、目录链与 fsync；歧义归为 `UNKNOWN_COMMIT`，Windows
production 路径保持 fail closed。最近 A/B focused 记录为 `90 passed, 3 skipped`，其中跳过项
是当前 Windows 主机不能执行的 POSIX/符号链接权限用例。该候选没有发布科学 bundle。

### 3.2 Decoder run-coordinate 合同 B 第二轮返修

当前磁盘身份：

| 文件 | 字节数 | SHA-256 |
|---|---:|---|
| `scripts/revision/stage2_decoder_run_coordinate_contract.py` | 43,782 | `491430c989272df7ee5dc66db68e9af41b409c684de6caedab0b841a502ccbda` |
| `tests/test_stage2_decoder_run_coordinate_contract.py` | 35,683 | `501b01611797fd50cb8fccf56d19b0516876198455cc4d88247b4950d583b401` |

作者侧返修已使模块内所有入口固定为 `authenticated=false`、
`submission_eligible=false`；调用方提供的源码摘要只是不赋权的 assertion。总运行数也已在
冻结源码读取、Stage 1 基底复制与预算展开前，由 canonical retention-grid 基数和已验证坐标数
做 checked multiplication。作者侧关键六模块联合记录为 `252 passed`，Ruff、format、compile
和双入口零动作均通过。

暂停时尚未对第二轮返修执行非作者独立复审，因此本候选**不得登记为独立审定完成**，
Transformer specification 也尚未适配这一“核心自身永不认证”的语义。

## 4. 必须按未完成中间态保存的文件

### 4.1 同一会话节点运行守卫

暂停时磁盘身份为：

| 文件 | 字节数 | SHA-256 |
|---|---:|---|
| `scripts/revision/hpc_same_session_node_guard_v1.py` | 92,335 | `6f32ab2e47380c848a05c7069582b76029f9f237464d1fc68a0171fbe51a0297` |
| `tests/test_hpc_same_session_node_guard_v1.py` | 54,665 | `23dd5218f552f76879fe4811d29af12ca96335f0cb9c46505fcef2283d789534` |

作者曾报告较早快照 source `9f95005c...`、test `dba557e5...` 为 `106 passed`，随后继续编辑，
所以该测试结论不能外推到上述当前磁盘身份。当前身份未完成最终回归，也没有非作者终审。
更重要的是，它仍没有真实节点注册表、合法独立密钥证据、正式来源加载器和同 PID exec/runtime
接管实现；所有 connect/execute/launch 路径应继续不可用。它不解除 HPC 科学启动阻断。

### 4.2 Transformer formal worker specification

暂停时磁盘身份为：

| 文件 | 字节数 | SHA-256 |
|---|---:|---|
| `scripts/revision/stage2_transformer_formal_worker_specification.py` | 179,450 | `003d2c0fd7eb2a5651dea360a6b5ac4b062d61224d7cb0ddc45e43bb9224b578` |
| `tests/test_stage2_transformer_formal_worker_specification.py` | 67,576 | `3dee3fa7cace85d013f66de641ed28e13cd274e72dc96e9ae5477be0cc2b18b3` |

测试文件已恢复到先前记录身份；source 与先前 `6550bf4a...` 的递归 Python code object 一致，
但文本字节身份未恢复，且暂停前没有对当前文本身份重新完成全部测试。它仍是非执行
specification，没有正式训练、checkpoint、prediction 或 publication release。恢复后必须先
复核当前字节，再适配 B 第二轮“无自认证”语义，不能恢复同调用 self-pin。

### 4.3 Train-only graph-signal validation core

暂停时磁盘身份为：

| 文件 | 字节数 | SHA-256 |
|---|---:|---|
| `scripts/revision/stage2_train_only_graph_signal_validation.py` | 69,854 | `9cc2608a61a0ceac79d837d2f426d2b28ac4bd3cc3f6af94a2d559c18b1955d8` |
| `tests/test_stage2_train_only_graph_signal_validation.py` | 22,881 | `0035f3e5b9ea673f1194ef596ac012a2ad57e1a336f354f39927589a6b6b0bbf` |

该文件是正在返修时被暂停的 **WIP**，不能运行、冻结或进入正式矩阵。最后一次完整 focused
结果 `30 passed` 属于更早快照；当前磁盘身份在以下变更后尚未重跑：训练/validation 时间轴
严格先后、normalized-Laplacian 分量零模态、显式 selected-node indices、graph decoder 在
centered transformed coordinate 中计算等。

当前已知未闭合项：

1. `run_budget()` 仍引用已改名的 `MAX_BUDGET_PEAK_BYTES`，当前调用会触发 `NameError`；
2. `ValidationBudgetInput` 已携带 selected-node indices，但 `run_budget()` 尚未完成与冻结
   ranking prefix 的逐元素核对及对应身份记录；
3. 现有 peak-memory 估算遗漏结果副本、QR/SVD workspace、availability grouping 和稀疏 LU
   fill-in；不能声称固定内存上界。正式 driver 必须使用独立进程内存限制，或改用真正有界的
   求解方案；
4. 大图分支用单个固定 ARPACK 起始向量推断 deflated complement minimum，未验证 Ritz
   residual，不能构成“最低 `K_op` 模态完整性”的数学证书。恢复时应绑定并独立验证 Stage 1
   已认证的 eigenpair count、`lambda_K`、`lambda_{K+1}` 与完整 eigenspace-gap 证据，或采用
   可审计 inertia/eigenvalue-count 方法；在此之前只能标为启发式诊断；
5. 当前完整测试、Ruff、format、compile、direct/module zero-action 和非作者复审均待重跑。

## 5. 已中止的并行工作

- graph-signal 非作者审计：已中止，但上述 P1 发现已完整写入第 4.3 节；
- same-session guard 作者返修/回归：已中止，当前文件按 WIP 处理；
- Transformer specification 对 B 的适配：因 B 早期自认证 P1 已主动停止，未继续；
- B 第二轮返修作者任务已自然完成，独立复审尚未开始。

暂停后不得让任何子任务自动继续，也不得把作者侧测试通过替代独立审定。

## 6. 建议的唯一重启顺序

1. 再次核验规范 cwd、Git top、工作树和本检查点所列 10 个文件的大小/SHA-256；差异先审计，
   不覆盖；
2. 不访问远端，先把 graph-signal WIP 修到可导入、可测试状态；补 selected-prefix 绑定和诚实
   资源语义，并用 Stage 1 外部证据替换固定-v0 ARPACK“证书”；
3. 对 B 第二轮返修进行非作者独立复审；无 P0/P1 后才能让 Transformer specification 消费其
   非赋权核心合同；
4. 对当前 guard 磁盘身份重新跑 focused/Ruff/format/内存 compile/双入口零动作，再进行
   非作者终审；即使通过，也只登记为 nonexecuting contract，直到真实 authority、registry、
   source loader 和同进程 runtime handoff 都存在；
5. 适配并独立审计 Transformer specification，随后运行 Stage 2 关键模块联合回归；
6. 再实现稳定输入 driver、selected-input producer、sample-LMMSE/graph-signal 文件执行和实际
   Transformer worker；
7. 只有运行身份与资源隔离闭环后，才重新只读核查 node001--node007，并以全新唯一身份决定
   是否恢复 V10k 重认证或 Stage 2 正式计算。

无论何时恢复，`82.37608784754572%` 与 Stage 2 `0/18` 的证据等级不得在没有新科学产物时
改变。
