# EPA：固定训练子空间的后续训练年份检验

下一问题是：较早训练期形成的节点子空间能否迁移，而不是再次证明构图样本内集中。依据当前方案3.4/执行管线7及已接受`stage1b_epa_four_graph_scientific_acceptance_20261017_r1.json`；本单只作本地准备，无新计算。

| 视图 | 拟合→held年份 | N / 固定K | held小时 |
|---|---|---:|---:|
| train2018_hold2019 | 2018→2019 | 97 / 81 | 8760 |
| train2018_2019_hold2020 | 2018–2019→2020 | 94 / 81 | 8784 |
| train2018_2020_hold2021 | 2018–2020→2021 | 88 / 74 | 8760 |

每折仅配对原边界view与同名已接受图目录，读取已有`node_basis.npy`、`analysis_center_z.npy`及对应`held_training_model_input_z.npy`、时间轴和原mask。令`Y=held_z-fit_analysis_center_z`，报告`||Y U_K||²_F / ||Y||²_F`及互补谱尾；K、列轴、预处理和中心均冻结，不重新eigh、不重选K、不减held自身均值。full_training的81站/K69资产不进入这三次held检验。三折资格集合不同，不拼接列、不平均K；重叠拟合窗口不是三个独立网络。六数据族×三尺度也不是18个独立网络。

这个能量比的对象是已明确填补的运行输入，不是未观测原始浓度的真实能量；它包含相对拟合中心的水平漂移，与旧PeMS/SimBench“每块自身中心化”终点不同，不能直接作同指标排名。披露每折held原始观测数/比例和mask角色；缺失点不作真实评分标签。若另报投影误差，只能在原观测mask上对原浓度评价，并须先固定该附加终点；全输入投影误差也不是保留少数检测器后的独立重构服务。

现有接口不能直接释放：`stage2_roll_forward_mechanism.analyze_mechanism`会重求谱、重选fit K并重新中心化held；旧结果保留，不改变旧接口。`spectral_energy_curve`是训练K分析，不应用于held选择；`theory.multilayer_gsp.spectral_energy_distribution`按传入模式的能量归一化，只传U_K会在K处成为1。新fixed-basis scorer仅复用投影/einsum数学和原已接受正交基，不重新认证旧特征对或复制旧资产。mask只报告覆盖，本批不增加观测点误差、随机对照或统计区间。

三个固定operational-input诊断可先计算，不构成正式对照机制。physical-only的原`W_dist`及既有normalized-Laplacian/dense数学具备，但控制基尚未计算，仍须先固定与主K匹配及简并边界处理。其他负对照只有方案中的族，未找到EPA具体冻结实例、数量、种子及秩/边密度口径；正式控制比较前须明确，不能依据本轮诊断挑选控制，不能用旧全窗最佳层或临时补值求显著。本单不添加控制、CI或bootstrap。

新接入为`stage1b_epa_fixed_basis_held_operational_20261017.py`、同名`run_...`worker及`prepare_submit_stage1b_epa_fixed_basis_held_once_20261017.py`。三fold各1CPU/4GiB，node001–006按资源放置，零重试/无同步；普通source/input准备和本地队列提交分开，root审查后唯一执行。新输出`formal-root/data/stage1b_epa_fixed_basis_held_operational_20261017_r1__<view>/complete.json`，仅回收小摘要；一个协调者核对原退出及三fold坐标。

保持95%只支持这一固定子空间能量目标；未达则保留，不增K追线、不据此否定重构。相对匹配对照的优势、时间稳定性及其余反事实完整才加强多层机制主张，单次通过不证明传感器数量。Stage2仍需完整训练指导/排序及自身输入与服务验证接入，不由能量比例自动放行或取消。
