# Sensing compressibility 分布式资产审计

日期：2026-08-28

性质：内部复现与资产回收记录，不属于论文正文或补充材料。初始只读审计未记录任何密码，未移动、删除或覆盖文件，未提交或取消作业；2026-08-31 的非覆盖小文件回收见第 10 节。

## 1. 结论

有用资产没有也不需要全部拉回 D 盘。2026-08-31 后续核验后的驻留状态为：

| 高优先级资产 | 超算共享存储 | D 盘状态 | 当前决定 |
|---|---:|---:|---|
| 18 个最终 train-only graph | 18 个；5,122,752,125 B；全部有 SHA-256 | 3 个存在且远近端 SHA-256 一致 | 其余 15 个在超算就地消费 |
| EPA/EEA/SimBench 规范缓存 | 9 个；11,798,907,684 B；全部有 SHA-256 | 0 个在登记路径 | 9 个均在超算就地消费 |
| 合计 | 27 个规范大资产 | 3 个已物化 | 约 15.46 GiB 无需为本地齐全而复制 |

逐文件路径、字节数、时间、哈希状态与当前动作见 [机器可读分布式资产表](distributed_asset_inventory_20260828.csv)。

这还不包括 EPA 原始 ZIP、旧 Transformer checkpoints、昂贵图层中间量和若干远端独有代码。D 盘当前约有 271.7 GB 可用空间，容量不是主要约束；身份核验、同名冲突和活动作业期间的共享存储 I/O 才是约束。

## 2. 审计覆盖与盲点

| 环境 | 已审计范围 | 结果 | 未覆盖范围 |
|---|---|---|---|
| D 盘 local | 规范仓库、历史方案目录、缓存、Stage 1、Stage 2、图、日志、稿件 | 完成 | 无已知路径盲点 |
| 交通楼 GPU1 | 两个项目部署根、缓存、revision、logs、归档 | 完成 | 多 GB 文件未全量哈希 |
| 交通楼 GPU2 | V10k、WebTRIS/EEA/SimBench、EPA raw、代码与小文件哈希候选 | 完成 | 多 GB 文件未全量哈希 |
| 交通楼 CPU1 | SSH 端口与认证方式 | 未完成；端口可达但 password 和 keyboard-interactive 均失败 | 全部项目文件；需要有效凭据 |
| 交通楼 CPU2 | 三个 Windows 项目/诊断根 | 完成 | 多 GB 文件未全量哈希 |
| 311linux | 当前账号可读的 /home、/data、现有挂载、ZFS snapshot | 未发现本项目遗留 | /home/erzhu419 无权限；三个旧 Windows NTFS 分区未挂载 |
| 超算 | 登录账户共享文件系统中的 US、EU、旧 EU 项目根；队列和作业 19029 | 完成 | node001–node006 本地 scratch；node007 活动作业期间的本地临时盘 |

因此这是对所有已授权且可读共享路径的完整审计，不是对物理磁盘和所有节点本地盘的绝对完备证明。未覆盖处必须保留为明确盲点，不能用“未发现”替代“已证明不存在”。

## 3. 超算规范资产

### 3.1 项目根

- US/node007：/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007
- EU：/home/zhengliang01/scheduleurm_work/sensing-compressibility-webtris
- 旧 EU L1：/home/zhengliang01/scheduleurm_work/sensing-compressibility-webtris-l1
- 早期空壳/旧根：/home/zhengliang01/sensing-compressibility-node007

这些根都不是 Git 工作树，不能提供 HEAD、branch 或 dirty 状态。远端代码只能按相对路径和 SHA-256 与 D 盘比较。

### 3.2 Train-only graph

远端 18/18 最终图合计 5,122,752,125 B。本地已有：

- PeMS L1：SHA-256 7ed67ec93dbea9de0836b5b879d70b6db882461baf019b4e5ad52b82ffcdeefd；
- PeMS L2：SHA-256 d7dbf4339804b9078f680ae2c03e415a97ffbad967ca3175e0c22e6291c282dc；
- TAMU load：SHA-256 a7e1d17a414b8b80232a61215620619acd73d42311b13e42115ae04434f43807。

三者均与远端逐字节一致。其余 15 个在 D 盘缺失但保留于超算共享存储；全部已有远端 SHA-256，其中 SimBench L1 为 fce4914044b0874f2a8c681d8d1aaea604688a9fe11599f95b7bd67291128aba，L2 为 6bc36a1e27ec23b3ef8540da7230c9b31629adc972f97923096e5c81524c42fa。

### 3.3 规范缓存

超算拥有 D 盘缺失的：

- EPA hourly 三尺度：510,618,212 B；
- EEA hourly 三尺度：1,191,951,968 B；
- SimBench 三尺度：10,096,337,504 B。

合计 11,798,907,684 B。它们是现有 Stage 1/图构建链的上游资产，九个远端 SHA-256 已全部记录。后续从 node001–node007 就地读取并在作业前核验可见性；不要求先拉回 D 盘。

### 3.4 Stage 2 证据边界

- 18/18 train-only graph 已生成；
- 超算 train-only 结果目录中的 10 个 CSV 只覆盖 PeMS L0/L1/L2 的训练期图上 Stage 1 static/L5 选择，不是正式 Stage 2 Transformer 重构；
- 当前统一科学定义下的正式 train-only Stage 2 非线性重构仍为 0/18；
- 旧 masked Transformer、paper-ready 与多数旧结果早于 18 个 train-only graph 完整形成，日志显示使用 full-cache，只能用于超参数、运行时间和失败模式。

### 3.5 PeMS L1 上机前语义身份复核：2026-09-08

在不写入远端、不启动科学计算的条件下，从 node007 重新核验了
`pems_d4_all_mainline_L1` 的缓存与 train-only 图。train-only 图为
81,012,152 B，SHA-256
`7ed67ec93dbea9de0836b5b879d70b6db882461baf019b4e5ad52b82ffcdeefd`，
与本地文件和既有机器可读登记完全一致。

缓存的 pickle 容器字节身份不同：D 盘文件为 361,404,408 B、SHA-256
`ebf524c2ab442bfe42dc6849c3856f217174c0c4c1724184ca9812c01736afe5`；
超算共享文件为 361,404,045 B、SHA-256
`3a09b4584890355499392c0911950cfd0bc242f55920509d91dec63ad1299c75`。
因此不能用容器哈希声称二者逐字节相同。

随后使用同一只读程序对两个容器内的科学载荷逐项计算确定性语义哈希。
两端的 key 集、meta key 集和 meta 规范摘要完全相同；核心载荷也逐项一致：

- `X`：shape `[8064,2291]`、float64、SHA-256
  `d15c6d8827106e766964027cc833b66af01900388c8a7b874463b02c43477407`；
- `X_raw`：shape `[8064,2291]`、float64、SHA-256
  `bd826bf6f6dbd685c49aabbd9181766037d3ed816a563e446a8576072fc344ba`；
- `dates`：shape `[8064]`、datetime64[us]、SHA-256
  `4a48a6f00aafbce29360bd50d08e22ce3886aeaa4314472384a89d3122ac83f4`；
- `W_road`：shape `[2291,2291]`、33,320 nonzeros、SHA-256
  `7118d2e135d8b49b4103e8ed9e04061536e039bade9606ccf2e69bc2b0ca2224`；
- `W_dist`：shape `[2291,2291]`、21,384 nonzeros、SHA-256
  `0e8200b3724ee4acac2b5d3039ded355e701740b91e5376ac1e312722e53b983`；
- meta 规范摘要：
  `9fd8ca0e61906e200f12673c60935983e4f052a83ad78dac407dac72a6ed1de9`。

据此将该差异归为 pickle 序列化层差异，而不是当前已枚举科学载荷的差异。
后续 PeMS L1 计算复用超算缓存和已登记 train-only 图，不重新生成、不为形式
一致性回收大文件；每次正式执行仍需核验上述语义摘要、图哈希和目标输出缺失。

同一只读检查确认 node007 暴露四个 NVIDIA 设备，既有计算环境的 PyTorch
2.5.1+cu121 返回 CUDA 可用、device count 4，四卡均识别为 GeForce RTX 2080 Ti。
系统 PATH 中没有 `nvidia-smi`，所以正式准入不得把“命令不存在”误判为无 GPU；
仍须在启动前通过设备显存和进程证据确认实时空闲度。

## 4. 远端代码

D 盘规范 Git 工作树当前为 branch revision-ncomms-final-contract-20260827、HEAD 8b7ff4be1b54b4d6cc99c5d7f4c23ff59a79f6bb。远端部署根无 Git。

超算 US 根独有的主要文件：

- configs/stage2_train_only_systems_registry.csv；
- scripts/revision/compute_stage2_blue_5systems_metrics.py；
- scripts/revision/launch_stage1_slepc_slice_node007.sh.pre-fcaf978；
- scripts/revision/launch_stage2_masked_st_transformer_phase_n2b_hpc_node007.sh；
- scripts/revision/slurm_compute_stage2_blue_5systems_metrics.sh；
- scripts/revision/slurm_pems_l1_mst2_wrapper.sh；
- scripts/revision/slurm_stage2_masked_st_transformer_phase_n2b.sh；
- scripts/revision/stage1_slepc_spectrum_slice.py.pre-fcaf978。

EU 根独有：

- configs/stage2_train_only_systems_registry.csv；
- scripts/revision/launch_stage1_webtris_l2_node007.sbatch；
- scripts/revision/submit_stage2_webtris_l2_dim8_node007.sbatch。

两个同名 registry 的 SHA-256 分别是 1f0d08a466f1e3c5790d18dab4cb16b9db688d7bbe6955a64f248b4dd23df05e 和 4925ad67f976c2fbd1cd8a5a6ee4d11bfb3408a93c7396d6315b68cd3ea9d05d，内容分别覆盖 US 与 EU。它们必须以来源隔离方式回收，不能互相覆盖，也不能直接作为当前统一 registry。

另有多个同路径异内容的 Stage 1/Stage 2 脚本。它们主要是 2026-07-11 至 2026-07-12 的部署快照，而 D 盘代码后来继续演进。处理规则是回收为只读来源快照、做语义差异审查，绝不把远端旧版本反向覆盖当前代码。

## 5. 交通楼服务器


### 5.1 GPU1

- sensing-compressibility-pems：17,926 文件，4,303,781,321 B；
- sensing-compressibility-v2k：39 文件，564,791,673 B。

PeMS L0/L1/L2 和 TAMU V2k 主缓存有 D 盘同名同字节对应物，尚未对多 GB 文件全量哈希。值得保留但不属于当前投稿证据的昂贵中间量包括 PeMS L2 layer4_granger（333,980,955 B）和 PeMS L1 layer4_granger（62,890,331 B）。

### 5.2 GPU2

- sensing-compressibility-v10k：约 6.18 GB；
- sensing-compressibility-webtris：89,797 文件，约 20.54 GB；
- EPA 2018–2024 raw：14 个 ZIP，共 549,542,050 B。

SimBench 三个规范缓存与超算对应文件字节数相同，可能是重复源，尚需哈希判重。GPU2 只有 EEA 规范 L0；L1/L2 仅有筛选 metadata，不是规范 cache。GPU2 的 EEA L0 为 166,785,722 B，而超算候选为 166,786,265 B，相差 543 B，必须视为冲突候选。

EPA ZIP 是原始下载，不是规范 hourly cache；它有来源追溯价值，但不能替代超算上的三个规范 EPA hourly cache。GPU2 还保留旧 Stage 2 checkpoints、混合图结果、TAMU V10k layer4/layer5 中间量和传输脚本，均为诊断或复现参考。

### 5.3 CPU2

三个早期 Windows 部署/诊断根合计约 3.44 GB，主要是早期 PeMS/V10k 与 screened-MI 快照。它们不包含当前 Stage 1 Parseval、stable-L5 或正式 train-only graph，回收优先级低。

### 5.4 CPU1

OpenSSH 服务可达，但提供的认证信息对 password 和 keyboard-interactive 均失败。本机状态不能审计，必须取得有效凭据后补查。

## 6. 311linux

当前账号可读的 /home、/data、ZFS snapshot 和现有挂载中，对项目名、关键脚本、Stage 1、Stage 2、train-only 和 V10k 关键词均为 0 命中。D 盘已经保存从 server3112080 恢复的 TAMU V10k 原始矩阵：

- shape (8784, 10000)，float64；
- 702,720,128 B；
- SHA-256 d625f2fcd3f62702d6166d9f7cabde62547cd4916150204433cd46987dbfdbde。

相关 server bundles 和已知旧结果也在 D 盘。仍不能作绝对完整声明，因为 /home/erzhu419 权限为 750，当前账号不可读；三个旧 Windows NTFS 分区未挂载。本轮没有 sudo 或主动 mount。

## 7. 已确认冲突

1. PeMS L2 规范语义文件：D 盘冻结文件 1,024,051,626 B；超算副本 1,024,051,313 B，相差 313 B。远端日志使用过较小副本，但没有来源 sidecar。两者保持独立；最终 PeMS L2 train-only graph 恰好远近端一致，不足以证明源 cache 一致。
2. EEA L0：GPU2 与超算同语义候选相差 543 B。
3. US/EU train-only registry：同名、不同哈希、不同覆盖范围。
4. 多个远端脚本与 D 盘同路径异内容；D 盘是后续演进版本。

以上冲突都禁止就地覆盖。需要同时保存来源、大小、时间和哈希，再审查语义差异。

## 8. 作业 19029

2026-08-28 19:56 +08:00 只读快照：

- RUNNING；node007；1 node、1 task、12 CPU、64G、24 h；
- 账户队列中只有该作业，Dependency=singleton；
- 19:52:58 有正常 300 s heartbeat，Python CPU 100%，RSS 约 8.14 GB；
- stdout 133,890 B，stderr 0 B；
- 已完成 SLEPc setup，仍在 solve；
- 目标前缀尚无最终 JSON/NPZ，不能同步或评价。

日志和成功条件见 [V10k 执行记录](stage1_parseval_v2_v10k_execution_log.md)。19029 结束、四件套远近端哈希一致且相对残差不超过 1e-7 前，不得提交下一项 V10k 作业。

## 9. 安全回收顺序

本轮是状态审查，因此没有擅自把远端文件写入 D 盘。建议顺序：

1. 等待 19029 终态并优先回收其 JSON、NPZ、TIME 和完整 stdout；
2. 在活动作业结束后计算 SimBench L1/L2 图和 9 个规范缓存的远端 SHA-256；
3. 对 15 个缺失 train-only graph 做目标不存在检查，下载到来源隔离的 staging，核对 SHA-256 后再进入规范路径；
4. 同样处理 9 个规范缓存；GPU2 和超算同大小 SimBench 只保留一个逐字节验证的来源；
5. 将两个 registry 和 11 个远端独有代码文件回收到按 server/root 隔离的只读来源目录，禁止覆盖 D 盘当前代码；
6. EPA raw、旧 checkpoints 和昂贵中间层按来源追溯价值分批回收；
7. 取得 CPU1 有效凭据、/home/erzhu419 读取权限，并在明确授权后安排旧 NTFS 的只读检查；
8. 19029 完成后再检查 node001–node007 的节点本地 scratch，避免干扰活动计算。

每次传输都执行远端哈希、目标不存在检查、非覆盖传输、本地哈希和逐字节一致确认。同名异哈希时停止，不自动选边。

## 10. 2026-08-31 后续核验与驻留决策

本节是对 2026-08-28 快照的后续记录；其中的现时状态和回收决策取代第 8–9 节的待办表述，但不改写当时事实。

### 10.1 作业 19029 终态

2026-08-31 11:46 +08:00 只读核验确认：

- Slurm 状态为 `COMPLETED`，`ExitCode=0:0`；
- 运行于 node007，时间为 2026-08-28 10:42:51–20:24:46，耗时 09:41:55；
- 区间为 `[1.0765625, 1.0796875]`，前缀为 `all4_w10_10765625_10796875_seq_r1`；
- 115 个特征对，全部有限、按特征值非降序排列且位于声明区间；
- `tol=1e-9`，实际最大相对残差为 `2.7071702215461084e-08`，通过 `1e-7` 数值要求；
- 谱能量增量为 `0.006845176147595015`，即 0.6845176147595015 个百分点；
- JSON 为 `status=complete`，SLEPc 收敛原因为正值 1，stdout 以 `job_end status=0` 结束；
- 矩阵 SHA-256 与作业 19028 一致。

四项非零关键产物已采用目标不存在检查、唯一临时文件、下载后 SHA-256 和独占安装的方式回收到 D 盘：

| 产物 | 字节数 | SHA-256 |
|---|---:|---|
| JSON | 1,262 | `a78fe1861c1ffb673a0dc53cb3a6905ac0650d213f380e5dceacfa8188864747` |
| NPZ | 3,558 | `87521e22519b6e73f65c5b36acd5033f6cb08d79ffeaeabde71307e54171c5e0` |
| TIME | 1,170 | `8631f70ac6b28a372c8880f36031b64b10a4278c6b1fa0adfbbbadf6497c9ceb` |
| stdout | 142,652 | `8c619646eceb958e7427367b4d6ae9045e10ae6ca4dd80fb376727b7e5f75e13` |

仅作算术工作集更新时，累计谱能量为 82.37608784754572%，距 95% 为 12.62391215245428 个百分点。该数值仍包含 10 个未通过当前残差要求的历史片区，因此不是严格合并值、`rho`、`k_star` 或投稿证据。

### 10.2 两个大图和九个缓存的远端身份

作业结束后已顺序计算全部待补远端 SHA-256。两个 SimBench train-only graph 合计 2,734,060,711 B：

| 资产 | 字节数 | SHA-256 |
|---|---:|---|
| SimBench L1 graph | 939,598,809 | `fce4914044b0874f2a8c681d8d1aaea604688a9fe11599f95b7bd67291128aba` |
| SimBench L2 graph | 1,794,461,902 | `6bc36a1e27ec23b3ef8540da7230c9b31629adc972f97923096e5c81524c42fa` |

九个规范缓存合计 11,798,907,684 B：

| 资产 | 字节数 | SHA-256 |
|---|---:|---|
| EPA L0 | 50,728,718 | `5452abde4a8e069579c289d5193e50f8d7f50eb18ba81e8cc833c2ff3d6cd584` |
| EPA L1 | 114,457,751 | `426fbd1f26ae027781d229e1976f5f6a791d676906592fdabcf12d447dd6fbb1` |
| EPA L2 | 345,431,743 | `04963662a9a1f54716ea1cfe06ef96806294ee0849a09ecd54c70fc44dbbed08` |
| EEA L0 | 166,786,265 | `f247b2f797f46899f442a602f468bd73b24d7af1cd6ff5bcf85f819e2ce6c013` |
| EEA L1 | 358,115,164 | `4664667c566adde6446a6fa086afd24804a877fec1169c8219310ffa7d45a65f` |
| EEA L2 | 667,050,539 | `5556073eea4d1e67b6c7c8cf42db9a503b12f09635a75c884e51f30c4d425fbd` |
| SimBench L0 | 1,096,907,109 | `ba2f1b2af5c551db5f02853d466433ce511b0b67b01bd83b2c254d40ebbe3e5e` |
| SimBench L1 | 3,093,630,560 | `73f9d2142105977f51d612ff63100a79c7c8ed930bafcad90f3c04be089f2a99` |
| SimBench L2 | 5,905,799,835 | `1bc6e9bbe7e86eb0afae0b2dd161b9fde25840953d89d123fc24eb09b0caebd3` |

精确绝对路径记录在机器可读分布式资产表中。它们位于超算共享文件系统，后续实验在 node001–node007 内就地消费；当前不把约 13.53 GiB 的这 11 个二进制文件拉回 D 盘。

### 10.3 分级回收与计算位置

立即回收类包括：小型最终 JSON/NPZ/CSV、完整作业日志、身份清单、传感器集合、投稿表图，以及规范 Git 中缺失且为已保留或正式证据所需的远端独有代码。两个 US/EU train-only registry 已按来源隔离回收到 `_remote_asset_snapshots/20260831/hpc_us` 和 `hpc_eu`，远近端 SHA-256 分别为 `1f0d08a466f1e3c5790d18dab4cb16b9db688d7bbe6955a64f248b4dd23df05e` 与 `4925ad67f976c2fbd1cd8a5a6ee4d11bfb3408a93c7396d6315b68cd3ea9d05d`。

另有两份 V10k `pre-fcaf978` launcher/solver 来源快照和一份 WebTRIS L2 Stage 1 launcher 已按来源隔离、非覆盖回收并核对 SHA-256。其余六个远端独有文件属于旧 Stage 2 指标后处理或调度包装，早于当前 train-only 统一定义，不阻塞当前执行，登记为远端 provenance-only；只有决定复现旧诊断时才回收。

大图、缓存、原始数据、昂贵中间量和非必要 checkpoint 默认远端驻留。仅在共享副本存在清理或丢失风险、下一阶段不能直接读取、投稿最小复现包明确需要，或科学归档要求第二个耐久副本时，才按哈希固定、来源隔离和非覆盖方式回收。

自 2026-08-31 起，所有产生科学结果的计算必须由 Slurm 分配到 node001–node007；登录节点、本地工作站、交通楼 GPU1/GPU2/CPU1/CPU2 和 311linux 只用于代码编写、静态检查、非科学单元测试、只读审计、传输和材料整理。node-local scratch 只作作业内临时空间，不能登记为耐久资产。每次作业还必须实时核验节点能力、共享根可见性和实际负载；本次观察到 node001–node006 虽显示 `IDLE`，仍有明显非 Slurm CPU 负载，不能只凭 Slurm 状态判断可用性。机器可读策略见 `configs/hpc_execution_policy_20260831.json`。
