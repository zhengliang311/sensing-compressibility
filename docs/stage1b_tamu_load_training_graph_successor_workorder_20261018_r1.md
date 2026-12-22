# TAMU load：三训练视图构图的下一步

本轮已接受 t8507 的训练边界。三视图各自保留 1,125 个母线是本轮原始 manifest 的实际结果，不是从旧缓存名称推定；后续仍分别绑定各自节点轴、`train_model_input_centered_mw.npy` 与原观测掩码。输入为因果填补后的 MW 减本折拟合观测均值，不改为空气 z 或交通 log1p，不读取 held、validation 或 future 数值。

| 视图 | 拟合范围 | 小时数 | 真实日历月数 |
|---|---|---:|---:|
| `train_janfeb_hold_marapr` | 2016 Jan–Feb | 1,440 | 2 |
| `train_janapr_hold_mayjun` | 2016 Jan–Apr | 2,904 | 4 |
| `full_training` | 2016 Jan–Jun | 4,368 | 6 |

## 固定电力层定义

- L1 复用 `scripts/path_b_tamu_cache.py:build_electrical_distance_knn` 与 `sensingcompress/data/loaders/tamu.py:build_electrical_graph`：在完整 2,000 母线拓扑中计算 BR_X 最短路，保留所有中间母线；k=4、Gaussian σ=0.5 p.u.，沿原并联电抗合并、非正电抗 1e-3 处理与最大值对称化。不能先将拓扑诱导到所选负荷母线；`W_road`/`W_dist` 是同一个物理层，不能重复计权。
- L2 复用 `sensingcompress/graphs/multilayer.py:correlation_pearson(X, k=4, threshold=None, keep_negative=False)`：正 Pearson、每行 top4、最大值对称化，不改成绝对相关。
- L3 复用同文件 `mutual_information(X, k_neighbors=5, k=4, threshold=None, random_state=0, n_jobs=资源约束值)` 的全配对定义。每个靶节点使用完整且顺序不变的其他节点特征和全部拟合小时；收齐所有原始有向行后，先算 `(M+M.T)/2`，再 top4 和最大值对称化。不得先在 shard 内截边或划分特征列改变估计器随机扰动顺序。
- L4 复用同文件 `granger_causality(X, max_lag=3, alpha=0.05, standardize=True)`，随后最大值对称化：连续小时 lag3 即 3 小时，全配对原 OLS 联合 F 检验与 `-log10(p)` 权重。内部标准化属于原估计器，不改变 MW 模型输入。不得隐式替换为空气/PeMS 筛选、BH 校正或其他采样间隔的 lag。
- L5 对真实拟合日历月分别使用同一正 Pearson k4：Jan/Feb/Mar/Apr/May/Jun 分别 744/696/744/720/744/720 小时，形成 2/4/6 月片；不使用旧全年等长 732 小时近似月，也不引入空气的 336 小时规则。

月层沿已有稳定层归约；五逻辑层采用 `scripts/revision/stage2_actionable_node_bandwidth.py` 的公共物理节点数学与 `equal_unique_laplacian` 复制不变计权。实际归约和权重随结果保存，不提前假定必为五个不同 Laplacian。若谱接口另取拟合分析中心，须显式保存，后续 held 只复用该中心。完整谱得到的 K 是拟合表示维度，不是保留检测器数量。这里的月层是新训练内 Stage1B 定义，不声称补齐或改变既有 Stage1A 稳定 L5 的 14/18 结论。

## 唯一待实现的关键接入

原 Granger 接口没有可派发的靶行参数；下一步需实现保持上述原数学的 MI/Granger 靶行任务及精确归并。首批真实 shard 就是最终计算的一部分，不另跑并丢弃调参样本。每个视图须覆盖全部有向靶行/节点坐标且无缺失、重复或跨视图混合，完整收齐后才做全局对称化与稀疏化；随后接入五层节点算子和完整谱。

并行轴为三视图及各自靶行，分片数、CPU 和内存由实际输入规模与 node001–node006 当时可用资源确定，不按 576 名义核心预设大额配额，不创建 GPU 工作。环境沿已接受运行时复用，只补新源码/视图输入可见性；本工作单不提交任务、不重验旧资产，不扩大到 V2k 或 Stage2。

## 本轮最小接入

新核心 `stage1b_tamu_load_training_graph_20261018.py` 保留原全配对数学，新增靶行与完整坐标归并；worker `run_stage1b_tamu_load_training_graph_20261018.py` 分 `rows/finalize`。每层、每视图按 25 个靶节点分成 45 片，共 270 个最终行任务；每片 1 CPU、4 GiB、BLAS1，实际同时运行数由调度器与节点实测资源决定。随后每视图仅一个 4 CPU、8 GiB、BLAS4 的完整谱归并任务。原始观测掩码仅在最终训练图摘要报告覆盖，不解释成填补数据的潜在真值。

`prepare_submit_stage1b_tamu_load_training_graph_once_20261018.py` 将源码准备与队列写入分离，零自动重试、关闭结果同步。归并阶段在本地所有 270 个实际行任务 `done0` 之前不消费入口；之后按各任务实际节点批量读取原 exit/token 与小型完成记录，全部精确为零才发布三份固定前序清单。最终 worker 仍检查所有有向行恰好覆盖、物理轴与本折一致后才组图；任一缺失、失败或不确定均不发布部分图。四个核心等价性、两个新装配和两个派发口径 synthetic cases 均首次通过；尚未安装、提交或得到新科学结果。
