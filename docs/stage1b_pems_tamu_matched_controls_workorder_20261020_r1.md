# PeMS L0与TAMU负荷：新的三折匹配机制对照

2026-10-20。本工作单与`configs/stage1b_pems_tamu_matched_controls_20261020_r1.json`共同冻结新比较，须先于两项新TAMU held评分实际执行。当前仅本地协议，不代表接入、派发或科学接受；不向已经退休的EPA/EEA/WebTRIS八折面板追加样本。

## 问题与三个固定坐标

检验同一拟合表示维数、节点轴、原中心及后续训练块下，多层表示相对physical-only和条件随机表示是否保留更多运行输入能量。只新增两控制族，不重新计算已接受主方法，不增K、不held自中心、不按结果增加实例。

| 家族/折 | 原图 | N/K | 拟合→held（左闭右开） | 物理层/原单位 |
|---|---|---|---|---|
| PeMS L0 `train1w_hold1w` | t8514 | 320/33 | Apr13–20→Apr20–27，2026；held2016个5分钟点 | `W_road.npz`；车辆/5分钟，能量在log1p域 |
| TAMU `train_janfeb_hold_marapr` | t10576 | 1125/956 | Jan1–Mar1→Mar1–May1，2016；held1464小时 | `W_dist.npz`；MW |
| TAMU `train_janapr_hold_mayjun` | t10577 | 1125/954 | Jan1–May1→May1–Jul1，2016；held1464小时 | `W_dist.npz`；MW |

PeMS原t9762主分数已经接受并已知，这一新比较是探索性的。TAMU两主分数尚未评分，本控制设计和随机算法在它们之前固定；实际控制仍须等待各自主任务原退出、唯一回执及小摘要接受。未知TAMU任务ID保持null，不创建假的前序或接受别名。两个TAMU拟合期重叠，三折不是三个独立运营网络，也不是未接触的真实外部确认。

PeMS直接复用原`held_training_target_flow.npy`与mask，以原`fitting_impute_log1p.npy`填补缺失输入，对真实非负流量作log1p，只减原`analysis_center_log1p.npy`，尺度全1；source/graph `detector_ids.npy`必须相同。`W_dist`是候选距离层，不代替此处原道路物理控制。TAMU的`held_training_model_input_centered_mw.npy`已减该折`train_center_mw`，只能再减原图`analysis_center_mw.npy`一次；不再减训练中心，不套用空气z或交通log1p。两域分别报告，不对保持率做跨单位合并排名。原mask仅披露可观测覆盖，不将填补输入宣称为未观测真值。

## 共同分母、物理控制与零块

三折共同遵守原八折控制定义：`Y=held_model_input−original_fitted_analysis_center`，`D=||Y||F²`，只读复用原主方法小摘要中的主保持率及完整分母。新控制核对自身分母与该原分母一致后计算`Δphysical=ηmain−ηphysical`、`Δrandom=ηmain−mean_r(ηrandom,r)`。主保持率与分母的TAMU数值必须来自B后续真实接受，不能在配置里预填。

Physical每折一个规范计算，消费原物理邻接，复用`stage1b_fixed_basis_paired_controls_20261018.py:physical_control`的对称单层归一化、孤立节点零对角、PSD/残差与完整块规则。K若切入简并块，精确rank-K标为`not_identified`，保留块前后投影及`[ηmain−ηphysical(k+),ηmain−ηphysical(k−)]`；不能偷增维或任选有利方向。边密度披露，但不声称已匹配。

随机控制条件于**主算子原已接受完整零块**`Z∈R^(N×q)`。复用`original_zero_block`：从原保存特征值中已经按原PSD规则置零的完整前缀及其已接受块端点取得q和Z；不估计新阈值、不默认q=0、不硬塞常量零模、不重求主谱或重新认证主特征对。原数值容差固定：对称1e-11、原PSD1e-9、完整块相对1e-8、Gram rtol/atol各1e-8、物理相对残差1e-7、能量/分母比较1e-8。

## 随机算法、Haar等分布及新种子映射

新面板固定99例，`r=0..98`，root seed为**20261020**；NumPy2.1.3的`default_rng(SeedSequence([20261020,family,fold,r]))`、PCG64、float64标准正态按C顺序生成。家族编号固定PeMS=3、TAMU=4；PeMS fold=0，TAMU按上表为0、1。这是新实例集合，不修改旧root seed20261018/八折编号，也不宣称逐实例复现旧随机方向。失败实例保留并暂停完整汇合，不换seed或重新抽样。

PeMS采用原直接算法：生成`G[N,K−q]`，投影`(I−ZZᵀ)G`、薄QR，再与Z并列形成rank-K控制。只有其原正交条件满足才评分。

TAMU采用预先固定的Haar尾空间算法以避免每例生成约千列随机基：令`d=N−q`、`k=K−q`，在`Z⊥`中生成`G[N,N−K]`的投影并作薄QR得T，尾维数分别为169、171；条件rank-K投影为`P=I−TTᵀ`。若高斯投影通过原正交容差，则T在`Gr(d,d−k)`上具有旋转不变Haar分布。映射`T→Z⊕(Z⊥∩T⊥)`把它送到`Gr(d,k)`上的旋转不变分布，因此与原直接高斯/QR条件rank-K控制**同分布**。这只是分布等价，不是相同seed下相同子空间；没有把新尾方向对应为旧99实例。

得分为`ηrandom=(D−||YT||F²)/D`，不物化N×K基，也不重算主投影。薄QR为`numpy.linalg.qr(mode='reduced')`，检查`TᵀT≈I`和`ZᵀT≈0`使用上述原Gram容差。q=K时按原定义退化为同一固定零子空间，仅报告一个固定结果和零随机例，不伪造99重复。数值能量超出原允许误差时停止，不通过裁剪、追加正交步骤或重新抽样改善结果。实际实现必须经过新小型投影恒等连接检查和独立窄审，准备状态不代表实际科学通过。

报告全部实例、均值、原`.05/.25/.5/.75/.95`线性分位数及main+99控制的描述性秩（步长1/100）；不产生正式p值、置信区间或“99个独立网络”。匹配维数随机方向不代表重构decoder，不从这些结果选传感器数量。

## 执行与唯一汇合

自然任务是系统×折，三折各一次加载held供一个physical和99random共享；旧八折消费者退休不重放。只有实测成本需要时才按预先登记的连续r块分片，物理只算一次；原图、基、中心不在各片重新生成。Scheduleurm在node001–node006按实际CPU/RAM/I/O派发，零自动科学重试、无结果目录同步；原环境复用，实际预算由新实现确定。

唯一汇合者按新三折及真实任务/原图/主摘要、物理轴、K、单位、中心和分母核对；每个非退化随机分支0..98恰一次。缺失、重复、失败、physical not_identified及退化控制保留原义，不用部分实例发布完整比较，不把分片比例简单平均。只回收小JSON/最终配对表，数组留服务器。新工作单没有派发入口，也不影响A父组、B主评分成员、旧八折接受或既有阶段计数。

依据：当前研究方案/执行管线；`stage1b_fixed_basis_paired_controls_workorder_20261018_r1.md`与原pure core；`sensing_stage1ab_next_wave_20261020_r1.md`§3；原PeMS/TAMU生产源码的文件/单位定义。本次只冻结新协议，不读取退休科学数组或重验已接受结果。

## 同轮最小实现

新单件worker为`scripts/revision/stage1b_pems_tamu_matched_controls_20261020_r1.py`，CLI为`--case pems_l0|tamu_janfeb|tamu_janapr --primary-task tN --write`。新snapshot与输出前缀均为同名schema；旧core在原安装目录复用，不复制或修改。任务为1CPU/4GiB/BLAS1，实际安装、依赖/资源核对、唯一提交和原退出汇合由root接续。

首次8项新合成测试通过（0.35秒/Python0），覆盖冻结seed/坐标、Haar尾投影恒等与零块正交、原主scalar和完整99索引、退化q=K、错误共同分母、PeMS median/log1p及默认无读/POSIX路径。root窄审发现旧physical helper输出标签硬编码W_dist；新适配只把该标签改为通用D−W并记录真实physical文件，旧core和科学数值不变。仅该标签的1项新用例首次通过（0.17秒/Python0），前8项没有重跑。现仅交付已检查的新实现，不以此处文档声称实际提交或接受。
