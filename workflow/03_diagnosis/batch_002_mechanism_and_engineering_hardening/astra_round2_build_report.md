**Round 2 已完成，五个工作包均已实现并在本机 CPU 上执行。**

### 验收结果

| 项目 | 实际结果 |
|---|---:|
| 首轮回归测试 | 41/41 通过 |
| 第二轮新增测试 | 30/30 通过 |
| 完整运行退出码 | 0 |
| 完整运行墙钟时间 | **340.316797 秒** |
| L1 峰值 RSS | **932.77 MiB** |
| D4 十二组训练与评分 | 12.636 秒 |
| 结果表 | 27 张 CSV，共 6,520 行 |
| NaN / Inf | 0 |

完成了独立评分重启验证，原有 11 张实验明细表的科学结果全部一致。首轮结果目录未修改，未访问锁定测试窗口，未获取 NOAA 数据，未启动远程任务。

### 核心科学发现

**1. Q3 预测改善仍存在明显的决策代价。**

| 校准预测器 | 错误可行声明 | 成功时平均多用传感器 |
|---|---:|---:|
| Graph posterior | 7/33 | 0 |
| LW posterior | 5/39 | 34.65 |
| Mismatched risk | 5/39 | 26.74 |
| Mask-averaged risk | 5/39 | 26.74 |
| Historical replay | **3/34** | 29.71 |
| Scale baseline | 9/42 | 51.00 |

历史回放误判最少，但错过了 10 个实际可行的选择。掩码平均没有进一步降低误判数量。

**2. EPA 的协方差交叉实验支持分离布点与解码。** 2022 年最佳组合为 LW 布点搭配 Cov(0.40) 解码，宽度加权 RMSE 为 3.540。精度融合后的单位对角归一化在 18 个固定布局比较中有 17 个增加了误差。首轮 0.44504% 的保留点 SSE 差额已由负测量值截断完整解释。

**3. PeMS 严格观测队列暴露了关键的数据迁移问题。** 训练和验证有效比例分别为 36.31% 和 48.03%，达到训练覆盖率 80% 的站点为 **0/673**。训练期缺乏可估计尺度的站点在验证期上线后造成严重误差。第三组哨点在 472 个传感器下的 RMSE 达到 183.38，固定布局并屏蔽这些输入后降至 24.79。该诊断单独保存，原始不利结果完整保留。

**4. P5 地理鲁棒性收益有限。** 8 km 故障下，P5 相对 P2 将 RMSE 从 55.167 降至 55.053；15 km 下则从 58.912 升至 58.948。尚未建立稳定优势。

**5. D4 有局部正结果，图结构的独立贡献仍未确立。**

| M25 传感器数量 | D1 | D3 图岭回归 | D4 Full |
|---:|---:|---:|---:|
| 74 | **55.22** | 55.66 | 60.11 |
| 147 | **52.36** | 54.05 | 53.75 |
| 368 | 53.32 | 52.78 | **49.09** |

368 个传感器时，无图和随机打乱图的 D4 也达到约 49.35。D3 单独增加滞后项没有在任何一个完整布局比较中取得最优结果。PCA 在 M25、TAMU 和原始 PeMS 上的迁移能量保留率高于自适应图表示。

### 交付文件

完整结果目录：

`D:\FFFFFFFFFFFFFFF\NaturePaper_SensorCompress\sensing-compressibility\workflow\03_diagnosis\batch_002_mechanism_and_engineering_hardening\results\`

- [Round 2 实验报告](workflow/03_diagnosis/batch_002_mechanism_and_engineering_hardening/results/round2_summary.md)
- [完整数值结果 JSON](workflow/03_diagnosis/batch_002_mechanism_and_engineering_hardening/results/round2_results.json)
- [预测封存记录](workflow/03_diagnosis/batch_002_mechanism_and_engineering_hardening/results/sealed_forecast_receipt.json)
- [运行与验收记录](workflow/03_diagnosis/batch_002_mechanism_and_engineering_hardening/results/execution.json)
- [L1 资源实测](workflow/03_diagnosis/batch_002_mechanism_and_engineering_hardening/results/l1_profile.csv)
- [PeMS 异常机制诊断](workflow/03_diagnosis/batch_002_mechanism_and_engineering_hardening/results/pems_support_diagnostic.csv)

### 适用边界与下一步

L1 采用允许范围内的 2,291 站合成网络。D4 使用单种子、128 个训练时点、18 个训练轮次。首轮测试中两处断言已适配新增元数据和测量值保留契约。完整运行后追加了 PeMS 诊断，通过独立重启评分与汇总阶段生成最终报告。

**建议下一步进入 Tier-L 独立只读审计，继续暂缓 Phase 2 全规模计算。** 首要解决 PeMS 无训练尺度站点的部署规则，并审查历史回放的误判与过度弃权之间的权衡。

