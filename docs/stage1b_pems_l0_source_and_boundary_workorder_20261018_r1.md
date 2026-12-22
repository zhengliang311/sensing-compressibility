# PeMS L0：共享D04来源与训练边界准备

新来源metadata已由root唯一观察通过：673个静态候选、无物理字段问题，原29来源路径从既有manifest复用，未重hash/逐成员stat或打开观测值。现只完成下一边界的本地接入，不执行远端或Stage2，不修改旧L1来源、边界、图或预测。原metadata观察范围结清，不再重放。

## 年份、静态轴与原来源

年份是2026，不是TAMU的2016。L0为`pems_d4_us101_L0`：原`data/pems/d04_text_meta_2026_04_08.txt`中`Type=ML`且`Fwy=101`的D04静态候选，按原detector ID排序。当前不预填673或935，不凭全窗口完整率筛站；缺物理字段或异常ID须明确报告，不静默另换cohort。

原29源驻留的正式根为`/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2`。只复用该根`data/stage2_pems_l1_raw_boundary_v1/audit_not_for_model_process/source_inventory_manifest.json`中的`full_source_inventory`，保留每个原路径/角色/日期/已记录bytes，不重hash或逐成员stat。它由原materializer的`FIXED_SOURCE_SPECS`产生：1个上述static、14个training、7个validation、7个future日文件，观测名为`data/pems/d04_text_station_5min_2026_{04,05}_DD.txt.gz`，完整日历2026-04-13至05-10。新入口仅打开原小manifest及约477kB静态metadata，返回新US101候选ID轴和静态缺项，不打开任何日观测文件或拉回CSV。

## 保持原三分区和训练内时间

全训练为Apr13–26共4032个5分钟点；validation Apr27–May3共2016点；future May4–10共2016点。已有PeMS科学inner定义来自`configs/stage2_roll_forward_mechanism_pems_input_binding_20261015_r1.json`：首2016行→后2016行，即Apr13–19拟合→Apr20–26诊断。没有增加另一个inner窗口，也不把首周误写为2016年。

新L0的全训练view和早一周view分别从该view拟合期重新决定70% fully-observed资格（finite nonnegative total_flow、samples>0、percent_observed=100），并沿原parser/normalization数学拟合log1p输入、训练观测中心/尺度与训练内填补。首周资格不能继承已筛出的935个L1全训练站，否则会遗漏首周合格但第二周不合格的候选。原935轴及其图不得简单截列当作新早折来源。

## 下一真实实现与资源

来源metadata确认后才完成显式L0静态selector/new-view接入，复用原纯parser和normalize；不得改L1全局常量、旧consumer或输出身份，也不再次下载来源。边界worker先只读取14个training原文件，在compute节点形成全训练及首周拟合view、原mask和独立资格/预处理；validation/future保留日期承诺，不为本轮构图打开数值。

新边界固定1CPU/4GiB：每次原parser只保留一个日文件的DataFrame，14日673站的target/quality/mask本体约46MiB；拼接、两view独立预处理及日DataFrame另有副本与开销，4GiB为保守预算而非实测峰值。没有图估计、dense谱或神经网络。root结合node001–006实际新可见性和资源决定唯一Scheduleurm入队，worker在数据前核对真实Python3.10.14/NumPy2.1.3、原parser路径、节点身份、可用内存/affinity和4GiB地址空间。原login metadata观察不代表compute容量或训练边界接受；后续只回收原退出与必要小manifest。

## 本地接入已完成

新adapter为`stage1b_pems_l0_training_boundary_adapter_20261018.py`，worker为`run_stage1b_pems_l0_training_boundary_20261018.py`，控制入口为`prepare_submit_stage1b_pems_l0_boundary_once_20261018.py`（均在scripts/revision）。控制器的`--prepare-remote`只独占安装两新源和不含validation/future观测的`source_scope.json`，原纯parser在正式根scripts/revision原位复用，不安装或更改；六节点只查新成员/输出、原parser和来源目录可见性及资源。`--submit-prepared`无Session，只做唯一Scheduleurm CLI提交，零自动重试、protect、skip-staging、无目录同步。输出新独占`data/stage1b_pems_d4_us101_training_boundary_20261018_r1`，最后发布complete，两个view分别发布小manifest；没有hash新输入或重验原L1接受。

FIRST五项新delta已通过：早合格而全训练不合格的候选保留独立轴、held值不能改变fit参数、14个training源只解析一次、future role拒绝、三成员bundle/AST/单任务argv。首次其中一个mock将Windows反斜杠与POSIX源键混用，修正fixture后只补该项；未重复已过四项或旧测试。新科学边界尚未安装、派发或接受。
