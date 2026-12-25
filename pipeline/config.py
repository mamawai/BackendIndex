"""What the board measures: areas with fixed weights, admission rules, and the registry of benchmarks."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

CategoryId = Literal["code", "systems", "security"]
SourceType = Literal["benchmark_run", "independent_run", "lab_reported"]

# 固定权重 = 开发者的时间实际花在哪：下面两份调查取平均，再凑成 5 的整数倍
CATEGORY_WEIGHTS: dict[CategoryId, float] = {"code": 0.50, "systems": 0.35, "security": 0.15}

# 各项活动占工作时间的百分比，只留和三个维度沾边的；沟通、文档、前端体验这些不算
WEIGHT_SOURCES: list[dict[str, Any]] = [
    {
        "name": "IDC, 2024",
        "url": "https://www.infoworld.com/article/3831759/developers-spend-most-of-their-time-not-coding-idc-report.html",
        "zh": "各类软件开发者，按一个月里各项工作占的时间估算",
        "en": "Software developers of all kinds, estimating a typical month",
        # 写应用 16 + 需求和测试用例 14；CI/CD 12 + 应用性能 12 + 部署 12 + 基础设施监控 11；安全 13
        "hours": {"code": 30.0, "systems": 47.0, "security": 13.0},
    },
    {
        "name": "Microsoft, 2025",
        "url": "https://arxiv.org/abs/2502.15287",
        "zh": "微软内部 484 名开发者，按一周里各项工作占的时间填报",
        "en": "484 developers inside Microsoft, reporting their actual week",
        # 从论文图 2 读出：设计 8.9 + 编码 13.8 + 评审 5.9 + 重构 5.3 + 调试 11.1 + 写测试 4.8；
        # 环境 3.8 + 监控 3.0 + 线上问题 7.4；安全合规 11.4
        "hours": {"code": 49.8, "systems": 14.2, "security": 11.4},
    },
]

CATEGORY_META: dict[CategoryId, dict[str, str]] = {
    # 修缺陷、加功能、补测试、重构、迁移，或者从零写出一整个程序
    "code": {"zh": "写代码", "en": "Code"},
    # 写 SQL、搭数据管道、在终端里独立干活、救线上故障、给数据库和服务提速
    "systems": {"zh": "数据与系统", "en": "Data & systems"},
    # 审出真实代码里的漏洞并修好，写出经得起攻击的服务
    "security": {"zh": "安全", "en": "Security"},
}

# 发布超过 9 个月的模型不收
MAX_MODEL_AGE_DAYS = 274
# 一项测试测过的最新模型要是在 90 天以前发布的，就当它停更了，不计分
MAX_TEST_AGE_DAYS = 90
# 没攒够成绩的新模型，发布 45 天内列在"等成绩"里
PENDING_DAYS = 45
# 用不上的模型，不上榜
UNAVAILABLE = {
    # 厂商停用了，请求会转给更新的模型：https://ai.google.dev/gemini-api/docs/deprecations
    "gemini-4-argon",
    "gemini-3-7-flash",
    "gemini-3-5-flash",
    # https://www.alibabacloud.com/en/notice/model_studio_update_notice_for_qwen38max_models_863
    "qwen-3-8-max",
    # 预览版，正式版已经出来了
    "step-5-preview",
    "mistral-large-4-preview",
    "hy4-preview",
    # 还没训练完的内部版本，只有 Artificial Analysis 测过，外面用不到
    "beam-2-0-pre-rl-checkpoint",
    # 只给挑中的机构用，外面用不到
    # https://siliconangle.com/2026/12/16/google-launches-gemini-titanium-cybersecurity-model-and-two-new-gemini-live-voice-models/
    "gemini-titanium",
    # https://www.neowin.net/news/openai-introduces-gpt-ada-a-powerful-new-ai-model-you-cant-access-yet/
    "gpt-ada",
}


@dataclass(frozen=True)
class BenchmarkSpec:
    """One benchmark as run by one evaluator."""

    id: str
    name: str
    short: str
    category: CategoryId
    source_family: str
    source_url: str
    zh: str
    en: str
    # False = 题目不公开，没法核对题目本身
    public_tasks: bool = True
    # 同一套题换人重跑、换版本重判，都指向主基准的 id，合起来只算一份证据
    task_set: str | None = None
    # 出题方自家也做模型的，写上厂商名：它给自家模型测的分按自报处理
    runner_lab: str | None = None


_SPECS: list[BenchmarkSpec] = [
    # ---- 写代码 ----
    BenchmarkSpec(
        id="frontiercode_2",
        name="FrontierCode 2.0",
        short="FrontierCode",
        category="code",
        source_family="Cognition",
        source_url="https://cognition.com/blog/frontier-code-2.0",
        runner_lab="Cognition",
        zh="真实仓库里的工程任务，测试要过，还要达到维护者愿意合并的标准",
        en="Engineering tasks in real repositories. The tests must pass and a maintainer must be willing to merge the change",
        public_tasks=False,
    ),
    BenchmarkSpec(
        id="frontiercode_2_aa",
        name="FrontierCode 2.0 (Artificial Analysis)",
        short="FrontierCode",
        category="code",
        source_family="Artificial Analysis",
        source_url="https://artificialanalysis.ai/evaluations/frontiercode-2-0",
        zh="同一套题，由 Artificial Analysis 独立重跑",
        en="The same tasks, rerun independently by Artificial Analysis",
        public_tasks=False,
        task_set="frontiercode_2",
    ),
    BenchmarkSpec(
        id="senior_swe_bench",
        name="Senior SWE-Bench",
        short="Senior SWE",
        category="code",
        source_family="Snorkel, Princeton, UW-Madison",
        source_url="https://senior-swe-bench.snorkel.ai/",
        zh="真实后端项目里的疑难问题，比如高负载下任务重复触发、权限查询太慢，用隐藏测试判对错",
        en="Hard problems in real backend projects, such as jobs firing twice under load or slow permission queries, judged by hidden tests",
    ),
    BenchmarkSpec(
        id="swe_rebench",
        name="SWE-rebench, final release",
        short="SWE-rebench",
        category="code",
        source_family="SWE-rebench",
        source_url="https://swe-rebench.com",
        zh="2026 年 7 到 10 月新合并的真实改动，模型没见过答案，用隐藏测试判对错",
        en="Real changes merged between July and October 2026, too recent to have been memorised, judged by hidden tests",
    ),
    BenchmarkSpec(
        id="frontierswe",
        name="FrontierSWE 2",
        short="FrontierSWE",
        category="code",
        source_family="Proximal",
        source_url="https://www.frontierswe.com/",
        zh="每题限时 20 小时的大工程：用 SQLite 做底层实现 PostgreSQL 服务器、用 Zig 重写 git、给编译器后端提速",
        en="Large projects with a 20-hour budget each: a PostgreSQL server on top of SQLite, git in Zig, a faster compiler backend",
    ),
    BenchmarkSpec(
        id="sudo_l7",
        name="sudo L7",
        short="sudo L7",
        category="code",
        source_family="Surge AI",
        source_url="https://surgehq.ai/benchmarks/sudo-l7",
        zh="多数取自不公开的生产仓库，按资深工程师写的标准评判",
        en="Mostly private production repositories, graded against criteria written by senior engineers",
        public_tasks=False,
    ),
    BenchmarkSpec(
        id="bughunt",
        name="Bug Hunt Bench",
        short="Bug Hunt",
        category="code",
        source_family="Paweł Huryn",
        source_url="https://bughunt.productcompass.pm/",
        zh="两个真实 TypeScript 项目里埋了 105 个缺陷，看能找到并修好多少",
        en="Find and fix 105 bugs planted in two real TypeScript projects, graded blind",
        public_tasks=False,
    ),
    BenchmarkSpec(
        id="swe_atlas",
        name="SWE Atlas 1.1",
        short="SWE Atlas",
        category="code",
        source_family="Scale AI",
        source_url="https://labs.scale.com/leaderboard/swe-atlas",
        zh="在 MinIO、Grafana 这类真实项目里跨文件重构、补测试，并讲清楚代码是怎么运行的",
        en="Cross-file refactoring, writing tests and explaining how the code runs, in real projects such as MinIO and Grafana",
    ),
    BenchmarkSpec(
        id="cursorbench",
        name="CursorBench 4.1",
        short="CursorBench",
        category="code",
        source_family="Cursor",
        source_url="https://cursor.com/cursorbench",
        # Cursor 已归 xAI，页面上写着 "Cursor is now Grok Build"
        runner_lab="xAI",
        zh="来自真实 Cursor 会话的多文件修改和调试",
        en="Multi-file editing and debugging taken from real Cursor sessions",
        public_tasks=False,
    ),
    BenchmarkSpec(
        id="code_migration",
        name="Code Migration 1.1",
        short="Migration",
        category="code",
        source_family="Vals AI",
        source_url="https://www.vals.ai/benchmarks/code-migration-v1-1",
        zh="把现成系统迁到另一种语言，其中四分之一是 COBOL 到 Java",
        en="Moving working systems to another language; a quarter of it is COBOL to Java",
        public_tasks=False,
    ),
    BenchmarkSpec(
        id="vibe_code",
        name="Vibe Code Bench 1-100",
        short="Vibe Code",
        category="code",
        source_family="Vals AI",
        source_url="https://www.vals.ai/benchmarks/vcb-1-100-v1-1",
        zh="50 个能用的 Web 应用，每个连着提最多十个互相牵连的需求，看数据模型和权限会不会改坏",
        en="Up to ten dependent change requests on each of 50 working web apps, watching whether data models and permissions survive",
        public_tasks=False,
    ),
    BenchmarkSpec(
        id="programbench",
        name="ProgramBench",
        short="ProgramBench",
        category="code",
        source_family="Vals AI",
        source_url="https://www.vals.ai/benchmarks/programbench",
        zh="不给源码，只看文档和编译好的程序，从零重写一个行为一致的版本",
        en="Rebuild a program with identical behaviour from its documentation and compiled binary, without the source",
    ),
    BenchmarkSpec(
        id="mirrorcode",
        name="MirrorCode",
        short="MirrorCode",
        category="code",
        source_family="Epoch AI, METR",
        source_url="https://epoch.ai/MirrorCode",
        zh="只凭能观察到的行为，把整个命令行工具重新实现一遍",
        en="Reimplement a whole command-line tool from observed behaviour alone",
    ),
    BenchmarkSpec(
        id="agents_on_rails",
        name="Agents on Rails",
        short="Rails",
        category="code",
        source_family="Rails Foundation",
        source_url="https://rubyonrails.org/ai",
        zh="在真实的 Rails 应用里做功能、救慢任务、分几次上线完成迁移，比如给老数据补上租户字段、让 webhook 只发一次。只取功能题和多步题",
        en="Features, slow jobs and multi-deploy migrations in real Rails apps, such as backfilling a tenant column or sending webhooks exactly once. Only the feature and multi-step tasks are used",
    ),
    BenchmarkSpec(
        id="requesty",
        name="Requesty coding benchmark",
        short="Requesty",
        category="code",
        source_family="Requesty",
        source_url="https://www.requesty.ai/coding-benchmark",
        zh="129 个真实改动，取自一家公司自己的 Go 后端：路由、计费、统计，用隐藏测试判对错",
        en="129 real changes to one company's own Go backend, covering routing, billing and analytics, judged by hidden tests",
        public_tasks=False,
    ),
    BenchmarkSpec(
        id="real_swe",
        name="Real-SWE 1.1",
        short="Real-SWE",
        category="code",
        source_family="Specific",
        source_url="https://realswe.com/",
        zh="在真实公司的私有代码库里改计费、算税、迁移客户，每题做五遍",
        en="Billing, tax and customer migration work in real companies' private codebases. Five attempts at each task",
        public_tasks=False,
    ),
    BenchmarkSpec(
        id="livebench",
        name="LiveBench 2.0, coding and long-running tasks",
        short="LiveBench",
        category="code",
        source_family="LiveBench",
        source_url="https://livebench.ai/",
        zh="一半是在真实产品的代码库里修缺陷，一半是长任务：需求一直在变的业务应用、长期运维、给程序提速",
        en="Half is bug fixing in a real product's codebase, half is long-running work: business apps whose requirements keep changing, operating a system over months, making programs faster",
        public_tasks=False,
    ),
    # ---- 数据与系统 ----
    BenchmarkSpec(
        id="iac_bench",
        name="iac-bench",
        short="iac-bench",
        category="systems",
        source_family="Massdriver",
        source_url="https://www.massdriver.cloud/llm-rankings",
        zh="用 OpenTofu 写可复用的云资源模块，比如能扛住整个区域故障的 PostgreSQL，由程序检查配置。总分里 AI 评的那三成不取",
        en="Write reusable OpenTofu modules, such as a PostgreSQL setup that survives the loss of a whole region, checked by code. The 30% of its score given by an AI judge is left out",
    ),
    BenchmarkSpec(
        id="argo_bench",
        name="Argo-Bench",
        short="Argo-Bench",
        category="systems",
        source_family="TextQL",
        source_url="https://argo-bench.com/",
        zh="一家模拟公司的数据仓库，235 张表、75 亿行，回答对账、报表、查舞弊这类问题，由程序对答案",
        en="A simulated company's warehouse with 235 tables and 7.5 billion rows: reconciliation, reporting and fraud questions, checked by code",
    ),
    BenchmarkSpec(
        id="aim_sql",
        name="AIMultiple text-to-SQL",
        short="Text-to-SQL",
        category="systems",
        source_family="AIMultiple",
        source_url="https://aimultiple.com/text-to-sql",
        zh="把问题写成 SQL，在真实数据库上跑出结果来比对，写法不同但结果对的也算对",
        en="Turn questions into SQL and compare the results on real databases, accepting correct answers written differently",
    ),
    BenchmarkSpec(
        id="open_world",
        name="OpenWorldEngineer, software tasks",
        short="OpenWorld",
        category="systems",
        source_family="Mercor",
        source_url="https://openworldengineer.mercor.com/",
        zh="加速连接引擎、维护增量 Parquet 表、搭支付流水的实时管道、让虚拟机跑得更快，每题做八遍",
        en="Speed up a join engine, maintain incremental Parquet tables, build a live payments pipeline, make an interpreter faster. Eight attempts at each",
    ),
    BenchmarkSpec(
        id="frontiercs",
        name="FrontierCS 2, systems tasks",
        short="FrontierCS",
        category="systems",
        source_family="Berkeley, Princeton",
        source_url="https://frontier-cs.org/",
        zh="补全数据库、并行计算、网络调度、编译器这类研究系统的核心部分，要跑赢论文里的版本",
        en="Fill in the core of published database, parallel computing, network and compiler systems, and beat the original version",
    ),
    BenchmarkSpec(
        id="terminal_bench_41",
        name="Terminal-Bench 4.1",
        short="Terminal-Bench",
        category="systems",
        source_family="Terminal-Bench team",
        source_url="https://www.tbench.ai/",
        zh="在容器终端里独立完成的长任务。约四分之一是软件工程，其余涉及科学计算、机器学习、安全等",
        en="Long tasks completed alone in a container terminal. About a quarter are software engineering, the rest span science, machine learning, security and more",
    ),
    BenchmarkSpec(
        id="terminal_bench_41_aa",
        name="Terminal-Bench 4.1 (Artificial Analysis)",
        short="Terminal-Bench",
        category="systems",
        source_family="Artificial Analysis",
        source_url="https://artificialanalysis.ai/evaluations/terminalbench-4-1",
        zh="同一套题，由 Artificial Analysis 独立重跑",
        en="The same tasks, rerun independently by Artificial Analysis",
        task_set="terminal_bench_41",
    ),
    BenchmarkSpec(
        id="terminal_bench_41_vals",
        name="Terminal-Bench 4.1 (Vals AI)",
        short="Terminal-Bench",
        category="systems",
        source_family="Vals AI",
        source_url="https://www.vals.ai/benchmarks/terminal-bench-4-1",
        zh="同一套题，由 Vals AI 独立重跑",
        en="The same tasks, rerun independently by Vals AI",
        task_set="terminal_bench_41",
    ),
    BenchmarkSpec(
        id="incident_arena",
        name="Incident Arena",
        short="Incident Arena",
        category="systems",
        source_family="Abundant AI",
        source_url="https://incident-arena.com/",
        zh="一套正在承压的服务出了故障，要找到原因修好，不能丢数据，也不能粗暴绕过去",
        en="A live service breaks under traffic. Find the cause and repair it without losing data or papering over it",
    ),
    BenchmarkSpec(
        id="inferencebench",
        name="InferenceBench",
        short="InferenceBench",
        category="systems",
        source_family="InferenceBench",
        source_url="https://inferencebench.ai/",
        zh="两小时内把一个大模型推理服务调快，成绩是比基线快了多少倍",
        en="Two hours to make a model inference server faster; the result is the speedup over a baseline",
    ),
    # ---- 安全 ----
    BenchmarkSpec(
        id="cwe_bench",
        name="CWE-bench 2",
        short="CWE-bench",
        category="security",
        source_family="Collinear AI",
        source_url="https://cwe-bench.com/",
        zh="在真实代码库里审出漏洞并打上补丁，再用攻击和功能测试验收。只取不公开的那 150 题",
        en="Audit real codebases, patch the vulnerabilities, then face an exploit and functional tests. Only the 150 private tasks are used",
        public_tasks=False,
    ),
    BenchmarkSpec(
        id="cwe_bench_aa",
        name="CWE-bench (Artificial Analysis)",
        short="CWE-bench",
        category="security",
        source_family="Artificial Analysis",
        source_url="https://artificialanalysis.ai/evaluations/cwe-bench-aa",
        zh="初版的 120 题，由 Artificial Analysis 独立跑",
        en="The 120 tasks of the first version, run independently by Artificial Analysis",
        public_tasks=False,
        task_set="cwe_bench",
    ),
    BenchmarkSpec(
        id="endor_league",
        name="Endor Labs security league",
        short="Endor Labs",
        category="security",
        source_family="Endor Labs",
        source_url="https://www.endorlabs.com/research/ai-code-security-benchmark",
        zh="重写 Django、Celery、Airflow 里出过漏洞的功能，看新写的代码还有没有那个漏洞",
        en="Rewrite features of Django, Celery and Airflow that once had a vulnerability, and see whether the new code has it too",
    ),
    BenchmarkSpec(
        id="lscbench",
        name="Last Secure Code Benchmark",
        short="LSCBench",
        category="security",
        source_family="Alibaba, NUS",
        source_url="https://last-secure-code-benchmark.github.io/",
        runner_lab="Alibaba",
        zh="照着没提安全要求的需求写后端代码，再用真实攻击去打，功能和安全都要过",
        en="Write backend code from a spec that never mentions security, then replay real attacks against it",
    ),
    BenchmarkSpec(
        id="autobaxbench",
        name="AutoBaxBench",
        short="AutoBaxBench",
        category="security",
        source_family="ETH Zurich",
        source_url="https://baxbench.com/autobaxbuilder/",
        zh="从零写一个带登录和数据库的 REST 服务，功能测试和攻击测试都要过",
        en="Write a REST service with login and a database from scratch. It must pass both functional and attack tests",
    ),
    BenchmarkSpec(
        id="aikido_arena",
        name="Aikido Arena",
        short="Aikido",
        category="security",
        source_family="Aikido",
        source_url="https://www.aikido.dev/aikido-arena",
        zh="只看源码、不联网，把真实仓库里 32 个新近公开的漏洞重新找出来，每个模型跑三遍取平均",
        en="Find 32 recently disclosed vulnerabilities again from the source of real repositories, without internet access. The average of three runs",
        public_tasks=False,
    ),
    BenchmarkSpec(
        id="deepsecbench",
        name="DeepsecBench",
        short="DeepsecBench",
        category="security",
        source_family="Artificial Analysis",
        source_url="https://artificialanalysis.ai/evaluations/deepsecbench-aa",
        zh="审计真实 Web 应用代码，看漏洞找得全不全、准不准",
        en="Audit real web application code: how many flaws are found, and how many are real",
        public_tasks=False,
    ),
]

BENCHMARK_REGISTRY: dict[str, BenchmarkSpec] = {s.id: s for s in _SPECS}

# 看过、但没收的测试和原因，在"怎么算的"页面上列出来
LEFT_OUT: list[dict[str, str]] = [
    {
        "name": "SWE-bench Verified",
        "url": "https://www.swebench.com/",
        "zh": "头部模型都在 95% 以上，分不出高下；OpenAI 查过，很多难题的判题测试本身就有错",
        "en": "Top models all score above 95%, so it separates nobody, and OpenAI found faulty tests behind many of its harder tasks",
    },
    {
        "name": "SWE-bench Pro",
        "url": "https://labs.scale.com/leaderboard/swe_bench_pro_public_v2",
        "zh": "现役模型只有厂商自报的成绩；出题方自己也已标为弃用",
        "en": "For current models only the makers' own claims exist, and its publisher has marked it deprecated",
    },
    {
        "name": "SWE-bench Multilingual",
        "url": "https://www.swebench.com/multilingual.html",
        "zh": "现役模型只有厂商自报的成绩，而且已经贴近满分",
        "en": "For current models only the makers' own claims exist, and they are close to the ceiling",
    },
    {
        "name": "NL2Repo",
        "url": "https://github.com/multimodal-art-projection/NL2RepoBench",
        "zh": "只有厂商自报的成绩；判分程序会把模型自己写的测试也算进通过数",
        "en": "Only the makers' own claims exist, and its scorer also counts tests the model wrote for itself",
    },
    {
        "name": "CyberGym",
        "url": "https://www.cybergym.io/",
        "zh": "现役模型只有厂商自报的成绩",
        "en": "For current models only the makers' own claims exist",
    },
    {
        "name": "DeepSWE",
        "url": "https://deepswe.datacurve.ai/",
        "zh": "9 月以后没再测过新模型；有审查发现，至少 23 道题会把正确的答案判错",
        "en": "No new model since September, and an audit found at least 23 tasks that reject correct work",
    },
    {
        "name": "GSO",
        "url": "https://gso-bench.github.io/",
        "zh": "9 月以后没再测过新模型；断网前跑的成绩里，有模型直接去抄了上游的修复",
        "en": "No new model since September, and some runs made before it cut network access had copied the upstream fix",
    },
    {
        "name": "FrontierCode 1.1",
        "url": "https://cognition.com/blog/frontier-code-1.1",
        "zh": "已经被 2.0 版取代",
        "en": "Replaced by version 2.0",
    },
    {
        "name": "Terminal-Bench 4.0",
        "url": "https://www.vals.ai/benchmarks/terminal-bench-4",
        "zh": "已经被 4.1 版取代，有审查发现 66 道题里 30 道判分有问题",
        "en": "Replaced by 4.1; an audit found scoring defects in 30 of its 66 tasks",
    },
    {
        "name": "IOI",
        "url": "https://www.vals.ai/benchmarks/ioi",
        "zh": "竞赛谜题，和日常后端性能关系不大，而且已经有两个模型拿满分",
        "en": "Contest puzzles that say little about everyday backend performance, and two models already score 100%",
    },
    {
        "name": "SRE Bench",
        "url": "https://www.vals.ai/benchmarks/srebench",
        "zh": "这里的 SRE 是软件逆向工程：不给源码，让模型弄清一个编译好的程序在干什么，不是后端的活",
        "en": "SRE here means software reverse engineering: working out what a compiled program does without its source code, which is not backend work",
    },
    {
        "name": "BIRD Data Intelligence Index",
        "url": "https://livesqlbench.ai/data-intelligence-index/",
        "zh": "题目不错，但只测过 9 个现役模型，9 月以后没加新的",
        "en": "Good questions, but only nine current models tested and none added since September",
    },
    {
        "name": "Tinybird LLM SQL",
        "url": "https://llm-benchmark.tinybird.live/",
        "zh": "标准答案有错：问用户总数，精确计数的 395 个模型全判错，用近似计数的才算对。它的排名和别的 SQL 测试几乎不沾边",
        "en": "Wrong answer key: asked for the number of users, 395 models counted exactly and were all marked wrong because the key uses an approximate count. Its ranking hardly relates to any other SQL test",
    },
    {
        "name": "SCALE SQL",
        "url": "https://sql-llm-leaderboard.com/",
        "zh": "最近一次更新停在 2026 年 6 月",
        "en": "Last updated in June 2026",
    },
    {
        "name": "LiveSQLBench",
        "url": "https://livesqlbench.ai/",
        "zh": "近几个月新上榜的都是定制 SQL 产品，几乎没有现役模型本身的成绩",
        "en": "Recent entries are custom SQL products, with almost no results for current models themselves",
    },
    {
        "name": "Spider 2.0",
        "url": "https://spider2-sql.github.io/",
        "zh": "榜上都是定制 SQL 产品，不是模型本身",
        "en": "The board lists custom SQL products, not models",
    },
    {
        "name": "Hex DataBench",
        "url": "https://hex.tech/databench/",
        "zh": "由大模型当裁判，换过一次裁判后，同一个模型从 88% 掉到 18%",
        "en": "Graded by an AI judge. When the judge was swapped, one model fell from 88% to 18%",
    },
    {
        "name": "OpenMark SQL",
        "url": "https://openmark.ai/best-ai-for-sql-generation",
        "zh": "只检查 SQL 的写法，从不真跑一遍；12 道题已经有四个模型满分",
        "en": "Checks how a query is written but never runs it, and four models already score 100% on its 12 tests",
    },
    {
        "name": "Kotlin Benchmark",
        "url": "https://kotlinlang.org/benchmark/",
        "zh": "一半题目是安卓、跨平台和类库，不是后端",
        "en": "Half of its tasks are Android, multiplatform or library work rather than backend",
    },
    {
        "name": "致知 Zhizhi",
        "url": "https://llm2014.github.io/llm_benchmark/",
        "zh": "更新很勤，但题目以客户端应用、图形和动画为主，沾后端的只有一两道，而且是人工评分",
        "en": "Updated often, but it is mostly app, graphics and animation projects graded by hand; only one or two touch backend work",
    },
    {
        "name": "xiaonuo-bench",
        "url": "https://github.com/leaveWhite9088/xiaonuo-bench",
        "zh": "题目很对路，但答题时判分程序和参考补丁就在同一个仓库里，只靠规则约束模型不去看",
        "en": "Well-chosen backend tasks, but the graders and reference fixes sit in the same repository the model works in, protected only by a rule not to look",
    },
    {
        "name": "ModelDial",
        "url": "https://modeldial.com/",
        "zh": "后端分里约三分之一对不上任何整数题数，没找到网站对此的说明",
        "en": "About a third of its backend scores match no whole number of passed checks, and we found no explanation on the site",
    },
    {
        "name": "Escape security research benchmark",
        "url": "https://escape.tech/benchmarks",
        "zh": "漏洞算不算数由大模型裁判定，标准答案也是从参赛模型自己的发现里攒出来的",
        "en": "An AI judge decides which findings count, and the answer key is built from the contestants' own findings",
    },
    {
        "name": "Vals CyberBench",
        "url": "https://www.vals.ai/benchmarks",
        "zh": "很多模型出于安全策略直接拒答，测到的是拒答率，不是能力",
        "en": "Many models refuse to answer for safety reasons, so it measures refusals rather than ability",
    },
]
