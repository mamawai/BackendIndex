"""Data structures shared by the fetchers, the normalizer and the scorer."""

from __future__ import annotations

from dataclasses import dataclass

from config import CategoryId, SourceType


@dataclass
class Observation:
    """One published result: a model (in some setup) on a benchmark."""

    canonical_model_id: str
    display_name: str
    organization: str
    benchmark_id: str
    category: CategoryId
    raw_score: float  # 0-1
    raw_display: str  # 页面上显示的写法，比如 "71.2%"、"2.1×"
    source_family: str
    source_type: SourceType
    source_url: str
    harness: str | None = None
    effort: str | None = None
    date: str | None = None
    cost_usd: float | None = None
    # 成本口径："per_task" 每题 / "per_run" 整轮跑完全部题目
    cost_unit: str | None = None
    # 原站给出的标准误，和 raw_score 同一刻度
    stderr: float | None = None
    # 榜单页面上印着的模型发布日期，别处查不到时拿来判断新旧
    model_release_date: str | None = None
    is_agent_product: bool = False


@dataclass
class ModelMetadata:
    """Name, lab, release date, price and limits of one model."""

    canonical_id: str
    display_name: str
    organization: str
    release_date: str | None = None
    # OpenRouter 上架日期，查不到发布日期时兜底
    listed_date: str | None = None
    is_open_weight: bool = False
    context_length: int | None = None
    blended_price_per_1m: float | None = None
    openrouter_id: str | None = None
