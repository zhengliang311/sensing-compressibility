# 2026-04-25 · Phase 2: 真实数据 loaders 接通

**对应 commits**: `b2d2569`（loaders），上接 `4feae75`（Theorem 1 骨架）
**代码路径**: [E:\papers\nature\sensing-compressibility\](file:///E:/papers/nature/sensing-compressibility/)

---

## 1. 今天的目标

把立项书 §10 列出的 5 个目标系统中**至少 3 个**接通真实数据下载：PeMS、EPA AQS、NEON。验证 Theorem 1 在合成图上的成功能否复现在真实拓扑上。

## 2. 实际做了什么

### 2.1 三家服务的认证机制差异（这是个**坑**）
| 服务 | 编程访问凭证 | 类型 | 备注 |
|---|---|---|---|
| **NEON** | API Token (JWT, 5 年有效期) | Bearer header | 公开数据其实**不需要 token**，token 只是为了升级速率限制 |
| **EPA AQS** | email + 12 字符口令式 key（如 `[REDACTED_CREDENTIAL]`） | query param | 没有"密码"概念，**网页登录 ≠ API 访问** |
| **PeMS** | 无 API key 系统 | web 表单导出 | 完全没有公开 API，唯一访问方式是登录后从 Data Clearinghouse 导出 tab 分隔文本文件 |

**坑 1（已踩）**：自己在调试时为了"再确认密钥"，重新 GET `https://aqs.epa.gov/data/api/signup?email=...` —— 这个调用会**作废旧 key 并发新 key**。所以在 EPA 那一阶段消耗了 3 把 key 才稳定（旧 → [REDACTED_CREDENTIAL] → [REDACTED_CREDENTIAL]）。**教训：拿到 EPA key 之后，绝对不要再点 signup**。

**坑 2（避开了）**：用户最初把 NEON token 贴成了 EPA key，把 EPA key 贴成了密码。这暴露出一个长期风险——**用户不一定区分"密码"和"API 凭证"的区别**。后续应在 README 里画一张明确的区分表。

### 2.2 凭证安全模式
最终方案：所有 3 把凭证 + EPA email 写到 [.env](file:///E:/papers/nature/sensing-compressibility/.env)（gitignored），通过 `python-dotenv` 在 `_credentials.py` 里集中加载。`.env.example` 作模板入库。

但已暴露的凭证（聊天日志里出现过的）必须**作废重申**：
- ☐ PeMS web 密码 `[REDACTED_CREDENTIAL]` —— 用户今天应改
- ☐ NEON web 密码 `[REDACTED_PWD]` —— 用户今天应改
- ✅ EPA 没有 web 密码概念，`[REDACTED_CREDENTIAL]` 本身就是 key，作废后无影响（但要记住是**当前唯一有效**的 key）

### 2.3 PeMS 的特殊性
PeMS D04 (Bay Area) 的 station metadata 是 18 列 tab-separated 文本，[load_pems_metadata](file:///E:/papers/nature/sensing-compressibility/sensingcompress/data/loaders/pems.py) 直接 `pd.read_csv(sep='\t')` 处理。

**关键发现**：D04 站点 Type 分布——
- ML（mainline 主线）: **2,291**
- OR（on-ramp 上匝）: 920
- FR（off-ramp 下匝）: 633
- FF（free-flow 枢纽连接）: 59
- HV（HOV 专用）: 2

立项书 Figure 1 里的"PeMS 拓扑"应该**只用 ML**，否则匝道与主线的相邻关系会污染 K-NN 图。已在 [`pems_mainline_stations()`](file:///E:/papers/nature/sensing-compressibility/sensingcompress/data/loaders/pems.py) 里固化这个过滤。

### 2.4 隐藏 bug：`.gitignore` 漏了初次提交里的代码
`.gitignore` 里 `data/` 这条规则太宽泛，匹配到了 `sensingcompress/data/`（这是**包目录**，不是数据目录），导致 `4feae75` 那次初始提交根本没把 `schema.py` 和 `data/__init__.py` 入库。**也就是说，过去 3 周写的所有代码从一个干净 clone 都跑不起来**——只是因为我们一直在同一个 `.venv` 里，掩盖了这个问题。

修法：`data/` → `/data/`（仅锚定仓库根目录）。已在 `b2d2569` commit 修。

## 3. 数字结果（投稿时引用用）

### NEON
- **API 站点总数**: 81（覆盖全美）
- **携带数据产品的站点数**: 81/81（全部活跃）
- **响应时间**: 单次 `/sites` 调用 < 1s
- **bounding box**: 完整美国大陆 + 阿拉斯加 + 波多黎各

### EPA AQS（加州 PM2.5 子集）
- **CA 州 88101 (PM2.5 FRM) daily 站点数**: 69（2024-01-01 到 2024-01-03）
- **行数**: 3,568（多个测量样本/站/天）
- **PM2.5 浓度范围**: -0.38 ~ 37.58 μg/m³（负值是 EPA 校准漂移，需后处理过滤）
- **响应时间**: ~3s（pure API 调用）
- **预估全美年度数据规模**: ~3,568 × (50/1) × (365/3) × (CA->US 倍率 ≈ 8) ≈ **170 万行/年**（足够小，可以全量入 HDF5）

### PeMS D04
- **Total stations**: 3,905
- **Mainline (ML)**: 2,291
- **Top 5 公路 ML 数**: US-101 (673) > I-80 (306) > I-680 (273) > I-880 (199) > I-580 (161)
- **方向分布**: N (755) ≈ S (744) > W (406) ≈ E (386) ——南北向占 65%（Bay Area 通勤主轴在南北方向，符合直觉）
- **车道数分布**: 4 lanes 是中位数（895 个站），最多 8 lanes（1 个站，应该是 Bay Bridge 段）
- **几何中心**: 37.77°N, 122.14°W（Hayward 附近）
- **bounding box**: 133 mi N-S × 89 mi E-W（Sonoma 到 Gilroy）
- **最近邻间距中位数 (Haversine)**: **33 米**

> 那个 33 米是**重要 finding**：同一物理站点经常有多个 lane detector，纬经度几乎相同。如果直接对 ID 做 K=1 NN 图，会得到一堆"自己连自己"的退化边。**Figure 1 PeMS 子图的拓扑构造必须先按经纬度去重或用 K≥5**。

## 4. 想法 / 疑问

### 关于通用 S 曲线（核心叙事）
1. NEON 81 站点跨越大陆尺度（数千公里），EPA 加州 69 站点跨越州尺度（数百公里），PeMS D04 2291 站点跨越**都市尺度**（~150 公里）。**3 个尺度差 1-2 个数量级**——如果"S 曲线坍缩"在真实数据上仍然成立，那是真正强的 universal claim。如果不成立，可能要把 §5.3 G4 的 fallback（降级 Nat Cities/PNAS）提前激活。
2. EPA 是**时空数据**，PeMS 也是**时空数据**，但 NEON 是**多模态生态数据**（土壤湿度、CO2 通量、生物多样性 ...）。要在 NEON 上跑 GSP 必须先决定**用哪个变量当 graph signal**。立项书写得是"重点 20 个高 SNR 站"，但具体变量没敲死。**这是一个未解决的设计决定**。

### 关于 Theorem 2
- Krause 2008 互信息贪心目前还是 TODO。在跑真实数据之前应该先在合成数据上数值验证（与 Theorem 1 的 E/D-optimal 做 benchmark），否则真实数据 + 未验证算法 = 双重风险。
- **关键问题**：Krause 的 MI 假设高斯先验。EPA PM2.5 是重尾的（log-normal-ish），NEON 生态变量更不像高斯。如果直接套 Krause 而效果差，会被审稿人针对。**需要 Phase 3 早期决定是否要写一个非高斯 MI 变体作为方法学贡献**。

### 关于 PeMS 数据获取节奏
- Metadata 一次性导出即可（很小，500 KB）。
- 但 5-min flow 数据每月每个 District ~50–200 MB，1 年 = 1–3 GB。要下载 365 天 × 5000 个 station 的明细很难——PeMS 只允许按月按 District 批量导出。
- **Phase 3 的实际策略**：先下载 **2024 全年 D04 hourly aggregated**（更小，~100 MB 量级），跑 Theorem 1 验证；如果通过，再考虑要不要 5-min 高频。

## 5. 下一步（Phase 3 候选）

按优先级：
1. **[实质性]** 实现 [`sensingcompress/selectors/mi.py`](file:///E:/papers/nature/sensing-compressibility/sensingcompress/selectors/mi.py)（Krause 2008 lazy greedy MI）+ 单元测试。在合成数据上与 D-optimal/E-optimal benchmark。
2. **[实质性]** 用 EPA 加州 2024 PM2.5 数据 + 69 站点 K-NN 图，跑 Theorem 1 验证（替换 [proto_fig1.py](file:///E:/papers/nature/sensing-compressibility/scripts/proto_fig1.py) 的 1 个合成拓扑为真实拓扑）。
3. **[基础设施]** 写 NEON 月度数据下载脚本（产品级别先选 1 个：表层土壤湿度 SWS 或 PM 大气浓度）。
4. **[基础设施]** 重新登录 PeMS，下载 2024 D04 daily aggregated，理解列结构后写 time-series loader。
5. **[战略]** 决定 NEON graph signal 用哪个变量（与领域专家咨询，立项书里没敲死）。
6. **[策略]** 按今天的"研究日志 5 部分"格式继续每日记录——写 Methods 时直接拼。

## 6. 当前 5 个目标系统的状态总览

| 系统 | 数据接通 | 拓扑可用 | Theorem 1 跑通 | Theorem 2 跑通 |
|---|:---:|:---:|:---:|:---:|
| PeMS (Bay Area 交通) | ✅ 元数据 | ✅ 2291 ML | ⏳ | ⏳ |
| EPA AQS (空气质量) | ✅ | ✅ 69 CA | ⏳ | ⏳ |
| NEON (生态) | ✅ | ✅ 81 站 | ⏳ | ⏳ |
| BattLeDIM (供水) | ⏳ 公开 zip | ⏳ | ⏳ | ⏳ |
| TAMU 合成电网 | ⏳ 邮件申请 | ⏳ | ⏳ | ⏳ |

**Phase 2 完成度**：3/5 系统数据通；0/5 系统跑过 Theorem 验证。**这是 Phase 3 的工作。**

---
*下次记录：Phase 3 启动当日。*
