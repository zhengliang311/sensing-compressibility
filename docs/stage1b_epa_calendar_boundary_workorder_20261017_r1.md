# EPA California训练边界下一任务

2026-10-17。内部执行文件。目的是形成不依赖TAMU失败半片的真实空气质量Stage1B输入，不计算重构服务或部署数量。

## 已满足来源与固定设计

本轮唯一实际来源观察见`logs/sensing_parallel_prerequisites_observation_20261017_r1.disposition.json`：EPA未插值series为40,020,451B，其静态站点metadata为17,842B。完整路径已固定在新worker中；不再次做同一stat，不重下载原始ZIP或复用旧插值缓存。

新的日历设计在查看任何验证表现前明确：2018-01-01至2021-12-31训练（35,064小时），2022验证（8,760小时），2023–2024封存未来（17,544小时）。本任务只发布2018–2021训练输入及三个训练内roll-forward折：2018→2019、2018–2019→2020、2018–2020→2021。验证/未来只记录日历角色和半开索引，不生成其数值输出。

沿用现有EPA来源的50%完整率和最大720小时连续缺失要求，但每个训练折分别重估资格，不使用metadata旧全窗口completeness/max_gap。站点ID/坐标保留；单位必须为保留站点共同声明的浓度单位，不改变物理信号、不做log1p。观测值与原始mask共同保留。

中心和尺度只由相应拟合训练块真实观测值估计，人口标准差下限1e-6。缺失输入向前填补：拟合块的初始缺口使用该块训练观测均值；held-training块从最后训练值接续，此后只使用当前或更早held观测。初始训练均值是拟合预处理，不宣称在线逐时训练预测。填补值不作为真实评分标签；后续机制统计必须说明其缺失处理定义。

原pickle格式必须机械反序列化全时段对象；新worker仅对≤2021数组切片做数值操作，未对2022+数值统计、调参、评分或回传。结果如实记录这一事实，不宣称实现了OS级未来隔离。

## 实现与派发

- 纯核心：`scripts/revision/stage1b_epa_calendar_boundary_core_20261017.py`。
- CPU worker：`scripts/revision/run_stage1b_epa_calendar_boundary_20261017.py`，无`--write`只打印准备状态；实际命令加`--write`。
- 推荐新快照：`/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2/code_snapshots/stage1b_epa_calendar_boundary_20261017_r1`，两个文件原名放同目录。仅安装新源，旧目录不动。
- 命令：`env PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 /home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python -B <新快照>/run_stage1b_epa_calendar_boundary_20261017.py --write`。
- 通过Scheduleurm在node001–node006实测可用节点放置：1物理CPU、4,096MiB RAM、零GPU、零自动重试；预估时间15分钟。不得手动改为Slurm或登录机科学计算。
- worker要求真实Scheduleurm task/launch token、compute-node/UID1004/GID1008、原共享Python3.10.14/NumPy2.1.3；pandas需原位可导入以解码原DatetimeIndex。确缺pandas时先停，准备目标ABI离线依赖，不盲目重装环境。
- 原始payload打开之前，再要求实际MemAvailable至少4GiB、当前affinity至少一个逻辑CPU并记录小事实；不对这个1CPU预处理任务施加whole-node load拒绝规则。scheduler仍负责放置与余量，命令固定BLAS线程1。
- 新独占输出固定为`.../data/stage1b_epa_california_calendar_boundary_20261017_r1`。每个view的payload先写、manifest随后，`complete.json`最后发布；任何失败保留占用与部分文件，不能用另一名称回放。

当前只完成本地实现与6个新增合成测试（0.153s/Python0），另2个新增资源合同首次通过（0.000s/Python0，未重跑前6项），无远端执行或安装。测试覆盖日历闰年、held不改变资格/统计、向前填补的前缀不变性、三个逐折训练统计、拒绝验证日期、原pickle切片后才做数值转换及忽略旧全窗筛选统计；资源合同覆盖恰好4GiB/1CPU通过与不足时停止。

## 结果汇合与下一释放

这是一个来源解析/边界发布任务，不拆成站点片重复读40MBpickle。四个view由唯一worker维护，逐折站点集合可以不同，不能按列位置跨折拼接。回收仅小`complete.json`、四个manifest与退出日志；观测数组、mask和model输入留服务器。

原worker退出0与complete一致后，核对四view日历、节点身份/形状和训练角色，再独立接受边界。随后按系统×训练折派发训练图、节点谱与预设对照；图/谱接口需要根据真实新manifest绑定，不能把当前边界发布写成节点指导或Stage1B机制已经完成。EEA拥有476份未插值series与metadata，作为下一独立适配；WebTRIS仅当前三固定路径缺失，下一必要观察只列已知父目录`.../sensing-compressibility-webtris/data/webtris`的直属子目录，不重复现r1或无界搜索其他位置。

## 实际执行补记

两件新源独占安装15,656B，六节点原依赖就绪。首次提交因CPU声明缺失在创建任务前被CLI拒绝；确认无任务后，补正确CPU预处理声明的新入口唯一提交t6698，未重装或重放原准备。任务自动放置node005，原退出记录已确认0及任务身份，日志显示四个训练视图发布（81、97、94、88站）。

原退出/5个JSON元数据请求成功，随后SFTP连接中断，原件目录为空；本轮停止全部后续远端动作。原回收消费者消费退休，不重放；仅确认执行和元数据，不正式接受边界或释放下游图/谱。证据为`logs/stage1b_epa_t6698_boundary_readback_20261017_r1.metadata_result.json`及`.disposition.json`，保留日志为`logs/stage1b_epa_t6698_scheduler_small_log_observation_20261017_r1.json`。WebTRIS后续父目录观察已完成且为空；本地原件已找到，改为准备来源上传。

## 人工重新回收指示后的最新状态

人工明确要求重新回收后，新的r2固定范围经独立窄审和3项新增解码检查通过，使用一次GPU1/node005 SSH小字节读取，原5个JSON共13,855B已验证并独占写回**同一原目录**，未重跑任务或读取数组。预命令banner诊断的失败hop未观察，不据此判定GPU2故障。主代理及独立聚焦接受通过，现为`ACCEPTED_TRAINING_BOUNDARY_ONLY`，原任务/回收/接受均退休，不再观察、复制或重验。见`logs/stage1b_epa_t6698_training_boundary_acceptance_20261017_r2.json`。

下游真实缺项是EPA训练图接口与SciPy/scikit-learn/joblib依赖，不是重做边界。按四view各自物理ID构图，不能按列位置拼接。原空气质量层族可复用，但新L4必须保持连续小时序列：旧builder用linspace抽取不等间隔行后做Granger，不能解释成固定小时lag。MI抽样须另行明确；旧描述性结果保留。当前没有新图、谱或完整Stage1B接受，指导仍2/18。
