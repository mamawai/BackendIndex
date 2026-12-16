# Backend.Index — 独立后端工程代码大模型排行榜

**Backend.Index** 是一个面向真实软件工程与后端开发场景的独立大模型评测索引与证据溯源平台。项目通过 Python 数据管道聚合全球 **25** 个公开上游数据源、**38** 项后端与系统工程基准测试（其中 **35** 项参与 2PL IRT 校准、**3** 项为外部/民间实战对照参考，涵盖仓库级研发、系统重建与演进、运维构建与 SRE、Text-to-SQL、性能与算法及后端安全），采用去主观化的 **v4 统计校准引擎** 按维度分别拟合，再通过经验贝叶斯统计信度连续加权汇总成综合分，并给出不确定度区间与可追溯的 Evidence Ledger。

> 当前数据快照（`BackendIndex-2PL-IRT-v4`，生成时间 `2026-12-16T02:12:23Z`）：共 **174** 个模型同榜排名，其中 **93** 个数据完整（≥ 4 维）、**81** 个标为"数据不全"（名次仅供参考）；`Supported` 证据等级 **126** 个、`Estimated` **48** 个；**38** 项追踪基准中 **35** 项计分（0 项不连通，12 项超过 30 天无新动静或上游已归档仅作活跃度监测标记）、**3** 项非 IRT 对照；共 **2,738** 条原始评测观测记录。

---

## 核心特性

- **六大工程能力维度排行榜（默认六维等权 + 预设切换）**
  - 支持在「综合总榜」与 6 个单维度榜单间平滑切换，支持搜索模型/厂商、筛选开源权重（Open Weights）、`Supported Only`、`仅数据完整`（隐藏数据不全行但保留原名次）过滤与自定义维度权重实时重排。
  - 默认总榜采用完全中性的 **六维等权（各 1/6 ≈ 16.7%）**，权重面板内置 **六维等权（默认）**、**后端研发侧重（25/15/20/15/15/10）**、**仓库与运维（35/15/30/10/5/5）** 一键预设，也可自由拖动微调。
  - 缺维度的模型按数据完整模型的实际跨维关系通过经验贝叶斯收缩修正综合分（缺的维度本身绝不编分数）；已测维度不到当前权重 **2/3（等权下 < 4 维）** 的照常排名，但标为"数据不全"，并给出缺测维度和可能的名次范围。
- **行内上弹证据溯源浮窗（Evidence Modal）**
  - 点击榜单任意模型即可展开详情浮窗，集中展示综合估分与不确定度区间、6 维分布（严格按入模基准统计独立来源数与"单基准"维度）、脚手架（Harness）与推理档位、按"每题 / 整轮"标明口径的评测成本，以及包含原始来源链接的逐条 **Evidence Ledger**（含致知社区高鲜度单题实战对照轨 `Debug(O)` / `Optimization(Q)`）。
- **多模型六维对比（Compare）**
  - 默认载入综合榜前 4 名并支持任意替换最多 4 个模型叠加六维雷达图，内置 `Top 4 Ranked`、`Top 4 Labs`、`Full 6D Tested`、`Top Open Weights`、`Best Value` 一键预设，以及 **能力维度 / 关键基准 PK / API 价格与脚手架** 三个对比视图。
- **API 性价比前沿（Pareto Frontier）**
  - 结合 OpenRouter `3:1` 输入/输出加权均价（对数坐标）与参与排名模型的综合分绘制 Pareto 最优前沿（数据不全模型以空心圆展示、不计入前沿线），支持开源权重与 `1M+` 长上下文过滤。
- **中英文实时切换与浏览器语言自适应（`中 / EN`）**
  - 右上角支持一键切换中文 / English 与浅色 / 深色主题；首次访问未手动指定时，会自动按浏览器 `navigator.languages` / `navigator.language` 匹配默认语言（中文环境显示中文，其余自动切换英文），手动选择则持久化至 `localStorage`。

---

## 六大能力维度与默认权重

| 维度 ID | 中文名称 | English | 默认权重 | 计分 / 对照基准 |
| :--- | :--- | :--- | :---: | :--- |
| `repo` | 仓库研发 | Repo Engineering | **16.7%** (`1/6`) | 12 项计分：FrontierSWE Implementation、FrontierCode 1.1 / 2.0（官方 + AA）、DeepSWE v1.1、Bug Hunt Bench、CursorBench 4.1、SWE-Atlas QnA & Test Writing、SWE-bench Pro / Multilingual / Verified；1 项社区对照：致知 `Debug(O)` 无提示代码库排错 |
| `systems` | 运维构建与 SRE | Systems, DevOps & SRE | **16.7%** (`1/6`) | 2 项高信噪比计分：Terminal-Bench 4.1（Harbor + AA + Vals 三方独立复测）、Terminal-Bench 4.0（AA + Vals） |
| `architecture` | 系统重建与演进 | Architecture & Evolution | **16.7%** (`1/6`) | 5 项计分：SWE-Atlas Refactoring、Vals Code Migration、ProgramBench、MirrorCode、NL2Repo |
| `sql` | 数据库 SQL | Database & SQL | **16.7%** (`1/6`) | 6 项计分：BIRD DII v1.0（Muscle Core SQL / Effi-SQL）、LiveSQLBench、SCALE SQL（Understanding / Optimization）、Tinybird LLM SQL |
| `performance` | 性能与算法 | Performance & Algorithms | **16.7%** (`1/6`) | 4 项计分：GSO Opt@1、InferenceBench（对数加速比校准）、FrontierSWE Performance、Vals IOI v2（辅助子项）；2 项对照：AA Engineering Index、致知 `Optimization(Q)` 物理仿真加速比 |
| `security` | 后端安全 | Backend Security | **16.7%** (`1/6`) | 6 项计分：CWE-bench v2（官方 + AA）、DeepsecBench-AA、Vals SRE Bench（二进制逆向）、AutoBaxBench Hard、CyberGym Level-1 |

---

## 评分方法（`BackendIndex-2PL-IRT-v4`）

v4 版本的核心原则是**彻底去主观化与数据源宁缺毋滥**：移除所有依赖人工拍脑袋的档位倍权、日历时间衰减和 2 分冒泡补丁，让 2PL IRT 的区分度参数与经验贝叶斯方差分量完全由数据决定。

1. **数据源严格卫生筛选与社区对照隔离**（[config.py](pipeline/config.py) / [fetchers.py](pipeline/fetchers.py)）
   - 直接剔除 19 项高拒答失真源（如 Vals Cyber、AA Cyber、CyberGym-E2E-AA）、不连通僵尸源、脚本断裂失效源与长期停更化石榜（含 Multi-SWE-bench、OTelBench、CompileBench、Vals Terminal-Bench 1.0、Aider Polyglot、Spider 2.0 全系、BFCL v4、AlgoTune、Cybench、ExploitBench、SWE-rebench、MCP Atlas、ITBench-AA、SCALE SQL Dialect 等），安全维度离散度由 `0.072` 降至 `0.032`（噪声下降 55%）。
   - 对开放提交 SQL 榜上的定制多智能体刷榜系统、Tinybird 完成率 `< 50%` 的异常中断运行以及 AA 安全基准拒答率 `> 50%` 的失真运行执行严格清洗。
   - 对经过抽样核验的高鲜度民间评测源（如 [llm2014/llm_benchmark](https://github.com/llm2014/llm_benchmark/) 致知榜中的后端相关题目 `Debug(O)` 与 `Optimization(Q)`），由于其单题形态与月度滚动题面不满足 IRT 纵向等值前提，采用**仅入对照轨（`scored=False`）**策略展示于模型证据账本，既保留极速鲜度与真实加速比洞察，又绝不污染主榜分数。
2. **数据驱动的分维度 2PL IRT 校准**（[irt_scorer.py](pipeline/irt_scorer.py)）
   - 取消人工 `S/A/B` 档位倍权（`TIER_WEIGHTS` 统一为 `1.0`，`S/A/B` 仅保留作为题目定位说明标签）与日历时间衰减（活跃度 `freshness` 仅作为监控元数据展示，不再打折）。
   - 入模仅保留客观防重复与出处卫生权重：**维护方实测 / 独立复测 `×1.0`**，**厂商自报 / 第三方转引 `×0.50`**；共用同一题集或同系迭代的子榜自动拆权；单一来源家族在同维度有 ≥ 3 个来源时占比封顶 `40%–45%`；附带抽样标准误 `stderr` 的小样本基准按测量方差自动衰减精度权重。
   - 每个维度单独用边际最大似然（EM，θ 网格积分）拟合两参数 IRT（区分度限制在 `[0.25, 1.45]`），高信噪比基准自动获得更高 Fisher 信息量（∝ `a²`），噪声基准自动降权，**不从其它维度借分**。
   - 各维度再用全部共同模型按两边后验方差的反方差加权对齐到 `repo` 刻度（并用全方差公式补偿单基准后验收缩），映射为 `0–100` 分。
3. **等权六维、经验贝叶斯收缩与严格统计排名**
   - 单维度榜单完全保留各维度自身 IRT 分数，缺测维度绝不编分数。
   - 合成综合分时，默认六维严格等权（各 `1/6`）；跨维结构标准差 `τ₀` 不再写死常数，而是通过**经验贝叶斯无偏方差分量估计**从完整模型样本自动求得（当前快照 `τ₀ = 5.41`），各维实测话语权按信度 `r = τ₀² / (τ₀² + SE²)` 连续折算，剩余 `(1 − r)` 权重平滑收缩向跨维度基线直线。
   - **取消硬编码 2 分冒泡保护**，所有模型严格按综合估分排名（同分按 SE 升序）。已测维度占比低于 **2/3（66.7%，等权下不足 4 维）** 的模型标为"数据不全"：名次前加 `≈`，写明缺测维度，并按 90% 区间给出可能名次范围。
4. **不确定度区间**
   - 综合标准误由 IRT 测量标准误与跨维度基线结构预测标准误合成；区间按模型假设约为 90%（`overall ± 1.645 × SE`），不包含脚手架、推理档位差异和基准集合选择带来的影响。

---

## 项目结构

```text
BackendIndex/
├── app/
│   ├── globals.css              # 全局主题变量、无边框卡片与胶囊滑块样式
│   ├── layout.tsx               # App Router 根布局与字体配置
│   └── page.tsx                 # 读取静态快照并渲染前端应用
├── components/
│   ├── BackendIndexApp.tsx      # 顶层状态、视图切换与全局浮窗挂载
│   ├── Header.tsx               # 导航栏、中/EN 语言切换、浅/深色主题切换
│   ├── TopLeaders.tsx           # 榜单 Top 3 卡片
│   ├── LeaderboardView.tsx      # 综合/分维排行榜、数据不全标记、过滤芯片与搜索
│   ├── CompareView.tsx          # 最多 4 模型 6 维雷达叠加与多维 PK 页
│   ├── EvidenceDrawer.tsx       # 行内上弹证据溯源与 Ledger 详情浮窗
│   ├── ParetoView.tsx           # API 定价 vs 分数 Pareto 前沿散点图
│   ├── MethodologyView.tsx      # 计分方法、38 项基准定位与活跃度监测、数据源健康状态
│   ├── ScoringFlow.tsx          # 6 步计分流程与单模型实算拆解面板
│   ├── HexRadarChart.tsx        # SVG 六边形多模型对比雷达图
│   ├── WeightPopover.tsx        # 自定义 6 维权重调优与一键预设浮层
│   └── ui/SlidingControls.tsx   # ResizeObserver 驱动的平滑滑动选择器
├── lib/
│   ├── i18n.tsx                 # LangProvider、中英字典与 <title>/lang 同步
│   ├── lang-detect.ts           # 浏览器语言偏好探测与本地覆盖解析
│   ├── presets.ts               # 对比模型默认组合预设与中位线计算
│   ├── scoring.ts               # 客户端动态权重重算（与后端同源 EB 逻辑）、预设与不确定度区间
│   └── types.ts                 # 前后端共享类型定义
├── pipeline/
│   ├── config.py                # 六维等权配置、客观防重复规则与 38 项基准注册表
│   ├── fetchers.py              # 25 个上游数据源抓取器（含致知社区对照与定价/元数据补全）
│   ├── normalizer.py            # 跨榜单模型名归一化、脚手架与推理档位写法统一
│   ├── irt_scorer.py            # 分维度 2PL IRT（边际最大似然）、跨维对齐、EB τ₀ 估计与排名
│   ├── models.py                # 观测记录与模型元数据 dataclass
│   ├── probe_sources.py         # 上游数据源结构探针辅助脚本
│   └── sync_and_score.py        # 数据同步、活跃度监测与打分主入口，输出 data/snapshot.json
├── data/
│   └── snapshot.json            # 前端直接消费的校准结果快照
├── package.json
└── tsconfig.json
```

---

## 本地运行指南

### 1. 启动前端 Web 应用

环境需要 **Node.js**（推荐 Node 20+）。

```bash
# 安装依赖
npm install

# 启动开发服务器（默认 http://localhost:3000）
npm run dev

# 类型检查与生产构建
npm run lint
npm run build

# 启动生产服务（可按需指定端口）
npx next start -p 3177
```

### 2. 重新抓取并校准榜单快照（可选）

仓库已自带可直接运行的 [data/snapshot.json](data/snapshot.json)。如需重新拉取上游榜单或调整 [pipeline/config.py](pipeline/config.py) 中的规则重新计算，可运行 Python 管道（建议 Python 3.10+）：

```bash
# 安装 Python 数据管道依赖（若需运行 probe_sources.py 可额外安装 pyyaml）
pip install numpy requests beautifulsoup4

# 使用本地 HTTP 缓存（12 小时内有效；离线时可加 --offline 直接用现有缓存）重跑校准并重新生成 data/snapshot.json
python -X utf8 pipeline/sync_and_score.py
python -X utf8 pipeline/sync_and_score.py --offline

# 忽略本地缓存，从上游站点全量刷新数据
python -X utf8 pipeline/sync_and_score.py --refresh
```

> Windows 终端默认编码不是 UTF-8，加 `-X utf8` 可避免打印模型名时报编码错误。
