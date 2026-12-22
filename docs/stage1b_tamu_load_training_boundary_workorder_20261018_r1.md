# TAMU load 训练边界：当前下一步

本轮由 root 在首次新 load 数值前固定 2016 年 6/3/3 月划分：Jan–Jun 训练 4,368 小时；Jul–Sep validation、Oct–Dec future 各 2,208 小时。训练内两折为 Jan–Feb（1,440 小时）拟合→Mar–Apr（1,464 小时），以及 Jan–Apr（2,904 小时）拟合→May–Jun（1,464 小时）。保留来源本地日历标签，不命名为 UTC。

新输出正式根为 `/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2`。仅在此根及原 Stage1 根 `/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007` 检查以下三个原生产代码明确消费的相对路径，存在性尚未观察：

- `data/tamu/Time Series/ACTIVISg2000_load_time_series_MW.csv`
- `data/tamu/bus.csv`
- `data/tamu/branch.csv`

先只执行新 `scripts/revision/observe_stage1b_tamu_load_source_metadata_20261018.py` 的 `REMOTE_SOURCE`。root 使用既有 pinned Session 的一次 `session.login(transport.python_command(REMOTE_SOURCE), timeout=35)`，先保留 Result，再解析；返回上限 16 KiB，任何失败停止后续远端动作。此请求在两个明确根各 stat 三个精确路径；仅对优先正式根、否则原 Stage1 根实际可读的 MW CSV，读取双 header、原贡献项 BUS_I/LOAD_I/单位结构及首个 Date/Time 标签。不读 bus/branch 表体，不返回负荷值，不扫描全年时间轴，不搜索其他目录。CSV 首行其余字符串会被机械分词，但不数值解析。若仅旧根有原 CSV，可显式只读复用该绝对来源，输出仍在新正式根，不搬运旧输入；两根 CSV 均不存在或不可读则停止安装与科学派发，由 root 另定唯一非覆盖上传范围。静态 bus/branch 缺失另列为后续物理图前序，不以未经观察的可见性放行。

来源观察通过后，新 compute-node worker 才流式解析训练日期内的 MW 贡献项。每个母线小时须全部应有贡献项有限，才将和标为原始有效母线观测；任一缺失/解析失败/非有限贡献使该小时母线值缺失，不能以零或部分和替代。保存贡献项有效掩码、母线完整观测掩码、贡献项 BUS_I/LOAD_I 和原零值事实；非零活动资格只在本折拟合期按“完整有效且和非零的小时数/拟合总小时数 ≥70%”计算，有效覆盖另报，不沿用旧全年 1,125 母线结论。中心仅取拟合有效母线观测，训练初始缺口用该均值、之后前向填补；训练内 held 只用最后训练值及当时或更早 held 观测。非有限、负值及最终候选数目前均未知，首次训练质量摘要须如实记录，不先填零或推定值。

模型输入沿原 load producer 的 MW 中心化定义，不套用空气 z 或交通 log1p：拟合均值仅由本折完整有效母线观测计算，填补后的 MW 减该均值，单位仍为 MW 差值，不除标准差。held 从最后训练填补 MW 开始因果延续，再减同一个拟合均值；不读 validation/future 数值决定中心、尺度或母线集合。零 MW 是有效值，非零活动资格与完整贡献项有效掩码分开。

后续新独占边界命名空间拟为 `data/stage1b_tamu_load_calendar_boundary_20261018_r1`，三 view 为 `full_training`、`train_janfeb_hold_marapr`、`train_janapr_hold_mayjun`。只发布训练/训练内 held 数组与小型质量 manifest；外部时段仅保留角色与索引，数值不解析，不沿用旧全年中心或图。图、真实日历月 L5 与完整谱另按自然 view 并行。来源可见性、确切 header 及实际缺失质量未闭合前，本单不是科学派发授权。

V2k 仍只等待原生成质量/逐时收敛掩码依据，不读取或重算旧电压数组，也不推进 Stage2。

## 本轮实际接入

两个旧根的六项精确观察均缺源；随后 root 已唯一将本地三原件 107,115,910 字节写入新 `data/stage1b_tamu_load_raw_20261018_r1` 并首复制核对，未搬动旧路径。新副本实际双 header 均 1,356 列，1,350 个 MW 贡献项、1,125 个 BUS_I、180 个多贡献母线、每母线最多 5 项、无重复贡献键；Date/Time 在 0/1 列，首标签为 2016-01-01 00:00。这些值已绑定新 adapter，不把候选 1,125 当作各折资格后的数量。

新源码为 `stage1b_tamu_load_training_boundary_adapter_20261018.py` 与 `run_stage1b_tamu_load_training_boundary_20261018.py`，worker 接口仅 `--write`。单个 1 CPU/4 GiB Scheduleurm 任务一次解析来源并生成三 view；复用现存 EPA `forward_fill` 纯函数，不重装环境。只在前 4,368 行数值解析贡献项，全年 8,784 行核对日期/宽度，外部其余字符串仅机械分词。保留有限负 MW 并如实报告，不静默删除；发布 `source_scope.json`、三份 view manifest 及末尾 `complete.json`，共五件小 JSON，数组留服务器。三个新纯处理测试与两个新源的首次 Python3.10 语法检查已通过；本地未运行真实来源、安装或提交。
