# 三个真实网络的训练边界：立即下一任务

2026-10-17，内部执行工作单。范围仅WebTRIS L0、EPA L0、EEA L0；不改变旧缓存、描述性Stage1A或已接受结果。

## 1. 本次唯一观察与决策

先执行一次`stage1b_real_network_source_inventory_20261017.py`，确认已保留的**未插值来源**及静态站点元数据实际驻留HPC。若存在，下一任务是计算节点上的训练边界适配；若缺失，只准备已知源的服务器间必要传输，不下载旧原始数据、不对旧拟合缓存重新命名充当新输入。

此观察只读固定目录、文件大小和CSV首行表头，输出一个小JSON。不开时间序列、pickle、NPZ、预测或未来值；不读取旧全窗口筛选统计的行内容，不扫描其他项目。没有科学计算、安装或派发。

原始路径依据：

- WebTRIS：既有`submit_webtris_cache_hpc.py`默认HPC根和`webtris_12week_cache.py:619–624`构建规则。固定根`/home/zhengliang01/scheduleurm_work/sensing-compressibility-webtris`；站点元数据`data/webtris/webtris_sites.csv`；原始报告`data/webtris/raw/m25_L0/20240101_20240324/*.csv.gz`。旧构建器在这些文件之后才全窗筛选、插值和log1p。
- EPA：原`logs/slurm_epa_hourly_pm25_18789.out`第2–3行实证根`/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007`。`epa_pm25_hourly_cache.py:219–396`先保留`series/california_L0_2018_2024_gmt_site_hourly_arrays.pkl`及`*_site_metadata.csv`；其中arrays以NaN保留未观测小时，插值在后续`build_signal_matrix`发生。原始ZIP仅记录存在/数量，不打开。
- EEA：既有`transfer_eea_data_gpu2_to_hpc.py`明确保留metadata和series到上述WebTRIS HPC根。`eea_pm25_hourly_cache.py:461–575`输出`data/eea/series/pm25_hourly_2018_2024/germany_L0/2018_2024/*.npz`；其中values保留validity-filtered未观测NaN，站点合并、全窗筛选和插值随后发生。metadata的rawdata_links/series_manifest/download_manifest只读表头。

这些路径是原记录确定的目标，不是本轮已观察事实。目录存在/文件计数也不等于时序内容、来源完整性或正式训练资格已经通过。

## 2. 执行信封

使用现有pinned key Session，GPU2→GPU1→311linux只在命令前有界建立连接，主机密钥先于认证。将本脚本完整源码通过既有`python_command(source)`送到HPC登录主机；只调用一次`session.login(command, timeout=35)`。源码无远端落盘需求、无第三方依赖；要求`zndx/UID1004/GID1008`。源码内部25秒截止；每个固定目录最多20,000项，最多4个样例名；每CSV表头32,768B。

Result.stdout/stderr/returncode必须先保留，再解析。returncode非0、stderr异常、JSON不完整或身份不符，停止本轮后续远端动作，不重连、不回放、不换Session恢复。缺失来源作为新输入缺口保留；完整JSON中的某族缺失不据此宣称服务器故障。四个密码环境变量仍在finally清空，保留真实Python退出码。不调用任何旧提交器。

## 3. 完整来源后的新边界计算

三族各一个独立Scheduleurm计算节点工作包，不在跳板机解析或拟合科学数据。CPU节点node001–node006按实测资源分配；先核对现有NumPy/pandas/SciPy及来源可见性，确缺才准备离线依赖。此时不先启动全层组合、神经训练或Stage2曲线。

新适配器须先明确与方案一致的**训练/验证/未来时间边界**及训练内roll-forward折；旧60/10/30比例不能不经明确工作单直接复制给新数据族。资格和任何缺失率/最大缺口统计只用相应训练区间。验证与未来的可观测性只控制其自身评分掩码，不反向决定入组站点。

- WebTRIS：复用静态route/direction/chain-position/coordinates；训练内筛选可用站点、拟合log1p后中心/尺度。旧全窗口completeness不输入资格。原始时间轴/重复记录聚合规则复用，评分使用实际观测mask。
- EPA：复用物理站点ID与未插值站点数组，不按旧metadata全窗口completeness或max_gap筛选。单位与GMT时间轴固定；相同站点多流的原始同时刻聚合规则保留并记录。训练内资格、填补及中心/尺度；评分保持原浓度与原始mask。
- EEA：按物理站点ID合并采样流；不按全窗口最完整流选择`best_sampling`。若采用station_mean，它只平均同一时刻的可用、符合原validity定义的采样流；训练资格仍只基于训练。明确原Validity/Verification规则，而不是从重构表现反推。

输入填补不得双向借用目标时刻之后或其他分区的观测。采用训练内预设的因果规则；最早缺失的回退统计只能从当前训练窗口拟合。未观测目标不算真实标签。训练图只接收训练输入，验证可见视图与封存未来分开输出，complete最后独占发布。所有输出为新命名空间，旧缓存原位保留。

## 4. 分片及汇合

当前三族自然并行；来源读一次、训练边界发布一次，不将每个站点分片都重复读整年pickle或下载原始文件。适配完成后再按系统×训练折×预设对照释放机制任务，各片保留同一站点身份与训练时间范围。

每族一个合并者检查站点ID唯一、时间覆盖无重叠或遗漏、原始观测mask与数值一致、训练拟合统计与分区角色一致、所有必需片退出与完整输出；这些检查解决真实合并错配，不增加无用途的逐行hash。只回收小型计数、时间范围、缺失概况与接受/失败日志，原始值和科学数组留服务器。

## 5. 尚缺且必须真实确定的事实

本轮尚未远端观察源路径；尚未为三族冻结正式时间边界、训练内资格/因果填补规则与对应服务要求。因此不生成看似就绪的提交命令、不把旧插值矩阵交给新机制worker。一次固定metadata观察后，先按真实来源形成边界适配器和新工作单，再进入科学派发。
