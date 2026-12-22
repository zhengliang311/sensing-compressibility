# 12 月 13 日｜服务风险和结构预测：第一轮工作交接

## 23:49+08 轮｜五族预测与 EPA 故障两组科研图完成

[本轮记录](../logs/sensing_parallel_progress_20261213_2349_r1.json) · [双图、英文图注与制图数据](../figures/revision/sensing_mechanism_20261213_r1/captions.md) · [制图独审](../logs/sensing_mechanism_panels_20261213_2349_r1_independent_review.json)

五族图保留两个参照模型在两种评价范围下的全部 20 项差值。相对只用预算与规模的预测，结构模型对三个运营族的固定检验站均有改善，但相对更强的无图参照仅 WebTRIS 有改善。EPA 图分列两个尺度、两种解码器在各预算下的最大误差与最大配对增量，同时给出单侧 95% 同时上界。两图均由已验收小摘要直接制成，未新增推断。

12 月 14 日 00:00:51，t46141 仍在 node002 队列，未见原启动记录。Scheduleurm 未给出新鲜可用的计算节点，本轮未发起远程请求、派发或回收。待节点状态更新后跟进原任务，分别核查 L1 的 53 站首段、原布设 L2 的情景分布和 node005 上 t46137 的独立只读取证条件。

## 23:19+08 轮｜明确 EPA 误差要求如何限制站数，接通首段后的代表预算

[本轮记录](../logs/sensing_parallel_progress_20261213_2319_r1.json) · [两类误差上限的联合解释](sensing_epa_service_results_20261213.md)

要求从某档起持续符合两项上限时，最高已测档必须同时通过。四条既有曲线的最大故障增量上界恰好都在该档，因此若该档通过增量要求，区分最低站数的就是绝对误差上限。两种方法在每个尺度上支持的要求组合互不包含。这是原有上界的推论，未另定业务标准。

[逐片提交与回收](../scripts/revision/submit_stage2_epa_placement_fault_wave_once_20261213_r1.py)和[两任务结果绑定](../scripts/revision/stage2_epa_placement_fault_range_binding_20261213_r1.py)已通过七项新增合成测试与独审。各案须先验收自己的高预算首段及同节点核验，才能按实测成本选择代表档。每次只处理一片；未决意图仍占用原区间。没有安装、提交或验收新计算。

23:28:18，t46141 仍排队，未见启动。node005 较早的可用记录已过时，随后未取得新鲜可用节点。t46137 的只读候选取证机会仍未使用。下次先跟进 t46141，再按实测资源分别处理 L1 的 53 站首段及原布设 L2 的情景分布。以下为此前时点。

## 22:49+08 轮｜五族敏感性分析完成，跨网络预测的优势随评价范围反转

[本轮原记录及下一步](../logs/sensing_parallel_progress_20261213_2249_r1.json) · [五族结果与解释](sensing_v3_sensitivity_results_20261213.md) · [主审](../logs/sensing_v3_sensitivity_summary_20261213_r1.five_families.main_acceptance.json) · [独审](../logs/sensing_v3_sensitivity_summary_20261213_r1.five_families.independent_acceptance.json)

**跨族预测。** 23:02 确认 t46138 唯一启动、稳定终态；原退出 0，首收 18,654 字节。15 项来源、分层平均、删一评价族和原精度差值均相符。共同八档中，三个运营族全网均由预算与规模参照预测得更准，固定检验站则均由结构模型预测得更准。结构模型相对非图模型 B 的检验站改善仅来自 WebTRIS；两个合成电网全网均不及 B。五折与汇总均已收口。该训练包含合成电网，纯运营训练的 EEA 仍待决定。

**EPA。** [位置故障评分程序](../logs/stage2_epa_placement_fault_shard_worker_20261213_r1.source.prepared.json)两件已安装一次，先按 L1 的 53 站、首 24 项核实 29 项依赖及资源；评分和同节点存盘核验均验收后，才可按[实测计划](../scripts/revision/stage2_epa_placement_fault_wave_20261213_r1.py)扩展。L2 归属表 t46137 的两次启动仍待区分，未用候选取证机会。[原布设随机故障的存盘核验](../scripts/revision/submit_stage2_epa_scenario_stored_once_20261213_r1.py)通过十项新合成测试与独审，按原编号核对每案 176 组 × 99 个值、复用和全部并列最差情景。尚未安装或执行。

截至 23:05:13，原布设 L1 的 t46141 仍排队，六个 CPU 节点均无新鲜可用资源记录。本轮未新派任务，未开启未来或外部确认资料。下次优先跟进原任务；原布设 L2 不依赖 t46137，满足资源及 497 项依赖时可单独提交。以下为此前时点。

## 22:19+08 轮｜L1 归属表通过；查清 L2 同号两次启动；另补随机故障的分布

[本轮记录与后续条件](../logs/sensing_parallel_progress_20261213_2219_r1.json) · [L1 原摘要](../logs/stage2_epa_placement_fault_map_worker_20261213_r1_originals/L1__full_training/complete.json) · [主审](../logs/stage2_epa_placement_fault_map_worker_20261213_r1.L1__full_training.main_acceptance.json) · [独审](../logs/stage2_epa_placement_fault_map_worker_20261213_r1.L1__full_training.independent_acceptance.json)

**EPA 位置对照。** t46136 原退出 0，11 档、三种位置对照、四种故障率、每率 99 个随机情景与一个定向情景，共 13,200 个名义条件。只需新增 7,617 个计算；另有 4,356 个重复引用、27 个首片引用（对应 24 个不同计算）、1,200 个全集引用。63 站全部复用；53 站需新增 1,199 个。这里只确定了计算归属，未得到完整位置效应。[53 站首段](../scripts/revision/submit_stage2_epa_placement_fault_edge_once_20261213_r1.py)限定前 24 个，29 项依赖的本地清单已接通，尚未安装、准入或派发。

**L2 位置对照。** [t46137 两份原退出](../logs/observe_stage2_epa_t46137_launch_once_20261213_r1.disposition.json)各自与启动记录匹配。确认超时的进程实际退出 0；随后调度器在原 ID 下启动的进程退出 1，两者均已结束。原归属表及摘要存在，摘要的共享存储修改时间比早次退出的记录时间晚约 439 秒，时钟是否对齐未知。未确认唯一写入者或晚次失败原因。已用完启动观察机会，停止了本轮后续远程操作。[下一次专属取证](../scripts/revision/observe_stage2_epa_t46137_candidate_once_20261213_r1.py)仅可在 node005 可用时核 648 字节日志的异常类别并单独保存 3,314 字节候选摘要。保留两次退出，不重派、不作常规验收；候选使用须另行决定。

**原布设的随机故障。** 既有 1,496 项上界中的随机条件是平均均方误差开根，另需查明极端情景。[新统计](../scripts/revision/stage2_epa_scenario_distribution_20261213_r1.py)按原归属恢复每组 00–98 号的全年误差，重复故障集保留全部名义权重，并回对原混合 RMSE。每尺度 176 组；原始情景向量留服务器。[三件源码](../logs/stage2_epa_scenario_worker_20261213_r1.source.prepared.json)安装一次。L1 通过 25 项现场依赖检查后，按 1 核、4,096 MiB 提交 [t46141](../logs/stage2_epa_scenario_worker_20261213_r1.L1__full_training.receipt.json)；22:43:59 仍排队。L2 复用原 t44730，与 t46137 无依赖；待新鲜节点准入及 497 项核对后再单次提交，无须重装。

**跨族预测。** t46138 已有一次确认启动；22:43:59 本机退出字段为 0，但调度器仍标记运行中、终态待确认，未回收。继续跟进原任务。未开启未来或独立确认资料。以下为此前时点。

## 21:49+08 轮｜跨网络改善的边界；三项原任务仍待核

[内部机制报告](sensing_internal_mechanism_report_20261213.md) · [本轮证据与后续条件](../logs/sensing_parallel_progress_20261213_2149_r1.json)

**科学判断。** [纯运营训练](sensing_v3_operational_results_20261213.md)若要在删去任一真实评价族后仍优于 B，EEA 的全网共同八档 B−S 必须严格大于 EPA 族差值的相反数，约 −0.01887。仍需超过三个简单参照。EEA 未评分。[加入合成训练族](sensing_v3_sensitivity_results_20261213.md)后，WebTRIS 的损失幅度大于两个空气质量族各自的增益；只剩一类空气质量网络与交通网络时，改善均不能维持。见[逐族逻辑独审](../logs/sensing_v3_pairwise_sign_logic_20261213_2149_r1_independent.json)。未提前计算完整汇总。报告限定了复制层反例的耦合强度，区分位置收益、曲线预测和站数决策。

**原任务。** 22:01:17 本机 t46136、t46137、t46138 均列为 queued，未见新增启动事件。node005 未见新鲜可用样本。t46137 实际启动仍不明，[只读入口](../scripts/revision/observe_stage2_epa_t46137_launch_once_20261213_r1.py)未用。下次先查原 ID 的全部启动历史、原意图和回收状态；条件具备才核对 node005。L1 和五族汇总按各自原 ID 独立跟进，不重派。V10k [新观察](stage1_v10k_seq8_short_reference_phase_design_20261213.md)在 HPC 认证响应阶段断流，未到达节点命令；本轮随即停止远程和调度操作，保留意图，不重放。

**后续准备。** [EPA 分片衔接](../scripts/revision/stage2_epa_placement_fault_coverage_20261213_r1.py)把每档已占范围和已验收范围分开。首段使用原计时、内存及读写记录，未决意图不能算作已完成。[地理中断](sensing_epa_geographic_outage_design_20261213.md)新增同半径暴露的双向计数关系及候选计算，八站示例的取整预期已更正。[PeMS 核验工作端](../scripts/revision/stage2_pems_first_statistics_worker_20261213_r1.py)使用首片完整回执和原资源记录。三项均仅完成合成测试和静审。未处理真实数组，未放行新任务或读取未来及外部确认资料。以下为此前时点。

## 21:19+08 轮｜EPA L2 归属表启动未确认，L1 和五族汇总仍按原 ID 跟进

[本轮证据与后续条件](../logs/sensing_parallel_progress_20261213_2119_r1.json) · [通信连续中断设计](sensing_epa_communication_outage_design_20261213.md)

**调度。** 21:22:56，t46137/node005 第二次异常涉及实际启动命令，约 20 秒未获确认；首次仅是工作目录探测失败。原提交、队列和第二次事件已在本机对应。21:30:05 本机 t46136、t46137、t46138 均列为 queued，但不能据此认定 t46137 没有执行。未重派、未改队列，本轮未访问远端。

**下次先核对原启动历史。** 同一 ID 以后获确认可能清空启动失败计数。t46137 暂停普通回收，先核实无前次观察或回收意图，按已[独审](../logs/observe_stage2_epa_t46137_launch_once_20261213_r1_independent_review.json)的[单次只读入口](../scripts/revision/observe_stage2_epa_t46137_launch_once_20261213_r1.py)区分第二次超时、队列和其他同 ID 启动，核对对应进程、退出及产物属性。归属不明的产物单独保留。t46136、t46138 独立，原启动唯一且终态稳定后各按原入口首收。

**EPA。** 53、218 站首段试算后的[存储核验入口](../scripts/revision/submit_stage2_epa_placement_fault_edge_check_once_20261213_r1.py)与[节点准入](../scripts/revision/stage2_epa_placement_fault_shard_check_admission_20261213_r1.py)已分别通过 4、3 项合成测试及独审。后续在各原节点核对原摘要、逐日误差、计数及复用；未安装或提交。新增连续通信中断候选设计：固定逐小时样本 LMMSE 下，可由已核日统计比较中断期间与全年影响。相对退化差按真实受影响站时占比缩放，位置优劣则可能反转。[构造例](../tests/test_stage2_epa_communication_windows_20261213_r1.py)和[静审](../logs/stage2_epa_communication_windows_20261213_r1_independent_review.json)通过，尚未采纳或做真实计算。以下为此前时点。

## 20:49+08 轮｜EPA 对齐正常与故障结果；V10k 在事件创建前中止

[本轮事实与后续条件](../logs/sensing_parallel_progress_20261213_2049_r1.json) · [EPA 结果](sensing_epa_service_results_20261213.md) · [V10k 处置](stage1_v10k_seq8_short_reference_phase_design_20261213.md)

**EPA。** 对齐原正常选址比较与本次两组失效顺序，直接比较均方误差。L1 的 6 组正常对照和 48 项故障对照中，多层选址均未领先。L2 的 4 组正常对照中仅全网相对物理度数的点值领先；对应 32 个位置比较，正常与故障状态各有 8 个正值。两方向翻转次数相等，不足以判定没有翻转。见[主审](../logs/stage2_epa_pilot_normal_signs_20261213_2049_r1_main.json)和[独审](../logs/stage2_epa_pilot_normal_signs_20261213_2049_r1_independent.json)。本轮统一了位置增益与退化差的记号，原估计值未变。

**后续成本实测。** [一次高预算试算入口](../scripts/revision/submit_stage2_epa_placement_fault_edge_once_20261213_r1.py)已完成局部测试与[独审](../logs/stage2_epa_placement_fault_edge_20261213_r1_controller_independent_review.json)。各自归属表通过主独审后，L1 53 站、L2 218 站各只取未计算部分的首段，最多 24、16 个独立计算，沿用相同计算方法与有效分母。最大预算均为全集复用。节点核对 29 项输入与已装依赖，按实际耗时、峰值内存和读写块计数决定后续分片。本轮未安装、未投算。

**存盘核验。** [分片核验工作端](../scripts/revision/stage2_epa_placement_fault_shard_check_20261213_r1.py)与[逐日核验](../scripts/revision/verify_stage2_epa_placement_fault_shard_20261213_r1.py)分别通过 3、4 项新合成测试与静审。以同案已验收首片的全网和固定检验站逐日计数为独立参照，核对每个新归属、全部引用和权重。仍须接入原任务退出、首收及对应的调度入口，未实际运行。

**原任务。** 截至 21:02:53，t46136、t46137、t46138 本机仍在队列，未见工作程序启动或原退出记录。调度器轮次仅探测部分节点，node005 和 node002 分别曾报不可用；无匹配不等于全机群资源耗尽。未干预或重复派发。

**V10k。** node003 原软件观察在导入路径与解析路径比较时退出，没有进入两个空事件或数值求解。本轮随后仅本地工作。保留原始失败，已用两份历史观察分别约束两种路径表达；[独立新入口](../scripts/revision/observe_stage1_v10k_seq8_native_trace_binding_pair_once_20261213_r1.py)通过三项合成测试及静审，未执行。不变更环境，也未开启未来或外部确认资料。以下为此前时点。

## 20:19+08 轮｜EPA 两个位置故障首片已验收，两个归属表和五族汇总已提交

[本轮原记录与后续条件](../logs/sensing_parallel_progress_20261213_2019_r1.json) · [EPA 结果与解释](sensing_epa_service_results_20261213.md)

**EPA。** [L1 t46133](../logs/stage2_epa_placement_fault_check_20261213_r1_originals/L1__full_training/complete.json)、[L2 t46134](../logs/stage2_epa_placement_fault_check_20261213_r1_originals/L2__full_training/complete.json) 原退出均为 0，新收 2,222 B。对应 t46055、t46056 的 365 日四组有效计数、误差差值、物理站点、复用归属与数值界均通过主审和独审。不重新预测。首个随机顺序和高杠杆定向故障下，多层选址的故障 MSE 更低分别为 0/48、8/32；增量更小为 30/48、20/32。两指标分开解释，仍待完整比较。

**调度。** [归属表](../scripts/revision/submit_stage2_epa_placement_fault_map_once_20261213_r1.py)三件共安装一次。分别实查 14 项输入后，L1 t46136/node002、L2 t46137/node005 各提交一次。[五族分层汇总](../scripts/revision/submit_sensing_v3_sensitivity_summary_once_20261213_r1.py)复用已装源码，实查 7 项后提交 t46138/node002。三项均为 1 核、4096 MiB。20:31:44 本机记录三项均在队列；t46137 首次检查工作目录超时发生在程序启动前。本轮随后只查本机，未重派。下轮按原 ID 分开跟进，确认唯一启动、稳定终态后分别核对原退出与小摘要。归属表留在服务器；汇总仅作敏感性分析。

**分片准备。** [单片程序](../scripts/revision/stage2_epa_placement_fault_shard_worker_20261213_r1.py)和[分片计划](../scripts/revision/stage2_epa_placement_fault_shard_plan_20261213_r1.py)分别通过 3、2 项新合成测试与独审。按预算只切新计算部分，保留所有名义引用；已有提交意图即占用原区间。实际放行仍需各自归属表主独验收、实测分片成本和经审阅的调度与核验入口。V10k 未请求；未开放未来或外部确认资料。以下为此前时点。

## 19:49+08 轮｜五族逐折验收完成，EPA 两首片已收

[本轮记录与交接](../logs/sensing_parallel_progress_20261213_1949_r1.json) · [五族分项结果](sensing_v3_sensitivity_results_20261213.md) · [带宽项能否独立解释预测改善](sensing_v3_bandwidth_identifiability_20261213.md)

**V3。** WebTRIS t46129 首收、EEA t46130 及 TAMU t46132 各一次具名补收成功，均原退出 0，保留上次两项中断。五折现均主独验收，96 个共同坐标包含在 154 个完整坐标内。新增三折共同预算全网 B−S 分别为 −0.01811、+0.01536、−0.01415，固定检验站分别为 +0.03281、−0.00768、−0.10109。原 WebTRIS 492 和 520 站低估均保留。已对齐十五个不同任务身份，[分层汇总](../scripts/revision/submit_sensing_v3_sensitivity_summary_once_20261213_r1.py)三件文件已独占安装一次，尚未提交。下一正常机会核新鲜资源与原意图，无既有提交才派一次。主分析 t46049 仍独立等待。

**科学解释。** 由原训练量与预测式可证明：在各折训练案例中，带宽比例本身未增加非图参照的设计秩，带宽与预算比例相乘才增加一维。岭回归下，两套预测规则仍可给出不同的留出预测。把优势单独归于带宽主效应缺少依据。[独审](../logs/sensing_v3_bandwidth_identifiability_20261213_1949_r1_independent_review.json)通过；新增的预算形状对照仍为建议，没有改原模型或执行。

**EPA。** [L1 23 站 t46055](../logs/stage2_epa_placement_fault_pilots_20261213_r1_originals/L1__full_training/complete.json)与[L2 94 站 t46056](../logs/stage2_epa_placement_fault_pilots_20261213_r1_originals/L2__full_training/complete.json)原退出 0。耗时 6.54 / 68.53 秒，峰值 111,124 / 291,672 KiB。分别 24 / 16 个直接计算条件，均无别名，双视图 48 / 32 列。先核原存储结果，未判定位置效应。两件[核验程序](../scripts/revision/submit_stage2_epa_placement_fault_check_once_20261213_r1.py)共安装一次，均核对 30 项依赖后分别提交 t46133/node002、t46134/node005。下一轮按原 ID 跟进，分案核对 365 日、四组有效计数、配对差、复用归属、误差界与主独验收，才能进入各自归属表。

19:59:04 调度缓存六节点均报探测超时，随后本轮只查本地资料。[t46133 第一次工作目录检查](../logs/stage2_epa_placement_fault_check_launch_scope_20261213_1949_r1_independent.json)在启动前返回，未执行核验程序。20:04:37 本机队列显示 t46133 等候，t46134 进入启动流程，尚未确认进程。没有改派、重复提交或读取未来数据。以下为此前时点。

## 19:19+08 轮｜SimBench 留出折已验收；EPA 两首片调度结束

[本轮记录及下一步](../logs/sensing_parallel_progress_20261213_1919_r1.json) · [选址与预测为何要分开看](sensing_v3_sensitivity_results_20261213.md)

**V3 敏感性分析。** 19:19:40 五个核验原任务均已调度退出 0。首收 SimBench t46131 原退出 0、摘要 9,461 B，与 t46120 预测及 t46127 评分对应；两视图共 32 个完整坐标，包含 16 个共同坐标。[主审](../logs/sensing_v3_sensitivity_check_20261213_r1.SimBench.acceptance_main.json)与[独审](../logs/sensing_v3_sensitivity_check_20261213_r1.SimBench.acceptance_independent.json)均通过。共同八档加入训练带宽后，全网曲线预测误差由 0.44144 增至 0.75452，固定检验母线由 0.15189 降至 0.11478。连同 EPA，已验收 2/5，尚未跨族汇总。

**EPA 优先接续。** 19:19:41 原 ID t46055（L1，23 站，node002）、t46056（L2，94 站，node005）均为正式结束 0，无延后终态或启动失败标记。队列 512 MiB 为调度估计，不是峰值。[改派衔接](../logs/stage2_epa_reassigned_pilots_20261213_r1_independent_review.json)仅确认接口。下一正常机会先核原任务与本地收取状态，确无前次收取才按[原首片入口](../scripts/revision/submit_stage2_epa_placement_fault_pilots_once_20261213_r1.py)收退出和摘要。按实际执行节点[核对已存日统计](../scripts/revision/submit_stage2_epa_placement_fault_check_once_20261213_r1.py)，逐案核齐 365 天、两视图计数、复用、数值诊断和 48/32 个比较的正负与零差，再分别主独验收。

**后续归属表。** [按尺度整理已有计算与缺项的入口](../scripts/revision/submit_stage2_epa_placement_fault_map_once_20261213_r1.py)已通过[局部测试](../logs/stage2_epa_placement_fault_map_20261213_r1_controller_tests.json)与[独审](../logs/stage2_epa_placement_fault_map_20261213_r1_controller_independent_review.json)。用完整配置和合成回执验证了原文传参超长，现无损压缩，保留两份决定及原报告。各案先验收自己的首片；三件源码共用一次安装，实测节点和 14 项依赖后才可分别制表。L1 的 13,200 和 L2 的 8,800 是名义条件数，需扣除已有计算和复用才能确定新增工作量。未安装、未提交。

**回收中断。** TAMU t46132 首收发生 EOFError，未留返回或原件，远端是否已读不明；[缺口判定](../logs/sensing_v3_sensitivity_t46132_collection_hold_20261213_1919_r1_main.json)及[独审](../logs/sensing_v3_sensitivity_t46132_collection_hold_20261213_1919_r1_independent.json)一致。此后本轮未再访问远端或调用调度命令。WebTRIS t46129 尚未首收；EEA t46130 与 TAMU t46132 仅限在原件仍缺、原任务唯一且终态一致时，经[原核验入口](../scripts/revision/submit_sensing_v3_sensitivity_check_once_20261213_r1.py)分别以 `complete-t46130 --family EEA` 和 `complete-t46132 --family TAMU` 补缺一次，保留原中断。见[新接口独审](../logs/sensing_v3_t46132_missing_copy_20261213_r1_independent_review.json)。未重派或读取未来与独立确认资料。以下为此前时点。

## 18:49+08 轮｜EPA 留出结果随尺度改变；五份评分已收，配对验收 1/5

[本轮原记录](../logs/sensing_parallel_progress_20261213_1849_r1.json) · [EPA 两尺度结果与解释](sensing_v3_sensitivity_results_20261213.md) · [另外四份评分独审](../logs/sensing_v3_sensitivity_other_scores_20261213_1849_r1_independent_review.json)

**敏感性分析。** EPA t46124 首收 17,904 B，原退出 0，覆盖 44 个完整坐标中的 32 个共同坐标，两视图合计 64 行指标，[主审](../logs/sensing_v3_sensitivity_check_20261213_r1.EPA.acceptance_main.json)与[独审](../logs/sensing_v3_sensitivity_check_20261213_r1.EPA.acceptance_independent.json)一致。共同八档全网 B−S 在 L1 为 +0.02613、L2 为 −0.00792；固定检验站两者均为负。本轮还首收 t46125–t46128 原退出 0 和小摘要 21,774 B。各自九项依赖可见，按实测资源分派四项核验，各一次。仅 EPA 通过逐折验收。

| 配对核验 | 预测 / 评分 | 原任务进度（19:06:14，本机调度记录） |
|---|---|---|
| WebTRIS t46129 / node002 | t46121 / t46125 | 见退出码 0，终态确认延后，等正式终态 |
| EEA t46130 / node005 | t46122 / t46126 | 调度结束 0；首收超时，缺原退出核对和摘要 |
| SimBench t46131 / node003 | t46120 / t46127 | 调度结束 0，待首次回收 |
| TAMU t46132 / node001 | t46119 / t46128 | 调度结束 0，待首次回收 |

**EEA 首收中断。** 18:59:17 本机记载 TimeoutError，只有首收意图，没有返回记录、首拷或目标目录；无法判定远端是否已读。本轮随即停止所有远端与调度命令，后续只用本机文件。见[缺件判定](../logs/sensing_v3_sensitivity_t46130_collection_hold_20261213_1849_r1_main.json)与[独审](../logs/sensing_v3_sensitivity_t46130_collection_hold_20261213_1849_r1_independent.json)。这不是原任务提交不明，也不是求解失败。与运营主分析 t46049、训练校准 t46101 分开。

**下一正常机会。** 先核最新原队列与已收目录。对正式结束、启动唯一且尚未首收的 SimBench、TAMU、WebTRIS，分别按[原核验入口](../scripts/revision/submit_sensing_v3_sensitivity_check_once_20261213_r1.py)的 `collect --family <族名>` 收取原件；EEA 仅可用该入口新设的 `complete-t46130 --family EEA` 一次，原意图和失败记录不动。若有新记录，先按实际情况接续。此修正与[五折汇合](../scripts/revision/submit_sensing_v3_sensitivity_summary_once_20261213_r1.py)的对应关系已通过[五项局部测试](../logs/sensing_v3_t46130_missing_copy_20261213_r1_tests.json)和[独审](../logs/sensing_v3_t46130_missing_copy_20261213_r1_independent_review.json)，尚未补收。五份完整验收前不汇总。

**EPA 位置故障。** 本轮另见[原 ID t46055 的节点调整记录](../logs/stage2_epa_placement_fault_pilots_20261213_r1.L1__full_training.reassignment.t46055.json)与[t46056 的节点调整记录](../logs/stage2_epa_placement_fault_pilots_20261213_r1.L2__full_training.reassignment.t46056.json)。调整前均未启动，实际分别在 node002、node005 启动。19:06:13 t46055 退出码 0 仍待终态确认，t46056 调度结束 0。原退出与摘要均待核，先查是否已由其他工作收回；无前次回收才按[原入口](../scripts/revision/submit_stage2_epa_placement_fault_pilots_once_20261213_r1.py)接实际节点，再独立核逐日统计与归属。没有重派。[同一地理片区中断](sensing_epa_geographic_outage_design_20261213.md)是候选设计，未采纳。

**V10k。** 首次静态观测找到跟踪回调与输出刷新位置，跟踪和默认计数共用一对回调。[两层空事件的送达实验](stage1_v10k_seq8_short_reference_phase_design_20261213.md)已完成本地合成测试和独审；原件优先且无异常时，下一正常机会可在原 node003 仅用一次 `--observe`。没有执行真实事件、构建或求解。其他线路与未来数据边界不变。以下为此前时点。

## 18:19+08 轮｜敏感性分析预测 5/5；五项评分、首项配对核验均已调度退出 0

[原回执、首收和下一步](../logs/sensing_parallel_progress_20261213_1819_r1.json) · [评分入口](../scripts/revision/submit_sensing_v3_operational_evaluation_once_20261213_r1.py) · [逐折核验入口](../scripts/revision/submit_sensing_v3_sensitivity_check_once_20261213_r1.py)。

补收 t46119、t46121、t46122 原退出和三份摘要，共 19,515 B。每折训练摘要包含六个案例，拟合仅用其余四族的七份服务摘要，未用本族的服务误差。连同此前 EPA、SimBench，五折预测均已分别通过主审和独审。此处只确认预测已保存。

| 留出族 | 已验收预测 | 同折评分 / 节点 | 已收和待办 |
|---|---|---|---|
| EPA | t46118 | t46123 / node005 | 首收 6,071 B，原退出 0，实测 0.01586 s、峰值 22,092 KiB。两尺度仅接入原四份验证摘要。[技术独审](../logs/sensing_v3_sensitivity_first_score_20261213_1819_r1_independent_review.json)通过。首个配对核验 t46124 / node003 待首收 |
| WebTRIS | t46121 | t46125 / node001 | 待首收评分摘要 |
| EEA | t46122 | t46126 / node005 | 待首收评分摘要 |
| SimBench | t46120 | t46127 / node003 | 待首收评分摘要 |
| TAMU | t46119 | t46128 / node002 | 待首收评分摘要 |

18:34:15 本机队列出现 t46127 运行中、退出码 0、终态确认延后；当轮后续仅查本机记录。18:37:59 五项评分均已在原 ID 下正式结束，均无启动错误或延后标记。t46124 已于 18:34:14 观察到正式结束。六条调度记录不等于六项科学验收，尚无可报告的预测差值。

**下轮先收原件。** 先确认相应任务仍为唯一稳定原终态。逐折核验入口先用 `collect --family EPA` 收 t46124，绑定 t46118、t46123、两尺度、两视图、32 个共同坐标在 44 个完整坐标内、64 行指标。评分入口仅用 `collect --panel with_synthetic --family <族名>` 首收表中其余四折。逐折核验三件源码已经安装，安装与 EPA 提交均已使用。EPA 核验主独通过后，其余四折各自原评分验收齐备再按实测资源提交核验。新汇合入口所需的主独记录文件名和字段见本轮原记录的 next.decisions。

**汇合与解释。** [五折汇合入口](../scripts/revision/submit_sensing_v3_sensitivity_summary_once_20261213_r1.py)与[计算端](../scripts/revision/sensing_v3_sensitivity_summary_20261213_r1.py)已通过合成测试及独审，未安装、未运行。五张核验表和十五个相异任务身份齐备后，在计算节点上分别汇总三个真实运营族和两个合成族。按族平均各参照减结构模型的曲线误差，并分别删去一个评价族；EPA 两尺度共同删除，不重新拟合。本分析不参与主模型筛选，不能补替运营主分析 t46049。

**并行线路。** 18:37:07 EPA 位置故障首片 t46055、t46056 仍排队，最近缓存两节点均无空闲核。新[逐日列衔接](../scripts/revision/stage2_epa_position_daily_join_20261213_r1.py)合成检验和独审通过，区分旧全集首片的原归属名，核对 365 日、两视图计数和 99 个情景的名义权重；未汇合实际列。[V10k 父子管道试验及原生日志位置准备](stage1_v10k_seq8_short_reference_phase_design_20261213.md)已完成；下轮在原件优先且无异常时，仅可用新入口一次 `--observe`，尚未查询、构建或求解。TAMU 位置 5/11、EEA 校准 35/36、PeMS 首片条件和 E1 来源要求不变。未读未来或独立确认资料。以下为此前时点。

## 17:49+08 轮｜六案例敏感性分析：五折均已退出，首收验收 2/5

[五项原回执、实测资源、两份小摘要及主独验收](../logs/sensing_parallel_progress_20261213_1749_r1.json) · [预测入口](../scripts/revision/submit_sensing_v3_operational_folds_once_20261213_r1.py) · [评分入口](../scripts/revision/submit_sensing_v3_operational_evaluation_once_20261213_r1.py) · [存储核验入口](../scripts/revision/submit_sensing_v3_sensitivity_check_once_20261213_r1.py)。

检验将合成电力系统加入训练后，结构信息对重构误差曲线的预测作用是否改变。六案沿用正常条件下的多层布设和 sample-LMMSE。每次留出一个完整数据族，另外四族等权；EPA 两尺度同进同出。本轮只补装 3,816 字节的六案例训练摘要，沿用原八件代码与计划。先验收 EPA 预测，再派其他四折。五项均为 `with_synthetic` 的新预测，每项 1 核、4,096 MiB，18:12:06 本机原队列已全部 done/0。

| 留出族 | 原任务 / 节点 | 预测使用的其他族响应摘要 | 进展 |
|---|---|---:|---|
| EPA | t46118 / node005 | 4 | 原退出 0，首收 5,857 B，0.08785 s，峰值 23,412 KiB，主独验收通过 |
| TAMU | t46119 / node003 | 7 | 待首次回收 |
| SimBench | t46120 / node001 | 7 | 原退出 0，首收 6,514 B，0.02068 s，峰值 23,552 KiB，主独验收通过 |
| WebTRIS | t46121 / node005 | 7 | 待首次回收 |
| EEA | t46122 / node003 | 7 | 18:09:53 曾为运行中且已见退出 0、终态延后；同一 ID 已转正式终态，待首次回收 |

**接续顺序。** 见到终态延后时已结束本轮远端操作，随后只读本机原队列。下一轮先核对 t46119、t46121、t46122 的原记录，再用预测入口 `collect --panel with_synthetic --family <族名>` 各首收一次，核原退出、摘要、资源和整族排除。五折预测主独验收齐备后，按同一面板和同一折的原预测分别提交评价，独立绑定对应留出响应。首个评分原退出和摘要齐备后再安装三件存储核验源码，按折核对服务器原曲线与误差，分别验收。评分、存储核验、真实汇合本轮均未执行。

[汇合程序](../scripts/revision/sensing_v3_operational_join_20261213_r1.py)的五折入口按真实运营和合成系统分列。每折绑定原预测、评分及存储核验三个不同任务；96 个共同网格视图坐标包含在 154 个完整坐标内，192 行指标不是独立样本。该分析不筛选外部候选，也不替代运营主分析中待处置的 t46049。此时只能确认两折预测已保存，尚无新预测优势结论。

**其他线路。** 18:12:23，EPA 位置故障首片 t46055、t46056 仍排队，node004、node006 最近缓存可用 CPU 均为 0；继续跟进原 ID。[高度数故障复用归属](../scripts/revision/stage2_epa_degree_outage_reuse_20261213_r1.py)及 [TAMU 逐母线分解](../scripts/revision/stage2_tamu_load_bus_contribution_20261213_r1.py)已通过合成测试和独审，前者仍需实测归属和逐日列，后者须等 11 档齐全。TAMU 位置对照仍为 5/11，EEA 校准仍为 35/36。E1、PeMS、V10k 条件未变。未开启未来或独立确认资料。以下为此前时点。

## 17:19+08 轮｜TAMU 负荷位置对照已验收 5/11 档

[原记录与主独结论](../logs/sensing_parallel_progress_20261213_1719_r1.json) · [各档结果](sensing_tamu_load_placement_results_20261213.md) · [原调度入口](../scripts/revision/submit_stage2_training_controls_once_20261213_r1.py)。

- 先验收 t46115（23 个母线，node005），再安装两件后续源码，按实际协方差求解维度分别记录内存需求。t46116（788、951，node005）、t46117（563、713，node002）都仅启动一次。三项原退出均为 0，按顺序实测 6.85、12.44、11.54 秒，峰值 260620、267144、266908 KiB；三个小摘要共 31,676 字节。原主臂预测复用 5 份，新对照 15 份，无别名。两视图每天 27,000 和 2,712 个有效坐标，92 天，420 个删段对比可重组回 30 个全窗差值。物理图度数在 5 档的两视图中均优于多层；多层只在 563 档对电气覆盖有两项优势，其中检验视图有 4 次删段反转。
- **派发暂停的位置**：第三组 k0338_k0476 在本机执行审查时被拦截，尚未进入提交程序。审查关注前一项是否入队。已只读查清 t46116、t46117 各有一条准确匹配的独立队列记录，提交时的 NOT_ACCEPTED 指仍待科学验收。两项均已回收并经过主审和独审。没有新的远端失败或状态不明的提交。
- **待确认的后续**：仅 k0338_k0476、k0169_k0225、k0056_k0113 三组未提交。恢复前需获准，复用现成安装，逐组核对原意图、队列及归档、48 项前置与实测资源。每次派发后先确认队列中只有一个与该预算对相符的原 ID，再考虑下一组。六份原摘要和两类验收齐备后，按实际组名和原 ID 进入[11 档汇合](../scripts/revision/stage2_tamu_load_position_summary_20261213_r1.py)，保留 66 项位置对比和删段反转。五档不能代替整条曲线。
- **其他路线**：17:44:20 两项 EPA t46055、t46056 仍排队，继续只跟进原 ID。[物理高度数故障设计](sensing_epa_high_degree_outage_design_20261213.md)推得 800 项名义比较中 88 项因取整重复，另有 80 项全集结构零差；尚未接入真实计算。[V10k 分相读取](stage1_v10k_seq8_short_reference_phase_design_20261213.md)四项新合成例与独审通过，仍缺实际计数和后端观测。EEA t46101、V3 t46049 的例外归属未改变，E1 仍待独立来源，PeMS 未派发。未读未来或独立确认资料。以下均为此前时点。

## 16:49+08 轮｜位置差异与共同未观测母线

[本轮原件、准入与主独验收](../logs/sensing_parallel_progress_20261213_1649_r1.json) · [同一调度入口](../scripts/revision/submit_stage2_training_controls_once_20261213_r1.py)。先补收已结束的四项，再按实测资源分别派发 t46113、t46114。两个新任务都已使用唯一安装和提交机会。

- **SimBench L0**：[逐母线分解](sensing_simbench_l0_placement_results_20261213.md) t46113 仅用 37 份既有 JSON。所有 16 档的直接观测净差和共同未观测误差差值均同向；15 档中后者绝对值更大，例外是 1,359 个母线。唯一度数占优的 971 档有 68.26% 的全网差异来自两种方案都没观测的母线。34,192 次同母线剔除均未改变方向。仅限回顾性诊断，不再重算配对曲线。
- **EEA**：t46100、t46104、t46108 补收并验收完毕。[35/36 个训练组合](../logs/stage2_eea_controls_first35_decisions_20261213_1649_r1.json)合计 809,844/812,434 个分解坐标；全部入选 λ = 0.0001。缺 22 站物理 QR 的 2,590 个坐标，仍按下文 t46101 例外另处。没有正式汇合索引，不重收或重派。随机 00 的[训练适配](../scripts/revision/stage2_eea_random_calibration_20261213_r1.py)覆盖 28 项来源，四项合成例和独审通过，未实际校准；待 36 项合法汇合后绑定原 t46060、t30983、实际参数与物理站序，先核年度统计大小和首组成本。
- **TAMU**：原 t46111 的 1,012 个候选电气覆盖顺序和 11 档均已验收。[t46114](sensing_training_position_controls_20261213.md) 原退出 0，K=951 物理图 QR 可用，四种排序齐全，均无检验站入选。 [后续点比较](../logs/stage2_tamu_load_deterministic_point_design_20261213_1649_r1.json)复用 t30922 与 t30946，按 2,208 小时、全网与固定检验母线比较。新[前缀归属](../scripts/revision/stage2_tamu_load_position_owners_20261213_r1.py)只完成合成例与独审。原主臂只发布了预测及汇总与逐站误差，不能从总量恢复逐日误差。[逐日配对方案](../logs/stage2_tamu_load_position_daily_pairing_20261213_1649_r1.json)及时间分段的描述性范围已审阅；原有按 24 行求和与闭合的函数可直接复用。下一步核对实际前缀、站序、同集合复用、安装依赖与服务接口，先接通 23 母线首档。原主臂直接用既有预测，仅在服务器补日统计；核对每天全网 27,000 与固定检验 2,712 个坐标、两项误差和及归属后方可扩展。完整确定性面板为 66 项名义位置差值，未作区间推断。无新随机布设或负荷评分。
- **其他**：17:12:46 两项 EPA 原任务 t46055/node004、t46056/node006 仍排队，最近节点缓存两台空闲 CPU 均为 0；只按原 ID 跟进。 [V10k](stage1_v10k_seq8_short_reference_phase_design_20261213.md)完成单流计时归属的局部合成核对，未实际构建或求解。V3 t46049 与 EEA t46101 不同，均不得自行把早次产物转为正式输入。E1 等独立来源，PeMS 未作实际试投。未读未来或独立评价资料。以下为此前时点。

## 16:19+08 轮｜SimBench 时段稳定性和 M25 同刻变化

[原任务、实测准入及主独验收](../logs/sensing_parallel_progress_20261213_1619_r1.json) · [EEA 32 组已验收索引](../logs/stage2_eea_controls_first32_decisions_20261213_1619_r1.json) · [原调度入口](../scripts/revision/submit_stage2_training_controls_once_20261213_r1.py)。EEA 复用原安装，新增 t46096–t46109，另三个独立案例各首次安装与派发一次（t46110–t46112）。无重复派发或未来窗读取。

- [SimBench L0](sensing_simbench_l0_placement_results_20261213.md) t46110 原退出 0。五个整周、末段和六种逐段剔除下，32 个预算与视图组合的方向均与原全窗相同。15 档多层较好，971 个母线时度数较好。已验收的是描述性稳定性。[下一步逐母线分解](../logs/stage2_simbench_l0_bus_decomposition_design_20261213_1619_r1.json)仅复用原逐点平方误差，区分直接保留项与两边共同未观测目标。
- [M25](sensing_training_position_controls_20261213.md) t46112 原退出 0。以 372 站为参照，492 与 520 站的六个训练周内每周都有升有降，16 档同刻配对、符号与并列极值均已核齐。不是对验证异常的因果归因。
- TAMU t46111（node002）为电气距离覆盖排序。16:46:42 本机与以下三个 EEA 原任务均显示运行中、已有退出码 0、终态延迟，尚未首收。待正式终态后仅按 collect --case tamu_order --group electrical_coverage 首收，核对 1,125 母线、1,012 候选、113 固定检验以及 11 档前缀。
- **德国 EEA** 本轮按普通程序验收 14 项（含 t46092–t46095），累计 32/36，805,665 个七档参数分解坐标。t46098 本机最后输出块为空，已用原入口完整结果、首收记录和成功状态确认，未重收。尚待按原 ID 跟进：t46100 / spatial_coverage_k0022、t46104 / physical_only_QR_k0015、t46108 / physical_degree_k0003。仅在确认终态后以 collect --case eea_remaining --group 加原组名首收。

**t46101，22 站物理图 QR，例外待决定。** [本机原历史](../logs/stage2_eea_t46101_terminal_local_20261213_1619_r1.json)显示首次启动确认超时，后续调度器同 ID 再次启动；后次创建专属目录时发现已存在，退出 1，未进入数值求解。[一次专项核查](../logs/stage2_eea_t46101_early_candidate_main_20261213_1619_r1.json)与[独审](../logs/stage2_eea_t46101_early_candidate_independent_20261213_1619_r1.json)确认早次在后次启动前已退出 0，3,415 B 原摘要完整，四年、七参数和计数一致。只作早次候选，保留两次退出；不普通回收、不重查、不重派。需要明确同意单列接纳该早次归属，再审阅专用汇合接入；不伪造普通成功回执。

**下一步。** 36 项全部合法归属前不创建正式汇合索引。先按已验收索引补齐普通记录，再处理上述例外。汇合实测和主独验收后才可用 eea_mask / annual_control_masks 检查 23 项前置、2022 年全年掩码和 365×96 原日计数；度数 52 站首个验证对照仍在其后。并行准备[随机训练](../logs/stage2_eea_random_calibration_source_plan_20261213_1619_r1.json)：首个顺序 00 的 12 档拟合共 288,183 个分解坐标，来自 t46060 整组 132 项、528 个年度单元。原确定性接口限定三臂且年度文件上限不足；随机组需单独按服务器原文件核定上限，不扩大本地回收。交互计算已通过合成测试与独审，须对齐每个原布设的物理集合、列归属、有效数与同信息基线后才对完整 96 项推断。

16:46:42 本机 EPA 两个首片 t46055、t46056 仍在排队，按原 ID 跟进。 V3 t46049 早次预测使用、E1 独立来源权限仍待决定，PeMS、V10k 条件不变。以下为此前时点。

## 15:49+08 轮｜德国位置对照已完成一半训练校准

[原任务与接续记录](../logs/sensing_parallel_progress_20261213_1549_r1.json) · [18 项主独判定索引](../logs/stage2_eea_controls_first18_decisions_20261213_1549_r1.json) · [训练结果与研究问题](sensing_training_position_controls_20261213.md)。t46082 已单次补齐，t46080 和 t46083–t46091 首收完成。11 项原退出均为 0，首份小摘要共 46,543 B，耗时 23.02–76.46 秒，最大峰值常驻内存 179,248 KiB。七档参数的四年有效数及平方误差逐项核对后通过主独验收。**累计 18/36 项**，覆盖 742,049 / 812,434 个预计分解坐标；后者只是计算量，不能代替实验进度或效果。未读验证或未来观测。

**本轮停止点。** [t46092 首收前本地中止](../logs/stage2_eea_t46092_prefix_precollection_20261213_1549_r1.json)：四个剩余原任务均有基于签名前缀的调度内存估值（申请 4096 MiB，估值 512 MiB）。此前本地逻辑只认项目级调整。未取回原件、未发起本次连接，此后未再访问远程或调用调度器。本地识别修正已通过四项新增测试与[独审](../logs/submit_stage2_training_controls_once_20261213_r1_eea_prefix_independent_review.json)，未改调度器或计算参数。

**下次执行顺序**（[同一入口](../scripts/revision/submit_stage2_training_controls_once_20261213_r1.py)，单项出现不确定即结束该轮远程操作）：

1. t46092–t46095 在 15:49:36 已调度退出 0，未验收。核实原记录未变后，t46092 仅用 `collect_first_t46092 --case eea_remaining --group physical_only_QR_k0052`；t46093–t46095 依次用 `collect --case eea_remaining --group` 加原组名 `physical_degree_k0044`、`spatial_coverage_k0044`、`physical_only_QR_k0044`。t46094 曾在收到进程号前断连，须按[原启动归属判读](../logs/stage2_eea_t46094_launch_assessment_20261213_1549_r1.json)核对成功写入者，不推断首次未启动。
2. 未派 14 项：29、22、15、7 站各三种，3 站仅度数和空间覆盖。复用原安装，分别核齐 30 项前置、实测资源后按原入口调度。15:19 所列 SimBench 时段、TAMU 电气距离排序及 M25 同时刻分析三项仍独立待安装与准入。16:04:48 本机显示 EPA t46055、t46056 仍排队，保持原任务。
3. 仅在 36 项成对验收齐全后，将以上 18 项索引与后续批次的主独路径合为新的 `logs/stage2_eea_controls_join_decisions_20261213_r1.json`，再走 `eea_join / parameter_join`。汇合入口已通过合成测试和[长度比对修正独审](../logs/submit_stage2_training_controls_once_20261213_r1_eea_join_size_delta_independent_review.json)，尚未安装或派发。服务器须核齐 67 项前置及实际归属、站点轴、年度计数与选参。
4. [新交互比较方案](../configs/stage2_eea_position_decoder_interaction_20261213_r1.json)已在新验证评分前确定。汇合通过后，先核对全年 8,760 行输入组合上限和两处实际排序，再以度数 52 站作为首个技术验证。仍须逐布设绑定 t30981 原列和同信息基线。[验证接口](../logs/stage2_eea_controls_validation_interface_20261213_1549_r1.json)的合成测试与独审不等于实测。99 个随机序列均有有效归属及训练参数后，才可对完整 96 项作同时推断。

V3、E1、PeMS 与 V10k 条件未变。下文为此前时点，已完成的补收不再执行。

## 15:19+08 轮｜位置效应随预算改变，EEA 待补一份原件

[逐项任务、实测准入、主独证据及剩余组名](../logs/sensing_parallel_progress_20261213_1519_r1.json) · [调度与回收入口](../scripts/revision/submit_stage2_training_controls_once_20261213_r1.py)。本轮首收并通过限定范围主独核对的共 8 项：t46073–t46079 和 t46081。原退出均为 0，小摘要共 48,669 B；未取数组或启封未来资料。

- [SimBench L0](sensing_simbench_l0_placement_results_20261213.md)：t46076 的 16 档同预算比较中，15 档的多层排序在两种视图误差均较低；971 母线时度数排序在两处均较好。需分解时段，不能把嵌套预算计作独立重复。
- [WebTRIS 与 EEA](sensing_training_position_controls_20261213.md)：M25 训练期的条件增益随 372、492、520 站增加，但超出更早训练周范围的次数并非单调。EEA 新增 5 项训练内校准，连同 t46070、t46072 共 **7/36**。检验站和全网的验证表现尚待比较。
- TAMU 负荷：[t46079 主核对](../logs/stage2_tamu_t46079_topology_main_acceptance_20261213_1519_r1.json)与[独审](../logs/stage2_tamu_t46079_topology_independent_acceptance_20261213_1519_r1.json)确认在保留全部 2,000 个母线作为路径节点时，1,125 个目标母线均可达。3,206 条支路合并 539 条并联记录后有 2,667 条无向边。原距离文件仍在服务器，尚未验证其物理轴与布设效果。

**按原任务接续。** 本轮经实测新提交 t46078–t46095，各一次，其中 t46079 是 TAMU，其余 17 项是 EEA。t46078 是原 129 站空间覆盖缺口的具名单次接续，已经验收。t46082 首收时跳板连接建立失败，此后仅作本地工作。以下为 15:44:38 本机队列；下次须以最新终态、实际原件和回收记录为准。

1. **EEA t46082 / node003**，调度已 done/0，[首收未取到原退出或摘要](../logs/stage2_eea_t46082_readback_gap_20261213_1519_r1.json)。下一正常机会仅用[已独审](../logs/submit_stage2_training_controls_once_20261213_r1_t46082_independent_review.json)且[通过三项测试](../logs/submit_stage2_training_controls_once_20261213_r1_t46082_tests.json)的 `collect_missing_t46082 --case eea_remaining --group physical_only_QR_k0103` 补缺一次，不重派。任一请求失败或不确定即终止该轮远程动作。
2. **EEA 其余 14 项均未首收。** t46080、t46083–t46090、t46092、t46094、t46095 共 12 项 done/0；t46091、t46093 显示退出码 0 但终态延迟。后两项发生过工作目录探测失败；t46094 有一次启动通信中断，后由调度器同 ID 启动并报告完成，须核实实际退出归属和排他发布。若归属不清就单独保留。仅对已确认终态的原任务按逐项记录中的组名 `collect --case eea_remaining --group <原组名>` 首收。
3. **EEA 未提交 14 项**：29、22、15、7 站各三种确定性对照，3 站仅度数和空间覆盖。复用原安装；各组合独立核实 30 项前置和当时资源。全 36 个唯一组合的七档参数、四年计数和平方误差、812,434 个分解坐标均一致后才[汇合](../scripts/revision/stage2_eea_controls_parameter_join_20261213_r1.py)。
4. **独立路线**：以下三组已完成本地实现、合成测试和独立审阅，尚未安装、准入或派发。只有原任务无冲突、原输入可见且节点合格，才依次对相应案例执行 `install --case <案例>` 与 `submit --case <案例> --group <组名> --node <合格节点>`。小结果仍须主独核对。

| 案例 / 组名 | 输入 | 目的 |
|---|---:|---|
| [simbench_time / time_stability](../logs/stage2_simbench_l0_time_stability_design_20261213_1519_r1.json) | 76 | 复用两种已存预测核齐原 32 点，比较五个完整周和末 154 行，逐段剔除检验方向 |
| [tamu_order / electrical_coverage](../scripts/revision/stage2_tamu_load_electrical_order_worker_20261213_r1.py) | 14 | 绑定原距离、母线轴和固定分区，在 1,012 个候选上生成 11 档共用顺序，保留 5 个超容量请求 |
| [m25_time / same_time](../logs/stage2_webtris_m25_same_time_design_20261213_1519_r1.json) | 97 | 按 t46075 训练明细原行序对齐，以 372 站为参照分解 492/520 站有符号变化，保留并列极值 |

EPA 两首片 t46055/node004、t46056/node006 仍在排队，不移位或重派。V3 t46049 早次预测的例外使用与 E1 来源权限仍待决定。PeMS 沿原条件仅首片。[V10k 小参考的计时设计](stage1_v10k_seq8_short_reference_phase_design_20261213.md)已明确如何分离移位和惯性提取，尚无动态计时、构建或求解。以下为此前时点。

## 14:49+08 轮｜电压重构对照曲线已验收，五项新任务待核

**15:06:40 本机队列补记。** [t46077 已出现退出码 0](../logs/stage2_eea_t46077_deferred_20261213_1506_r1.json)，仍标为运行中且终态确认延迟；以原任务正式终态为回收依据。其余状态未变。

[逐项原记录和接续条件](../logs/sensing_parallel_progress_20261213_1449_r1.json) · [调度与回收入口](../scripts/revision/submit_stage2_training_controls_once_20261213_r1.py)。t46071 原中断保留，缺件已补齐；t46072 已首收。两项原退出均为 0，分别取得 27,203 和 4,801 字节原件并通过主独核对，所有回收入口均已消费。前者仅验收 [SimBench 物理度数的 16 档验证结果](sensing_simbench_l0_placement_results_20261213.md)，121.38 秒、715,440 KiB；后者仅验收 [EEA 129 站度数训练校准](sensing_training_position_controls_20261213.md)，102.78 秒、179,696 KiB。

**下轮先按原 ID 跟进。** 以下为 15:05:15 本机调度记录。五项均只提交一次、尚未回收。先核当时的终态与未回收范围，再按 `collect --case 案例 --group 分组` 首收，独立验收后再汇合。任一请求失败或不确定即停止该轮远程操作。

| 原任务 | 案例 / 分组 | 节点及当时状态 | 本项重点 |
|---|---|---|---|
| t46076 | simbench_contrast / degree_contrast | node001，退出 0 | 两套物理前缀、32 个共同分母的点差；另 16 项动态未保留集只作描述 |
| t46075 | m25_gain / training_gain | node002，退出 0 | 1,098 个非空模式、96 个预算周单元，首周无先前范围；保留 492 和 520 站异常 |
| t46074 | eea_remaining / physical_only_QR_k0003 | node005，退出 0 | 原站序、检验站排除、4 年计数与 7 档合并训练误差 |
| t46073 | eea_remaining / spatial_coverage_k0073 | node003，运行中 | 同上；只跟进原 ID |
| t46077 | eea_remaining / physical_only_QR_k0129 | node005，运行中 | 同上；与空间覆盖 129 站不同 |

**EEA 36 项归属：2 项已验收、3 项已提交待核、1 项准入中断、30 项尚未尝试。** 空间覆盖 129 站的[原意图与中断](../logs/stage2_eea_spatial_k0129_gap_main_20261213_1449_r1.json)及[独立判定](../logs/stage2_eea_spatial_k0129_gap_independent_20261213_1449_r1.json)表明，超时发生在 Scheduleurm 提交之前，未创建任务。未收到可见性响应，不能判断具体连接环节；本轮至此停止远程操作。原入口已消费。仅在下次正常机会按[已审阅的专用接续](../logs/submit_stage2_training_controls_once_20261213_r1_continue_spatial_129_independent_review.json) `continue_spatial_129 --case eea_remaining --group spatial_coverage_k0129 --node node003` 再核实原签名、当前队列与归档、空输出、30 项依赖与实际资源，满足后才可首次提交。有任务或任何不确定即停。其余 30 项可独立分批，不重装、不挪用其他预算的参数。

**其他线路。** [TAMU 静态拓扑入口](../logs/submit_stage2_training_controls_once_20261213_r1_tamu_topology_independent_review.json)已完成准备，未安装或提交。下一机会按 `install --case tamu_topology` 及 `submit --case tamu_topology --group electrical_topology --node <实测合格节点>` 核 12 项输入、pandas 与 NetworkX 版本和资源，检查 2,000 个母线的原图上 1,125 个目标的可达性；不可达也保留。EPA t46055、t46056 均仍排队；原 1,496 个上界不重算。V3 的 t46049、外部来源范围待另行决定；PeMS 未满足原准入，V10k 未执行构建或求解。未读取未来或独立确认数据。

## 14:19+08 轮｜两个原任务已退出，先核原件

[本轮记录](../logs/sensing_parallel_progress_20261213_1419_r1.json) · [统一入口](../scripts/revision/submit_stage2_training_controls_once_20261213_r1.py)。14:31 本机队列显示 t46071、t46072 均为 done、退出 0，均未取得原始退出和结果。t46071 首收超时后本轮停止一切远程操作，没有重派。后续只在新的正常执行机会按以下次序接续，遇到请求失败或归属不明即停止该轮远程操作。

1. **SimBench L0 [t46071](../logs/stage2_simbench_l0_degree_worker_20261213_r1.physical_degree.receipt.json)，node005。** [首次回收中断](../logs/stage2_simbench_t46071_readback_gap_20261213_1419_r1.json)，没有留存返回或原件，不能判断请求到达哪一步。原普通回收入口已用。仅在原终态未变且仍无结果、首份副本和目标目录时，用[已独审](../logs/submit_stage2_training_controls_once_20261213_r1_t46071_independent_review.json)的 `collect_missing_t46071 --case simbench_degree --group physical_degree` 在原目标补收一次。原退出、16 档计数、误差及复用归属主独核对后，再与 t30954 做[同预算双视图点估计](../scripts/revision/stage2_simbench_l0_degree_contrasts_20261213_r1.py)。
2. **EEA [t46072](../logs/stage2_eea_controls_remaining_worker_20261213_r1.physical_degree_k0129.receipt.json)，node003。** 先前已一次安装、核齐 30 项依赖并提交。按 `collect --case eea_remaining --group physical_degree_k0129` 首收，核对原站序、4 年分母与逐年平方误差、7 个参数的合并误差和选择、实际时间及内存。申请 4,096 MiB，队列估值 512 MiB，实测峰值未知。另 34 项尚未提交；新鲜准入后按资源分批，可先安排 spatial_coverage_k0073 与 physical_only_QR_k0003。沿用原安装和 t46070，[36 项汇合](../scripts/revision/stage2_eea_controls_parameter_join_20261213_r1.py)按布设和预算绑定各自参数，不按到达顺序；这条线只做训练校准，与 V3 t46049 的双启动处置分开。

**EPA。** 14:38:37 本机队列中 t46055、t46056 仍未启动。各案先验收自己的首片再扩展。已接通[四格组装](../scripts/revision/stage2_epa_placement_fault_four_cells_20261213_r1.py)与[两尺度联合推断](../scripts/revision/stage2_epa_placement_fault_family_20261213_r1.py)的合成例。1,600 项名义对比含 176 项失效数取整后的重复项，另列 160 项全集结构零差；真实汇总仍须逐源对齐日期、模型误差列、365 日两视图有效计数和复用关系，恢复 99 个情景的原权重。未做实际推断，既有原布设 1,496 项上界不重复计算。

**其余进展限于软件准备。** [WebTRIS M25 训练条件增益](../logs/submit_stage2_training_controls_once_20261213_r1_m25_gain_independent_review.json)已完成入口审阅，尚未安装或派发；新机会核对原训练依赖及资源后只派一项。PeMS [首片统计绑定](../logs/stage2_pems_first_statistics_binding_20261213_r1_independent_review.json)未实算；V10k [小参考计时草案](../logs/stage1_v10k_seq8_reference_sites_20261213_r1_independent_review.json)未改动环境或重跑。未读取未来或独立确认数据。静态 Stage 1A 为 17/18，正式 Stage 2 为 0/18。

## 13:49+08 轮｜训练缺测检查完成，已验收首项物理度数对照校准

**14:18:33 更新。** SimBench 物理度数对照 [t46071](../logs/stage2_simbench_l0_degree_worker_20261213_r1.physical_degree.receipt.json) 已按 23 项依赖、原数学环境、空间与资源实测在 node005 单次提交，队列中尚无启动。只跟进原 ID，确认终态后用原入口 `collect --case simbench_degree --group physical_degree` 首收，核对同集复用、16 档计数和数值误差，再按预定公式比较。EPA 两首片仍排队。EEA 余 35 项的[工作端已独审](../logs/stage2_eea_controls_remaining_worker_20261213_r1_independent_review.json)，尚未接入派发。

[逐项结果及原小摘要](sensing_training_position_controls_20261213.md) · [本轮任务、审阅和后续](../logs/sensing_parallel_progress_20261213_1349_r1.json)。本轮没有读取未来或独立确认资料。静态 Stage 1A 为 17/18，正式 Stage 2 仍为 0/18。

**EEA。** t46058 原计数及主独验收通过后，九组随机对照 t46060、t46061、t46063–t46069 均一次提交、原退出 0、首次小回收及主独核对通过，覆盖 00–98 无遗漏。连同三个确定性对照，10 个任务共 4,896 个年度单元。t46070 在 node005 确认 27 项原依赖后首算物理度数排序 52 站，28.30 秒、165,432 KiB，最大后向误差 1.676×10⁻¹⁵。主独均只接受训练校准，不能把选出的 λ 沿用到其他布设。

**下一步。** 原 t30981 的 48 项中 12 项复用原主臂、36 项新增、同集别名 0。复用 t46070 后，确定性对照余 **35 项、796,271 个分解坐标**。先接通余项入口，各自按 30 项实际依赖核对节点，按布设和预算作为独立任务；以实测时间和资源控制批量。不得把 4 年或 7 个参数当成不同样本，也不按单次耗时线性推算所有任务。合并须全 36 个不同键、逐年有效计数和总平方误差闭合，合计 812,434 个分解坐标；随机布设另计。EEA 跨族预测 t46049 的原双启动仍待单独决定，不影响此线。

**电网与交通。** t46059 原启动归属已澄清，原退出 0；t46062 原退出 0。两项均完成首次小回收和主独训练期验收。SimBench [预定同预算比较](../logs/stage2_simbench_l0_degree_point_comparison_20261213_1349_r1.json)只比较度数与原主臂，复用原点值；大文件留节点。M25 [条件增益计算模块](../logs/stage2_webtris_m25_training_gain_20261213_r1_independent_review.json)待接入原 t30921、t46062 的训练文件，不改原预算、协方差或异常点。

**其他线路。** EPA t46055、t46056 原任务截至 14:14 仍排队，node004、006 最近的调度缓存均为 0 个空闲核，只跟进原 ID。其余节点当次缓存负载也高于 PeMS ≤12 的条件，不执行实际准备来试资源。V10k [新静态观测](../logs/stage1_v10k_seq8_phase_call_sites_20261213_r1.main.json)及[独立解读](../logs/stage1_v10k_seq8_phase_call_sites_20261213_r1.independent.json)确认移位设置与取惯性值是不同调用点；两份源码的筛选结果有截断。下一步仅据此准备分段、嵌套和未返回调用的计时观测，尚无独立用时或 255 维参考求解结果。E1 来源范围待明确。

## 13:19+08 轮｜两项训练期对照已报退出 0，原结果待验

[本轮原记录与接续](../logs/sensing_parallel_progress_20261213_1319_r1.json) · [按案例执行的入口](../scripts/revision/submit_stage2_training_controls_once_20261213_r1.py)。13:41:06 本机队列显示以下两项均为 done、退出 0。两项各提交一次，原退出和小摘要均未回收，没有新增科学验收。

- **EEA t46058，node003。** 已核 19 项训练依赖和原导入，调度起止相差 7.09 秒。下次按 `collect --case eea_l0 --group deterministic` 首收，核对三种位置对照、12 档预算、4 年训练掩码（36 组合、144 年度单元），逐项保留超出 4,096 种模式的预算。首组主独验收都绑定原任务和原件后，才可按成本推进 9 组随机对照。此线不使用 t46049，未做校准。
- **SimBench t46059，node001。** 已核 13 项依赖；[首次启动确认超时](../logs/stage2_simbench_t46059_launch_uncertainty_20261213_1319_r1.json)后本轮不再发出远程或调度命令。本地记录显示调度器随后在原 ID 下确认了进程，起止相差 13.89 秒。下次先用[单次只读归属核对](../scripts/revision/observe_simbench_t46059_ownership_once_20261213_r1.py)区分不同启动。仅在返回 READY_FOR_ORIGINAL_COLLECTION_ONLY 后按 `collect --case simbench_l0 --group placement` 核对原退出与训练期排序摘要；有第二个来源即保留并暂停判定。尚不知道固定 K=81 的物理 QR 是否可用。

**EPA 两首片仍排队。** t46055、t46056 均无已确认启动或退出，按各自原 ID 跟进。[位置故障归属映射工作端](../logs/stage2_epa_placement_fault_map_worker_20261213_r1_independent_review.json)已完成合成测试与静态审阅。实际映射仍须各案首片、逐日存储核验与主独判定一致；不能只比对任务号。

**其他准备。** WebTRIS 的[训练支持分析](../logs/stage2_webtris_m25_training_support_design_20261213_r1.json)已接通同一入口（webtris_l0，support），尚未安装或执行。先按原六周、16 档查看缺测、真实零值、目标共同可观测与超出此前周范围的频数，再定条件增益诊断的工作量。PeMS 修正了[首片回收路径](../logs/stage2_pems_first_resource_posix_20261213_r1_correction.json)及[调度参数与回执字段](../logs/stage2_pems_first_binding_20261213_r1_correction.json)；[首片统计核对](../logs/stage2_pems_first_statistics_check_20261213_r1_independent_review.json)尚需接入原记录。原 12 核、168 GiB 调度内存、160 GiB 进程上限与余量不变，未派发。未来及独立确认数据未读取。

## 12:49+08 轮｜两个留出族分别验收，M25 误差集中于第二周

[原始记录索引](../logs/sensing_parallel_progress_20261213_1249_r1.json) · [科学结果、原摘要及主独验收](sensing_v3_operational_results_20261213.md)。静态 17/18、正式 Stage 2 为 0/18。未来与独立确认数据均未读取。

**已完成。** t46053、t46054 原退出均为 0，首收 17,687 / 9,595 B，核验 EPA 64、WebTRIS 32 组指标。共同八档全网的非图减结构误差为 +0.01887 / +0.03832，检验站为 −0.01033 / +0.27877，不能推成共同的布设优势。EEA t46049 等待早次原预测单独复核的明确决定，不启用普通回收，不重跑，未计算三族总分。

**新增 WebTRIS 分解。** t46057 经 node003 实测检查后仅提交一次；原退出 0，首收 20,462 B，工作程序 0.348 秒、峰值 21,868 KiB。按 t30982 原四份元数据及三份日统计复用，96 周行、32 整窗行和 8 个有向差已主独通过。492、520 站的全网平方误差各有 99.9996% 集中在第二周，固定检验站三周却都比 372 站好。后续优先训练内适用域诊断，保留全部原观测；不重做本次分析。

**跟进原 EPA 两首片。** 13:13:45 的排布记录显示 node004、node006 实测均无空闲 CPU，t46055（L1 23 站）、t46056（L2 94 站）均排队、无远端 PID。排布次数不是启动次数。仅在各自终态后用[原入口](../scripts/revision/submit_stage2_epa_placement_fault_pilots_once_20261213_r1.py)按案 collect。第一份原摘要确认后用[存储核验入口](../scripts/revision/submit_stage2_epa_placement_fault_check_once_20261213_r1.py)按首个就绪案例安装一次，再在各自原节点按新鲜资源分别核验。两份决定均需绑定 case、pilot_task_id、verification_task_id 和实际验收结论。按案放行，不互相等待。

**已准备，未作实际计算。** [EPA 确定性扩展](../logs/stage2_epa_placement_fault_expansion_preparation_20261213_1249_r1.json)已接通 12 项 JSON 依赖定义、唯一归属映射与新增分片内核。后续在服务器核实原输入、按实测成本生成每档分片；不得把 13,200 / 8,800 个名义条件当作真实工作量。新对照仍需完整汇合及独立推断。

- [EEA 布设与解码器缺项](../logs/stage2_eea_placement_decoder_gap_20261213_r1.json)与 t46049 独立。[训练掩码工作端](../scripts/revision/stage2_eea_cross_pattern_worker_20261213_r1.py)及适配已独审。下一步接入调度、首收和新鲜准入，实查 19 项依赖及原 load_modules() 全部导入。先三个确定性对照，再按资源做九组各 11 条随机序，核齐 1,224 个预算组合、4,896 个年度单元；主臂不重复，不能外借其校准参数。
- [SimBench 训练位置](../logs/stage2_simbench_l0_training_placement_20261213_r1_independent_review.json)已准备图度数与同 K 的物理 QR，尚未实测。检验站抽样种子不能直接充作随机布设规则。电气覆盖仍缺原线路、变压器及映射。
- [V10k 小参考](../logs/stage1_v10k_seq8_reference_observables_20261213_r1_independent_review.json)的模态匹配、全记录残差及事件计时差通过 6 项模拟测试和静态独审。入口刷新不能证明长调用中断可回收，嵌套事件不可相加；独立惯性计时、调用嵌套、用时开销与内存仍待实证。未构建或执行求解。E1 来源及 PeMS 原准入不变。

## 12:19+08 轮｜两族评分已算，EEA 确认两次启动，EPA 两首片已提交

[本轮记录](../logs/sensing_parallel_progress_20261213_1219_r1.json)，截至 12:47:44。静态 17/18、正式 Stage 2 为 0/18；未使用未来或独立确认数据。

- **跨族预测**：EPA t46048 和 WebTRIS t46050 原预测通过主审和独审。原评分 t46051、t46052 已核对退出 0 和小摘要。核验任务 t46053（node003）、t46054（node001）已从等待转为调度显示运行。终态后分别用原核验入口 collect；核对 EPA 32/44、WebTRIS 16/32 的共同支持与完整预算、两视图、基线减结构模型的误差方向和剔除个案，再独审。尚无预测优劣结论。
- **EEA**：[两次启动的证据及处置](../logs/sensing_v3_t46049_dual_exit_disposition_20261213_1219_r1.json)。早次退出 0、留下 17,736 字节预测及 4,849 字节摘要，后次因同目录存在退出 1。已独审早次归属并单独保留摘要。待用户决定是否允许单独接收早次原预测，复核通过后仅评分一次。保留两次退出，不重查、不重算，暂不合并三族。
- **EPA 位置与故障**：[两首片依赖](../logs/stage2_epa_placement_fault_pilots_20261213_r1_inputs_release.json)已独审，源码已安装。分别通过节点检查后提交 L1 23 站 t46055（限 node004）和 L2 94 站 t46056（限 node006），当时均排队。两片分别回收原退出与摘要后再做服务器端逐日计数、误差及复用核验；首份回收后仅安装一次核验源码。核对 24/16 个条件、48/32 项双视图对比；L2 无物理 QR。随机情景 00 不是 99 情景平均。各自独审通过再决定扩展。

## 11:49+08 轮｜EPA 原布设服务上界通过，三族预测待核

[本轮原记录](../logs/sensing_parallel_progress_20261213_1149_r1.json)：t46039–t46043、t46045–t46047 共八项已分别核对原退出 0 与首次小量回收（35,972 B）。不再调用此前的五项滞留观察。调度排布次数包含未找到资源的轮次；提交的 4,096 MiB、排布估值 512 MiB 和实测峰值不可混用。例如 t46046 实测 726,956 KiB，后续仍按原申请核对资源。

**EPA。** [t46039 及独立存储核验 t46047](../logs/stage2_epa_1496_service_bounds_accepted_20261213_1149_r1.json)与[独立验收](../logs/stage2_epa_1496_independent_acceptance_20261213_1149_r1.json)一致。两尺度、两方法均出现最大已测预算的最差条件 RMSE 最低、最大配对故障增量最高的现象。见[八组数值与解释](sensing_epa_service_results_20261213.md)。下一步补独立审阅的正式输入绑定与调度入口，再分别做 L1 23站、L2 94站位置故障首片。原 1,496 项不回答位置优势，不重算。

**V3。** [四个运营案例](../logs/sensing_v3_operational_training_accepted_20261213_1149_r1.json)和[两个合成电网案例](../logs/sensing_v3_synthetic_training_accepted_20261213_1149_r1.json)通过的是训练特征。仅运营主分析已安装一次，每族预测各提交一次。截至 12:08，EPA t46048/node001、WebTRIS t46050/node003 调度显示 done/0，未回收。EEA t46049/node002 先有启动通信异常，随后同一 ID 确认 PID 77610、调度 failed/1。本地调度诊断与原路径匹配：该进程在排他创建预测目录时遇到 FileExistsError，尚未读取响应。不能据此推定较早写入者是谁、预测已成功或模型失败。发现通信异常后本轮只查看本地记录，未重连、重派或改动调度器。

**下轮按原 ID 分流。** EPA、WebTRIS 各自确认未收后，从[预测入口](../scripts/revision/submit_sensing_v3_operational_folds_once_20261213_r1.py)执行一次 `collect --family`，核对原退出、训练包、预测摘要和实测资源。每族分别取得两份一致的预测验收，才按新鲜资源从[评分入口](../scripts/revision/submit_sensing_v3_operational_evaluation_once_20261213_r1.py)评价原预测。EEA 暂不走正常回收或评分：仅在[只读观察](../scripts/revision/observe_sensing_v3_t46049_collision_once_20261213_r1.py)的独立审阅和[三项合成测试](../logs/sensing_v3_t46049_collision_20261213_r1_tests.json)均通过后，下一执行机会单次核对本次退出、同 ID 其他退出及原目录和两个文件的大小与时间。早期退出与产物归属未绑定前保持待查，不重装、不改输出路径，不将失败改记成功。任一远程请求不确定即结束当轮远程动作。

[EEA 观察入口独审通过](../logs/sensing_v3_t46049_collision_20261213_r1_independent_review.json)，本轮未调用。[单折复核](../scripts/revision/verify_sensing_v3_operational_pair_20261213_r1.py)已通过 3 项合成测试和[静态独审](../logs/sensing_v3_operational_pair_20261213_r1_independent_review.json)，待在服务器绑定保存的曲线。运营三族共 64 个共同网格视图坐标，是完整 100 个的子集；EPA 两尺度同族。未合并、未作外部确认，未读未来数据。下文为较早时点。

## 11:19+08 轮｜原五项均有一次启动记录，退出待核

截至 11:23，[五项原记录](../logs/sensing_t46039_t46043_launch_observation_20261213_1119_r1.json)与提交身份、命令、节点一致。t46039–t46043 的启动时间在本机 10:54:58–10:55:03 之间，各有一个远端 PID。队列仍为 running，最后写入为 10:55:03；本机未查见匹配的 watcher 进程。t46039 的 Scheduleurm 日志请求超时，本轮停止全部后续远程与调度动作。无法据此判断进程仍在运行、已成功或已失败。

原申请每项 4096 MiB；调度器按项目历史在启动前将排布估计更新为 512 MiB。这两个数都不是实测峰值。原回收逻辑要求估计值恒定，会误拒这五项。[已修正并独审](../logs/sensing_t46039_t46043_collection_delta_independent_review_20261213_r1.json)：只在能对上该原始变更记录时接受，提交和计算参数不变。

下轮先看原五项状态。已终态的，沿用[原入口](../scripts/revision/submit_sensing_epa1496_continuation_and_v3_training_once_20261213_r1.py)各自 `collect --case`，依次为 `epa1496`、`epa_88101_L1`、`epa_88101_L2`、`eea_germany_L0`、`webtris_m25_L0`，跳过已收。仅当仍为 running 且按本机启动时刻已满 3600 秒，才可用[一次只读观察](../scripts/revision/observe_sensing_five_stale_launches_once_20261213_r1.py)核对原退出标识、时间和摘要大小；不读摘要正文，不替代正式首收。任一连接或请求失败即停止该轮后续远程及调度调用。保留原 ID，不重派，不干预共享服务。

[本轮软件交接与测试](../logs/sensing_v3_epa_handoffs_20261213_1119_r1.json)：EPA 已准备 t46039 存储核验工作程序，两位置首片各映射 44 个输入与 15 个已装代码文件。V3 预测与评分分任务，运营族八件包的合成样例从 71,320 B 压至 24,816 B。下一步接入各自的真实验收与节点检查；未安装、派发或读取真实标签，尚无新增科学结果。下文为较早时点。

## 10:49+08｜V3 分族预测与 EPA 核验准备

t46039–t46043 仍在原队列，未见分配、启动或退出。共享调度服务的停点未变。未重派、重装或读取真实结果。

[本轮准备记录](../logs/sensing_v3_epa_preparation_20261213_1049_r1.json)：V3 已用合成数据检验训练摘要、按族留出预测和分步评分；EPA 已准备 792 项绝对误差与 704 项退化量的服务器端存储核验，并区分 L1 23 站、L2 94 站位置故障首片的前序来源。下一步衔接首片及核验入口；真实预测须等训练摘要验收，先保存预测再读取留出族评分数据。

## 10:25+08 更新：两条主分析线已提交

[五项独立审阅](../logs/sensing_t46039_t46043_submission_independent_review_20261213_r1.json)与主审一致，仅确认安装、依赖和提交。

2026-12-13 10:25+08｜[五项原提交与调度停点](../logs/sensing_t46039_t46043_submission_progress_20261213_r1.json)：EPA 1496 项 t46039，V3 训练指标 EPA L1/L2、EEA、WebTRIS 为 t46040–t46043。各自仅一条匹配记录，均 queued，未见启动或退出。两项源码安装及五次提交已消费；共享 watcher 原进程未见，定向派发仍会处理其他项目的历史记录，暂不执行。仅跟进原 ID，不重装、不重派。

| 任务 | 范围 | 允许节点 | 就绪依赖数 |
|---|---|---|---:|
| t46039 | EPA 原布设服务上界与故障变化 | node001 | 21 |
| t46040 | EPA 88101 L1 训练指标 | node003 | 9 |
| t46041 | EPA 88101 L2 训练指标 | node001 | 9 |
| t46042 | EEA 德国 L0 训练指标 | node002 | 12 |
| t46043 | WebTRIS M25 L0 训练指标 | node005 | 13 |

每项 1 CPU、4096 MiB、3600 秒；允许节点不是已分配节点。上次 watcher 进度为 12 月 12 日 12:37:20，未查见原进程或替代的 Scheduleurm watcher。调度器按 ID 派发前仍有共享启动记录恢复步骤，可能影响另 52 条其他项目的 launching 记录；不能认定这些任务均失败。等待共享服务恢复或另行明确处置。未改调度配置、ACL 或其他任务。

随后核对原状态；到终态才按下方分支原名首次回收。V3 另按[六案原训练方差对照](../configs/sensing_v3_training_fit_references_20261213_r1.json)核对同源轴，再独立判断有效秩和物理尺度。仅排队不表示实际开算或科学验收。TAMU、SimBench 敏感性分析尚未提交；待调度恢复后按实测资源另行安排。未读未来数据。

## 10:19 前的历史起点（原提交指令不再适用于已创建任务）

[研究方案](sensing_compressibility_research_plan_20261213.md) · [执行顺序](sensing_compressibility_unified_execution_20261213.md) · [历史结果](../logs/stage2_epa_l2_join_and_joint792_accepted_progress_20261206_r1.json)

**本轮新增计算任务 0，新增科学验收 0。** EPA 已完成的 245 片和 792 项仍按 12 月 6 日结论使用；不能把 501 个正下界改写成业务达标数量。静态 1A、稳定 L5 各 17/18，原训练指导接口 7/18，88101 两队列另计，正式 Stage 2 为 0/18。

## 下一执行机会

采用[新具名入口](../scripts/revision/submit_sensing_epa1496_continuation_and_v3_training_once_20261213_r1.py)（[独审](../logs/sensing_epa1496_continuation_and_v3_training_20261213_r1_independent_review.json)、[新增 5 项测试](../logs/sensing_epa1496_continuation_and_v3_training_20261213_r1_tests.json)）。本机用含 Paramiko 的 Python，`python -B -X utf8`；已装的调度器使用 `--no-auto-requeue` 和布尔字段 `no_auto_requeue`。当前入口没有执行过，不能将“审阅通过”视作已完成或资源可用。下次先看下列各自原记录的**最新**状态；消费记录只向前跟进，不能按这张历史快照重派。

1. **EPA 1496 项。** [三件源文件安装](../logs/stage2_epa_service_bounds_20261213_r1.dispatch.prepared.json)已独占完成，原安装与原提交入口均退休。第一次 [node003 准入](../logs/stage2_epa_service_bounds_20261213_r1.dispatch.fresh_admission.json)核对 21 项依赖，未预约容量。[原提交](../logs/stage2_epa_service_bounds_20261213_r1.dispatch.submission_result.json)在命令行解析时返回 2，旧参数 `--max-auto-retry 0` 不再支持；输出为空，原回执不存在，当时队列与归档均无该签名。原作业未创建，不是计算故障。保留所有意图和失败记录；本轮至此停止远程与调度调用。
2. 仅对这次确定的创建前拒绝，新机会为 `submit --case epa1496 --node <实测合格节点>`，沿用同签名、命令、输出、三项已接受输入及 1 CPU、4096 MiB、3600 秒。记录前缀 `logs/stage2_epa_service_bounds_20261213_r1.continuation`。不重装；重新查当前及归档任务、原依赖与导入、输出空缺和实测资源；若已创建或状态不明只跟进。终端后 `collect --case epa1496` 首收原退出和至多 32 KiB 的摘要，核验 792 个原单位误差、704 个与正常配对的变化、共同抽样方向与 44 行后缀边界，再主独验收。不是重做原 792 个相对增益。
3. **独立 V3 训练量。** [六案来源](../configs/sensing_v3_training_inputs_20261213_r1.json)与[提取程序](../scripts/revision/sensing_v3_training_scalars_20261213_r1.py)经[独审](../logs/sensing_v3_training_scalars_20261213_r1_independent_review.json)及[6 项合成测试](../logs/sensing_v3_training_scalars_20261213_r1_tests.json)。未安装、未提交。唯一的 `install_v3` 只装训练程序及输入说明；按实测资源以每案独立 `submit --case <case_id> --node <合格节点>` 和 `collect --case <case_id>` 管理。记录前缀 `logs/sensing_v3_training_scalars_20261213_r1.<v3_source或case_id>`。先接通真实运营族，EPA 两案不可分到不同外折。核对站序、训练时轴、原始掩码计数、原量纲尺度、未收缩协方差有效秩、与原拟合记录的球形方差一致性、峰值内存和耗时。
4. 每轮按当前队列、节点可用资源和共享 I/O 判定并行度；任何已选会话请求或提交失败、不确定时，本轮停止后续远程和调度动作。每案首次回收只表示字节与身份核对完成；待验收时不重收。

## 并行准备

- **V3 整族预测。** [六案响应目录](../configs/sensing_v3_response_sources_20261213_r1.json)已定位 8 份原小摘要、77 档 × 2 视图，包含共同 48 档 × 2；这是来源覆盖，尚未提取真实标签。[方法独审](../logs/sensing_v3_fold_methods_independent_review_20261213_r1.json)及[合成测试](../logs/sensing_v3_and_epa_position_methods_20261213_r1.json)通过。真实训练量验收后，将[预测](../scripts/revision/sensing_v3_fold_predict_20261213_r1.py)与[评分](../scripts/revision/sensing_v3_fold_score_20261213_r1.py)分开接入：只用其余训练族八档拟合，先保存逐折预测，再按整数预算、视图连接留出族原始 SSE 和有效数。区分最大低估与绝对误差，保留 WebTRIS 492/520 站、相邻升降相反及两网格结论反转。尚未得到真实预测误差。
- **位置首片存储核验。** [核验函数](../scripts/revision/verify_stage2_epa_placement_fault_pilots_20261213_r1.py)新增 5 项合成测试通过；独立还原原站点优先序和四格逐日配对，不重算预测。待接至实际首片原退出与首次小收之后。

- **EPA 位置 × 故障。** [规划](../configs/stage2_epa_placement_fault_pilots_20261213_r1.json)和[软件独审](../logs/stage2_epa_placement_fault_pilots_20261213_r1_independent_review.json)已就绪。配对 3 项、首片计算 5 项合成测试通过。L1 23 站与 L2 94 站名义上分别补 24 和 16 个新条件，原故障 00 和定向必须取 t38238、t42273 直接列，不能取故障均值；L2 无物理 QR。仍需真实输入绑定、存储结果核验和调度入口；规划文件不能直接投产。各自四格逐日计数、别名及差异符号核齐后才扩展各自尺度。
- [独立运营网络](sensing_e1_external_network_eligibility_20261213.md)已明确纳入条件，来源待定。V10k 仍先走 255 维小参考，PeMS 不具备原生产准入前不派发。确认期保持封存；没有新增论文结论。
