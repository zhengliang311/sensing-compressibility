# WebTRIS 固定基训练内迁移诊断

本次在首次 WebTRIS held 评分前固定与 EPA/EEA 相同的投影口径：沿用各折已接受的完整节点基、K 与拟合分析中心，不重新求谱、选择 K 或估计 held 均值。该协议受已观察的 EPA/EEA 诊断启发；WebTRIS 来源参与过其他分析，不称完全未触碰的外部确认。

训练内两折为 `train2w_hold2w`（t8398，N749/K73）和 `train4w_hold2w`（t8399，N746/K109）。K73/109 均来自已独立接受的实际原始图摘要，而非 held 值；worker 的显式 `--fixed-k` 必须同时匹配该固定值与原图摘要。两折各为一个自然任务，Scheduleurm 节点 node001–node006 实测资源池，1 CPU、4 GiB、零自动重试、关闭结果同步；本地准备与队列提交分开。

既有边界生产者实际写出 `held_training_model_input_centered_log1p.npy`、`held_training_observed.npy`、`held_training_timestamps_us.npy`。第一折 held 为 2024-01-15 00:00 至 01-28 23:45，第二折为 01-29 00:00 至 02-11 23:45，均 1,344 个连续 15 分钟点，严格位于六周训练期内。验证与未来时段不进入本次读取。

边界模型输入是原交通量取 log1p、用最后训练值或当时及更早 held 观测前向填补，再减本折训练观测 log1p 均值。评分只再减图任务已拟合并保存的 `analysis_center_model_input.npy`，计算 `||Y U_K||F² / ||Y||F²`，分母是全部 held 模型输入能量，而不是已供模式的能量。原单位为每 15 分钟车辆数，评分域为其 log1p 模型输入；原观测掩码仅报告覆盖率，不把填充值作为潜在原始真值。

新 worker 为 `scripts/revision/run_stage1b_webtris_fixed_basis_held_operational_20261018.py`，显式复用现存 EPA 纯投影函数，使用 WebTRIS schema、单位与文件名。新独占输出为 `data/stage1b_webtris_fixed_basis_held_operational_20261018_r1__<view>`。只消费本次所需的原图摘要、基、中心、节点轴及 held 模型输入/掩码/时间轴，不重新认证旧边界或旧图。后续只回收原退出记录与小型 `complete.json`。

这两个数值只诊断固定拟合表示对填补后运行输入的时间迁移；不构成完整 Stage1B 对照机制、检测器保留数量或重构服务结果，不添加临时随机控制、置信区间或新种子，也不按所得分数修改原 K 或中心。
