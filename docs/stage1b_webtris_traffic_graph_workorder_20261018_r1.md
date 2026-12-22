# WebTRIS训练期交通关系与节点结构

本轮在后续检验不可见时确定主定义；只消费已接受三个拟合视图，不读取held、validation或future。full_training为4032×743，train2w_hold2w的拟合输入为1344×749，train4w_hold2w为2688×746。各自物理site_id、坐标、路线、方向和链位轴独立保留；原始mask仅标明真实观测，不把填补模型输入当作真值。

复用原交通估计器：道路代理按同route/direction链位排序、每侧至多8个邻居，Gaussian marker差宽度10；marker物理单位未观察，不能称为km或实测道路连接，也不新增M25环闭合。缺marker者仅在道路层孤立，不改候选集合，不以行号虚构链距。地理k8、sigma10km图保留并参与MI/Granger物理一二跳候选，但不作为第六个算子层。

Pearson正相关top8；MI沿原screen100、neighbors5、top8、random0，使用全部拟合行。Granger沿原screen100、alpha0.05、三个15分钟样本即45分钟滞后，使用完整连续时间行。L5每672行一周，三视图分别6、2、4周；每片正相关top8，再沿既有mean adjacency×edge persistence归并。主节点算子为road/corr/MI/Granger/weekly-stable五个逻辑层的对称归一化Laplacian，沿既有replication-safe默认，不额外增加地理层权重。

沿既定epsilon0.05完整dense谱及块端点规则，只描述本拟合块的填补、中心化log1p输入能量。不能解释为未观测真值能量、未来机制通过、传感器最小数量或Stage2完成。后续held检验及负对照另有预先确定的工作单，不在本任务内。

每view独占输出，4CPU/8GiB、node001–006实测资源池、零自动重试、无目录同步。新adapter/worker独占安装，既有共享依赖只复用；准备与实际入队分离，root审核后唯一执行。完成后只取原退出和必要小complete摘要，不拉数组或重验原训练边界。
