本轮 P0、P1 修复已完成，四个数据集全部重新运行，**40 项测试全部通过，完整运行耗时 207.1797423 秒，退出码 0。**

## 一、验证结果

| 验证项目 | 结果 |
|---|---:|
| 数据物理隔离及 SHA-256 校验 | 12/12 通过 |
| pytest | 40/40 通过 |
| 完整运行耗时 | 207.18 秒 |
| CSV 与 JSON 一致性 | 6,088 行全部通过 |
| Q3 预测曲线复算 | 288/288 通过 |
| Q5 故障比较复核 | 396/396 通过 |
| 报告链接 | 7/7 有效 |

所有修改均在白名单内。原始结果已归档保留，未启动远程任务，未评估锁定测试集。

## 二、更新后的科学结果

### Q1–Q2：自适应权重取得明显改善

| 数据集 | 原始 K | 标准化 K | 自适应 K | 等权保留率 | 自适应保留率 |
|---|---:|---:|---:|---:|---:|
| M25 | 129 | 52 | 34 | 92.87% | **93.91%** |
| TAMU | 982 | 154 | 119 | 96.23% | **97.02%** |
| EPA | 489 | 527 | 523 | 93.36% | **93.59%** |
| PeMS | 131 | 84 | 80 | 93.16% | **93.20%** |

自适应权重相对等权的胜率从原来的 1/4 提升至 **4/4**，相对最佳单层为 3 胜 1 平。M25 最终选择了单独的稳定性层。

### Q3：独立校准后，图先验优势消失

以下为 P2 布点下固定哨兵节点的预测曲线 RMSE，越低越好。

| 数据集 | 图先验 | 独立校准 LW | 朴素基线 | 训练期最优融合 |
|---|---:|---:|---:|---|
| M25 | 11.654 | 11.654 | 237.48 | LW |
| TAMU | 0.4283 | 0.4283 | 8.6695 | LW |
| EPA | 0.4440 | **0.2085** | 3.1645 | 精度融合 0.40 |
| PeMS | 6.3441 | **4.9769** | 90.517 | 协方差融合 0.15 |

**这是本轮最重要的负面发现。** 图先验与独立校准 LW 相比为 0 胜、2 平、2 负。图结构对训练期重构协方差选择有帮助，但尚无证据支持其具有额外的预测优势。

### Q4：布点有效，时空解码收益仍有局限

- P2 在 **30/35** 个预算上优于随机布点，在 **34/35** 个预算上优于物理度数布点。
- D3 优于 D1 的次数从 4/29 提升到 **8/29**，其中 M25 为 6/11，PeMS 为 2/6，TAMU 和 EPA 均为 0/6。
- 四个数据集的 D2 仍然全部选择新的正则化下界 `1e-6`。

### Q5：M25 精度与冗余的帕累托前沿

下表为 11 个预算的平均哨兵 RMSE，故障比例为 30%。

| 冗余参数 | 正常运行 | 随机故障 | 高杠杆故障 | 地理聚集故障 |
|---|---:|---:|---:|---:|
| 0.00 | **55.498** | **57.086** | 58.234 | **67.217** |
| 0.05 | 56.340 | 57.764 | **57.744** | 67.446 |
| 0.10 | 56.932 | 58.050 | 57.900 | 68.397 |
| 0.20 | 57.209 | 57.978 | 58.563 | 68.632 |
| 0.35 | 58.330 | 58.940 | 59.060 | 69.197 |

`p_fail=0.05` 在高杠杆故障下进入平均性能帕累托前沿。`p_fail=0.20` 在三种故障中均降低了误差增量，但绝对故障后误差仍全部高于 P2。

## 三、交付文件

完整目录为 `D:\FFFFFFFFFFFFFFF\NaturePaper_SensorCompress\sensing-compressibility\workflow\03_diagnosis\batch_001_vertical_pilot_probes\results\`

- [报告入口及七个修正后的链接](D:/FFFFFFFFFFFFFFF/NaturePaper_SensorCompress/sensing-compressibility/workflow/03_diagnosis/batch_001_vertical_pilot_probes/results/pilot_report.html)
- [完整科学结果报告](D:/FFFFFFFFFFFFFFF/NaturePaper_SensorCompress/sensing-compressibility/workflow/03_diagnosis/batch_001_vertical_pilot_probes/results/pilot_summary.md)
- [完整 JSON、交叉验证分数及运行记录](D:/FFFFFFFFFFFFFFF/NaturePaper_SensorCompress/sensing-compressibility/workflow/03_diagnosis/batch_001_vertical_pilot_probes/results/pilot_results.json)
- [数据拆分清单](D:/FFFFFFFFFFFFFFF/NaturePaper_SensorCompress/sensing-compressibility/data/v2_splits/manifest.json)
- [修复前结果归档](D:/FFFFFFFFFFFFFFF/NaturePaper_SensorCompress/sensing-compressibility/workflow/03_diagnosis/batch_001_vertical_pilot_probes/results/before_cycle_1.zip)

**保留事项：** TAMU 和 EPA 权重搜索分别耗时 3.02 秒和 1.55 秒，超过单项 1.5 秒目标。整体运行满足 220 秒优化目标及 300 秒硬限制。报告保留了此前 TAMU 探索性访问例外、历史面板成员筛选和 PeMS 提供方估算流量占比的披露。

建议下一步进入独立只读复审，重点确认 Q3 图贡献的负面结果及 Q2 自适应权重的跨域改善。

