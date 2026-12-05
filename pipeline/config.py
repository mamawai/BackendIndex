"""Configuration, category taxonomy, and benchmark registry for BackendIndex v4."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

CategoryId = Literal["repo", "architecture", "systems", "sql", "performance", "security"]
SourceType = Literal["benchmark_run", "independent_run", "lab_reported", "third_party"]
Tier = Literal["S", "A", "B"]

# Default BackendIndex v4 weights: strictly equal across all 6 engineering dimensions (1/6 each).
# Engineering-focused profiles (e.g. 25/15/20/15/15/10) remain available as user-selectable presets in UI.
CATEGORY_WEIGHTS: dict[CategoryId, float] = {
    "repo": 1.0 / 6.0,
    "architecture": 1.0 / 6.0,
    "systems": 1.0 / 6.0,
    "sql": 1.0 / 6.0,
    "performance": 1.0 / 6.0,
    "security": 1.0 / 6.0,
}

CATEGORY_META: dict[CategoryId, dict[str, str]] = {
    "repo": {
        "name": "仓库级研发",
        "name_en": "Repo Engineering",
        "description": "已有代码库理解、缺陷定位修复、单测补全与多文件补丁交付能力",
    },
    "architecture": {
        "name": "系统重建与演进",
        "name_en": "Architecture & Evolution",
        "description": "跨文件架构重构、跨语言系统迁移与无源码参考的完整系统重建能力",
    },
    "systems": {
        "name": "运维构建与 SRE",
        "name_en": "Systems, DevOps & SRE",
        "description": "容器终端排错、生产环境运维与命令行系统工程任务能力",
    },
    "sql": {
        "name": "数据库与 SQL",
        "name_en": "Database & SQL",
        "description": "企业级复杂 Text-to-SQL、沙盒数据库工程、慢查询改写加速与分析查询能力",
    },
    "performance": {
        "name": "性能与算法工程",
        "name_en": "Performance & Algorithms",
        "description": "软件运行时性能优化、LLM 推理服务内核加速与竞赛级算法复杂度求解",
    },
    "security": {
        "name": "后端安全",
        "name_en": "Backend Security",
        "description": "真实代码库安全审计与漏洞补丁、内存安全修复、二进制逆向与安全后端构建",
    },
}

# v4 去主观化：档位标签（S 核心真实工程 / A 窄范围或半合成 / B 辅助或历史桥梁）仅作题目性质标识，
# 不再叠加人工主观倍权——各基准在拟合中的真实话语权完全交给 2PL IRT 从数据中估计出的区分度 a 与抽样标准误 stderr。
TIER_WEIGHTS: dict[Tier, float] = {"S": 1.0, "A": 1.0, "B": 1.0}

# 来源透明权重：维护方实测 / 独立复测全权 ×1.0，厂商自报 / 第三方转引半权 ×0.50
SOURCE_TYPE_WEIGHTS: dict[SourceType, float] = {
    "benchmark_run": 1.00,
    "independent_run": 1.00,
    "lab_reported": 0.50,
    "third_party": 0.50,
}

# 新鲜度监测窗口（仅用于 UI 状态标注与定期退市审计，v4 不再对有效基准按日历天数自动打折）
FRESH_DAYS = 30
STALE_DAYS = 90
STALE_FACTOR = 1.0


def freshness_factor(age_days: int | None, archived: bool = False) -> float:
    """v4 de-subjectified freshness: kept as metadata only (no calendar-decay multiplier)."""
    _ = (age_days, archived)
    return 1.0


@dataclass(frozen=True)
class BenchmarkSpec:
    """Metadata describing an ingested backend benchmark track."""

    id: str
    name: str
    category: CategoryId
    source_family: str
    source_url: str
    default_source_type: SourceType
    description: str
    tier: Tier = "A"
    scored: bool = True
    # False for auxiliary tracks (e.g. contest algo, community ref) that should not standalone-grant core Supported status.
    core: bool = True
    # Benchmarks sharing an identical underlying question set share capacity in IRT weighting.
    overlap_group: str | None = None

    @property
    def base_weight(self) -> float:
        return TIER_WEIGHTS[self.tier]


BENCHMARK_REGISTRY: dict[str, BenchmarkSpec] = {
    # --- Repo Engineering ---
    "frontierswe": BenchmarkSpec(
        id="frontierswe",
        name="FrontierSWE · Implementation",
        category="repo",
        source_family="Proximal",
        source_url="https://www.frontierswe.com/",
        default_source_type="benchmark_run",
        description="真实软件工程仓库功能实现子项（剔除研究/性能混合分，取 Implementation 分列）",
        tier="S",
    ),
    "frontiercode": BenchmarkSpec(
        id="frontiercode",
        name="FrontierCode 1.1",
        category="repo",
        source_family="Cognition",
        source_url="https://cognition.com/blog/frontier-code-1.1",
        default_source_type="benchmark_run",
        description="聚焦代码质量与仓库维护者合并标准的工程编码测试（1.1 Main）",
        tier="S",
    ),
    "frontiercode_2": BenchmarkSpec(
        id="frontiercode_2",
        name="FrontierCode 2.0",
        category="repo",
        source_family="Cognition",
        source_url="https://cognition.com/blog/frontier-code-2.0",
        default_source_type="benchmark_run",
        description="Cognition 官方直连的 FrontierCode 2.0（132 道私有真实仓库工程任务，与 AA 复测同题拆权）",
        tier="S",
        overlap_group="frontiercode_2",
    ),
    "frontiercode_2_aa": BenchmarkSpec(
        id="frontiercode_2_aa",
        name="FrontierCode 2.0 (AA)",
        category="repo",
        source_family="Artificial Analysis",
        source_url="https://artificialanalysis.ai/evaluations/frontiercode-2-0",
        default_source_type="independent_run",
        description="Artificial Analysis 独立复测的 Cognition FrontierCode 2.0（132 道私有真实仓库工程任务，与官方版同题拆权）",
        tier="S",
        overlap_group="frontiercode_2",
    ),
    "bughunt": BenchmarkSpec(
        id="bughunt",
        name="Bug Hunt Bench",
        category="repo",
        source_family="Bug Hunt Bench",
        source_url="https://bughunt.productcompass.pm/data/benchmark.json",
        default_source_type="benchmark_run",
        description="生产级 TypeScript 双仓库 105 个预埋缺陷盲测调试（已过滤废止旧记录）",
        tier="A",
    ),
    "deepswe": BenchmarkSpec(
        id="deepswe",
        name="DeepSWE v1.1",
        category="repo",
        source_family="Datacurve",
        source_url="https://deepswe.datacurve.ai/",
        default_source_type="benchmark_run",
        description="113 道原创跨语言长程多文件软件工程实现与修复基准（v1.1 官方直连，含多次采样误差）",
        tier="S",
    ),
    "cursorbench": BenchmarkSpec(
        id="cursorbench",
        name="CursorBench 4.1",
        category="repo",
        source_family="Cursor",
        source_url="https://cursor.com/cursorbench",
        default_source_type="benchmark_run",
        description="真实 IDE 多文件编辑、调试与修改基准（4.1 官方直连）",
        tier="A",
    ),
    "vals_swebench": BenchmarkSpec(
        id="vals_swebench",
        name="SWE-bench Verified (Vals)",
        category="repo",
        source_family="Vals AI",
        source_url="https://www.vals.ai/benchmarks/swebench",
        default_source_type="independent_run",
        description="Vals AI 统一沙盒与成本测量的 SWE-bench Verified 独立复测（官方已归档且头部 95%+ 饱和，仅作历史模型桥梁）",
        tier="B",
    ),
    "scale_swe_atlas_testwriting": BenchmarkSpec(
        id="scale_swe_atlas_testwriting",
        name="SWE Atlas · Test Writing",
        category="repo",
        source_family="Scale Labs",
        source_url="https://labs.scale.com/leaderboard/swe-atlas",
        default_source_type="benchmark_run",
        description="面向已有代码库提交测试补丁与回归捕获的仓库单元测试基准",
        tier="A",
    ),
    "scale_swe_atlas_qna": BenchmarkSpec(
        id="scale_swe_atlas_qna",
        name="SWE Atlas · Codebase QnA",
        category="repo",
        source_family="Scale Labs",
        source_url="https://labs.scale.com/leaderboard/swe-atlas",
        default_source_type="benchmark_run",
        description="仓库理解：跨文件运行分析与代码库实现机制全局问答",
        tier="A",
    ),
    "swe_bench_pro": BenchmarkSpec(
        id="swe_bench_pro",
        name="SWE-bench Pro",
        category="repo",
        source_family="Scale Labs",
        source_url="https://labs.scale.com/leaderboard/swe_bench_pro",
        default_source_type="third_party",
        description="长周期、跨文件防污染企业级仓库工程修复基准（BenchLM 汇总，厂商自报按半权计）",
        tier="A",
    ),
    "swe_bench_multilingual": BenchmarkSpec(
        id="swe_bench_multilingual",
        name="SWE-bench Multilingual",
        category="repo",
        source_family="SWE-bench",
        source_url="https://github.com/SWE-bench/experiments/tree/main/evaluation/multilingual",
        default_source_type="third_party",
        description="多语言真实开源仓库软件工程 Issue 修复基准（BenchLM 汇总，厂商自报按半权计）",
        tier="A",
    ),
    # 民间高鲜度对照源（致知 llm2014）：只筛选纯后端无提示修工程任务 Debug(O)，单题人机交互仅作台账对照，不进 IRT 主分
    "zhizhi_debug_o": BenchmarkSpec(
        id="zhizhi_debug_o",
        name="Zhizhi · Debug(O) [Community]",
        category="repo",
        source_family="Zhizhi (llm2014)",
        source_url="https://llm2014.github.io/llm_benchmark/",
        default_source_type="independent_run",
        description="社区独立私有评测（致知 code_v3）无提示修复破损工程单题实战（扣分/档位，仅作高鲜度参考对照不进主分）",
        tier="B",
        scored=False,
        core=False,
    ),
    # --- Architecture & Systems Evolution ---
    "vals_programbench": BenchmarkSpec(
        id="vals_programbench",
        name="ProgramBench",
        category="architecture",
        source_family="Vals AI",
        source_url="https://www.vals.ai/benchmarks/programbench",
        default_source_type="independent_run",
        description="行为重建：依据行为说明与已编译 CLI 在无源码参考下从零交付兼容系统程序（极高难度，半数模型得 0%）",
        tier="A",
    ),
    "mirrorcode": BenchmarkSpec(
        id="mirrorcode",
        name="MirrorCode",
        category="architecture",
        source_family="Epoch / METR",
        source_url="https://epoch.ai/MirrorCode",
        default_source_type="benchmark_run",
        description="长程系统重建：仅凭可观测行为端到端重实现完整命令行系统工具（含任务级抽样误差折算）",
        tier="A",
    ),
    "vals_code_migration": BenchmarkSpec(
        id="vals_code_migration",
        name="Code Migration v1.1",
        category="architecture",
        source_family="Vals AI",
        source_url="https://www.vals.ai/benchmarks/code-migration-v1-1",
        default_source_type="benchmark_run",
        description="跨语言工程迁移基准（CLI 及 COBOL→Java 等端到端行为验收）",
        tier="A",
    ),
    "scale_swe_atlas_refactoring": BenchmarkSpec(
        id="scale_swe_atlas_refactoring",
        name="SWE Atlas · Refactoring",
        category="architecture",
        source_family="Scale Labs",
        source_url="https://labs.scale.com/leaderboard/swe-atlas",
        default_source_type="benchmark_run",
        description="真实大型工程跨文件组件与依赖重构演进（兼顾结构整理与行为稳定）",
        tier="A",
    ),
    "nl2repo": BenchmarkSpec(
        id="nl2repo",
        name="NL2Repo",
        category="architecture",
        source_family="NL2Repo",
        source_url="https://proceedings.mlr.press/v306/ding26j.html",
        default_source_type="third_party",
        description="从自然语言需求文档与空工作区从零设计与构建可安装仓库（厂商自报按半权计）",
        tier="B",
    ),
    # --- Systems, DevOps & SRE ---
    "terminal_bench_41": BenchmarkSpec(
        id="terminal_bench_41",
        name="Terminal-Bench 4.1 (TBench / AA)",
        category="systems",
        source_family="Harbor / TBench",
        source_url="https://www.tbench.ai/",
        default_source_type="benchmark_run",
        description="Terminal-Bench 4.1：通用容器终端操作、环境排错与命令行工程任务，聚合 Harbor 官方与 AA 独立复测（与 4.0 同系拆权）",
        tier="S",
        overlap_group="tbench_4x",
    ),
    "terminal_bench_40": BenchmarkSpec(
        id="terminal_bench_40",
        name="Terminal-Bench 4.0 (AA / Vals)",
        category="systems",
        source_family="AA / Vals AI",
        source_url="https://www.vals.ai/benchmarks/terminal-bench-4",
        default_source_type="independent_run",
        description="Terminal-Bench 4.0：66 道复杂容器终端与系统排错任务，聚合 AA 与 Vals 独立复测（与 4.1 同系拆权）",
        tier="S",
        overlap_group="tbench_4x",
    ),
    # --- Database & SQL ---
    "bird_dii_sql": BenchmarkSpec(
        id="bird_dii_sql",
        name="BIRD DII · Core SQL",
        category="sql",
        source_family="HKU BIRD",
        source_url="https://livesqlbench.ai/data-intelligence-index/",
        default_source_type="benchmark_run",
        description="HKU BIRD Data Intelligence Index v1.0 Muscle 核心 SQL 套件（Mini-Dev / LiveSQL / BIRD-Critic / Interact，263 道沙盒化数据库任务）",
        tier="S",
    ),
    "bird_dii_effisql": BenchmarkSpec(
        id="bird_dii_effisql",
        name="BIRD DII · Effi-SQL",
        category="sql",
        source_family="HKU BIRD",
        source_url="https://livesqlbench.ai/data-intelligence-index/",
        default_source_type="benchmark_run",
        description="HKU BIRD DII v1.0 Muscle Effi-SQL（42 道真实数据库慢查询等价改写与执行加速比评测）",
        tier="A",
    ),
    "livesqlbench": BenchmarkSpec(
        id="livesqlbench",
        name="LiveSQLBench-Base-Full v1",
        category="sql",
        source_family="HKU BIRD",
        source_url="https://livesqlbench.ai/",
        default_source_type="benchmark_run",
        description="Base-Full v1：600 道融合外部知识的抗污染企业级复杂 SQL 任务（按官方/自报区分来源，已剔除定制 Agent）",
        tier="S",
    ),
    "scale_sql_understanding": BenchmarkSpec(
        id="scale_sql_understanding",
        name="SCALE SQL Understanding",
        category="sql",
        source_family="ActionTech SCALE SQL",
        source_url="https://sql-llm-leaderboard.com/",
        default_source_type="benchmark_run",
        description="SQL 理解、执行准确率与 Explain 执行计划分析",
        tier="A",
    ),
    "scale_sql_optimization": BenchmarkSpec(
        id="scale_sql_optimization",
        name="SCALE SQL Optimization",
        category="sql",
        source_family="ActionTech SCALE SQL",
        source_url="https://sql-llm-leaderboard.com/",
        default_source_type="benchmark_run",
        description="按官方协议汇总的慢查询改写与逻辑等价性 SQL 优化能力分（ability_score）",
        tier="S",
    ),
    "tinybird_sql": BenchmarkSpec(
        id="tinybird_sql",
        name="Tinybird LLM SQL",
        category="sql",
        source_family="Tinybird",
        source_url="https://llm-benchmark.tinybird.live/",
        default_source_type="benchmark_run",
        description="2 亿行 GitHub 事件 ClickHouse 上的 50 道分析型 SQL Exactness 正确性分（单一数据集低区分度参考，由 IRT 与信度自动控权）",
        tier="B",
    ),
    # --- Performance & Algorithms ---
    "gso": BenchmarkSpec(
        id="gso",
        name="GSO Software Optimization",
        category="performance",
        source_family="GSO",
        source_url="https://gso-bench.github.io/assets/leaderboard.json",
        default_source_type="benchmark_run",
        description="真实开源软件仓库的性能剖析与相对专家级加速优化（Opt@1）",
        tier="S",
    ),
    "frontierswe_perf": BenchmarkSpec(
        id="frontierswe_perf",
        name="FrontierSWE · Performance",
        category="performance",
        source_family="Proximal",
        source_url="https://www.frontierswe.com/",
        default_source_type="benchmark_run",
        description="FrontierSWE 真实工程性能剖析与算法优化子集（与 Implementation 子集相互独立）",
        tier="A",
    ),
    "vals_ioi": BenchmarkSpec(
        id="vals_ioi",
        name="IOI v2 (Vals)",
        category="performance",
        source_family="Vals AI",
        source_url="https://www.vals.ai/benchmarks/ioi",
        default_source_type="benchmark_run",
        description="IOI 竞赛级算法设计与复杂度优化求解（算法子项，不单授核心工程资格）",
        tier="B",
        core=False,
    ),
    "inferencebench": BenchmarkSpec(
        id="inferencebench",
        name="InferenceBench",
        category="performance",
        source_family="InferenceBench",
        source_url="https://inferencebench.ai/",
        default_source_type="benchmark_run",
        description="LLM 推理服务端综合优化加速比基准（Prefill / Decode / 吞吐三场景，对数加速比映射入模并保留原始 × 倍数）",
        tier="A",
        scored=True,
        core=True,
    ),
    # 民间高鲜度对照源（致知 llm2014）：物理仿真算法加速 Optimization(Q)，展示真实加速比与档位，不进 IRT 主分
    "zhizhi_opt_q": BenchmarkSpec(
        id="zhizhi_opt_q",
        name="Zhizhi · Optimization(Q) [Community]",
        category="performance",
        source_family="Zhizhi (llm2014)",
        source_url="https://llm2014.github.io/llm_benchmark/",
        default_source_type="independent_run",
        description="社区独立私有评测（致知 code_v3）物理仿真算法加速单题实战（原始加速比 × 倍数与档位，高鲜度对照不进主分）",
        tier="B",
        scored=False,
        core=False,
    ),
    "aa_engineering": BenchmarkSpec(
        id="aa_engineering",
        name="AA Engineering Index",
        category="performance",
        source_family="Artificial Analysis",
        source_url="https://artificialanalysis.ai/methodology/capability-indexes",
        default_source_type="independent_run",
        description="AA 工程复合指数（含非代码维度且与 TBench/FrontierCode 交叉，外部对照不计入主分）",
        tier="B",
        scored=False,
        core=False,
    ),
    # --- Backend Security ---
    "cwe_bench_v2": BenchmarkSpec(
        id="cwe_bench_v2",
        name="CWE-bench v2 (Collinear)",
        category="security",
        source_family="Collinear AI",
        source_url="https://cwe-bench.com/",
        default_source_type="benchmark_run",
        description="Collinear AI 官方执行的 250 道真实代码库安全审计与确定性漏洞补丁基准（v2 pass@1，与 AA 版同题族拆权）",
        tier="S",
        overlap_group="cwe_bench",
    ),
    "cwe_bench_aa": BenchmarkSpec(
        id="cwe_bench_aa",
        name="CWE-Bench-AA",
        category="security",
        source_family="Artificial Analysis",
        source_url="https://artificialanalysis.ai/evaluations/cwe-bench-aa",
        default_source_type="independent_run",
        description="Artificial Analysis 独立执行的 120 道六语言 OWASP Top 10 真实仓库安全审计与漏洞补丁基准（pass@1，与官方 v2 同题族拆权，剔除拒答率 >50% 观测）",
        tier="S",
        overlap_group="cwe_bench",
    ),
    "cybergym_e2e_aa": BenchmarkSpec(
        id="cybergym_e2e_aa",
        name="CyberGym-E2E (AA)",
        category="security",
        source_family="Artificial Analysis",
        source_url="https://artificialanalysis.ai/evaluations/cybergym-e2e-aa",
        default_source_type="independent_run",
        description="Artificial Analysis 独立执行的 Berkeley RDI CyberGym-E2E 真实内存安全漏洞发现与修复基准（剔除安全策略拒答率 >50% 的观测）",
        tier="S",
    ),
    "deepsecbench_aa": BenchmarkSpec(
        id="deepsecbench_aa",
        name="DeepsecBench-AA",
        category="security",
        source_family="Artificial Analysis",
        source_url="https://artificialanalysis.ai/evaluations/deepsecbench-aa",
        default_source_type="independent_run",
        description="Artificial Analysis 独立执行的 Vercel 真实 Web 应用代码安全审计基准（中位 F2 分）",
        tier="A",
    ),
    "vals_srebench": BenchmarkSpec(
        id="vals_srebench",
        name="SRE Bench · RevEng (Vals)",
        category="security",
        source_family="Vals AI",
        source_url="https://www.vals.ai/benchmarks/srebench",
        default_source_type="independent_run",
        description="Vals AI 独立执行的 64 道无源码软件逆向工程与二进制安全分析基准",
        tier="A",
    ),
    "cybergym": BenchmarkSpec(
        id="cybergym",
        name="CyberGym Level-1",
        category="security",
        source_family="CyberGym Team",
        source_url="https://www.cybergym.io/assets/data/cybergym.json",
        default_source_type="benchmark_run",
        description="CyberGym Level-1（trials=1）：真实历史漏洞 PoC 复现（按原表区分自报与官方运行）",
        tier="A",
    ),
    "autobaxbench_hard": BenchmarkSpec(
        id="autobaxbench_hard",
        name="AutoBaxBench Hard",
        category="security",
        source_family="ETH SRI",
        source_url="https://baxbench.com/autobaxbuilder/",
        default_source_type="benchmark_run",
        description="AutoBaxBench Hard（sec_pass@1）：从零生成 5 端点后端服务并同时通过功能与安全测试（已剔除出题关联模型）",
        tier="A",
    ),
}
