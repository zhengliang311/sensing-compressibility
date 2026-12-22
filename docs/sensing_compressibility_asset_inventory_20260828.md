# Sensing compressibility 资产盘点

日期：2026-08-28
最近更新：2026-09-13

性质：内部复现与计算决策记录，不属于论文正文或补充材料。状态仅表示本次在 D 盘规范仓库中的只读观察；本地缺失不能解释为远端缺失，更不能直接触发重算。

## 1. 盘点结论

| 资产层 | 当前可核验状态 | 科学与计算决定 |
|---|---:|---|
| 18 个核心系统尺度的规范缓存 | 9/18 在 D 盘；缺失 9 个已在超算共享根逐文件哈希 | Stage 1 描述性分析按既有身份复用；正式 Stage 2 还须逐数据族复核 detector/site universe、缺失处理和时间边界 |
| Stage 1 静态多层谱分析 | 17/18 已有满足当前数值要求的结果 | 全部复用；仅 TAMU V10k 仍在严格分片计算中 |
| Stage 1 稳定 L5 扩展 | 14/18 已有结果 | 复用 14 个；TAMU 三尺度与 WebTRIS L2 先查远端，确认缺失后才在超算补算 |
| 历史 train-only 多层图最终文件 | 远端 18/18 且均有 SHA-256；D 盘 3/18 与远端匹配 | 哈希只证明文件身份；PeMS 三尺度已降为诊断资产，其余数据族完成上游时间边界复核后才能决定是否正式复用 |
| 当前统一定义下的正式 Stage 2 结果 | 0/18 | 旧结果只用于超参数、资源和边界诊断；正式矩阵在 train-only 身份对齐后于超算运行 |
| 活跃投稿稿件 | 4 个文件已有用户修改；2026-09-08 语言检查为 0 命中 | 保留用户内容；已将内部复现词汇改写为谱能量、传感器布设和未来状态重构等科学表述 |

逐系统状态见 [机器可读资产表](sensing_compressibility_asset_registry_20260828.csv)。核心面板定义见 [18 尺度配置](../configs/submission_systems_18scale_20260828.csv)。

18 个尺度约属于 6 个相关 independence clusters：PeMS、TAMU ACTIVSg、EPA AQS、WebTRIS、EEA/Eionet 和 SimBench。嵌套尺度不是独立科学复制。TAMU ACTIVSg 与 SimBench 为合成电网，只用于机制与边界分析；它们不能充当真实电力运营网络的 external confirmation。配置表已显式记录 independence cluster、network/operator identity、real/synthetic provenance 和数据角色。

## 2. 缓存资产

D 盘已存在的九个规范缓存是 PeMS L0/L1/L2、TAMU load/V2k/V10k 和 WebTRIS L0/L1/L2。EPA hourly、EEA hourly 与 SimBench 各三个尺度位于超算规范共享根，合计 11,798,907,684 B；2026-08-31 已逐文件取得 SHA-256。后续任务在 node001–node007 就地读取，不重新生成、重新下载或默认同步到 D 盘。

“D 盘缺失”现在表示存储驻留差异，不是科学资产缺口。精确远端路径、字节数和 SHA-256 见分布式资产表；作业提交前须从目标节点验证可读性与大小。只有共享副本有风险、后续任务不能直接读取或归档明确要求时才触发非覆盖回收；同名异哈希仍立即停止。

data/path_b_cache 中的 EPA daily 缓存属于早期时间分辨率，保留作诊断与来源追溯，不能替代当前 18 尺度面板中的 EPA hourly 数据。

## 3. Stage 1 可复用结果

静态多层谱结果位于 figures/revision/stage1_parseval_v2；稳定 L5 结果位于 figures/revision/stage1_l5_parseval_v2。已经满足当前算子定义、能量恒等式和相对残差要求的结果不重跑。

TAMU V10k 是唯一未完成的静态谱行：

- 旧 23 个 continuation 分片中 13 个的实际最大相对残差不超过 1e-7，可直接保留。
- 仅重算 10 个超阈值父区间：[0.75,0.8]、[0.8,0.825]、[0.9,0.925]、[0.95,0.975]、[0.975,1.0]、[1.0,1.0125]、[1.0125,1.025]、[1.025,1.0375]、[1.04375,1.05] 和 [1.05,1.05625]。
- 作业 19028 的结果与完整日志已经同步，并与已知远端 SHA-256 相符。其新增区间是 [1.075,1.0765625]，最大相对残差为 1.6910981266258903e-08。
- 作业 19029 已于 2026-08-28 正常完成并回收四件套；115 个特征对，最大相对残差 2.7071702215461084e-08，新增 0.6845176147595015 个百分点。
- 82.37608784754572% 仍混合了尚未重新满足数值要求的旧 10 片，只是运行期算术诊断，绝不进入主文、补充材料或最终汇总表。

V10k probe、已通过的 13 个分片、19028 文件集和后续满足相同数值要求的分片都属于可复用资产。禁止以整段重算替代缺口式补算。

## 4. Stage 2 资产与旧结果边界

本地最终 train-only 图只有：

- data/stage2_train_only_graphs/tamu_load_N1125/tamu_load_N1125__train_graph__aa9e8d1e3a09e9cd.pkl
- data/stage2_train_only_graphs/pems_d4_all_mainline_L1/pems_d4_all_mainline_L1__train_graph__342cfd3217a13e87.pkl
- data/stage2_train_only_graphs/pems_d4d7_mainline_L2/pems_d4d7_mainline_L2__train_graph__131c673145b64b01.pkl

跨服务器审计已确认超算具有 18/18 个历史 train-only graph，合计 5,122,752,125 B，且 18 个均有远端 SHA-256。本地三个文件与远端逐字节一致；这只证明资产身份和可恢复性，不自动证明其满足更新后的未来独立性要求。2026-09-08 的上游复核确认 PeMS 缓存先用完整窗口筛选检测器并双向插补，因此 PeMS L0/L1/L2 图全部降为诊断资产，必须从原始日文件按训练窗口重建。其余十五个图继续保留在共享盘而不默认拉回，但在逐数据族通过 detector/site universe、插补与划分复核之前不得进入正式 Stage 2。完整路径证据见 [跨服务器资产审计](distributed_asset_audit_20260828.md)。work 子目录只能视为中间状态；例如 TAMU load 的 target_00505.npz 是零字节文件，而对应最终图已存在，因此不能用中间文件数量推断最终资产是否完整。

figures/revision/paper_ready/us_eu_synthesis/us_eu_stage2_18scale_all_methods.csv 等旧 72 行汇总，以及旧模型和传感器选择检查点，缺少当前统一研究要求的完整 train-only 图身份、排序身份和传感器集合身份。它们可以用于确定保留率网格、超参数范围、显存和墙钟时间，但不能作为正式 Stage 2 证据，也不能无条件 warm-start 正式模型。

## 5. 四级复用规则

1. 直接复用：数据身份、算子、时间划分、单位、数值误差和所需输出均一致。
2. 派生复用：上游文件一致，但必须以只读方式补算新统计量或重新汇总。
3. 诊断复用：旧结果只用于超参数、运行时间和失败模式，不进入统计检验与论文表格。
4. 不复用：存在数据泄漏、物理量错位、残差超阈值、文件冲突或身份不可追溯。

任何本地缺失项先归为待查，而不是不复用。只有本地、远端、同步记录和历史计算根均无可验证资产时，才允许生成新的超算任务。

## 6. 恢复执行的安全顺序

1. 19029、两个大图和九个缓存的远端状态与 SHA-256 已核验；四件套、两份来源隔离 registry 和三份关键 Stage 1 来源快照已非覆盖回收。
2. 15 个 D 盘缺失 graph 与 9 个缓存保留在超算共享根；提交前从目标节点验证绝对路径、可读性、字节数和身份。
3. 先建立 node001–node007 资源与共享挂载预检；科学实验只能在这些计算节点运行。V10k 使用已验证的 guarded-direct 入口，其他作业仅在调度与隔离条件匹配时采用相应入口，登录节点不产生科学结果。
4. V10k 在 node001–node006 按 claim-aware 有界并行策略重认证旧 10 个超残差父区间；pilot 阶段最多 3 个、每节点最多 1 个，完整 pilot 释放后最多 6 个；node007 保留 Transformer/GPU 工作。
5. 先从原始观测修正 PeMS 三尺度的训练期 detector universe、缺失处理和专用 training-graph-input 身份；再在超算补齐真正缺失或经审计不可复用的图、节点低频结构与完整排序，随后运行统一 Stage 2 基线、Transformer、保留率—服务曲线与故障实验。
6. 尺度关系的独立样本审计不足时，才从官方来源增加新网络；新增数据与现有 18 尺度面板分开登记，避免把同一网络的多个尺度当作独立重复。

## 7. 投稿语言提醒

2026-09-08 已对 main.md、supplementary.md、title_and_abstract.md 和 cover_letter.md 完成针对性改写。专用投稿语言检查器返回 0 命中；候选主图脚本中的 `audit metric`、`Stage 1` 和 `Stage 2` 图中文字也已替换为 graph-spectral、sensor placement 和 reconstruction 的科学表述。哈希、版本、锁、运行状态与调度信息只保留在本资产盘点和执行记录中。最终导出仍须对正文、Supplementary Information、图、表和 cover letter 重跑检查，并人工复核科学主张边界。

## 8. 快照限制

本盘点以 2026-08-28 的本地观察为初始快照，并纳入 2026-08-31 对作业 19029、远端图、缓存和选择性回收的后续核验。远端作业、文件和队列仍会变化，使用前必须重新核查；历史目录 D:/FFFFFFFFFFFFFFF/NaturePaper_SensorCompress/Nature 只用于方案演化和来源追溯，不作为当前实验结果的规范位置。

## 9. 2026-09-11 合同与诊断增量快照

Stage 1 V10k runtime V6 与 Stage 2 Transformer validation 的本地合同均已通过，
但本地合同通过不生成科学资产。runtime V6 未进行远端 admission、dispatch 或科学启动；
Transformer 未进行远端正式训练或推理。因此第 1 节所列“当前统一定义下的正式
Stage 2 结果”继续为 `0/18`。

内部 host-key collector v2 未能泛化到 node001 当前的主机信任状态并 fail closed，
且未重试。另一次独立、单次、只读诊断准确取得
`REMOTE HOST IDENTIFICATION HAS CHANGED`，把冲突定位到
`/root/.ssh/known_hosts` 第 6 行的 ECDSA 条目，并记录当前呈现的 ED25519 指纹为
`SHA256:H3ukDEpx0AYH4EYeseU7F3QpnlL9MZg5mqa+NEDoLE8`。该指纹仍是未批准的诊断
观察，不得据此登记为正式 host-key pin 或可复用科学资产。

本轮没有远端项目写入或科学进程启动；全部新增信息仅为控制面诊断证据。TAMU V10k
的 `82.37608784754572%` subtotal 继续为 provisional，10 个历史超残差父区间仍未认证；
第 1 节和第 3 节的科学资产资格状态不变。

## 10. 2026-09-11 内部节点身份范围增量

一次性只读范围观察已稳定覆盖 node001--node007。七个名称在登录节点 root 的
`known_hosts` 中都对应同一枚未标记 ECDSA 指纹
`SHA256:h70jARBrAh9OmOO5ZuMqGReLWRb+BVCLNOHvtbOg7Fg`，两轮实时扫描也都呈现同一枚
ED25519 指纹 `SHA256:H3ukDEpx0AYH4EYeseU7F3QpnlL9MZg5mqa+NEDoLE8`。观察前后的
known_hosts 内容 SHA-256 均为
`76c9705d7ea6d49d6e6c2d60f0bf13103559189990c9bd9bfff2d1d8e163cbf0`，没有直接修改
known_hosts、项目对象或科学结果。

该一致性只能缩小问题范围，不能证明七个名称对应七台预期物理节点，也不能证明当前
ED25519 或历史 ECDSA 密钥可信。它可能反映共享主机密钥、DNS/hosts 别名、共同 SSH
入口或统一镜像/轮换。范围观察不是正式资产 inventory，也不构成科学计算的主机信任
批准。后续须从集群控制台、BMC、配置管理或独立管理员签名渠道核对名称、IP、物理节点
和合法轮换记录；在该独立证据闭合前，node001--node007 上的新 Stage 1/Stage 2 正式
实验继续暂停。已有远端数据和结果不因此失效或需要迁回本地，仍按原身份与复用规则保留。

科学状态不变：TAMU V10k `82.37608784754572%` 仍为 provisional，10 个历史超残差
父区间尚未认证；正式 Stage 2 仍为 `0/18`。

后续一次非 root 映射观察把 node001--node007 稳定地解析为七个不同地址
`10.141.0.1`--`10.141.0.7`，并在名称与数值 IP 两条路径上得到相同结果：每个端点都
同时呈现历史 ECDSA
`SHA256:h70jARBrAh9OmOO5ZuMqGReLWRb+BVCLNOHvtbOg7Fg` 和同一枚 ED25519
`SHA256:H3ukDEpx0AYH4EYeseU7F3QpnlL9MZg5mqa+NEDoLE8`。这排除了所有节点名解析到同一
IP 的解释，也表明旧 ECDSA 在诊断时没有消失；先前 ED25519 强制路径上的报错更符合
算法/历史记录类型不匹配，而不是 ECDSA 被替换。

七个不同节点共享两种主机密钥仍不是逐节点物理身份凭证，且该观察不批准 ED25519
密钥。映射结果只作为控制面诊断资产；已有科学资产资格不变。后续若不能取得独立的
管理员/BMC/配置管理证据，至少须另行审查“既有 ECDSA 组信任 + 固定名称/IP + 节点
自身份”的运行合同，且不得修改 known_hosts 或降低主机密钥检查。

## 11. 2026-09-11 Stage 2 最小部署选择与直接上游缺口

Validation-only 最小部署选择器已经完成独立对抗审计并冻结：源文件 SHA-256 为
`20bb3e61bf56ff7cc00c397578c61aeecc3f1c0b9826768591347f838cbd34a8`，专项测试 SHA-256
为 `f38b89f1d7514f7d4d63f2f00c45e60fca90b9c6e44bd7459ee72309f8d247d8`。46 项专项、
156 项四模块联合及全部 Stage 2 的 369 项测试通过，另有 6 项按环境条件跳过。该模块
固定 simultaneous one-sided uncertainty、原始非单调曲线的 persistent-suffix 判定及
一次性 future 确认承诺；它没有读取 future 数据、执行选择或产生科学结果。

直接上游 `stage2_validation_curve_resample_bundle_v1` 的内存生产/验证核心现已冻结，详见
第14节。现有 Transformer validation result 仍只含汇总指标，缺少重新计算
median/pooled/negative-R2/worst-decile 等服务指标所需的逐观测预测、真实观测掩码和
时空块身份；仓库也没有正式 HPC bundle driver。因此尚不能生成选择器输入，正式
Stage 2 状态仍为 `0/18`。

## 12. 2026-09-11 节点自身份合同与未升级的 live 证据

组作用域双轮节点自身份 census 的本地合同已通过独立审查并冻结。源文件/测试 SHA-256
为 `609f22bda36d7553276b80114217f238ba13f9c1b01534a2e90ed6909d544f9b` /
`909dafe2d422088ac6a522c833cfc1e6539521f41ac7dddd03e4ccde5eb84b2f`；91 项专项、337 项
联合和 425 项扩大测试通过。它把固定 root `known_hosts` 内容、权限、七个唯一 ECDSA
别名条目、固定名称/IP、双轮节点自报哈希和不可回放挑战绑定在一起，但按设计只能形成
共享凭据组内印证，不能证明逐节点物理身份或建立独立信任根。

唯一一次 live 只读请求返回码为 2，stderr 为空；stdout 为 1836 字节、SHA-256
`6dabcb42be9bd7e7cf9bdfe3e0ba3f286ccd45974e3c9ea02c62aa9a78b3bf53`。外层摘要器没有
成功保留分类字段，故该次结果不登记为成功 corroboration，也不重试。终态后本地没有
残留 census 或规范仓库 `.venv` Python 进程。没有产生科学结果或正式 inventory；
node001--node007 的新科学任务继续等待独立节点证据或另行审定的同会话运行保护。

## 13. 2026-09-11 PeMS L1 正式执行链缺口

`data/pems` 的 29 个固定原始对象已全部通过冻结 materializer 的只读身份预检：总计
786,519,475 字节，清单 SHA-256 为
`c360c6236e1f6e5f183750ab3097ff39eddce0bc51dee75f1777be3015d02606`。正式 raw-boundary
输出尚未生成，故不重新下载、不使用旧 full-window cache 代替，也不把历史 train-only
图升级为正式资产。

现有 train-only 多层图、可操作节点带宽/低频基、完整排序、正式双网格、服务评估与
Transformer validation plan 提供了可复用的数学核心；缺失项是 node001--node006 图构建
dispatcher、basis/ranking publishers、正式 sample-LMMSE/图信号与 Transformer validation
workers、共同重采样 bundle 的稳定读取/非覆盖发布 driver，以及同 namespace future
隔离科学 launcher。旧 Transformer 9 行汇总只有单一约 20% 保留率，继续只用于诊断。
因此 PeMS L1 仍为正式 Stage 2 `0/18`；最短突破路径是补齐上述执行链，而不是重跑旧
pilot。

## 14. 2026-09-11 Validation resample bundle 核心冻结

正式 validation retention--service 重采样核心及专项测试已冻结为
`f6750d102d2f00c10b0ef674ba71e05d0c4b999ae5a4c37aeba006bfffc302bc` /
`1720d0e30a12778b623e8548b9e7aa01cf345114051fa963be5863256f563421`。54 项专项、210 项
五模块联合和全部 Stage 2 的 423 项通过、6 项跳过；Ruff、格式、编译和两种零动作入口
通过，独立终审未发现剩余 P0/P1。

可复用能力包括：由真实时间轴重算不跨 gap 的完整 moving-block 起点；以共同 schedule
锁定预算间与 decoder 间 paired draws；空间 cluster multiplicity；八项服务指标的充分
统计量实现；随机 decoder 的固定多种子估计对象；以及确定性 decoder 的单一 canonical
run。external receipt manifest 与 verifier identity 已进入合同，不能用重新封装的篡改
artifact 自行刷新期望值。

限制同样明确：该模块是纯内存核心，不负责文件稳定读取、TOCTOU 防护、分块执行或
O_EXCL 发布；这些属于尚未实现的 HPC driver。仓库也还没有可供它消费的正式
observation-indexed sample-LMMSE/图信号或 Transformer predictions。本轮没有生成科学 bundle，
正式 Stage 2 仍为 `0/18`。

## 15. 2026-09-11 Train-only sample-LMMSE 内存核心冻结

正式 sample-LMMSE 的纯内存生产/验证核心及专项测试已冻结为
`3155021828cf1c014eeceb6744f42e7578c65f53e2c2c02936e03a1102bc51bd` /
`2d3f9e8f1ff43348611586e49f1c09a90a9402337e25a198597e34deefcaa3a5`，大小为
81,931 / 35,794 字节。40 项专项和 160 项相邻合同测试通过，独立终审未发现该核心剩余
P0/P1/P2。可复用能力包括 training-only Ledoit--Wolf 收缩协方差、严格预算前缀切片、
保守 Cholesky 数值误差检查、缺失模式批处理、原始单位逆变换和确定性 canonical run。

该资产只能登记为 train-only shrinkage-covariance sample-LMMSE，不能登记为 exact MMSE、
GLS 或 BLUE。它尚不是可调度的正式 decoder：稳定文件读取、固定外部 verifier 的私有
加载、内存上限、非覆盖发布和提交不确定状态仍属于待审定 driver。当前没有对应的逐观测
prediction artifact，因而没有形成 service curve 或部署规模证据；正式 Stage 2 仍为
`0/18`。

## 16. 2026-09-12 恢复后的 PeMS L1 资产

超算独立目录 `sensing-compressibility-stage2-formal-20260912-r2` 现有 29/29 个固定
PeMS D04 原始对象；完整源预检与深解析均通过。新的正式面板由训练期完整率规则得到
935 个检测器，训练/验证/未来分别为 4032/2016/2016 行。node001 已材料化
`training_graph_input`、`validation_visible` 和 `sealed_future_preparatory`，完成清单确认
没有模型训练或 future evaluation。

约 189 MB 数值资产继续留在超算；本地只保留代码与执行记录。远端另有 17 个正式 Stage 2
代码文件及完成清单，覆盖多层图、谱引导、完整排序、sample-LMMSE、图信号重构、因果
图时空 Transformer 和 validation 重采样入口。旧 2291 检测器 full-window PeMS L1 缓存
与旧图仍只能作诊断资产。尚未生成 training-only 多层图、逐观测预测或
retention--service curve，故正式 Stage 2 仍为 `0/18`。

## 17. 2026-09-12 远端边界与运行中图资产

node002 已完成 SimBench power L0 三分区边界资产，覆盖 1,942 个节点以及
21,082/3,514/10,540 个训练/验证/封存未来样本；完成记录明确没有启动建模或未来评估。
约 1.1 GB 原始缓存和材料化数组留在超算，本地不回收。

node001 的 PeMS L1 双模式 training-only 图作业仍在运行。首个
`deployment_all_train` 图已发布，大小 61,510,139 字节；第二个
`mechanism_w1_to_w2` 图尚未发布，作业整体不能登记为完成，也不得重复启动。正式
Stage 1-guided 排序、逐观测 decoder predictions 和 retention--service curve 仍未生成。

## 18. 2026-09-12 PeMS L1 新增可复用资产

PeMS L1 双模式多层图现已完成：部署图 61,510,139 字节，roll-forward 机制图
31,202,709 字节。部署图的紧凑谱引导目录包含 `guidance.npz`、完整排序、归一化
Laplacian 和最终 manifest；其训练期节点域带宽为 `K_op=145`。这些远端资产可直接供
后续重构消费，本地不回收大图。

新的 Stage 1-guided service package 已完整发布，含 157,251 字节 service manifest 与
397 字节 decoder binding。sample-LMMSE 逐观测 validation predictions 已覆盖 16 个部署
预算并完成最终 inventory，共 33 个远端文件；NPZ 均留在超算。旧 service 不完整目录、
graph-signal 的 75 字节失败日志及一次 0 字节修复代码上传均保留为审计资产，不能作为
科学结果或复用入口。graph-signal 修订运行、Transformer、共同重采样曲线与 future
confirmation 尚未完成，因此 PeMS L1 仍未升级为正式 Stage 2 结果。

## 19. 2026-09-13 正式验证资产增量

PeMS L1 新增一份预先发布的 validation 科学要求文件，固定服务指标、639 次配对时空
block bootstrap、288 时刻时间块和 46 个 freeway--direction 空间簇；发布时没有读取验证
目标、任何预测或封存未来期。graph-signal 正式目录现有 16/16 diagnostics、16/16
Laplacian/Tikhonov 逐观测预测，以及 6 个可辨识预算的严格图带限最小二乘预测；最终清单
完整且无缺失。大型预测数组继续留在超算。

SimBench power L0 的双模式多层图已完成，deployment 图约 659 MB、mechanism 图约
323 MB，均不回收本地。新的 deployment 谱引导给出 `K_op=81/1942`、完整节点排序和最大
特征对残差 `2.313279351303613e-15`。PeMS/SimBench 共同修复代码位于远端
`code_snapshots/stage2_formal_20260913_r2`，含 21 个源文件及最后发布的清单。

node007 的 GPU0 正在运行 PeMS true-none、seed 0 Transformer 粗网格分片，首个 `k=19`
三件套已发布；GPU1 正在运行 spectral-only、seed 0。GPU2--GPU3 被其他项目占用，本项目
没有挤占。共同 retention--service 重采样、最小充分检测器布设规模和冻结未来期确认仍未
完成，正式 Stage 2 仍为 `0/18`。

TAMU V10k 的 r3 子区间 `[1.05,1.053125]` 已在 node002 以 12 CPU 和 64 GiB 上限恢复，
300 秒首心跳已通过；尚无终态科学输出。静态多层谱主分析仍为 `17/18`，10 个旧父区间
仍为 `0/10` 完整认证，暂算谱能量不进入投稿证据。稳定 L5 与 train-only Stage 1-guided
资产另行计数，不能用静态 `17/18` 替代它们的完成状态。
