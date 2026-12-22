# 失败半片的一次区间参考计算

日期：2026-10-17。承接人工在标量诊断完成后再次要求“下一步”。目的为完成针对本失败区间的参考计算准备、必要的小型接口试验及审阅后的单次派发；不是重放 t4124 或放宽残差要求。

## 要解决的判断

t6241 已查明 t4124 的 114 对中有 13 对残差超过 `1e-7`，但未见残差邻域触及端点或相邻邻域重叠。现在要判断：原问题中的残差及基正交性如何影响区间谱投影和能量，而不是继续盲目二分。

原 `EPS.computeError(...RELATIVE)` 已计算原问题事后残差。本次增加的是独立稀疏矩阵复算和完整向量诊断，不能声称旧程序没有检查真实残差，也不把未经验证的 `setTrueResidual` 当作修复。

## 不变的范围

固定 TAMU N10000、L1+L2+L3+L4、omega=10、原对称算子与 Parseval 定义、区间 `[0.95625,0.9625]`、求解容差 `1e-9`、最大相对残差要求 `1e-7`、边界排除 `1e-8`。不读取或重算已接受半片；不接受旧失败模态，不修改原输出、源码或主文。

先通过 Scheduleurm 运行极小已知对角矩阵试验，确认现有 PETSc 3.14.0/SLEPc 3.14.2、Python 3.10.14/NumPy 2.1.3 下端点 inertia 提取及独立残差诊断可运行。此试验不证明 `setTrueResidual` 向内部 spectrum-slicing EPS 的传播；长任务不依赖该选项。

## 一次昂贵求解，随后就地诊断

1. 使用原 Krylov–Schur spectrum slicing / shift-and-invert / Cholesky 求解一次，在释放 EPS 前提取 shifts/inertias；原矩阵与向量留在计算节点内存。
2. 独立计算 `A U-U Lambda`、每对归一化残差及 Gram 正交性缺陷。
3. 对完整 U 做 thin QR，再对小矩阵 `Q.T A Q` 作 Rayleigh–Ritz；报告修正前后残差及区间模态能量。它只改变同一 span 内的基，不是独立子空间重复，也不能用“两个 span 相同”证明准确。
4. 若端点 inertia 差等于完整向量列数，且 Ritz 值严格位于区间、基满秩，则以到两端点的距离作为外部谱分离的保守下界，形成数值后验投影/能量误差估计；记录其关于非奇异端点分解及浮点运算的条件，不冒称区间算术证明。

对 Ritz 向量 V，记 `rho_i=||A v_i-theta_i v_i||`、`delta_i=min(theta_i-a,b-theta_i)`、`alpha=||V.T V-I||_2`。当以上条件及 `alpha<1` 成立，采用

`beta=min(1, sqrt(sum((rho_i/delta_i)^2))/sqrt(1-alpha))`，

以及能量半宽 `gamma=beta+alpha`，报告归一化区间能量范围 `[max(0,Ehat-gamma),min(1,Ehat+gamma)]`。若条件不足，误差估计明确不可用；不以相邻计算特征值间距冒充真实外部谱隙。

不另造统一投影误差阈值。将来判断能量是否达到 95% 时，须使用完整累计谱及对应误差范围；本半片不能单独认证全局维数或传感器数量。修正后真实残差若仍超过 `1e-7`，保留新失败，不自动增加迭代、切片或重试。

## 派发与输出

参考计算使用新的 solver/worker/绑定、固定前缀 `t4124_reference_20261017_r1` 和新的 run。输出仅进入 `.scheduleurm_runs/stage1_v10k_reference/`，新 claim 仅进入 `.scheduleurm_claims/stage1_v10k_reference/`；不写正式 canonical 目录。绑定依据为 t4124 数值失败及 t6241 诊断，不借用 t4123 的求解前失败证明。

继续通过 Scheduleurm 在 node001–node006 实测就绪池分派。保留 12 个物理核/24 SMT、64 GiB 地址空间、至少 96 GiB 实测可用内存、每节点一项 V10k/六槽、300 秒心跳、82,800 秒 watchdog、零自动重试。冻结科学依赖核验在实时选核之前；worker 在实际启动前再次检查资源及新参考坐标。不重装现成环境，不下载软件档案。

特征向量只用于服务器内存中的诊断；修正前后的小型标量数组独占保存在新 reference 目录，以免有用结果被释放后必须再次昂贵求解。本地只回收小型 JSON、必要日志和退出记录，不拉取 NPZ 或大向量。参考计算完成不等于正式 child 接受，更不释放父区间、全谱能量或 seq18；这些须后续按实际完整证据另行判断。

## 当前状态

本文件先冻结设计。小型接口试验、源码窄审、实际派发与科学结果分别记录；未完成前不填入成功或接受状态。没有新自动监控任务。

## 执行补记：小试验发现新实现接口不兼容，长计算未提交

新 helper/solver/worker/controller 的数学与执行窄审通过；20 个新数值用例和 6 个新控制用例按新增差异检查通过。实际一次准备经 pinned GPU2 完成：四件新资产共52,194B独占安装，六节点准备均通过，未重装原环境。唯一小型试验 t6373（1CPU/1024MiB/六节点池/零自动重试）被派至node004。

该试验未通过，原 Scheduleurm 退出码15、token匹配。完整1,620B日志显示PETSc signal11位于spectrum-slicing EPS清理路径，没有首个setup事件，也没有TAMU求解或项目科学数据读取。后续一次不构造EPS的只读能力查询成功，确认原Python3.10.14/NumPy2.1.3/PETSc3.14.0/SLEPc3.14.2绑定**没有** `EPS.getKrylovSchurInertias`。这明确阻断r1新实现，不代表原数值环境整体损坏；r1把接口检查放在配置EPS之后，清理崩溃又遮蔽了干净的Python错误报告。

再次只读查询受支持计数接口的说明/源码时，在实际源码读取前遇到CXXABI导入错误，remote return1。该独立查询未先导入NumPy，与已成功的能力查询及solver顺序不同；导入顺序的因果尚未验证。此后停止本轮全部远端操作，不重连、不重放、不重装、不换节点试跑。

原r1 snapshot及t6373保留/消费，不执行 `submit-reference`。下一工作是通过新只读范围确认旧版实际支持的区间计数语义，再准备不同身份的修正版和小试验；不能捏造两个端点inertia，不能把收敛对数自动冒充已独立确认的真实计数。长参考计算仍未尝试，t4124、父区间/全能量/seq18、17/18、0/18和稿件状态不变。

证据：`logs/stage1_t6373_original_small_failure_capture_20261017_r1.json`、`logs/stage1_reference_binding_capability_capture_20261017_r1.json`、`logs/stage1_reference_current_access_disposition_20261017_r1.json`。

## 后续新只读语义核对

新的NumPy-first查询成功读取实际SLEPc3.14.2说明和源码，未构造EPS或读取项目数组。`getKrylovSchurSubcommInfo()`返回`(k,n,Vec)`，向量需销毁；setup后`n=sr->numEigs`，实际`ks-slice.c`赋值为`dir*(inertia1-inertia0)`，即区间特征值计数。该接口不提供两个绝对端点inertia；solve结束也把`eps->nconv`赋为同一`sr->numEigs`，不能把结束收敛数当作独立完整性见证。

可据此准备不同身份的r2小试验：单partition，在setup后、solve前保留实际inertia-derived区间计数，再与输出及独立残差比较。不捏造端点数或修改既有r1/t6373；当前仅确认接口语义，新的小试验与长参考均未执行。原源码观察见`logs/sensing_parallel_prerequisites_observation_20261017_r1.supported_count_semantics_result.json`及`logs/sensing_dependency_location_observation_20261017_r2.count_assignments_result.json`，两范围现退休。

## 当前接口修正与长参考释放条件

上段是历史准备状态。实际t7135证实旧绑定在getter内部同时请求BV Vec，求解前不可用；原退出1及身份已确认，不是TAMU科学失败。新t7156仅将getter改在solve后、提取向量前，已知对角谱12模态与独立重算残差通过。后续长参考不能执行历史r1的不存在API，也不能声称solve前独立取得计数；应以已核对源码保留字段语义下的**求解后条件性区间计数**表述，明确与nconv同源。

该软件小试验不自动授权长计算。新的长参考源/目标/原失败绑定尚须按当前支持接口完成必要接入，仍检查完整基满秩/正交性、独立真实残差、区间Ritz值和非奇异端点分解条件；不足时不提供误差界或科学接受。条件二分中点0.959375及两失败子片候选保留，尚未派发；不因机器空闲或计数小试验通过就重复昂贵求解。

## 2026-10-18 实际收口

上述未执行状态由实际日志覆盖：t7280启动前资源拒绝，后续t7322完成参考求解和诊断但真实残差仍13/114超标，QR/Ritz未降低3.426e-7最大值。此次参考目的已得到数值判断，结果不接受；不再重复同一参考。下一建议转为原失败半片的中点先行二分准备，尚未实际派发。完整新证据与条件性界限制见`logs/stage1_t7322_terminal_reference_disposition_20261018_r1.json`及最新Stage1执行日志，原数值要求不变。
