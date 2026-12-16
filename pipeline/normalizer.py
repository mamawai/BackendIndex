"""Model entity resolution, effort/harness extraction, and provider inference."""

from __future__ import annotations

import re

# Known organizations ordered safely with word-boundary checks to prevent false substring hits (e.g. "Scaling" -> "ling")
ORG_RULES: list[tuple[tuple[str, ...], str]] = [
    (("claude", "anthropic", "fable", "opus", "sonnet", "haiku", "mythos"), "Anthropic"),
    (("gpt", "o1", "o3", "o4", "codex", "openai"), "OpenAI"),
    (("gemini", "gemma", "google"), "Google"),
    (("deepseek",), "DeepSeek"),
    (("qwen", "qwq", "alibaba"), "Alibaba"),
    (("glm", "z.ai", "zai", "zhipu"), "Z.ai"),
    (("kimi", "moonshot"), "Moonshot AI"),
    (("grok", "xai", "x-ai"), "xAI"),
    (("llama", "meta", "muse"), "Meta"),
    (("mistral", "mixtral", "codestral", "devstral", "pixtral"), "Mistral AI"),
    (("minimax",), "MiniMax"),
    (("ernie", "baidu"), "Baidu"),
    (("doubao", "seed", "bytedance"), "ByteDance"),
    (("mimo", "xiaomi"), "Xiaomi"),
    (("stepfun",), "StepFun"),
    (("ling", "llada", "llada2", "inclusion", "inclusionai"), "inclusionAI"),
    (("mercury", "inception"), "Inception"),
    (("inkling", "thinking"), "Thinking Machines"),
    (("hy", "hunyuan", "tencent"), "Tencent"),
    (("nova", "ergo", "amazon"), "Amazon"),
    (("copilot", "phi", "mai", "microsoft"), "Microsoft"),
    (("sakana", "fugu"), "Sakana AI"),
    (("laguna", "poolside"), "Poolside"),
    (("ornith", "deepreinforce"), "Ornith AI"),
    (("beam", "reflection"), "Reflection AI"),
    (("nemotron", "nvidia"), "NVIDIA"),
    (("granite", "ibm"), "IBM"),
    (("lfm", "lfm2", "lfm3", "liquid", "liquidai"), "LiquidAI"),
    (("longcat", "meituan"), "Meituan"),
    (("ripple", "ricursive"), "Ricursive Intelligence"),
    (("dots", "dots3"), "Dots Studio"),
    (("spark", "iflytek"), "SparkLLM"),
]

# Explicit canonical alias overrides (normalized slug -> (canonical_id, display_name, org))
EXPLICIT_ALIASES: dict[str, tuple[str, str, str]] = {
    "fable-5-2": ("claude-fable-5-2", "Claude Fable 5.2", "Anthropic"),
    "claude-fable-5-2": ("claude-fable-5-2", "Claude Fable 5.2", "Anthropic"),
    "anthropic-fable-5-2": ("claude-fable-5-2", "Claude Fable 5.2", "Anthropic"),
    "fable-5-1": ("claude-fable-5-1", "Claude Fable 5.1", "Anthropic"),
    "claude-fable-5-1": ("claude-fable-5-1", "Claude Fable 5.1", "Anthropic"),
    "fable-5": ("claude-fable-5", "Claude Fable 5", "Anthropic"),
    "anthropic-fable-5": ("claude-fable-5", "Claude Fable 5", "Anthropic"),
    "claude-fable-5": ("claude-fable-5", "Claude Fable 5", "Anthropic"),
    "opus-5-5": ("claude-opus-5-5", "Claude Opus 5.5", "Anthropic"),
    "claude-opus-5-5": ("claude-opus-5-5", "Claude Opus 5.5", "Anthropic"),
    "anthropic-opus-5-5": ("claude-opus-5-5", "Claude Opus 5.5", "Anthropic"),
    "opus-5": ("claude-opus-5", "Claude Opus 5", "Anthropic"),
    "anthropic-opus-5": ("claude-opus-5", "Claude Opus 5", "Anthropic"),
    "claude-opus-5": ("claude-opus-5", "Claude Opus 5", "Anthropic"),
    "sonnet-5-5": ("claude-sonnet-5-5", "Claude Sonnet 5.5", "Anthropic"),
    "claude-sonnet-5-5": ("claude-sonnet-5-5", "Claude Sonnet 5.5", "Anthropic"),
    "sonnet-5": ("claude-sonnet-5", "Claude Sonnet 5", "Anthropic"),
    "anthropic-sonnet-5": ("claude-sonnet-5", "Claude Sonnet 5", "Anthropic"),
    "claude-sonnet-5": ("claude-sonnet-5", "Claude Sonnet 5", "Anthropic"),
    "claude-opus-4-6": ("claude-opus-4-6", "Claude Opus 4.6", "Anthropic"),
    "claude-4-6-opus": ("claude-opus-4-6", "Claude Opus 4.6", "Anthropic"),
    "claude-opus-4-5": ("claude-opus-4-5", "Claude Opus 4.5", "Anthropic"),
    "claude-4-5-opus": ("claude-opus-4-5", "Claude Opus 4.5", "Anthropic"),
    "claude-sonnet-4-6": ("claude-sonnet-4-6", "Claude Sonnet 4.6", "Anthropic"),
    "claude-4-6-sonnet": ("claude-sonnet-4-6", "Claude Sonnet 4.6", "Anthropic"),
    "claude-sonnet-4-5": ("claude-sonnet-4-5", "Claude Sonnet 4.5", "Anthropic"),
    "claude-4-5-sonnet": ("claude-sonnet-4-5", "Claude Sonnet 4.5", "Anthropic"),
    "claude-haiku-4-5": ("claude-haiku-4-5", "Claude Haiku 4.5", "Anthropic"),
    "claude-opus-4-1": ("claude-opus-4-1", "Claude Opus 4.1", "Anthropic"),
    "claude-sonnet-4": ("claude-sonnet-4", "Claude Sonnet 4", "Anthropic"),
    "claude-3-7-sonnet": ("claude-3-7-sonnet", "Claude 3.7 Sonnet", "Anthropic"),
    "claude-sonnet-3-7": ("claude-3-7-sonnet", "Claude 3.7 Sonnet", "Anthropic"),
    "claude-3-5-sonnet": ("claude-3-5-sonnet", "Claude 3.5 Sonnet", "Anthropic"),
    "claude-sonnet-3-5": ("claude-3-5-sonnet", "Claude 3.5 Sonnet", "Anthropic"),
    "claude-3-opus": ("claude-3-opus", "Claude 3 Opus", "Anthropic"),
    "gpt-6-3-astra": ("gpt-6-3-astra", "GPT-6.3 Astra", "OpenAI"),
    "gpt-6-3-astra-pro": ("gpt-6-3-astra-pro", "GPT-6.3 Astra Pro", "OpenAI"),
    "gpt-6-2-astra": ("gpt-6-2-astra", "GPT-6.2 Astra", "OpenAI"),
    "gpt-6-2-astra-pro": ("gpt-6-2-astra-pro", "GPT-6.2 Astra Pro", "OpenAI"),
    "gpt-6-2-sol": ("gpt-6-2-sol", "GPT-6.2 Sol", "OpenAI"),
    "gpt-6-2-sol-pro": ("gpt-6-2-sol-pro", "GPT-6.2 Sol Pro", "OpenAI"),
    "gpt-6-1-sol": ("gpt-6-1-sol", "GPT-6.1 Sol", "OpenAI"),
    "gpt-6-astra": ("gpt-6-astra", "GPT-6 Astra", "OpenAI"),
    "gpt-6-sol": ("gpt-6-sol", "GPT-6 Sol", "OpenAI"),
    "gpt-5-6-sol": ("gpt-5-6-sol", "GPT-5.6 Sol", "OpenAI"),
    "gpt-5-6-terra": ("gpt-5-6-terra", "GPT-5.6 Terra", "OpenAI"),
    "gpt-5-4": ("gpt-5-4", "GPT-5.4", "OpenAI"),
    "gpt-5-3-codex": ("gpt-5-3-codex", "GPT-5.3 Codex", "OpenAI"),
    "gpt-5-2-codex": ("gpt-5-2-codex", "GPT-5.2 Codex", "OpenAI"),
    "gpt-5-2": ("gpt-5-2", "GPT-5.2", "OpenAI"),
    "gpt5-2": ("gpt-5-2", "GPT-5.2", "OpenAI"),
    "gpt-5-mini": ("gpt-5-mini", "GPT-5 Mini", "OpenAI"),
    "gpt5": ("gpt-5", "GPT-5", "OpenAI"),
    "gpt-5-1-codex-max": ("gpt-5-1-codex-max", "GPT-5.1 Codex Max", "OpenAI"),
    "gpt-5-1-codex": ("gpt-5-1-codex", "GPT-5.1 Codex", "OpenAI"),
    "gpt-5-1": ("gpt-5-1", "GPT-5.1", "OpenAI"),
    "gpt-5-codex": ("gpt-5-codex", "GPT-5 Codex", "OpenAI"),
    "gpt-5": ("gpt-5", "GPT-5", "OpenAI"),
    "o1-preview": ("o1-preview", "o1-preview", "OpenAI"),
    "o1-mini": ("o1-mini", "o1-mini", "OpenAI"),
    "o1": ("o1", "o1", "OpenAI"),
    "o3-mini": ("o3-mini", "o3-mini", "OpenAI"),
    "o3": ("o3", "o3", "OpenAI"),
    "o4-mini": ("o4-mini", "o4-mini", "OpenAI"),
    "claude-mythos-preview": ("claude-mythos-preview", "Claude Mythos Preview", "Anthropic"),
    "muse-spark": ("muse-spark", "Muse Spark", "Meta"),
    "muse-spark-1-1": ("muse-spark-1-1", "Muse Spark 1.1", "Meta"),
    "gemini-4-neon": ("gemini-4-neon", "Gemini 4 Neon", "Google"),
    "gemini-4-carbon": ("gemini-4-carbon", "Gemini 4 Carbon", "Google"),
    "gemini-4-hydrogen": ("gemini-4-hydrogen", "Gemini 4 Hydrogen", "Google"),
    "gemini-4-argon": ("gemini-4-argon", "Gemini 4 Argon", "Google"),
    "gemini-3-5-flash": ("gemini-3-5-flash", "Gemini 3.5 Flash", "Google"),
    "gemini-3-1-pro": ("gemini-3-1-pro", "Gemini 3.1 Pro", "Google"),
    "gemini-3-1-pro-preview": ("gemini-3-1-pro", "Gemini 3.1 Pro", "Google"),
    "gemini-3-pro": ("gemini-3-pro", "Gemini 3 Pro", "Google"),
    "gemini-3-pro-preview": ("gemini-3-pro", "Gemini 3 Pro", "Google"),
    "gemini-3-flash": ("gemini-3-flash", "Gemini 3 Flash", "Google"),
    "gemini-3-flash-preview": ("gemini-3-flash", "Gemini 3 Flash", "Google"),
    "grok-grok-4-5": ("grok-4-5", "Grok 4.5", "xAI"),
    "grok-4-5": ("grok-4-5", "Grok 4.5", "xAI"),
    "grok-4-6": ("grok-4-6", "Grok 4.6", "xAI"),
    "grok-4-1-fast": ("grok-4-1-fast", "Grok 4.1 Fast", "xAI"),
    "grok-4-1-fast-reasoning": ("grok-4-1-fast-reasoning", "Grok 4.1 Fast Reasoning", "xAI"),
    "grok-4-fast-reasoning": ("grok-4-fast-reasoning", "Grok 4 Fast Reasoning", "xAI"),
    "grok-4": ("grok-4", "Grok 4", "xAI"),
    "deepseek-v4-pro": ("deepseek-v4-pro", "DeepSeek V4 Pro", "DeepSeek"),
    "deepseek-v4-1-flash": ("deepseek-v4-1-flash", "DeepSeek V4.1 Flash", "DeepSeek"),
    # 1017 / 1214 均为独立发布的新版本（含 OpenRouter canonical_slug 的 8 位日期写法），避免被日期尾缀剥离并入原版
    "deepseek-v4-1-flash-1017": ("deepseek-v4-1-flash-1017", "DeepSeek V4.1 Flash 1017", "DeepSeek"),
    "deepseek-v4-1-flash-20261017": ("deepseek-v4-1-flash-1017", "DeepSeek V4.1 Flash 1017", "DeepSeek"),
    "deepseek-v4-1-flash-1214": ("deepseek-v4-1-flash-1214", "DeepSeek V4.1 Flash 1214", "DeepSeek"),
    "deepseek-v4-1-flash-20261214": ("deepseek-v4-1-flash-1214", "DeepSeek V4.1 Flash 1214", "DeepSeek"),
    "deepseek-v3-2": ("deepseek-v3-2", "DeepSeek V3.2", "DeepSeek"),
    "glm-5-4": ("glm-5-4", "GLM-5.4", "Z.ai"),
    "glm-5-3": ("glm-5-3", "GLM-5.3", "Z.ai"),
    "glm-5-2": ("glm-5-2", "GLM-5.2", "Z.ai"),
    "glm-5": ("glm-5", "GLM-5", "Z.ai"),
    "glm-4-7": ("glm-4-7", "GLM-4.7", "Z.ai"),
    "kimi-k3-1-pro": ("kimi-k3-1-pro", "Kimi K3.1 Pro", "Moonshot AI"),
    "kimi-k3-pro": ("kimi-k3-pro", "Kimi K3 Pro", "Moonshot AI"),
    # OpenRouter 下架 moonshotai/kimi-k2 后，保留 Kimi K2 0711 的稳定主 ID 映射
    "kimi-k2": ("kimi-k2-0711", "Kimi K2 0711", "Moonshot AI"),
    "kimi-k2-thinking": ("kimi-k2-thinking", "Kimi K2 Thinking", "Moonshot AI"),
    "minimax-m2-7": ("minimax-m2-7", "MiniMax M2.7", "MiniMax"),
    "minimax-m2-5": ("minimax-m2-5", "MiniMax M2.5", "MiniMax"),
    "qwen3-8-27b": ("qwen3-8-27b", "Qwen3.8 27B", "Alibaba"),
    "qwen-3-8-27b": ("qwen3-8-27b", "Qwen3.8 27B", "Alibaba"),
    "qwen3-8-max": ("qwen-3-8-max", "Qwen 3.8 Max", "Alibaba"),
    "qwen-3-8-max": ("qwen-3-8-max", "Qwen 3.8 Max", "Alibaba"),
    "qwen3-8-max-0902": ("qwen-3-8-max", "Qwen 3.8 Max", "Alibaba"),
    "qwen3-7-max": ("qwen3-7-max", "Qwen3.7 Max", "Alibaba"),
    "qwen-3-7-max": ("qwen3-7-max", "Qwen3.7 Max", "Alibaba"),
    "qwen3-7-max-2026-05-20": ("qwen3-7-max", "Qwen3.7 Max", "Alibaba"),
    "qwen3-7-plus": ("qwen3-7-plus", "Qwen3.7 Plus", "Alibaba"),
    "qwen-3-7-plus": ("qwen3-7-plus", "Qwen3.7 Plus", "Alibaba"),
    "qwen3-6-plus": ("qwen3-6-plus", "Qwen3.6 Plus", "Alibaba"),
    "qwen-3-6-plus": ("qwen3-6-plus", "Qwen3.6 Plus", "Alibaba"),
    "qwen-3-6-27b": ("qwen3-6-27b", "Qwen3.6 27B", "Alibaba"),
    "qwen-3-5-flash": ("qwen3-5-flash", "Qwen3.5-Flash", "Alibaba"),
    "qwen3-8-omni-flash": ("qwen3-8-omni-flash", "Qwen3.8 Omni Flash", "Alibaba"),
    "qwen4-max": ("qwen4-max", "Qwen4 Max", "Alibaba"),
    "qwen-4-max": ("qwen4-max", "Qwen4 Max", "Alibaba"),
    # 0731 是独立发布的新版本（OpenRouter / Hugging Face 都单独上架），不能并进 0423 原版
    "deepseek-v4-flash-0731": ("deepseek-v4-flash-0731", "DeepSeek V4 Flash 0731", "DeepSeek"),
    "deepseek-v4-flash-0423": ("deepseek-v4-flash", "DeepSeek V4 Flash", "DeepSeek"),
    "claude-haiku-5-5": ("claude-haiku-5-5", "Claude Haiku 5.5", "Anthropic"),
    "haiku-5-5": ("claude-haiku-5-5", "Claude Haiku 5.5", "Anthropic"),
    "haiku-4-5": ("claude-haiku-4-5", "Claude Haiku 4.5", "Anthropic"),
    "opus-4-8": ("claude-opus-4-8", "Claude Opus 4.8", "Anthropic"),
    "o3-mini-2025-01-31": ("o3-mini", "o3-mini", "OpenAI"),
    "kimi-k2-6": ("kimi-k2-6", "Kimi K2.6", "Moonshot AI"),
    "kimi-2-5": ("kimi-k2-5", "Kimi K2.5", "Moonshot AI"),
    "kimi-k2-5": ("kimi-k2-5", "Kimi K2.5", "Moonshot AI"),
    "grok4-7": ("grok-4-7", "Grok 4.7", "xAI"),
    "grok-4-7": ("grok-4-7", "Grok 4.7", "xAI"),
    "minimax-m3": ("minimax-m3", "MiniMax M3", "MiniMax"),
    "minimax-m3-1-flash": ("minimax-m3-1-flash", "MiniMax M3.1 Flash", "MiniMax"),
    "minimax-m4": ("minimax-m4", "MiniMax M4", "MiniMax"),
    "step-5-preview": ("step-5-preview", "Step 5 Preview", "StepFun"),
    "qwen3-6-max": ("qwen3-6-max", "Qwen3.6 Max", "Alibaba"),
    "qwen3-6-max-preview": ("qwen-3-6-max-preview", "Qwen 3.6 Max (Preview)", "Alibaba"),
    "qwen3-6-35b-a3b": ("qwen-3-6-35b-a3b", "Qwen 3.6 35B-A3B", "Alibaba"),
    "qwen3-5-397b-a17b": ("qwen3-5-397b", "Qwen3.5 397B", "Alibaba"),
    "mistral-large-4-0": ("mistral-large-4", "Mistral Large 4", "Mistral AI"),
    "hy4-preview": ("hy4-preview", "Hy4 preview", "Tencent"),
    # AA 写作 "Tencent Hy4" / "Tencent Hy4 Flash"，Vals/OpenRouter 写作 "Hy4" / "Hy4 Flash"；注意与独立预发布版 hy4-preview 区分
    "tencent-hy4": ("hy4", "Hy4", "Tencent"),
    "tencent-hy4-flash": ("hy4-flash", "Hy4 Flash", "Tencent"),
    "hy4-flash": ("hy4-flash", "Hy4 Flash", "Tencent"),
    "muse-wonder": ("muse-wonder-1-0", "Muse Wonder 1.0", "Meta"),
    "muse-wonder-1-0": ("muse-wonder-1-0", "Muse Wonder 1.0", "Meta"),
    "wonder": ("muse-wonder-1-0", "Muse Wonder 1.0", "Meta"),
    "muse-wonder-full": ("muse-wonder-full", "Muse Wonder Full", "Meta"),
    "muse-wonder-full-1-0": ("muse-wonder-full", "Muse Wonder Full", "Meta"),
    "wonder-full": ("muse-wonder-full", "Muse Wonder Full", "Meta"),
    "muse-ember": ("muse-ember-1-0", "Muse Ember 1.0", "Meta"),
    "muse-ember-1-1": ("muse-ember-1-1", "Muse Ember 1.1", "Meta"),
    # AA 写作 "Muse Glimmer" (30B)，OpenRouter/Tinybird/BenchLM 写作 "Muse Glimmer 30B"
    "muse-glimmer": ("muse-glimmer-30b", "Muse Glimmer 30B", "Meta"),
    "muse-glimmer-30b": ("muse-glimmer-30b", "Muse Glimmer 30B", "Meta"),
    "inkling-small-2": ("inkling-2-small", "Inkling 2 Small", "Thinking Machines"),
    "inkling-2-small": ("inkling-2-small", "Inkling 2 Small", "Thinking Machines"),
    "swe-1-6": ("swe-1-6", "SWE-1.6", "Cognition"),
    "swe-1-7": ("swe-1-7", "SWE-1.7", "Cognition"),
    "swe-2": ("swe-2", "SWE-2", "Cognition"),
    "swe-2-flash": ("swe-2-flash", "SWE-2 Flash", "Cognition"),
    "swe-2-1": ("swe-2-1", "SWE-2.1", "Cognition"),
    "ergo-1-0": ("amazon-ergo", "Amazon Ergo", "Amazon"),
    "amazon-ergo": ("amazon-ergo", "Amazon Ergo", "Amazon"),
    # Harbor TBench 4.1 与 CWE-bench v2 写作 "Amazon Ergo 1.0"，需与 OpenRouter/AA/Vals 的 Amazon Ergo 归并
    "amazon-ergo-1-0": ("amazon-ergo", "Amazon Ergo", "Amazon"),
    "gpt-6-sol-daybreak-blue": ("gpt-6-sol-daybreak-blue", "GPT-6 Sol (Daybreak Blue)", "OpenAI"),
    "gpt-6-sol-daybreak-blue-max": ("gpt-6-sol-daybreak-blue", "GPT-6 Sol (Daybreak Blue)", "OpenAI"),
    "daybreak-blue": ("gpt-6-sol-daybreak-blue", "GPT-6 Sol (Daybreak Blue)", "OpenAI"),
    "glm-5-1": ("glm-5-1", "GLM-5.1", "Z.ai"),
    "mimo-v2-6-pro": ("mimo-v2-6-pro", "MiMo-V2.6-Pro", "Xiaomi"),
    "mimo-v2-6-flash": ("mimo-v2-6-flash", "MiMo-V2.6-Flash", "Xiaomi"),
    # OpenRouter/BenchLM 写作 Beam 1.0 501B-A23B（挂同一 AA 指数），Vals/AA 写作 Beam 1.0
    "beam-1-0": ("beam-1-0", "Beam 1.0", "Reflection AI"),
    "beam-1-0-501b-a23b": ("beam-1-0", "Beam 1.0", "Reflection AI"),
    # BenchLM 写作 Nemotron 3.5 Super VL 120B A12B，OpenRouter/AA 写作 Nemotron 3.5 Super VL
    "nemotron-3-5-super-vl-120b-a12b": ("nemotron-3-5-super-vl", "Nemotron 3.5 Super VL", "NVIDIA"),
}

EFFORT_PATTERN = re.compile(
    r"(?:\s*\(\s*(xhigh|high|medium|low|max|minimal|none|pro|promax|persistent|thinking|reasoning|non-reasoning|ultra|unknown)\s*\)"
    r"|\s*\(\s*((?:\d+k|no)\s+thinking)\s*\)"
    r"|\s*\[\s*(xhigh|high|medium|low|max|minimal|none|persistent|thinking|reasoning|non-reasoning|ultra)\s*\]"
    r"|,\s*(xhigh|high|medium|low|max|minimal|none|promax|persistent|ultra|unknown)"
    r"|_(xhigh|high|medium|low|max|minimal|none|promax|persistent|ultra|unknown)"
    r"|-(xhigh|high|medium|low|max|persistent)(?=$|-)"
    r"|(?<=\))\s+(xhigh|high|medium|low|max|minimal|none|persistent)"
    r"|\s*-\s*thinking(?:-\d+k)?)$",
    re.IGNORECASE,
)

# 仅对明确将推理档位以空格拼接在模型名后的系列做受控剥离，避免误伤 Qwen 3.7 Max / GPT-5.1 Codex Max 等自带 Max 的模型名
SPACE_EFFORT_BASES = frozenset({"muse-spark-1-3"})
SPACE_EFFORT_PATTERN = re.compile(r"\s+(xhigh|high|medium|low|max|minimal)$", re.IGNORECASE)

HARNESS_KEYWORDS = (
    "cli",
    "code",
    "agent",
    "aider",
    "harbor",
    "openhands",
    "codex",
    "opencode",
    "harness",
    "terminus",
    "grok build",
    "mistral vibe",
)

# Separate precision suffixes from reasoning effort so quantization checkpoints fold cleanly without overwriting effort
QUANT_PATTERN = re.compile(
    r"(?:\s*\(\s*(?:fp8|nvfp4|fp4|bf16|fp16|int8|int4|[48]-?bit)\s*\)"
    r"|\s*\[\s*(?:fp8|nvfp4|fp4|bf16|fp16|[48]-?bit)\s*\]"
    r"|[-\s]+(?:fp8|nvfp4|fp4|bf16|fp16|int8|int4|[48]-?bit))$",
    re.IGNORECASE,
)

AGENT_PRODUCT_MARKERS = (
    "claude code agent",
    "codex agent",
    "cursor agent",
    "junie",
    "copilot fusion",
    "genloop",
    "signalpilot",
    "databao",
    "decisionx",
    "native mini",
    "sqlflash",
    "sqlshift",
    "interfaze",
    "tcdataagent",
    "judge",
)


# 脚手架统一写法：只合并大小写、连字符/空格不同的同一个东西，名字不同的（如 Codex 和 Codex CLI）不硬合
HARNESS_CANON: dict[str, str] = {
    "claude code": "Claude Code",
    "codex cli": "Codex CLI",
    "codex": "Codex",
    "mini swe agent": "Mini-SWE-agent",
    "antigravity cli": "Antigravity CLI",
    "antigravity": "Antigravity",
    "openhands": "OpenHands",
    "opencode": "OpenCode",
    "devin cli": "Devin CLI",
    "grok build": "Grok Build",
    "mistral vibe": "Mistral Vibe",
    "muse code": "Muse Code",
}

# 推理档位统一写法
EFFORT_CANON: dict[str, str] = {
    "extra high": "xhigh",
    "extra-high": "xhigh",
    "x-high": "xhigh",
    "x high": "xhigh",
    "no thinking": "none",
    "non-reasoning": "none",
}


def normalize_harness(harness: str | None) -> str | None:
    """Unify harness spelling (case / hyphen variants) while keeping version tails like '· v2.1'."""
    if not harness or not harness.strip():
        return None
    base, sep, tail = harness.strip().partition(" · ")
    key = re.sub(r"[-_\s]+", " ", base.strip().lower())
    canon = HARNESS_CANON.get(key, base.strip())
    return f"{canon}{sep}{tail}" if sep else canon


def harness_family(harness: str | None) -> str | None:
    """Harness name without version / provider tails ('Claude Code / DeepSeek API' -> 'Claude Code')."""
    norm = normalize_harness(harness)
    if not norm:
        return None
    return re.split(r"\s+[·/]\s+", norm)[0].strip() or None


def normalize_effort(effort: str | None) -> str | None:
    """Lower-case reasoning effort labels and fold synonyms ('Extra High' -> 'xhigh')."""
    if not effort or not effort.strip():
        return None
    low = re.sub(r"\s+", " ", effort.strip().lower())
    # 上游写"unknown"或 Next.js RSC 占位符 "$undefined" 等于没给档位
    if low in ("unknown", "n/a", "-", "$undefined", "undefined", "null"):
        return None
    return EFFORT_CANON.get(low, low)


def infer_organization(name: str, fallback: str | None = None) -> str:
    """Infer model creator organization from name or fallback without substring collisions."""
    if fallback and fallback.strip() and fallback.strip().lower() not in ("unknown", "other"):
        fb = fallback.strip()
        low_fb = fb.lower()
        if "google" in low_fb:
            return "Google"
        if "moonshot" in low_fb or low_fb == "kimi":
            return "Moonshot AI"
        if low_fb == "qwen":
            return "Alibaba"
        if "zhipu" in low_fb or fb == "Z.ai":
            return "Z.ai"
        if "spacexsi" in low_fb or low_fb == "xai":
            return "xAI"
        if low_fb.startswith("meta"):
            return "Meta"
        if "mistral" in low_fb:
            return "Mistral AI"
        if "reflection" in low_fb:
            return "Reflection AI"
        if "ricursive" in low_fb:
            return "Ricursive Intelligence"
        if "deepreinforce" in low_fb or "ornith" in low_fb:
            return "Ornith AI"
        if "poolside" in low_fb:
            return "Poolside"
        if "liquid" in low_fb:
            return "LiquidAI"
        if "nvidia" in low_fb:
            return "NVIDIA"
        if "ibm" in low_fb:
            return "IBM"
        if "meituan" in low_fb:
            return "Meituan"
        return fb
    low = name.lower()
    for keys, org in ORG_RULES:
        for k in keys:
            if re.search(rf"(?<![a-z0-9]){re.escape(k)}(?=$|[^a-z])", low):
                return org
    return "Other"


def slugify(text: str) -> str:
    """Normalize text to a lowercase hyphenated slug."""
    s = text.lower().strip()
    # 保留紧跟在字母数字后的 '+'（如 Command A+ -> command-a-plus），避免与基础版碰撞，同时不影响带空格的 'Agent + Model'
    s = re.sub(r"(?<=[a-z0-9])\+(?=$|[\s)])", "-plus", s)
    s = s.replace(".", "-")
    s = re.sub(r"[^a-z0-9]+", "-", s)
    return s.strip("-")


def _peel_paren_wrapper(
    cleaned: str,
    harness: str | None,
    effort: str | None,
    is_agent_product: bool,
) -> tuple[str, str | None, str | None, bool, bool]:
    """Strip trailing '(Harness)' or 'Wrapper (BaseModel[, effort])' wrappers once per pass."""
    paren_m = re.match(r"^(.+?)\s*\(([^()]+)\)\s*$", cleaned)
    if not paren_m:
        return cleaned, harness, effort, is_agent_product, False
    outer, inner = paren_m.group(1).strip(), paren_m.group(2).strip()
    eff_m = EFFORT_PATTERN.search(inner)
    inner_eff = next((g for g in eff_m.groups() if g), None) if eff_m else None
    inner_clean = EFFORT_PATTERN.sub("", inner).strip().rstrip(",").strip()
    low_inner = inner.lower()
    if any(re.search(rf"(?<![a-z0-9]){re.escape(k)}(?![a-z0-9])", low_inner) for k in HARNESS_KEYWORDS):
        return outer, (harness or inner), effort, False, True
    if infer_organization(inner_clean) != "Other" and infer_organization(outer) == "Other":
        if inner_eff and inner_eff.lower() != "unknown":
            effort = effort or inner_eff.lower()
        return inner_clean, (harness or outer), effort, False, True
    return cleaned, harness, effort, is_agent_product, False


class ModelNormalizer:
    """Maps disparate benchmark model strings into canonical model IDs."""

    def __init__(self) -> None:
        self.epoch_version_to_group: dict[str, tuple[str, str]] = {}
        self.known_aliases: dict[str, tuple[str, str, str]] = dict(EXPLICIT_ALIASES)

    def register_epoch_metadata(self, rows: list[dict[str, str]]) -> None:
        """Register Epoch model_metadata.csv mappings for exact resolution."""
        for r in rows:
            ver = (r.get("model_version") or "").strip().lower()
            grp = (r.get("model_group") or "").strip()
            org = infer_organization(grp, r.get("organization"))
            if ver and grp:
                self.epoch_version_to_group[ver] = (grp, org)
                slug = slugify(grp)
                if slug not in self.known_aliases:
                    self.known_aliases[slug] = (slug, grp, org)

    def register_openrouter_models(self, models: list[dict]) -> None:
        """Register OpenRouter model names & slugs to enrich alias lookup."""
        for m in models:
            mid = m.get("id", "")
            if any(tag in mid for tag in (":batch", ":free", ":extended", ":thinking", ":tee")):
                continue
            raw_name = m.get("name", "")
            if ":" in raw_name:
                org_part, model_part = [p.strip() for p in raw_name.split(":", 1)]
            else:
                org_part, model_part = "", raw_name.strip()
            org = infer_organization(model_part, org_part)
            slug = slugify(model_part)
            if slug and slug not in self.known_aliases:
                self.known_aliases[slug] = (slug, model_part, org)
            id_tail = slugify(mid.split("/")[-1])
            if id_tail and id_tail not in self.known_aliases:
                canon_id, disp, o = self.known_aliases[slug]
                self.known_aliases[id_tail] = (canon_id, disp, o)

    def normalize(
        self,
        raw_name: str,
        org_hint: str | None = None,
        harness_hint: str | None = None,
    ) -> tuple[str, str, str, str | None, str | None, bool]:
        """Return (canonical_id, display_name, org, effort, harness, is_agent_product)."""
        text = re.sub(r"\s+", " ", raw_name).strip()
        low = text.lower()

        if low in self.epoch_version_to_group:
            grp, org = self.epoch_version_to_group[low]
            eff_m = EFFORT_PATTERN.search(text)
            effort = next((g for g in eff_m.groups() if g), None) if eff_m else None
            # 手写别名优先：同一个版本串（如 mistral-large-4-0）不能这里归 Epoch 分组、别处归手写别名
            ver_slug = slugify(text[: eff_m.start()] if eff_m else text)
            if ver_slug in EXPLICIT_ALIASES:
                cid, disp, canonical_org = EXPLICIT_ALIASES[ver_slug]
            else:
                slug = slugify(grp)
                cid, disp, canonical_org = self.known_aliases.get(slug, (slug, grp, org))
            return cid, disp, canonical_org, effort, harness_hint, False

        is_agent_product = any(marker in low for marker in AGENT_PRODUCT_MARKERS)

        # Strip ONLY valid HuggingFace/OpenRouter namespace prefixes (never dates like '(11/25)')
        cleaned = re.sub(r"^openrouter/[a-z0-9_.-]+/", "", text, flags=re.I)
        ns_m = re.match(r"^[a-z][a-z0-9_.-]{1,30}/(.+)$", cleaned, flags=re.I)
        if ns_m and not cleaned.startswith("http"):
            cleaned = ns_m.group(1)
        cleaned = re.sub(r"\s+Model$", "", cleaned).strip()

        # Handle "Agent + BaseModel" patterns (multi-LLM combinations like "X + Opus 4.5 Judge" are agent systems)
        harness = harness_hint
        if " + " in cleaned:
            parts = [p.strip() for p in cleaned.split(" + ")]
            if len(parts) > 2 or "judge" in cleaned.lower():
                is_agent_product = True
            else:
                left, right = parts
                l_org = infer_organization(left)
                r_org = infer_organization(right)
                if l_org != "Other" and r_org != "Other":
                    is_agent_product = True
                elif r_org != "Other":
                    harness = harness or left
                    cleaned = right
                    is_agent_product = False
                elif l_org != "Other":
                    harness = harness or right
                    cleaned = left
                    is_agent_product = False

        # Handle wrapper patterns like "AntQL 1.1 (Claude Opus 5.5)", "Claude Opus 4.6 (OpenHands CLI)", "OpenCode-Grok4.7"
        if cleaned.lower().startswith("opencode-"):
            harness = harness or "OpenCode"
            cleaned = cleaned[len("opencode-"):].strip()

        # Peel trailing (MM/YY) benchmark date tags and AA '(..., Default Fallback)' markers cleanly
        cleaned = re.sub(r"\s*\(\d{2}/\d{2}\)\s*$", "", cleaned).strip()
        cleaned = re.sub(r"\(\s*([^()]+?)\s*,\s*Default Fallback\s*\)$", r"(\1)", cleaned, flags=re.I).strip()

        # Peel quantization, effort/thinking tags, and parenthesized harness wrappers in one loop
        # so strings like "Model (Harness) max" unwrap both the trailing effort and the harness cleanly.
        effort: str | None = None
        while True:
            pre_slug = slugify(re.sub(r"\s+", " ", cleaned).strip())
            if pre_slug in self.known_aliases:
                break
            if QUANT_PATTERN.search(cleaned):
                cleaned = QUANT_PATTERN.sub("", cleaned).strip()
                continue
            m = EFFORT_PATTERN.search(cleaned)
            if m:
                found = next((g for g in m.groups() if g), None)
                if found and found.lower() != "unknown":
                    effort = effort or found.lower()
                cleaned = cleaned[: m.start()].strip()
                continue
            sm = SPACE_EFFORT_PATTERN.search(cleaned)
            if sm and slugify(cleaned[: sm.start()]) in SPACE_EFFORT_BASES:
                effort = effort or sm.group(1).lower()
                cleaned = cleaned[: sm.start()].strip()
                continue
            cleaned, harness, effort, is_agent_product, peeled = _peel_paren_wrapper(
                cleaned, harness, effort, is_agent_product
            )
            if not peeled:
                break

        if slugify(cleaned) not in self.known_aliases:
            cleaned = re.sub(r"\s+\d{4}$", "", cleaned).strip()
            cleaned = re.sub(r"-\d{8}$", "", cleaned).strip()
        if slugify(cleaned) not in self.known_aliases:
            cleaned = re.sub(r"-preview$", "", cleaned, flags=re.I).strip()
        cleaned = re.sub(r"-together$", "", cleaned, flags=re.I).strip()
        cleaned = re.sub(r"\s+", " ", cleaned).strip()

        # Strip duplicated org/wrapper prefixes while keeping canonical brand prefix intact
        cleaned = re.sub(
            r"^(?:CodeArts-|Anthropic\s+|OpenAI\s+|Google\s+|Z\.ai\s+|Grok\s+|DeepSeek\s+|Qwen\s+|Mistral\s+)(?=(?:Claude|Fable|Opus|Sonnet|Haiku|GPT|o1|o3|o4|Gemini|GLM|Grok|DeepSeek|Qwen|Mistral|MiniMax))",
            "",
            cleaned,
            flags=re.I,
        )
        harness = normalize_harness(harness)
        if cleaned.lower().startswith("anthropic ") and not cleaned.lower().startswith("anthropic claude"):
            cleaned = "Claude " + cleaned[len("anthropic "):].strip()

        slug = slugify(cleaned)
        if slug in self.known_aliases:
            cid, disp, org = self.known_aliases[slug]
            return cid, disp, org, effort, harness, is_agent_product

        org = infer_organization(cleaned, org_hint)
        disp = cleaned
        if disp == disp.lower() and "-" in disp:
            disp = " ".join(w.upper() if w in ("gpt", "glm", "swe") else w.capitalize() for w in disp.split("-"))
        return slug, disp, org, effort, harness, is_agent_product
