# 投稿科学语言与复现管理语言隔离规范

日期：2026-08-28

文档属性：复现管理文件，不进入投稿材料。

## 1. 两个语言域

### 1.1 投稿科学语言域

适用文件：

- `manuscript/main.md`
- `manuscript/supplementary.md`
- `manuscript/title_and_abstract.md`
- `manuscript/cover_letter.md`
- 最终主图、扩展数据图和表格中的文字

该语言域只描述科学问题、数据、方法、数值精度、统计分析、结果、边界和意义。

### 1.2 复现管理语言域

适用文件：

- `docs/*execution*.md`
- `docs/*audit*.md`
- 作业日志、资产账本、同步清单和哈希清单
- 内部运行脚本的状态字段

该语言域可以记录版本、资格阶段、锁、指纹、门槛、流水线、审批、作业号、远端前缀、同步状态和冲突处理。

## 2. 投稿材料的首选科学术语

### 2.1 核心概念

- sensing compressibility
- sensor deployment
- retained sensor fraction
- service-constrained minimum deployment
- multilayer spectral projection
- signal energy
- spectral energy
- multilayer graph low-frequency subspace
- multilayer spectral rank
- actionable node-domain bandwidth
- graph coherence
- sampling-operator conditioning
- graph and signal distribution shift

### 2.2 模型与任务

- graph-temporal masked Transformer
- graph-free Transformer
- spectral-only Transformer
- train-only shrinkage-covariance sample-LMMSE reconstruction
- strict graph-bandlimited least-squares reconstruction
- Laplacian/Tikhonov graph reconstruction
- traffic-state reconstruction
- air-quality field reconstruction
- electrical-state reconstruction
- held-out future observations
- prospective validation

### 2.3 迁移与可靠性

- transferability of sensor-placement mechanisms
- resilience of sensor-placement rules
- random sensor failure
- targeted sensor failure
- geographically contiguous outage
- communication dropout
- deployment reserve
- prespecified service requirement
- non-inferiority criterion

## 3. 不进入投稿材料的内部语言

下列词语或概念若表示项目管理、文件身份或发布流程，应只留在复现档案：

- internal version labels，例如 `v1`、`v2`、`r1`；
- evidence contract、qualification、eligibility；
- gate、release gate、approval；
- lock、locked artifact；
- fingerprint；
- pipeline；
- certified row、certification ledger；
- provisional arithmetic accounting；
- job ID、Slurm、queue、node name；
- output prefix、launcher hash、solver hash；
- sync status、pull status、remote/local conflict；
- manuscript release、promotion to evidence。

软件包版本和公开数据产品版本如为科学复现所必需，可以在 Data/Code availability 或复现仓库中说明；本规范禁止的是内部项目版本和审批语言，而不是必要的软件环境信息。

## 4. 科学上可以直接写出的质量信息

以下内容不是内部治理语言，可以进入 Methods 或 Supplementary Methods：

- 数据来源、获取日期、空间范围和时间范围；
- train/validation/test 划分；
- 图层定义、稀疏化规则和参数；
- 完整 Parseval energy denominator；
- repeated-eigenvalue block 的完整投影；
- maximum relative residual was below \(10^{-7}\)；
- five independent model initializations；
- all methods used identical training observations and sensor sets；
- performance on held-out future observations；
- prespecified numerical-accuracy criterion；
- prespecified service requirement；
- confidence interval、bootstrap unit 和 multiple-testing control。

## 5. 内部表述到科学表述的转换

| 内部表述 | 投稿科学表述 |
|---|---|
| 通过 Parseval-v2 数值门 | The cumulative projection used the full lifted-signal Parseval energy and terminated at a complete eigenspace; the maximum relative residual was below \(10^{-7}\). |
| graph fingerprint 一致 | All compared methods used a graph constructed from identical training observations. |
| selection fingerprint 一致 | All compared reconstruction methods used the same physical sensor set. |
| Stage 2 locked test | Hyperparameters and sensor locations were selected before evaluation on held-out future observations. |
| v2 actionable bandwidth | A train-only node-domain effective bandwidth. |
| 结果获得投稿资格 | The result satisfied the prespecified numerical and experimental criteria. |
| 运行流水线 | The analytical framework / computational procedure / sequence of analyses. |
| 认证合并 | The interval-resolved eigensolutions were combined after checking residual accuracy, spectral continuity and complete eigenspace boundaries. |
| 暂算进度 | 不进入投稿材料；等待完整数值结果后再陈述科学结果。 |

## 6. Stage 1/Stage 2 的投稿改写

内部执行仍可使用 Stage 1 和 Stage 2。投稿结果章节优先改为：

1. Multilayer spectral organization of infrastructure signals
2. A node-domain bandwidth for sensor placement
3. Predicting retention–service relationships on future observations
4. Transferability and resilience of sensor-placement mechanisms
5. Prospective traffic-state and environmental reconstruction
6. Service-equivalent reliability and sustainability consequences

若方法部分必须解释两类分析，可以写：

> We first quantified descriptive multilayer spectral energy concentration over the analysis window. We then rebuilt all data-dependent graph relations from the training observations and evaluated sensor placement and reconstruction on held-out future observations.

需要同时说明：full-window analysis 的系统特定层组合、权重、谱维数、节点基和传感器排序没有传入 reconstruction analysis；共享的只是预先确定的关系层定义与算法族。主要机制证据来自 train-only graph 和随后时间块上的 cross-fitted spectral evaluation。不要写成项目审批顺序或结果资格流程。

## 7. 表格与图件生成规则

1. 科学表格源只包含科学字段；内部路径、哈希、作业号、资格状态和发布标记必须在导出前移除。
2. 图注描述数据、方法、统计单位和不确定性，不描述文件来源、检查点或审批过程。
3. 数值暂算、未完成作业和未通过预设数值精度的结果不进入图表源。
4. 同一传感器集合的内部身份校验保存在审计表；投稿文本只写各方法使用相同物理传感器集合。
5. 最终生成后对主文、补充材料、cover letter、摘要、表格 Markdown/LaTeX 和图中文字运行语言检查。

## 8. 投稿前检查

- 术语是否把 supra spectral rank 错写为物理传感器数？
- 是否把 \(\rho\) 写成可删除传感器比例？
- 是否把 sample-LMMSE、图带限最小二乘或 Gauss--Markov 条件下的理论界外推给 Transformer？
- 是否把经验协方差线性预测器误称为 exact MMSE 或 BLUE？
- 是否把回顾性 masking 写成真实故障或现场干预？
- 是否把已存在但后来下载的数据写成 prospective？
- 是否把嵌套尺度、年份或随机种子写成独立系统？
- 是否出现内部版本、锁、指纹、门槛、流水线、审批或作业记录？
- 是否统一使用 sensing compressibility、sensor deployment、multilayer spectral projection、signal energy、spectral energy、multilayer graph low-frequency subspace、Transformer、traffic-state reconstruction、transferability 和 resilience 等科学术语？

## 9. 科学主张人工检查

管理语言扫描不能判断科学主张是否越界。投稿前还必须逐项人工确认：

1. full-window multilayer spectral analysis 只称描述性分析；任何影响 sensor placement 或 reconstruction 的系统特定数值均由 train-only / cross-fitted analysis 重新估计；
2. \(r_{\rm sup}^{\ast}/L\) 不称为 physical sensor count、minimum deployment 或 removable fraction；
3. fixed-20% reconstruction 只称历史锚点，不替代完整 retention–service curves；
4. 18 个尺度约为 6 个相关数据族，不写成 18 个独立系统；随机种子、时间点和嵌套尺度不扩大科学样本量；
5. TAMU ACTIVSg 与 SimBench 明确为 synthetic mechanism/boundary evidence，不写成 real operational power systems；
6. 已存在但后来下载的数据称 external retrospective validation；只有方案冻结后新产生的数据才称 prospective；
7. cold-start、historical warm-start 与 external prospective prediction 分开；
8. 最小充分布设规模显式限定 placement policy、decoder、failure scenario、confidence level 与 service requirements；
9. 图、表、LaTeX、CSV 和矢量图文字人工检查，不把 Markdown linter 的无命中视为科学表述合格。
