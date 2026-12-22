# SimBench L0：确定性电压重构曲线工作单

日期：2026-10-17。内部实验准备文件；本工作单尚未派发计算。

## 科学目标与当前决定

检验已接受的训练期节点结构及嵌套母线排序，在不同测量数量下是否支持良好的验证期电压重构。先得到原单位完整曲线，再根据事先明确的电压服务要求确定是否能选择最小充分数量。训练块迁移的94.6669%是有效结果，不调大早期K追求95%，也不据此预判重构失败。

SimBench L0可独立于TAMU V10k失败半片推进。它是德国合成电网机制证据，不是欧洲真实运营网络确认。本轮不重做边界、构图、谱分解或完整排序。

## 可复用输入

远端项目根为`/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2`。

- 边界目录：`data/stage2_simbench_power_l0_boundary_v1`。固定1,942个母线、35,136个15分钟观测；训练为全窗口行`[0,21082)`，验证`[21082,24596)`，未来`[24596,35136)`。
- 训练输入：上述目录的`training_graph_input`。已记录训练清单标识`700da34467c1e281ec17514dcc3ac05bc91b822e369752f53e121898758139a8`。使用`train_voltage_pu.npy`、`train_model_input_z.npy`、训练均值/尺度、时间轴及母线ID。
- 验证输入：上述目录的`validation_visible`，目标是`validation_voltage_pu.npy`，模型输入是`validation_model_input_z.npy`。未来目录保持不可见，不读取原全年度缓存来替代已分区输入。
- 部署图：`data/stage2_simbench_power_l0_multilayer_graph_formal_20260912/simbench_power_L0__deployment_all_train__1c6def49ab340843.pkl`。已记录图标识`1c6def49ab3408437699bfb3befa431739d602fb1f743c259bd5d6a31a0e9f0d`。
- 部署指导已接受：`K_op=81`，最大特征对残差`2.313279351303613e-15`，训练期95%能量边界`[0.9502234278506274,0.9502234280954894]`，完整排序已发布。仅复用原指导包、排序与归一化Laplacian，不从机制图生成部署排序。

接受依据为统一执行方案第35、37节；边界和双图的小清单已保存在`logs/rollforward_training_inventory_20261015_r1.json`。本工作单只引用已有记录，没有重新读取数组或核验已接受科学结果。

## 预算与解码方法

使用研究方案既定两组网格的并集：`q={0.02,0.05,0.10,0.15,0.20,0.30,0.50,0.70}`与`n_s/K_op={0.5,0.75,1,1.25,1.5,2,3,4}`。按已有`formal_dual_retention_grid`的half-up规则计算，本系统的候选整数预算为：

`39,41,61,81,97,101,122,162,194,243,291,324,388,583,971,1359`。

这16点由N=1942、K=81推导，不是PeMS预算的移植；最终执行只接纳原指导清单允许的deployable capacity以内预算，超出者明确列为不可用。所有预算使用同一原完整排序的前缀，所有decoder共享相同物理母线集合。

| 方法 | 首轮范围与含义 |
|---|---|
| train-only sample-LMMSE | 全部可实现预算；训练期拟合一次均值与收缩协方差，逐验证时刻仅条件于当时可用的保留母线 |
| Laplacian/Tikhonov | 全部可实现预算；复用训练期Laplacian，在训练内固定时间块选择正则化，不用验证目标调参 |
| strict graph-bandlimited least squares | 只在实际采样基满列秩且满足已有数值条件时输出；39、41、61因小于K必然不可辨识，其余13点也不能仅凭数量宣称可辨识 |

原单位是电压幅值p.u.，变换为`z=(voltage_pu-training_mean)/max(training_std,1e-6)`，逆变换必须是`identity`而不是`expm1`。已接受L0边界声明全源有限且无失败潮流，因此可以在接口中物化全真观测掩码；不得将这条L0事实扩展到L1/L2。均值回退使用原训练均值；sample-LMMSE不称为exact MMSE或BLUE，Tikhonov不称为BLUE。

## 真实文件接入缺项与下一释放动作

现有纯数值核心`stage2_train_only_sample_lmmse_validation.py`与`stage2_train_only_graph_signal_validation.py`已支持`inverse_transform="identity"`，应原位复用。两个现有`*_file_worker.py`却固定PeMS边界schema、`detector_ids`、流量字段、log1p参数及`inverse_transform="expm1"`；SimBench指导另用`bus_ids`与`spectral_analysis`。这是真实输入差异，不能直接运行PeMS worker、改名数组或猴子补丁绕过。

一次必要的新小清单观察已通过原固定Session完成，结果保存在`logs/sensing_dependency_location_observation_20261017_r2.disposition.json`。原部署guidance目录为`data/stage2_simbench_power_l0_guidance_deployment_formal_20260913_r2`；原指导清单17,211B，原验证清单1,979B，二者与已接受训练边界关联一致，指导容量为1,942。只读取了小JSON及有限目录名，没有复制图或数值数组，也不重复这一观察。

最小显式接入模块为`stage2_simbench_l0_identity_file_inputs_20261017.py`，直接提供原两数值核心的identity-transform参数、原母线/时间轴、完整排序、K边界与Laplacian，不另写解码算法、不改变已接受PeMS入口。实际执行仍需由Scheduleurm外层接入承担任务和唯一结果发布，sample-LMMSE原外部receipt/verifier要求继续保留，不能在接入中自授生产资格。新小型合成测试检查identity参数、排序前缀、清单关联及不可辨识结果。

首次6项新合成测试通过（3.64秒，Python退出0）：可见文件连接不读future、保留p.u.；实际记录清单不匹配与训练关联错误时停止；所有LMMSE前缀共享同轴；原LMMSE与图核心在小数据上保持identity原单位；严格低K点保留不可辨识。没有重跑旧测试或读取实际科学数组。

独立审查指出原排序验证helper会重新生成已接受完整排序；现改为仅按原记录的ranking/basis内容标识及K/N/capacity绑定新读取的输入，不重建旧排序，也不新增标识格式。只运行这一修正对应的1项新测试（1.74秒/Python0，前6项未重跑）：禁止调用重建/旧验证helper时仍接受正确原排序，错误但仍完整的排列被拒绝。

Tikhonov沿用核心已固定lambda候选集及训练内评分目标；训练内两个连续时间块可固定为行`[0,10541)`与`[10541,21082)`，两者都位于既定训练分区。其含义是训练内调参，不冒充新的roll-forward独立检验。正式文件接入还需将该选择明确记录，不能静默继承PeMS时段。

上述原清单已定位且本地保留，不再作为输入未知项。当前还需接入外层执行与结果发布，以及独立审定后的任务依赖/节点可见性安排。因此本工作单不是可执行提交命令；不能凭资产存在推断节点当前可见性、依赖就绪或空闲资源。

## 曲线报告与最小数量的边界

第一批可在输入接入完成后产生验证期描述性曲线，即使尚未选择运营阈值。输出全网络RMSE/MAE（p.u.）、pooled R²、节点负R²比例和worst-decile节点误差，并分别保留retained-truth substitution前的decoder输出、替代后的全网络服务及动态未保留节点诊断。原排序没有本工作单新设的sentinel或强制站点，不能声称已经完成固定sentinel、覆盖、公平或安全约束实验。

电压运行范围、事件定义、可接受RMSE/MAE、worst-decile与失败服务要求没有在当前正式记录中形成SimBench预声明要求。不得复制PeMS的R²≥0.90/负R²≤0.10，也不得把任意p.u.偏差称作运营标准。没有这些要求时不输出最小充分传感器数。

共同重采样的时间块、训练定义空间分组、复制数及联合一侧区间设计需按15分钟合成电压过程预先确定，不能自动沿用PeMS的288步、46组或639次配置。需求与统计设计在读取本分支验证曲线前单独固定；若先看描述性曲线，再制定需求，后续结论必须标为探索性并另留确认数据。未来只在冻结排序、decoder、需求和验证选择后确认一次，不据未来失败提高预算。

## Scheduleurm并行与唯一归并

计算只在node001–node006，cpu1/cpu2排除；网关负责依赖配送和小型最终汇总。复用已存在的Python/NumPy/SciPy环境，只有真实缺项才准备匹配Linux/ABI的离线包，不重复安装已接受环境。

自然计算坐标为`simbench_power_L0/deployment_all_train/placement/decoder/k/run0`。确定性方法每预算只有一个规范运行，不制造种子重复。共享sample-LMMSE训练拟合一次；不能为增加shard数量在每片重新拟合同一协方差。Tikhonov/strict可按预算分片，但共享已接受图、基、排序及训练统计，避免重复构图或谱分解。实际并发按实时内存、CPU和I/O分配，不把16预算等同必须16并发；首次新文件接入小任务通过后才释放长计算。

本批由一个协调入口拥有最终inventory。各预算只写自己新的输出目录；一个预算两图方法的available/unavailable状态分别记录。唯一合并者核对预定坐标集合、预算、训练/验证时间轴与母线顺序、原worker退出、完整输出清单及预测形状；缺失或重复坐标保留并停止完整曲线发布，不用部分科学输出补齐。预测数组留服务器，本地只回收必要小日志和最终JSON/表格。共同重采样完成前不合并或平均分片置信区间及最小预算。
