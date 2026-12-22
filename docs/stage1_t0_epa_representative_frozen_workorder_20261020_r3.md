# EPA81：有限耦合对应的代表例

本工作单固定首次代表例的估计对象与计算范围；不是新的科学接受或投稿文字。原提案文件保留。入口定义见[冻结配置](../configs/stage1_t0_epa_representative_frozen_20261020_r3.json)。

## 数学对象与原输入

只消费已接受 `t7161/full_training`：81个原字符串站点、2018–2021年35064个训练小时、原五主层和48个真实训练月切片。各层沿原对称规范化，L5沿原 stable mean-times-persistence；五个唯一分量权重均为1/5。节点参照为原保存算子、基、K=69与训练模态能量，不重新构图、求节点基或重选K。

原输入为 `train_model_input_z.npy` 减保存的 `analysis_center_z.npy`，不再标准化。`train_timestamps_us.npy`、原物理ID和图/边界小清单用于来源、日历与轴连接，不读held、validation或future。边界view manifest不含任务ID；原边界任务t6698由其根complete记录绑定，不能给view manifest杜撰字段。

对每个冻结耦合值0、0.001、1、100，构造

\[
 A_\omega=\operatorname{diag}(L_1,\ldots,L_L)+\omega(L_{\rm path}\otimes I),\qquad
 J_L=(\mathbf1_L\otimes I)/\sqrt L.
\]

不二次规范化supra算子。层算子只需对称半正定，不要求归一化关系层逐行和为零。精确压缩恒等式是 \(J_L^TA_\omega J_L=\bar L\)，不是谱投影可交换的断言。

每个omega自然片只计算一次 \(C=X_c^TX_c\)。令 \(B_r=J_L^TU_r\)，则 \(H_r=B_rB_r^T\)，能量为 \(\operatorname{tr}(H_rC)/\operatorname{tr}C\)。不构造重复的全时间supra信号，也不用截断模态能量和充当分母。\(H_r\) 是半正定收缩核，一般不是正交投影；\(1-\operatorname{tr}(H_r)/r\) 衡量所比supra子空间的非同步份额。

## 秩、角度与界

主秩始终为69，包括十层复制条件。只有69是完整supra谱块端点时，才报告该主秩为identified；否则保留not_identified，并分别报告相邻完整块端点。端点核的能量因投影嵌套而给出区间，端点principal angles不是单调上下界。

次秩为完整supra谱上首次达到95%完整输入能量的完整块端点，和主秩并列，不选择较有利者。完整谱块沿原相对间隙1e-8及原谱扰动余量规则确定，沿既有残差/Gram常数保留数值失败。

比较固定 \(Q=J_LP_{69}J_L^T\)。当r=69，\(\|P_r-Q\|_2=\sin\theta_{\max}\)，\(\|P_r-Q\|_F/\sqrt{2\cdot69}\) 是RMS正弦，不是角度的RMS。另报所有已匹配角度的max与RMS。

当r不等于69，常规principal angles仅有min(r,69)个，必须同时报告unmatched_rank=abs(r−69)；此时supra投影算子范数差恒为1。Frobenius量仍按原提案除以sqrt(2×69)，明确称equal-K-reference-normalized norm，允许大于1，不解释为通用[0,1]距离。不得通过重新正交化range(H)丢掉核的收缩信息。

对同一C有确定性界

\[
 |E_{\rm sup}-E_{\rm node}|\leq\|H_r-P_{69}\|_2
 \leq\|P_r-Q\|_2.
\]

报告层异质性、实际节点/supra间隙和 \(\omega\lambda_2(L_{\rm path})\)。omega0是弱极限锚点，不把零耦合分母代入有限正耦合界。观测到的角度不是研究方案中尚待证明的统一有限耦合定理，也不要求其随omega单调。

## 置换与复制

全部120个层次序保持path5位置不变，回答order–topology sensitivity，不是120个独立试验。反转path的60对严格共轭，每omega只解60个按索引字典序选出的代表；另60个明确链接其代表，不重复求谱或复制为独立结果。仅omega-index3再做一次同步cyclic重标记：层与耦合一起变换，核对算子共轭，不额外求谱。这是代数/实现一致性，不是经验假设获得支持。

全层复制固定为原列表叠两次，即[0,1,2,3,4,0,1,2,3,4]，使用uniform J10与path10。算术均值不变，但中间新增原末层到首层的连接，且耦合谱隙从2−2cos(pi/5)变为2−2cos(pi/10)；它不是“保持同一耦合”的实验，不事后改成adjacent twins或补较有利的耦合。

仅omega-index0附五个单层复制的节点权重拆分恒等式：原1/5份额拆为1/10+1/10，其余份额不动，节点算子不变，不重新求节点基。不给uniform J6的supra对应结论。恒等式、共轭和权重拆分只证明定义与实现一致，不计独立科学复制。

## 执行范围与输出

四个自然片对应omega-index0–3；每片60个path反转轨道代表加一个全复制条件，共61次新supra稠密分解，合计244次，维数405/810。每片一次C，四片共四次，不另建共享预作业。候选资源各2CPU/4GiB、BLAS2、7200秒、零自动重试、无结果目录同步。当前仅本地准备，没有安装或提交。

每片新目录 `data/stage1_t0_epa_representative_20261020_r3__omega<index>`；完整代表details.json不超过1MiB且留计算节点，complete.json不超过64KiB，仅含覆盖、范围、最坏情况和限定解释。派生反转次序引用代表，不重复存放数值数组。数值失败和not_identified保留，不挑best order、不做独立p值或传感器数量/服务结论，不提高全局阶段计数。

## 另待冻结的有效破坏控制

下列定义均为 **NOT_FROZEN_NOT_DISPATCHED**，不进入本worker：

- null layer：若零算子或零权重使既定节点对象不变，它仅属于T0 sanity，不是有破坏力的机制对照。真正null须先明确消除哪类关系信息，同时保留哪些权重、尺度、物理轴和缺测条件，不能用代数恒等式冒充零模型证据。
- rewiring：须明确保留无权degree/support还是加权strength，及对称化、权重和要破坏的结构。近稠密支持上的二元换边可能几乎不改对象，不能据无变化声称机制稳健；本轮不指定替代算法或新种子。
- time/phase：须实际破坏节点同步或时滞关系，同时明确自身时序结构、原观测mask、真实日历和分区边界的保留方式。仅重排月份不会改变mean×persistence，不是有效时间破坏。具体移位/相位对象与缺测处理尚未确定，不读取新结果后挑方案，也不添加种子。

来源：[研究方案§5.1](sensing_compressibility_research_plan_20260828.md#51-多层算子到节点算子的有限耦合对应)、原EPA构造器和既有single/dropout纯数学接口。旧科学接受与回收范围均不重开。
