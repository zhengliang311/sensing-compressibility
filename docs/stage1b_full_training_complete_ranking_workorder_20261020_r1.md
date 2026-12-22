# 全训练完整节点排序：复用原数学的薄接入

拟进行的唯一新科学计算是：从各自已接受的全训练 `node_basis.npy` 取前 K 列，执行 `build_stage1_guided_complete_ranking` 的原确定性排序数学一次，得到全部预算共同使用的零基行索引排序。训练图、完整特征基、K 与分析中心均不重算；内折和 held 表现不用于挑选排序。

五族精确目录、原小记录及节点类型保存于 `configs/stage1b_full_training_complete_ranking_20261020_r1.json`。PeMS 全训练是 t8513（303/23），不是内折 t8514（320/33）；EPA t7161 为81/69，EEA t7273 为146/103，WebTRIS 全训练 t8397 为743/123，TAMU 全训练 t10578 为1125/951。这里分子/分母均为 N/K，不是保留传感器数量。

节点轴不转换：PeMS/TAMU 保留原 int64，EPA/EEA/WebTRIS 分别保留原 `<U11`、`<U7`、`<U5`。完整排序始终是原轴的零基行索引置换，`ranked_node_ids = node_ids[complete_ranking]`，任意两个预算取同一排序的嵌套前缀，不从字符串 ID 推造整数，也不重新排序原节点轴。

## 真实来源接入与下一步

已保留的原图 complete 与训练边界 manifest 提供真实任务、路径、N/K、shape/dtype 和原 operator identity，但没有保存公共 `TrainingBasisIdentities` 所要求的五项既有值：`basis_content_sha256`、`training_partition_sha256`、`node_order_sha256`、`graph_sha256`、`actionable_bandwidth_sha256`。其中已有 `operator_sha256` 与公共 `graph_sha256` 属不同对象，不能互填。它不是缺少科学基或需要重建图，而是原公共文件接口与这批已接受资产的来源表示不相配。

经原代码窄审，上述五项不进入排序数学：basis 字段仅作内容相等检查，另外四项仅作格式检查和来源记录。因此它们的缺失不是科学输入缺失。主线已确定在合作操作者场景下采用真实全训练任务、固定文件、N/K、原节点轴与保存基元数据绑定；新的薄 publisher 使用自己的来源记录，不冒充旧 digest manifest、不填假值，也不改旧公开接口。

新源 `scripts/revision/stage1b_full_training_complete_ranking_20261020_r1.py` 复用原 `_canonical_basis`、`_validate_orthonormal_columns`、`_rank_revealing_seed`、`_stable_descending_nodes` 与置换检查，并原样保留中间 SVD、Gram、Cholesky、solve、边际增益和拼接数值顺序。原1e-10正交容差、1e-12独立性条件和机器精度内索引 tie-break 不变；mandatory/reserved 固定为空。每族只计算一个全排序，之后不调用重新构建排序的 verifier。

仅需安装两个成员：新 publisher 与原 `stage2_stage1_guided_complete_ranking.py`；后者仅依赖 NumPy 与标准库，不复制整个 guidance 包，也不为定位旧安装位置增加探针。CLI 为原 Python3.10.14/NumPy2.1.3 环境下 `-B <snapshot>/stage1b_full_training_complete_ranking_20261020_r1.py --case <case> --write`，cwd 为配置 root。五个 case 键见小配置。读取仅限原图 complete/basis/节点轴与训练边界 manifest/节点轴；不读取信号、观测 mask、算子、分析中心内容或未来数据。

输出为 `ROOT/data/stage1b_full_training_complete_ranking_20261020_r1__<case>/{ranking.npy,ranked_node_ids.npy,complete.json}`；独占目录在计算前创建，摘要最后写入，任何失败保留部分证据、不自动重派。候选每任务1CPU/4096MiB、BLAS1；TAMU 原完整基和K-Gram均仅约十MiB，4GiB无需扩大，但 O(NK²) 运算建议留3600秒，其他族候选600秒。实际资源准入与派发由唯一主线控制器完成，长算不在跳板执行。

首次小合成测试核对与未改公开 builder 的同序、原 tie-break、Unicode 原样落盘、完整置换和预算嵌套前缀；另确认生产薄数学不调用 digest 或 verifier。公开 builder 参照只使用新合成数组及真实合成身份，不读取旧科学资产。排序输出接受也不自动代表完整部署指导、重构服务或完成 Stage1B；现有指导计数不自动提升。本记录与实现均未访问服务器、真实数组、held/future、checkpoint 或重新验证退休科学结果，实际提交仍待新源窄审与派发前依赖检查。
