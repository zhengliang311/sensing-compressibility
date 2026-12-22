# EEA：固定子空间的后续训练年份运行输入诊断

本协议在EEA首次held评分前固定。采用与已接受EPA诊断相同的终点，而不是改变EPA端点或挑选新K；该选择已经知晓EPA结果，且EEA来源曾参与其他分析，因此不称完全未触碰的外部确认。

三自然折分别为2018→2019（149站/K99，原图t7274）、2018–2019→2020（147站/K100，t7275）和2018–2020→2021（144站/K99，t7276）。只消费各自已接受的EEA基、拟合analysis_center_z、held-training model-z、物理ID/时间轴与原mask；完整训练视图t7273不进入这三折。EEA单位明确ug/m³、物理轴沿用EoI站点，绝不继承EPA的LC单位或列顺序。

固定`Y=held_z-fit_analysis_center_z`和`||Y U_K||²_F/||Y||²_F`。直接import既有EPA纯评分数学，但新结果schema/scale/unit显式EEA，不改既有模块全局变量。无新eigh、K选择、held自中心、随机对照或CI；95%仅作预设点能量诊断。mask仅披露覆盖，不把填补输入当作潜在原浓度真值，不声称重构服务、传感器数量或完整Stage1B机制。不同折资格集合及重叠拟合窗口不能当独立网络复制。正式对照比较另行事先冻结实例/口径，不依据这些诊断结果挑选控制。

新worker为`run_stage1b_eea_fixed_basis_held_operational_20261018.py`；新控制器为`prepare_submit_stage1b_eea_fixed_basis_held_once_20261018.py`。只在新snapshot独占安装这一个worker，通过显式PYTHONPATH复用已安装EPA评分源与既定NumPy环境；六节点只核对新source/input可见性，不重复环境import或旧图接受。普通`--prepare-remote`和本地队列写入`--submit-prepared`分开，root审后唯一执行。三项各1CPU/4GiB、node001–006按实测资源放置、零自动重试/无目录同步；worker启动再核对资源与原运行时。

输出分别位于`formal-root/data/stage1b_eea_fixed_basis_held_operational_20261018_r1__<view>/complete.json`，独占发布；只回收三份新小complete及原退出身份。失败/不确定停止后续动作，部分结果保留，旧资产和已接受科学不重验、不重算。
