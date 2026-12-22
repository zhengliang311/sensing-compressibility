# PeMS L1普通用户验证执行方式：评审与最小实现范围

日期：2026-10-17。内部工作单。状态：`SCIENTIFICALLY_ACCEPTABLE_DESIGN_REVIEW_ONLY`。

人工已授权评审普通用户替代方案。本次评审不构成实际生产运行授权，不派发、安装、读取科学payload或改变旧隔离记录。

## 评审结论

在合作操作者、自有账号的研究场景中，**固定输入清单、明确训练/验证/未来角色、程序只消费验证预测的普通用户方式，在科学上可接受**。原管理员namespace/chroot交付不必成为验证统计和验证期数量选择的前置条件。它不改变17个接受运行、272个必需坐标、五个decoder、639个共同重采样及每decoder持续满足服务要求的最小预算定义；不重训、不增加预算/种子、不访问未来观测。

普通用户实际生产入口及其输入归并仍未实现完成。本结论只批准方案的科学解释，不把已完成的纯计算合成试验当作正式文件接入证据。未来确认仍需在选择冻结后，另行评审其固定模型、设备、预算和未来输入工作单。

## 必须修改的实际源码

| 源码 | 最小必要变更 |
|---|---|
| `submit_stage2_pems_l1_validation_resample_hpc_20261001_via_gpu2.py` | 保留唯一提交入口，在该入口接入真实Scheduleurm普通用户工作单、节点资源、分片任务和唯一合并任务。新路线不调用旧`isolated_main_contract`、`sbatch`、root bootstrap或旧三项root授权检查。旧源与消费记录保留，不把旧False改True。 |
| `stage2_pems_l1_validation_resample_file_worker.py` | 用固定的接受目录/坐标清单替代输入范围发现；保留原inventory/metadata、artifact与共同truth/mask/reference验证，将验证后的坐标流交给已有`compute_replicate_shard`；归并后按原schema发布五个最终包，inventory最后写入。 |
| `stage2_pems_l1_minimum_deployment_file_worker_20261001.py` | 将`assert_cpu_compute_context`的Slurm-only检查改为同一实际普通用户Scheduleurm上下文；保持既有包校验和选择器，消费完整归并结果，不重新bootstrap。 |

普通用户上下文复用本项目已经实际使用的`SCHEDULEURM_TASK_ID`、`SCHEDULEURM_LAUNCH_TOKEN`、实际hostname和UID1004/GID1008，节点限node001–node006；不伪造SLURM变量。记录任务ID和实际节点，不记录launch token内容。资源从当前实测和scheduler放置取得，不按节点总核数或旧快照推断。

不需要改动`stage2_service_constrained_minimum_deployment.py`的选择定义、`stage2_validation_curve_resample_shards.py`的全局draw/归并数值核心、已接受模型、排序和科学要求。外层和文件接入源确有变化，须独立审查实际新源；不得继续声称执行源码全部未变。原root-only paired/selection launcher保留为历史路线，不局部删除其保护条件来冒充普通用户已获通过。

## 本路线不再要求的root-only闭包

验证与验证期选择不再要求管理员helper路径/argv/权限交付、root上下文、私有mount namespace、逐文件只读bind mount、chroot、不可逆capability移除及`/proc`/future路径的操作系统拒绝证明，也不要求为chroot复制并逐文件登记全部解释器/共享库闭包。既有环境及版本观察复用，不重装。

仍需在实际计算节点确认既有运行环境可导入、必要源文件/训练与验证前序对象可读、输出目录未被消费和资源足够。配对统计使用既有py310环境；选择使用已接受的独立Python3.13.15/NumPy2.4.4环境，不能混用或再次安装已接受环境。原176GiB分配与160GiB虚拟保护不因本评审自行缩减；分片资源改变须依据实际内存/I/O观察。

## 真正输入与归并风险

1. **输入角色错误。**仅列出必要service/requirements、已接受的17个运行和272坐标，不扫描数据根目录、不从失败运行补片、不使用full-window缓存或future路径。保留6个混合inventory附加payload，但它们不进入五个必需decoder面板。输入role清单与实际caller必须一致。
2. **流式接入跳过原科学验证。**已有分片核心明确只接收已验证数组。caller必须继续复用原artifact verifier、坐标/顺序和共同truth、mask、训练均值、时间轴检查，再yield当前prediction；不能只检查文件可读或数组shape就跳过这些检查。五个decoder必须具有相同验证观测范围和共同draw。
3. **历史整文件引用缺项。**575/576中的缺项是graph r3 seed1的inventory历史整文件引用，不是缺预测。普通用户方案可直接绑定既有接受证据中的必需坐标与文件记录，不要求伪造该历史引用；如实际接入仍消费该inventory，则明确区分其当前读取与已接受逐artifact证据，不能称为恢复历史整文件pin。已完成查找/重哈希/回收保持退役，不重启。
4. **分片被误当成完整统计。**按`decoder × 全局replicate连续块`派发，每个decoder恰覆盖0–638，五个decoder用相同全局索引。先拟6–12块，最终并发按实测内存、共享I/O和计算量确定；更多块会重复读取预测，不能为占核心无限细分。单个decoder的数值结果不能混入另一decoder或另一run。
5. **多路归并发布混乱。**固定一个合并者；复用已有归并器的输入/设计一致、索引无缺失重叠、shape及point metrics一致检查，另绑定本次真实任务坐标和原worker成功退出。全部639及五个decoder齐备才发布完整inventory，随后运行原选择器。失败片保留且完整科学结论保持未完成；不平均片置信区间、最小预算或seed均值来替代原统计定义。

## 限制与下一步

该方式是程序性数据分区，不是操作系统级不可见保证：同一合作账号理论上仍有权限读取其其他数据；不得把普通用户结果描述为已通过旧namespace/chroot/EACCES负测。未来数据不出现在本次输入或执行分支中，未来确认仍未授权运行。本次验证方案本身不产生新的未来结论。

下一步是按上述三处最小源码范围实现同入口文件接入，审查固定输入清单及真实任务/归并调用，再进行仅针对新接入的少量合成文件测试和资源测量；现有数值核心及旧合成测试不重复。完成后再形成可派发工作单。本次未更改源代码、冻结配置、环境、旧权限字段、已接受结果或稿件，未执行测试、远端或科学任务。

## 同日后续本地实现

已完成普通用户文件adapter及上述三处必要源接口：实际任务上下文、逐坐标原验证、统计分片文件、原schema最终包与唯一归并，以及selection用户上下文均已接入。13项新增合成文件/上下文合同通过；两个完整包经真实小型NPZ加载、原artifact验证、非均匀分片和逆序JSON归并后与原schema包完全一致。最初的tuple序列化错误已修正，Windows临时目录问题仅通过新测试普通mkdir处理，未改ACL或删旧目录。

唯一提交入口现可在本地准备新执行源bundle，但`--submit`仍在Session之前明确停止。实际scheduler准入/单次派发、原退出记录汇集、已批准selector依赖的原位路径和实测分片资源仍待接完；新配置production授权为False。未运行任何远端安装、回收consumer或科学任务，也未搬移已批准selector资产。具体证据：`logs/stage2_pems_l1_ordinary_user_file_adapter_preparation_20261017_r1.json`。
