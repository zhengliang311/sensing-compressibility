# EPA：四训练视图的空气关系图与节点结构

2026-10-17，内部下一计算工作单。本批属于Stage1B结构准备，不运行Stage2重构、预算、布设或未来确认。

接受输入沿用`logs/stage1b_epa_t6698_training_boundary_independent_qualification_20261017_r1.json`；不重读/复制/重校验已接受原件。实际worker为新计算必要地加载对应服务器view的训练数组，原始mask与单位仍引用原边界，不重新认证边界。

| 独立view | 训练小时×物理站点 | 月度切片 | MI行数 | Granger连续小时行数 |
|---|---:|---:|---:|---:|
| full_training | 35064×81 | 48 | 20000 | 35064 |
| train2018_hold2019 | 8760×97 | 12 | 8760 | 8760 |
| train2018_2019_hold2020 | 17520×94 | 24 | 17520 | 17520 |
| train2018_2020_hold2021 | 26304×88 | 36 | 20000 | 26304 |

## 固定科学定义

原空气层含义与估计族不变：L1地理距离KNN（k8、sigma300km，不伪造道路或电网连接）；L2正Pearson top8（不是绝对相关）；L3 screened MI（Pearson screen48、KSG neighbors5、random_state0、top8、maximum对称）；L4 screened Granger预测关联（screen32、小时lag3、原pairwise alpha0.05、maximum对称）；L5训练期月内正Pearson top8，月份至少336小时。

修复旧小时构建路径的实际时间语义问题：MI可按明确的最多20,000个linspace整数索引取样；Granger始终接收完整连续小时训练序列，不能把不等间距MI样本解释为小时lag。未改变旧描述性图或结果。当前L4保留原pairwise筛选，不冒称FDR控制或因果干预结论。

新节点结构政策在查看held结果前固定：L5按现有stable方法取月度平均邻接×边出现频率；五个逻辑层分别构建对称归一化Laplacian，沿用现有重复层不改变总权重的equal-unique默认collapse。每view完整dense-eigh，使用该view训练model-z重新训练内中心化后的谱能量与epsilon0.05。原库的残差、正交性、简并块及Parseval规则不变；未解析的K保留未解析，不人为制造带宽或传感器数量。

本批只加载`train_model_input_z`、训练时间轴、站点ID/坐标及原mask轴，绝不打开held、validation、future或原始全年度pickle。图和训练谱描述明确填补过的训练model输入，不把填补值当真实浓度标签；原LC单位和mask路径保留。四view节点集合不同，不按列位置堆叠。held谱能量、稳定性与负对照需后续明确缺失处理后另行计算；训练期集中不等于交叉拟合机制通过。

## 实现与执行准备

- 新接入：`scripts/revision/stage1b_epa_air_graph_adapter_20261017.py`。
- 新worker：`scripts/revision/run_stage1b_epa_air_training_graph_20261017.py`，每view一个唯一任务；默认只打印准备状态，实际加`--write --view <view> --jobs <调度CPU数>`。
- 原位复用`sensingcompress.graphs`、既有EPA月度函数、WebTRIS原screened估计函数，以及`stage2_actionable_node_bandwidth`的normalized/collapse/dense节点数学。库文件名称不表示本批运行Stage2。不得运行PeMS固定文件reader、roads、log1p、绝对Pearson或weekly-L5。
- 新快照拟为formal-root下`code_snapshots/stage1b_epa_air_graph_20261017_r1`。两新文件置于快照顶层；必要未修改库源通过既有dependency-closure准备工具按原package路径绑定，`PYTHONPATH`指向该新闭包。不假定服务器旧PeMS快照包含EPA库源，不覆盖任何旧源。
- 先确认目标节点NumPy/Pandas/SciPy/scikit-learn/joblib实际可导入及源/训练输入可见，记录版本。已接受边界的六节点NumPy/Pandas事实不代替新图依赖；只有真实缺包才从既定跳板准备离线包。
- Scheduleurm按node001–node006当时资源放置，建议每view4物理CPU/8192MiB、BLAS线程1、零GPU、零自动重试、关闭目录同步；可4view并行，不为填满500核重复构图或拟合。`--jobs`与实际CPU申请一致，worker再次检查affinity至少jobs及MemAvailable至少8GiB；8GiB虚拟保护与RSS申请概念不同。
- 每view新独占输出为`formal-root/data/stage1b_epa_air_graph_20261017_r1__<view>`。一个view负责人完成其共享预处理、五层及节点结构；内部MI/Granger按目标行并发与独立新row checkpoints归并，避免跨节点重复读取/构造同一矩阵。任何失败保留部分目录，不回放。

所有图、节点基和训练谱数组先发布，最后独占写`complete.json`（包含文件形状、nnz、物理ID轴、策略与原退出关联）。只回收新小complete/日志；图、基、model数组留服务器。四view汇合者只整理各自状态，不把其当四个独立网络，不平均K或置信区间。

实际控制器为`prepare_submit_stage1b_epa_air_graph_once_20261017.py`，远端准备与本地队列写入分开：普通权限`--prepare-remote`仅以一个Session完成一次stdin独占安装、六节点新依赖/可见性检查，独占保存四个任务的prepared记录后退出；`--submit-prepared`只读该记录和既定本地queue，逐一生成唯一intent并调用CLI，不创建Session或重装源码。本机C盘队列写入所需升权仅用于后一阶段；CLI环境显式指定既定state目录与nodes文件。首个不确定/失败请求停止该阶段后续动作，已有成功提交不重复派发。prepared节点池不是资源预约，Scheduleurm实际放置与worker启动检查仍必需。

## 本地首次验证状态

8个新增合成合同已通过，原科学/边界测试未重复。首次7项中4项内存合同通过；3项filesystem夹具在Windows默认Temp目录遇到权限问题，改为新的workspace合成目录保留证据后，仅这3项分别通过（1.240/0.081/1.424秒）。其中小型真实MI/Granger与完整节点算子运行通过，使用的全部是合成数值。新增JSON发布合同另首次通过（0.010秒）；两新源Python3.10 AST通过。

当前无远端、安装、派发或实际EPA图/谱结果。独立源码审查和真实依赖/资源准备完成后，root才可释放本批四任务；原边界、Stage1A结果和其他系统不变。
