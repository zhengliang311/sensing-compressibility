# EEA L0：四训练视图的共同空气关系图

仅Stage1B训练结构，不运行held评分、验证/未来观测、Stage2重构或部署决策。输入沿用已接受EEA t7160四视图：35064×146、8760×149、17520×147、26304×144。单位明确`ug/m3`，物理身份为EoI站点；原SamplingPoint同时有效值已在接受边界内汇合，不重复聚合或资格筛选。EPA的LC单位、物理ID与列轴不继承。

本批在任何held评分前固定采用EPA新共同空气训练政策，形成跨区域同策比较：地理k8/sigma300km，正Pearson k8，MI screen48/neighbors5/最多20000行，Granger screen32/连续小时lag3/alpha0.05，月度正Pearson至少336h。MI取样不用于Granger时间滞后。旧EEA builder默认50km/screen100和100/月168h只是已读源码默认，不冒称历史真实实参；本批不是旧EEA描述性图复现，不改旧资产，不按结果改政策或追加敏感性。选择写入新complete的`graph_policy_binding`。

新EEA输入绑定直接import已reviewed EPA纯图/节点数学，不monkeypatch任何EPA全局变量、不复制一套数学。现有stable-L5、逻辑层归一化/collapse、完整dense谱和训练谱能量规则不变。每view保留独立站点集合、mask路径和单位；完整训练图不是训练内roll-forward机制通过，K不是检测器数量。

新文件为`stage1b_eea_air_graph_inputs_20261017.py`与`run_stage1b_eea_air_training_graph_20261017.py`。两文件独占置于formal-root新`code_snapshots/stage1b_eea_air_graph_20261017_r1`，通过显式PYTHONPATH引用已安装的`stage1b_epa_air_graph_20261017_r1`纯数学闭包；不重装或复核旧依赖。六节点只观察新源码和这四view训练输入可见性，不重复已确认NumPy/Pandas/SciPy/sklearn/joblib导入。worker计算时必要导入并记录版本，启动时再次检查4CPU affinity/8GiB内存与原运行时。

四view各一项Scheduleurm任务，每项4CPU/8192MiB、零GPU/自动重试、禁止自动结果目录同步；node001–006可见池由实测资源放置。每view内部MI/Granger目标行由4个job并行，不重复构图，不按地域窗口再随意切时间滞后。输出`formal-root/data/stage1b_eea_air_graph_20261017_r1__<view>`独占，数组后`complete.json`最后发布；只回收小complete与原退出。部分目录保留，不重提消费身份。

控制器`prepare_submit_stage1b_eea_air_graph_once_20261017.py`分普通`--prepare-remote`与本地队列写入`--submit-prepared`，后者单独用所需本地权限，不创建Session或重复安装；显式固定既定state/nodes。任一不确定/失败请求停止后续动作。root先接受EPA四个新原退出和complete，再唯一释放EEA；本地准备不声称该依赖已完成。
