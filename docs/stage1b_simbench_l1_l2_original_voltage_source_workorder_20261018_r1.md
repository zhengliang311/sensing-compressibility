# SimBench L1/L2：原电压来源的最小后继

日期：2026-10-18。仅本地来源判读，无数组、NPY、pickle、远端或潮流执行。

## 已知与缺口

原执行记录明确报告L1/L2全年完成、`failed_powerflows=0`：L1为`1-MVLV-rural-all-0-sw`，L2为`1-MVLV-urban-all-0-sw`；名义时间轴均为2016年35,136个15分钟点。L1记录指向`logs/simbench_l1_full_cache_gpu2_20260630_111209.log`；L2记录指向原cache audit job18714，但没有给出该原小日志文件名。L1原日志与下述默认stats文件目前均未在本地观察到；不据此判断服务器文件缺失。

原producer `scripts/revision/simbench_power_cache.py`的原始电压是`run_powerflow_timeseries`中的`X`检查点。最终cache的`X_raw`已经过**全窗口资格筛列及双向插值**，不能仅凭其all-finite摘要当作填补前真值。`powerflow_done.npy`表示已处理；允许继续失败时，失败步也标为done，不是收敛/观测掩码。`powerflow_stats.json`仅有异常失败累计数，不保存独立逐时收敛向量。

无需因此重跑潮流：若原填补前电压还在，逐cell的finite掩码即可表示可用原合成电压，失败或未供电位置保持缺失；输入填补不成为评分真值。原stats的0必须绑定对应已完成run；也不把0误解为每个bus-cell必然有限。

## 精确路径与来源绑定

producer根下为`data/simbench/checkpoints/<scale_id>/<tag>/`，其中`tag=safe_checkpoint_tag(code + '_T' + (max_steps or 'full'))`。**实际tag尚未由原CLI输出/小记录闭合**；即使最终T=35136，也不能排除显式`--max-steps35136`，故下表只是默认无截断命令的精确候选，不冒称已观察路径。

| 尺度 | 默认相对目录 | 文件基名 |
|---|---|---|
| L1 | `data/simbench/checkpoints/simbench_power_L1/1-MVLV-rural-all-0-sw_Tfull/` | `simbench_power_L1_1-MVLV-rural-all-0-sw_Tfull_powerflow` |
| L2 | `data/simbench/checkpoints/simbench_power_L2/1-MVLV-urban-all-0-sw_Tfull/` | `simbench_power_L2_1-MVLV-urban-all-0-sw_Tfull_powerflow` |

各基名的`_X.npy`是填补前电压，`_stats.json`是必要小quality记录。真实目录以原producer启动输出中的tag为准，不扫描归档寻找替代者。源码上传器的默认GPU2根为`/home/erzhu419/sensing-compressibility-webtris`；这是源码默认而非本轮确认挂载，不能自动改拼到正式HPC根。

原bus轴来自同一次原`simbench.get_simbench_net(code)`的`list(map(int, net.bus.index))`。producer**没有另写未筛选bus轴或dates小文件**；最终cache的coords只含全窗口筛列后的轴，不能假定原N等于5479/10458，或拿筛后轴直接配原检查点。dates由producer的`pd.date_range('2016-01-01', periods=n_steps, freq='15min')`生成；这是名义日历来源，不编造`dates.npy`路径。下一绑定须明确原模型/版本对应的静态bus轴来源，不需要重新运行AC潮流。

## 下一必要小观察，不新造框架

1. 从已明确的L1原log仅取有界开头/结尾，绑定实际code、tag、全年完成；L2先取得其原启动/审计小记录的**实际路径**，不猜日志名或做任意目录搜索。
2. 对已绑定run只读两件`*_powerflow_stats.json`（各≤64KiB）。对其精确`*_powerflow_X.npy`仅取NPY header的shape/dtype和文件存在/字节数，不读payload、不新hash。若默认候选不在，停止并回到原CLI记录，不换tag试探。
3. 静态原bus顺序、实际原始N与35,136行闭合后，再准备计算节点的新训练边界消费者：一次消费原电压、生成finite原观测掩码、每view独立资格/中心和因果填补。当前不拟合图、不继承旧相关/MI/Granger层、不重算L0。

若填补前检查点或原bus轴无法定位，且没有填补前质量依据，正式truth前序保持未完成；不能从已插值cache倒造有效掩码，也不自动重跑全年潮流。

依据：`simbench_power_cache.py`的原检查点/finite_filter/build_cache定义；`docs/simbench_power_execution_log.md`的L1/L2完成条目；当前registry仅提供筛后cache坐标，未提供上述新前序接受。
