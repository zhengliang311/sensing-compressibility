# 同K全部主单层比较

本轮在原8折和新3折分别补齐全部主单层，54个坐标完整报告，不依据held挑best-single。复用9个已经接受、且确实对应主单层的physical结果；新增45个单层特征分解，按11个“系统×原训练折”自然任务共享一次held输入及共同分母。原主投影、已接受physical和99随机实例不重算，也不合并两个面板或声称独立网络数增加。

WebTRIS原8折控制实际读取`W_dist.npz`，是地理候选proxy，不是主算子的`W_road`路线/marker邻域层。原数值结果完整保留，只能解释为相对地理proxy的比较，不能称优于道路主层。本轮首次补两折W_road；旧W_dist仅附原小摘要引用。依据：`stage1b_webtris_traffic_graph_adapter_20261018.py:21,33,89,116–119`；`run_stage1b_fixed_basis_paired_controls_20261018.py:91,147`；原t8398/t8399 complete中的`graph_policy.node_operator.components`及`geographic_candidate_graph`。

EPA/EEA/TAMU主层为dist、corr、MI、Granger、stable-L5；WebTRIS为road、corr、MI、Granger、stable-L5。PeMS原首周主算子只有road、corr、MI、Granger，单周L5仍仅诊断，不偷偷补为第五主层。原保存L5切片按原stable算法聚合，不重新估图、不改时间窗/权重。所有新单层沿原规范化和完整谱块规则，K切入简并块时保留not_identified及上下完整块能量界，不增加K。

输入绑定由新小配置固定：原graph/main/control实际任务、view、N/K、物理轴、held日历、单位和拟合中心。PeMS仍为原观测log1p/拟合median填补；TAMU held已减boundary训练中心，只再减analysis_center_mw。其他族沿原z或log1p域。主分数仅引用原摘要，新held分母必须与原分母一致，不用held均值重中心。

新源独占安装为worker+小配置；原physical pure core及原node-math仅按已知安装路径复用，不重装或散列旧资产。计算留node001–node006，各1CPU/4GiB/BLAS1，候选7200秒。首次仅回收原退出、完整小摘要；图/held/basis均不拉回本地。提交与回收由同一主线具名入口各一次执行，不自动重试。

下一layer-dropout先固定“删去一个原主层，保留剩余原权重和主K”的估计对象，使用原component operators而非重估邻接；重复逻辑Laplacian的原权重归并须明确后再释放新接口。它不改变本组已明确单层任务；null/phase-shuffle没有因此获得定义或执行。单层比较仍是训练内填补输入的机制证据，不是完整Stage1B、传感器数量或未来重构服务结论。
