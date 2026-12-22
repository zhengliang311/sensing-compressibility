# PeMS L1 普通用户执行下一步

日期：2026-10-30。仅为内部执行工作单；配对统计、选择、未来确认均尚未运行。

## 本轮判断

人工已授权普通用户方式正式执行既定配对统计。`selector_approved_source_root=null`只限制其后的数量/位置选择，不限制配对统计自身；不能继续把它作为639次统计的总阻塞。普通用户方式不要求恢复原管理员namespace/chroot交付。

已有逐坐标验证、共同观测检查、全局replicate分片、原退出汇集函数和五包唯一归并均可复用，不再新造数值或分片框架。本轮已在原唯一入口的普通用户分支接入准备、首块、续派、原退出汇集和唯一merge的源码。实际新源安装、计算节点运行时/源可见性、正式派发及汇集尚未发生。

配置的`actual_execution_authorized=True`现在只准确表达已有人工授权（`execution_authority_scope`明确其含义），不是生产已就绪。worker在读取任何实际科学输入前仍必须读取并核对本次真实安装/节点观察生成的`ordinary_preparation.json`；该实际记录当前尚不存在，不能手填。selector未绑定继续只限制下游选择。

## 先做一项新的小观察

在当前资源允许的一个node001–node006上，用既有`scomp-py310/bin/python -B`一次返回以下信息；这不是重新验证旧预测或旧安装资产。

- 实际hostname、UID1004/GID1008、解释器路径和版本；固定复用已有Python3.10.14／NumPy2.1.3，只导入标准库和NumPy，不借用下游selector环境。
- 当前MemAvailable、load1m和在线逻辑CPU数，用于决定176GiB RSS任务能否放置，不由机器总核数推定。
- 固定service/requirements父目录及17个验证预测目录的目录可读性；不再stat、重哈希或拉取575项旧记录，也不读取NPZ。
- `code_snapshots/stage2_pems_l1_ordinary_validation_20261017_r1`与`data/stage2_pems_l1_validation_resample_user_20261017_r1`是否已存在；若被占用，先核对该实际身份，不能换目录重装。

单次请求timeout35s，stdout上限16384B、stderr上限4096B。返回原Result后再解析；失败/不完整即停止该次后续远端请求。它决定是否复用当前环境、是否可安排原资源任务，以及下一步能否首次安装新普通用户执行源。不会改变任何科学接受状态。

安装与节点观察仅针对这次普通用户执行源，不包括已安装44261B资产。安装后在将要放置的节点分别完成新源可见性及plan-only导入，保持输入未读；未观察节点不进入allowed_nodes。

## 生产接入与派发

在原唯一入口的普通用户分支接通已有Scheduleurm描述器：只为每个`decoder × 全局replicate连续块`创建一次任务，原退出确认后独占交付`completion_records.json`，再派唯一merge。每项提交前保留intent，提交后绑定实际task、signature、坐标和原退出；不自动重试或变更不确定身份。

显式阶段顺序为`prepare → submit → observe-first → continue → collect → merge`。`submit`只提交冻结矩阵的首个自然坐标（sample-LMMSE、全局replicate[0,54)），不是新增试验；该片原退出0和小型`resource.json`提供实际elapsed/RSS/I/O观察后，`continue`才唯一提交原余59坐标。首片不重算，其原退出在最终汇集中直接复用。首次资源观察不证明最坏神经模型内存上界或布局最优，因此不据有利首片自行降低176GiB分配。

当前12块/decoder仍是候选布局，不是测量结论。它共有60个科学分片，每个decoder恰覆盖0–638，五方法共享全局draw。更多块会重复读取预测，不能按500余总核心无限拆片。没有新内存/I/O证据之前保留12CPU、176GiB RSS分配与160GiB RLIMIT_AS；按scheduler实测空闲资源限并发，不重复安装现有环境。

五个最终包及inventory全部通过后，再绑定实际原位selector源并执行选择。已记录的Oct15临时批准源候选目录`/tmp/scomp-shard-selector-synthetic-20261015-g0_h92ed`只证明当时的合成连接，当前可见性未观察；不将外层合成源安装目录误当作批准selector闭包，也不重新安装旧selector环境或重跑旧合成试验。

17个接受运行、272个必需预测坐标、639次共同统计、root seed20260912、时间块288及训练期空间簇不变；未来数据不进入本次输入。统计和选择仍在计算节点完成，跳板仅处理小型结果摘要，最终本地只收必要JSON与日志。
