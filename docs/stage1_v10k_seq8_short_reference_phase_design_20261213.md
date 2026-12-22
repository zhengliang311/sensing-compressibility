# V10k：小参考怎样区分移位准备、惯性提取和迭代耗时

目标是判断长叶未返回时能把时间归到哪一类操作。一个已知 32 个特征值的短问题可以验证测量方法，不能预测原大矩阵的耗时。保留[原解析问题与精度](../configs/stage1_v10k_seq8_short_reference_design_20261116_r1.json)。

## 可识别性结论

现有程序在 setup 和 solve 两端能取累计事件计数、包含子调用的时间和独立墙钟。但一个“移位后取惯性”总时长同时可能包含移位、分解和提取；即使知道每种事件的总时间，也不能判断哪一次分解对应哪次移位。现有证据不足以执行具有所需解释力的小参考。

最小新增信息是**同一进程中有先后关系的调用起止记录**。优先在原有运行环境确认是否已有可用的逐调用记录。若仅能得到累计量，则另行审议独立副本的局部计时改动；原环境不变。以下为观测设计，未构建或执行。

## 应观察的位置

依据[当前源码位置](../logs/stage1_v10k_seq8_phase_call_sites_20261213_r1.main.json)和[独立解读](../logs/stage1_v10k_seq8_phase_call_sites_20261213_r1.independent.json)：

| 需要区分的量 | 实际记录位置与判别 |
|---|---|
| 初次准备和后续移位 | 区分 ks-slice.c:519 的 STSetUp、设置端点时的调用（522、539、570）与迭代提取移位（947、954）。在同一移位内分别记录 STSetShift、PCFactorGetMatrix、MatGetInertia（384、387、388）。仅最后一项计为惯性提取。 |
| 分解 | 先观察实际使用的后端，再分辨 sinvert.c:125、159 的 KSPSetUp 与实际触发的合并、符号或数值分解。未发生的分支不填估计；未被观测覆盖的分支记未知。 |
| 算子应用与外迭代 | 按切片层次、移位序号及内层迭代编号标记 BVMatLanczos 和 DSSolve。在算子内核对实际的 STMatSolve 和 MatSolve 调用。单列特征对存储时的 STApply（1325），不计入迭代应用。 |

两份源码的观察结果有截断，位置只指导测量，不证明调用链。每次调用在可能阻塞前写出单调时钟、调用编号、直接上级及上下文，返回时记录同一编号和时钟。测试中断时，最后一个完整记录应能确定未返回的最深可见调用。没有同一时钟下的后续观测时，只有“未返回”这一事实，没有可量化的持续时间。

## 哪部分计时已经可验证

[单进程分相计时](../scripts/revision/stage1_v10k_seq8_reference_nested_time_20261213_r1.py)在[四个合成例](../logs/stage1_v10k_seq8_reference_nested_time_20261213_r1_tests.json)中能区分同一位置调用的成功返回和非零返回。只有相位墙钟、三个记录来源的计数及调用嵌套均一致，才分别报告成功的独占时间；失败的独占部分与记录范围外时间仍归为未解释。记录中断时只保留最后可确认的调用栈。[独立检查](../logs/stage1_v10k_seq8_reference_nested_time_20261213_r1_independent_review.json)支持此归属规则。下一步要验证实际记录如何按相位传递、如何取得独立计数和识别所用后端，再评估可否实施小参考。尚无真实耗时。

[分相读取](../scripts/revision/stage1_v10k_seq8_reference_phase_stream_20261213_r1.py)已能把同一有序记录流中的阶段标记与内部调用对应起来。[四项合成验证](../logs/stage1_v10k_seq8_reference_phase_stream_20261213_r1_tests.json)和[独立核对](../logs/stage1_v10k_seq8_reference_phase_stream_20261213_r1_independent_review.json)表明，相同位置在不同阶段的调用可分开；缺少独立写入计数时只保留可证实的墙钟信息，中断时仍能报告最后可确认的调用栈。下一步须在独立小参考环境中落实三个来源各自的尝试及失败累计数，验证相邻阶段计数连续、实际后端可识别、记录可按原顺序读出。这些合成结果没有测量求解器耗时。

[父子进程的管道试验](../logs/stage1_v10k_seq8_reference_phase_pipe_20261213_r1_tests.json)进一步核对了交付顺序：子进程先写内层调用的入口，收到父进程读到该条记录的回应后才异常退出。父端在文件结束处保留两层尚未返回的调用，未把中断折算成求解用时。正常返回和缺一个来源的计数快照也分别核过。三项均属本地 Python 合成试验，见[独立复核](../logs/stage1_v10k_seq8_reference_phase_pipe_20261213_r1_independent_review.json)。原生数值库能否在长调用前交付同样的记录，仍待实证。

**原生回调的静态证据。** [只读查询](../scripts/revision/observe_stage1_v10k_seq8_native_trace_sites_once_20261213_r1.py)经[合成检查](../logs/stage1_v10k_seq8_native_trace_sites_20261213_r1_tests.json)和[独立审阅](../logs/stage1_v10k_seq8_native_trace_sites_20261213_r1_independent_review.json)后，首次定位到[原生记录语句](../logs/stage1_v10k_seq8_native_trace_sites_20261213_r1.observed.json)。plog.c:225–226 指定一对开始和结束回调，263、299、334 分别为默认、完整和跟踪模式的设置位置。不能把切到跟踪模式后的默认计数当成独立旁证。utils/eventlog.c:871–878、909–912 包含起止标记、相对时间及刷新操作。指定的 utils/logtrace.c 不存在。见[本次判读](../logs/stage1_v10k_seq8_native_trace_sites_20261213_r1.main.json)与[独立判读](../logs/stage1_v10k_seq8_native_trace_sites_20261213_r1.independent.json)。

**判别实验。** 在原环境用两个名称不同的空事件，先进入外层，再进入内层。让子进程停在内层，父进程必须先读到两条起始记录才允许返回，再检查两条结束记录的逆序。若只能在退出后读到，不能用来定位未返回调用。通过只支持这种记录方式在已测事件上及时可读；显示时间精度、实际惯性事件及后端、调用覆盖和开销另行判断。更改原生代码须另定独立副本范围。

[双事件软件实验](../scripts/revision/stage1_v10k_seq8_native_trace_delivery_20261213_r1.py)与[原一次性观察入口](../scripts/revision/observe_stage1_v10k_seq8_native_trace_delivery_once_20261213_r1.py)分别通过[四项合成子进程测试](../logs/stage1_v10k_seq8_native_trace_delivery_20261213_r1_tests.json)、[四项入口测试](../logs/stage1_v10k_seq8_native_trace_delivery_20261213_r1_controller_tests.json)及[工作端](../logs/stage1_v10k_seq8_native_trace_delivery_20261213_r1_independent_review.json)和[入口](../logs/stage1_v10k_seq8_native_trace_delivery_20261213_r1_controller_independent_review.json)独立审阅。

**12 月 13 日 20:51，事件建立前中止。** node003 [原返回](../logs/stage1_v10k_seq8_native_trace_delivery_20261213_r1.result.json)显示运行时仅扩展路径字段不符：将原导入路径中的 `slepc314-current` 直接与解析后的 `slepc314-18896` 比较。后者与此前 node002 观察到的解析路径相符。没有进入两层事件，尚不能判断原生跟踪记录能否实时送达；也没有建立矩阵或运行求解器。[主审](../logs/stage1_v10k_seq8_native_trace_delivery_20261213_r1.main.json)与[独审](../logs/stage1_v10k_seq8_native_trace_delivery_20261213_r1.independent.json)均保留原异常，旧入口已用。

[新路径核对](../scripts/revision/observe_stage1_v10k_seq8_native_trace_binding_pair_once_20261213_r1.py)沿用原环境及空事件协议，要求导入路径与原记录一致，且预期路径和实际扩展路径严格解析到同一已观察目标。路径相符不等同于文件内容相同。[三项新合成测试](../logs/stage1_v10k_seq8_native_trace_binding_pair_20261213_r1_tests.json)与[独立审阅](../logs/stage1_v10k_seq8_native_trace_binding_pair_20261213_r1_independent_review.json)通过，尚未执行新观察。

**12 月 13 日 22:00，双路径观察未到达节点。** 新入口已留[单次意图](../logs/stage1_v10k_seq8_native_trace_binding_pair_20261213_r1.intent.json)，建立 HPC 连接、等待公钥认证回应时传输关闭或遇到 EOF。没有 node003 命令返回、事件或数值结果，不能由此认定公钥被拒绝。见[主判](../logs/stage1_v10k_seq8_native_trace_binding_pair_20261213_r1.main.json)与[独审](../logs/stage1_v10k_seq8_native_trace_binding_pair_20261213_r1.independent.json)。双路径与更早的观察均不重放；实时送达、独立计数和中断前记录仍待验证。

## 验证后如何决定

1. 先用已知嵌套的短调用验证归属，再在相同问题、设置和后端下比较记录开关两种状态的墙钟、峰值内存、迭代数和全部特征对。在独立软件验证中检查中断后的记录是否可读；不主动中断科学计算。
2. 所有成功返回的调用以返回减进入计时；仅从父调用中扣除已证明属于它的**直接子调用时间区间的并集**。例如 20 ms 的移位含 16 ms 的准备，准备内含 12 ms 的数值分解，则三层独占部分为 4、4、12 ms，而非 20+16+12。未配对、记录缺失、无法证实嵌套的时段保留未归因。计时不能判定时不以迭代次数代替。
3. 两种状态均须独立满足正收敛、第 65–96 模态各一次、谱差 ≤10⁻⁸、边界距离 >10⁻⁸、逐对相对残差 ≤10⁻⁷，求解容差维持 10⁻⁹。计时改变数值分支或过程时，分别报告，不把两次差额简单解释为记录开销。
4. 若能分离准备与提取，再决定是否值得比较移位策略；若主要可见成本来自反复应用，再研究应用次数与收敛；若仍有未归因的长调用，优先补该处测量。以上只决定下一项方法评审，不能放行原失败叶、上片或全谱合并。
