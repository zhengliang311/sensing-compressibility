**Stage R-2 图表重绘完成。** 五张主图、S8 和验证指标均已生成，两个生成入口均退出 `0`。

### 交付文件

目录为 `D:\FFFFFFFFFFFFFFF\NaturePaper_SensorCompress\sensing-compressibility\paper\`

| 主图 | 尺寸（英寸） | 格式 |
|---|---|---|
| Fig. 1 理论框架与三洲地图 | 7.2 × 6.9 | PDF、PNG、SVG |
| Fig. 2 可压缩性、拓扑、布点与解码 | 7.2 × 7.2 | PDF、PNG |
| Fig. 3 跨尺度预测与盲测 | 7.2 × 6.9 | PDF、PNG |
| Fig. 4 定向水文重建 | 7.2 × 6.6 | PDF、PNG |
| Fig. 5 运行可靠性与经济情景 | 7.2 × 7.2 | PDF、PNG |

:codex-file-citation{path="D:\FFFFFFFFFFFFFFF\NaturePaper_SensorCompress\sensing-compressibility\paper\figures\fig1_framework.pdf" purpose="output"}

:codex-file-citation{path="D:\FFFFFFFFFFFFFFF\NaturePaper_SensorCompress\sensing-compressibility\paper\figures\fig2_representation_placement_d4.pdf" purpose="output"}

:codex-file-citation{path="D:\FFFFFFFFFFFFFFF\NaturePaper_SensorCompress\sensing-compressibility\paper\figures\fig3_density_forecasting.pdf" purpose="output"}

:codex-file-citation{path="D:\FFFFFFFFFFFFFFF\NaturePaper_SensorCompress\sensing-compressibility\paper\figures\fig4_directed_hydrology.pdf" purpose="output"}

:codex-file-citation{path="D:\FFFFFFFFFFFFFFF\NaturePaper_SensorCompress\sensing-compressibility\paper\figures\fig5_operational_reliability.pdf" purpose="output"}

- [Supplementary Table S8](./paper/tables/si_table_s8_economics.tex)，12 个经济情景，独立 LaTeX 编译通过。
- [完整验证指标](./paper/tables/figure_table_metrics.txt)。

### 关键数值验证

| 澳洲 Option B | shift 合并窗口 | full 重复30天窗口 |
|---|---:|---:|
| 气压 | 1/36（2.78%） | 143/1,296（11.03%） |
| 气温 | 0/27（0.00%） | 97/972（9.98%） |
| 风速 | 0/6（0.00%） | 23/216（10.65%） |

- 严格气压预测与实测曲线精确连接，**18/18** 低于预测区间下界。
- 拓扑对照 **16/19** 排名第一，\(p=0.0385\)。
- D4 共 756 次拟合，签名读出在 5/12 个比较单元改善。
- 澳洲物理难度对比 6/6，流域删除稳定性 18/18。
- 全部 PNG 为 180 DPI。PDF 已逐页检查，只有指定的 TAMU 点层栅格化。

### 文件边界与注意事项

**受保护路径的整体零差异验证未通过。** 执行期间工作区出现了其他并行修改，涉及主文、补充材料、参考文献和四个章节，共 121,328 字节 Git diff。我未编辑或回退这些文件。

其余检查均通过：

- 指定的 `paper/` 外科研目录差异为 **0 字节**。
- Table 1、S1–S7 差异为 **0 字节**。
- 脚本无绝对路径、用户名、手填结果数组或残留 `__pycache__`，经济模块未加载 `h5py`。

图 1b 使用欧美训练步数与澳洲指定的 8,768 个评估时点，图中已注明这一口径。图 5 的成本敏感性区间取自项目经济模块，可靠性储备带仅作情景示意，尚未逐项核验机构原始报价。

