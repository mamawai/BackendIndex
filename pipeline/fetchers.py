"""One fetcher per benchmark source, each turning a public page or data file into Observation rows."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import time
import zipfile
from collections.abc import Iterable
from datetime import datetime, timezone
from html import unescape
from pathlib import Path
from typing import Any

import requests
from bs4 import BeautifulSoup

from config import BENCHMARK_REGISTRY, SourceType
from models import ModelMetadata, Observation
from normalizer import RENAMED_ON, ModelNormalizer, normalize_effort, normalize_harness

ROOT = Path(__file__).resolve().parent
CACHE_DIR = ROOT / "cache"
CACHE_DIR.mkdir(parents=True, exist_ok=True)
AA_ARCHIVE_PATH = ROOT.parent / "data" / "aa_archive.json"

HEADERS = {"User-Agent": "BackendIndex-ETL/1.0"}
DEFAULT_TTL_SEC = 12 * 3600
OFFLINE_CACHE_ONLY = False


def cached_get(url: str, refresh: bool = False, binary: bool = False) -> bytes:
    """Fetch a URL with a local disk cache and retries; when the site is down, use the last good copy and say so."""
    digest = hashlib.sha256(url.encode("utf-8")).hexdigest()[:16]
    cache_path = CACHE_DIR / f"{digest}{'.bin' if binary else '.txt'}"
    if not refresh and cache_path.exists():
        if OFFLINE_CACHE_ONLY or (time.time() - cache_path.stat().st_mtime) < DEFAULT_TTL_SEC:
            return cache_path.read_bytes()
    last_exc: requests.RequestException | None = None
    for attempt in range(3):
        try:
            resp = requests.get(url, headers=HEADERS, timeout=30)
            resp.raise_for_status()
            cache_path.write_bytes(resp.content)
            return resp.content
        except requests.RequestException as exc:
            last_exc = exc
            status = exc.response.status_code if exc.response is not None else None
            if attempt < 2 and (status is None or status >= 500 or status == 429):
                time.sleep(2**attempt)
                continue
            break
    if cache_path.exists():
        print(f"  ! using the last good copy of {url} ({last_exc})")
        return cache_path.read_bytes()
    assert last_exc is not None
    raise last_exc


def cached_text(url: str, refresh: bool = False) -> str:
    return cached_get(url, refresh=refresh).decode("utf-8", errors="ignore")


def next_payload(html: str) -> str:
    """Next.js pages embed their data as escaped JSON inside script tags; undo the escaping."""
    return html.replace('\\"', '"').replace("\\\\", "\\")


def normalize_iso_date(raw: str | None) -> str | None:
    """Normalize upstream dates (e.g. 'Oct 28, 2026', '2026-12-11T00:00:00Z') to ISO."""
    clean = re.sub(r"\s+", " ", raw or "").strip()
    if m := re.search(r"\d{4}-\d{2}-\d{2}", clean):
        return m.group(0)
    for fmt in ("%b %d, %Y", "%B %d, %Y"):
        try:
            return datetime.strptime(clean, fmt).strftime("%Y-%m-%d")
        except ValueError:
            pass
    return clean or None


def parse_pct(text: str) -> float | None:
    """'71.2%' -> 0.712"""
    m = re.search(r"\d+(?:\.\d+)?", text.replace(",", ""))
    return float(m.group(0)) / 100.0 if m else None


def parse_cost(text: str) -> float | None:
    m = re.search(r"(\d+(?:\.\d+)?)\s*(k)?", text.replace(",", "").lower())
    return float(m.group(1)) * (1000.0 if m.group(2) else 1.0) if m else None


def split_effort(name: str) -> tuple[str, str | None]:
    """'Gemini Neon Extra High' -> ('Gemini Neon', 'Extra High')"""
    m = re.match(r"(.+?)(?:\s+(Extra High|High|Medium|Average|Low|Max|Minimal|None))?$", name, re.I)
    return m[1], m[2]


def table_rows(html: str) -> list[tuple[dict[str, str], Any]]:
    """First table of a page as (column -> text, <tr>) rows."""
    table = BeautifulSoup(html, "html.parser").find("table")
    head, *body = table.find_all("tr")
    columns = [c.get_text(" ", strip=True).lower() for c in head.find_all(["th", "td"])]
    return [
        (dict(zip(columns, (c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])))), tr) for tr in body
    ]


def make_obs(
    norm: ModelNormalizer,
    benchmark_id: str,
    raw_model: str,
    raw_score: float,
    raw_display: str | None = None,
    *,
    org_hint: str | None = None,
    harness: str | None = None,
    effort: str | None = None,
    source_type: SourceType = "benchmark_run",
    source_url: str | None = None,
    date: str | None = None,
    cost_usd: float | None = None,
    cost_unit: str = "per_task",
    stderr: float | None = None,
    model_release_date: str | None = None,
    is_agent_product: bool = False,
) -> Observation:
    spec = BENCHMARK_REGISTRY[benchmark_id]
    cid, name, org, parsed_effort, parsed_harness, is_agent = norm.normalize(
        raw_model, org_hint=org_hint, harness_hint=harness
    )
    day = normalize_iso_date(date)
    if day and cid in RENAMED_ON and day < RENAMED_ON[cid][0]:
        _, cid, name = RENAMED_ON[cid]
    # 出题方自家的模型考自家的卷子，等于自报
    if spec.runner_lab == org:
        source_type = "lab_reported"
    score = max(0.0, min(1.0, raw_score))
    return Observation(
        canonical_model_id=cid,
        display_name=name,
        organization=org,
        benchmark_id=benchmark_id,
        category=spec.category,
        raw_score=score,
        raw_display=raw_display or f"{score * 100:.1f}%",
        source_family=spec.source_family,
        source_type=source_type,
        source_url=source_url or spec.source_url,
        harness=normalize_harness(parsed_harness or harness),
        effort=normalize_effort(effort or parsed_effort),
        date=day,
        cost_usd=round(cost_usd, 4) if cost_usd else None,
        cost_unit=cost_unit if cost_usd else None,
        stderr=stderr,
        model_release_date=normalize_iso_date(model_release_date),
        is_agent_product=is_agent_product or is_agent,
    )


# ---------------------------------------------------------------- 模型资料


def fetch_openrouter(norm: ModelNormalizer, refresh: bool = False) -> dict[str, ModelMetadata]:
    """Names, prices, context windows and open-weight flags from OpenRouter."""
    models = json.loads(cached_text("https://openrouter.ai/api/v1/models", refresh=refresh))["data"]
    norm.register_openrouter_models(models)
    meta_map: dict[str, ModelMetadata] = {}
    for m in models:
        mid = m["id"]
        # ':' 后缀是批量、免费、可信执行环境之类的变体，'~' 开头是会跟着换代的"最新版"别名，都不是单独的模型
        if ":" in mid or mid.startswith("~"):
            continue
        org, _, name = m["name"].rpartition(": ")
        cid, display, lab, _, _, _ = norm.normalize(name.strip(), org_hint=org.strip())
        if cid in meta_map:
            continue
        per_million = {k: float(v) * 1_000_000 for k, v in m["pricing"].items() if k in ("prompt", "completion")}
        prompt, completion = per_million.get("prompt"), per_million.get("completion")
        # 价格为负是"动态定价"，没有固定单价
        priced = prompt is not None and completion is not None and prompt >= 0
        meta_map[cid] = ModelMetadata(
            canonical_id=cid,
            display_name=display,
            organization=lab,
            listed_date=datetime.fromtimestamp(m["created"], tz=timezone.utc).strftime("%Y-%m-%d"),
            is_open_weight=bool(m.get("hugging_face_id")),
            context_length=m.get("context_length"),
            # 按行业通用 3:1 输入/输出配比算综合均价
            blended_price_per_1m=round((3.0 * prompt + completion) / 4.0, 4) if priced else None,
            openrouter_id=mid,
        )
    return meta_map


def fetch_epoch_archive(
    norm: ModelNormalizer,
    meta_map: dict[str, ModelMetadata],
    refresh: bool = False,
) -> list[Observation]:
    """Epoch AI archive: release dates and open-weight flags for every model, plus MirrorCode results."""
    archive = zipfile.ZipFile(
        io.BytesIO(cached_get("https://epoch.ai/data/benchmark_data.zip", refresh=refresh, binary=True))
    )

    def rows(name: str) -> list[dict[str, str]]:
        return list(csv.DictReader(io.TextIOWrapper(archive.open(name), encoding="utf-8")))

    metadata = [r for r in rows("model_metadata.csv") if r["model_group"].strip()]
    # 没有正式显示名的多是老模型的内部写法，不登记进名称表，免得把别的模型带偏
    norm.register_epoch_metadata([r for r in metadata if r["display_name"].strip()])
    for r in metadata:
        cid, display, org, _, _, _ = norm.normalize(r["model_group"].strip(), org_hint=r["organization"])
        is_open = "open" in r["accessibility"].lower()
        released = normalize_iso_date(r["date"])
        meta = meta_map.setdefault(cid, ModelMetadata(canonical_id=cid, display_name=display, organization=org))
        meta.is_open_weight = meta.is_open_weight or is_open
        meta.release_date = max(filter(None, (meta.release_date, released)), default=None)

    return [
        make_obs(
            norm,
            "mirrorcode",
            r["Model version"],
            float(r["mean_score"]),
            org_hint=r.get("Organization"),
            stderr=float(r["stderr"]) if r.get("stderr") else None,
        )
        for r in rows("mirrorcode.csv")
        if r["mean_score"].strip()
    ]


# ---------------------------------------------------------------- 写代码


def fetch_frontiercode_2(norm: ModelNormalizer, refresh: bool = False) -> list[Observation]:
    """FrontierCode 2.0 from Cognition's own data file."""
    raw = json.loads(cached_text("https://cognition.com/data/frontier-code-2.0/data.json", refresh=refresh))
    out = []
    for model, efforts in raw["data"].items():
        for effort, subsets in efforts.items():
            main = subsets.get("main") or {}
            if isinstance(main.get("new_score"), (int, float)):
                out.append(
                    make_obs(
                        norm,
                        "frontiercode_2",
                        model,
                        main["new_score"],
                        harness=raw["harness"].get(model),
                        effort=effort,
                        cost_usd=main.get("cost"),
                    )
                )
    return out


def fetch_frontierswe(norm: ModelNormalizer, refresh: bool = False) -> list[Observation]:
    """FrontierSWE: its 14 implementation and 6 performance tasks, without the research ones."""
    html = next_payload(cached_text("https://www.frontierswe.com/", refresh=refresh))
    start = re.search(r'"entries":(?=\{)', html).end()
    entries, _ = json.JSONDecoder().raw_decode(html, start)
    return [
        make_obs(
            norm,
            "frontierswe",
            r["model"],
            (14 * r["implementation"] + 6 * r["performance"]) / 2000.0,
            org_hint=r.get("vendor"),
            harness=r.get("harness"),
            cost_usd=r.get("avgCostUsd"),
        )
        for r in entries["abs"]["mean"]
        if not r["allOnly"]
    ]


def fetch_bughunt(norm: ModelNormalizer, refresh: bool = False) -> list[Observation]:
    """Bug Hunt Bench runs, without the ones its author has replaced."""
    raw = json.loads(cached_text("https://bughunt.productcompass.pm/data/benchmark.json", refresh=refresh))
    planted = raw["meta"]["planted_total"]
    out = []
    for r in raw["runs"]:
        if r["superseded"]:
            continue
        # model_id 里带日期版本号的，以它为准（页面上只写了笼统的 "DeepSeek V4-Flash"）
        slug = (r["model_id"] or "").rsplit("/", 1)[-1]
        out.append(
            make_obs(
                norm,
                "bughunt",
                slug if re.search(r"-\d{4}$", slug) else r["model"],
                r["fixed"] / planted,
                f"{r['fixed']:g} / {planted}",
                org_hint=r["vendor"],
                harness=r["harness"],
                effort=r["effort"],
                date=r["date"],
                cost_usd=r["cost_usd"],
                cost_unit="per_run",
            )
        )
    return out


def fetch_cursorbench(norm: ModelNormalizer, refresh: bool = False) -> list[Observation]:
    """CursorBench 4.1 table; the effort is written behind the model name."""
    out = []
    for row, _ in table_rows(cached_text("https://cursor.com/cursorbench", refresh=refresh)):
        cells = list(row.values())
        name, effort = split_effort(cells[1])
        out.append(
            make_obs(norm, "cursorbench", name, parse_pct(cells[2]), effort=effort, cost_usd=parse_cost(cells[3]))
        )
    return out


def fetch_swe_atlas(norm: ModelNormalizer, refresh: bool = False) -> list[Observation]:
    """Scale AI's overall SWE Atlas score: refactoring, test writing and codebase questions together."""
    html = next_payload(cached_text("https://labs.scale.com/leaderboard/swe-atlas", refresh=refresh))
    boards, _ = json.JSONDecoder().raw_decode(html, re.search(r'"variants":(?=\[\{"key":)', html).end())
    return [
        make_obs(
            norm,
            "swe_atlas",
            e["model"],
            e["score"] / 100.0,
            org_hint=e["company"],
            stderr=e["confidenceInterval_upper"] / 196.0,
        )
        for board in boards
        if board["key"] == "overall"
        for e in board["entries"]
    ]


def fetch_senior_swe_bench(norm: ModelNormalizer, refresh: bool = False) -> list[Observation]:
    """Senior SWE-Bench: share of tasks whose hidden tests pass."""
    out = []
    for row, _ in table_rows(cached_text("https://senior-swe-bench.snorkel.ai/agents", refresh=refresh)):
        out.append(
            make_obs(
                norm,
                "senior_swe_bench",
                row["model"],
                parse_pct(row["basic solve rate"]),
                harness=row["harness"],
                effort=row["effort"],
                cost_usd=parse_cost(row["output $"]),
            )
        )
    return out


def fetch_swe_rebench(norm: ModelNormalizer, refresh: bool = False) -> list[Observation]:
    """SWE-rebench, final release: pull requests merged between July and October 2026."""
    html = next_payload(cached_text("https://swe-rebench.com", refresh=refresh))
    items, _ = json.JSONDecoder().raw_decode(html, re.search(r'"items":(?=\[\{"modelId":)', html).end())
    out = []
    for item in items:
        stats = item["rangeStats"]["all"].get("1782864000000:1793491200000")
        if stats and stats["runsCount"]:
            out.append(
                make_obs(
                    norm, "swe_rebench", item["modelName"], stats["resolvedRate"] / 100.0, stderr=stats["sem"] / 100.0
                )
            )
    return out


def fetch_sudo_l7(norm: ModelNormalizer, refresh: bool = False) -> list[Observation]:
    """Surge AI's sudo L7 board."""
    soup = BeautifulSoup(cached_text("https://surgehq.ai/benchmarks/sudo-l7", refresh=refresh), "html.parser")
    out = []
    for box in soup.select('[data-cmp-cms-values="sudo-l7"]'):
        cell = {d["data-cmp-cms-value"]: d.get_text(strip=True) for d in box.select("[data-cmp-cms-value]")}
        # "Claude Opus 5.6 (Adaptive/Max)"：括号里是运行设置
        name, _, setting = cell["name"].partition(" (")
        out.append(
            make_obs(norm, "sudo_l7", name, float(cell["score"]) / 100.0, effort=setting.rstrip(")").split("/")[-1])
        )
    return out


# ---------------------------------------------------------------- 数据与系统


def fetch_incident_arena(norm: ModelNormalizer, refresh: bool = False) -> list[Observation]:
    """Incident Arena: share of live outages repaired."""
    raw = json.loads(cached_text("https://incident-arena.com/data/leaderboard.json", refresh=refresh))
    return [
        make_obs(
            norm,
            "incident_arena",
            m["name"],
            m["score"] / 100.0,
            org_hint=m["provider"],
            effort=m["effort"],
            stderr=(m["ci"][1] - m["ci"][0]) / 392.0,
            date=raw["updated"],
        )
        for m in raw["models"]
    ]


def fetch_tbench(norm: ModelNormalizer, refresh: bool = False) -> list[Observation]:
    """Terminal-Bench 4.1 official board."""
    html = next_payload(cached_text("https://www.tbench.ai/", refresh=refresh))
    rows, _ = json.JSONDecoder().raw_decode(html, re.search(r'"rows":(?=\[)', html).end())
    out = []
    for r in rows:
        md, mt = r["metadata"], r["metrics"]
        if r["status"] != "display":
            continue
        half = mt["accuracy_ci95_half_width"] / 100.0
        out.append(
            make_obs(
                norm,
                "terminal_bench_41",
                md["model_display"]["label"],
                # 这里的 accuracy 一律是百分数，0.91 就是 0.91%
                mt["accuracy"] / 100.0,
                org_hint=(md.get("model_org") or {}).get("label"),
                harness=(md.get("agent_display") or {}).get("label"),
                effort=md.get("reasoning_effort"),
                cost_usd=mt.get("total_cost_usd"),
                cost_unit="per_run",
                stderr=half / 1.96 if half else None,
                model_release_date=md["date"],
                # 同时调度好几个模型的产品，不是单个模型
                is_agent_product=bool(md.get("is_router")),
            )
        )
    return out


def _unpack_astro(value: Any) -> Any:
    """Astro wraps every serialized prop as [type, value]; peel the wrapping."""
    if isinstance(value, list) and len(value) == 2 and value[0] in (0, 1):
        kind, inner = value
        if kind == 1:
            return [_unpack_astro(v) for v in inner]
        return {k: _unpack_astro(v) for k, v in inner.items()} if isinstance(inner, dict) else inner
    return value


def fetch_vals(norm: ModelNormalizer, refresh: bool = False) -> list[Observation]:
    """Vals AI boards: names and scores from the table, standard errors from the chart data behind it."""
    pages: list[tuple[str, str, SourceType]] = [
        ("programbench", "programbench", "independent_run"),
        ("code_migration", "code-migration-v1-1", "benchmark_run"),
        ("vibe_code", "vcb-1-100-v1-1", "benchmark_run"),
        ("terminal_bench_41_vals", "terminal-bench-4-1", "independent_run"),
    ]
    out = []
    for benchmark_id, slug, source_type in pages:
        html = cached_text(f"https://www.vals.ai/benchmarks/{slug}", refresh=refresh)
        props = re.search(r'component-url="[^"]*ScatterGraph[^"]*"[^>]*?\sprops="([^"]*)"', html).group(1)
        view = _unpack_astro(json.loads(unescape(props))["benchmarkView"])
        stderr = {key.replace("/", "_", 1): r["stderr"] for key, r in view["tasks"]["overall"].items()}
        for row, tr in table_rows(html):
            key = tr.find("a")["href"].rsplit("/", 1)[-1]
            out.append(
                make_obs(
                    norm,
                    benchmark_id,
                    row["model"],
                    parse_pct(row.get("score") or row["accuracy"]),
                    harness=row.get("harness"),
                    source_type=source_type,
                    cost_usd=parse_cost(row.get("cost / test", "")),
                    stderr=stderr[key] / 100.0 or None,
                )
            )
    return out


def fetch_inferencebench(norm: ModelNormalizer, refresh: bool = False) -> list[Observation]:
    """InferenceBench speedups. Only runs on the current prompt, the ones the site itself shows by default."""
    html = cached_text("https://inferencebench.ai/", refresh=refresh)
    script = re.search(r'src="(script\.js[^"]*)"', html).group(1)
    js = cached_text(f"https://inferencebench.ai/{script}", refresh=refresh)
    out = []
    for block in re.findall(r'\{[^{}]*\btype:\s*"agent"[^{}]*\}', js):
        text = dict(re.findall(r'\b(model|scaffold|mark):\s*"([^"]*)"', block))
        number = {k: float(v) for k, v in re.findall(r"\b(value|sem):\s*([\d.]+)", block)}
        # † = 现行提示词；没有这个标记的是旧提示词跑的，两者成绩不能混着比
        if "†" not in text.get("mark", ""):
            continue
        # 加速比没有上限，折算到 0-1：1 倍算 0，6 倍算 0.5，越高越接近 1
        gain = max(number["value"] - 1.0, 0.01)
        out.append(
            make_obs(
                norm,
                "inferencebench",
                text["model"],
                gain**2 / (gain**2 + 25.0),
                f"{number['value']:.1f}×",
                harness=re.sub(r"\s*·\s*prompt\s+v[\d.]+", "", text["scaffold"], flags=re.I),
                stderr=50.0 * gain / (gain**2 + 25.0) ** 2 * number["sem"],
            )
        )
    return out


def fetch_agents_on_rails(norm: ModelNormalizer, refresh: bool = False) -> list[Observation]:
    """Agents on Rails: tickets and multi-deploy changes in real Rails apps, graded by hidden tests."""
    html = cached_text("https://rubyonrails.org/ai", refresh=refresh)
    data = json.loads(re.search(r'id="ai-benchmark-data"[^>]*>(.*?)</script>', html, re.S)[1])
    # 小题九成的分给"用没用对 Rails 的专用接口"，考的是背接口，不取
    tasks = [t["results"] for t in data["tasks"] if t["type"] != "atomic"]
    out = []
    for m in data["models"]:
        runs = [t[m["id"]] for t in tasks]
        out.append(
            make_obs(
                norm,
                "agents_on_rails",
                m["name"],
                sum(r["score"] for r in runs) / len(runs),
                harness=m["agent"],
                effort=m["effort"],
                cost_usd=sum(r["cost_usd"] for r in runs) / len(runs),
            )
        )
    return out


def fetch_requesty(norm: ModelNormalizer, refresh: bool = False) -> list[Observation]:
    """Requesty: changes taken from its own Go backend, solved only when every hidden test passes."""
    soup = BeautifulSoup(cached_text("https://www.requesty.ai/coding-benchmark", refresh=refresh), "html.parser")
    table = next(t for t in soup.find_all("table") if "Benchmarked" in t.get_text())
    rates = {}
    for tr in table.find_all("tr")[1:]:
        cells = tr.find_all("td")
        rates[cells[1].find(string=True, recursive=False)] = parse_pct(cells[2].get_text())
    # 榜单页停在 12 月 2 日，之后测的几个新模型只写在这篇文章里
    post = cached_text(
        "https://www.requesty.ai/blog/deepseek-v4-1-flash-1214-coding-benchmark.md", refresh=refresh
    )
    for model, rate in re.findall(r"^\|\s*\d+ \| \**([\w.-]+)\**\s*\|\s*\**([\d.]+)%", post, re.M):
        rates.setdefault(model, float(rate) / 100.0)
    return [make_obs(norm, "requesty", model, rate) for model, rate in rates.items()]


def fetch_real_swe(norm: ModelNormalizer, refresh: bool = False) -> list[Observation]:
    """Real-SWE: work in private company codebases, five attempts at each task."""
    soup = BeautifulSoup(cached_text("https://realswe.com/", refresh=refresh), "html.parser")
    out = []
    for row in soup.select_one('figure[aria-label="Model leaderboard"] ol').find_all("li", recursive=False):
        link = row.select_one('a[href^="/models/"]')
        # 名字有缩写时，全称藏在给读屏软件用的那一段里
        name = (link.select_one(".sr-only") or link).get_text(strip=True)
        rate, low, high = re.findall(r"([\d.]+)%", row.get_text(" "))[:3]
        out.append(
            make_obs(norm, "real_swe", name, float(rate) / 100.0, stderr=(float(high) - float(low)) / 200.0)
        )
    return out


def fetch_livebench(norm: ModelNormalizer, refresh: bool = False) -> list[Observation]:
    """LiveBench 2.0: the coding suite and the long-running suite, averaged."""
    home = cached_text("https://livebench.ai/", refresh=refresh)
    script = re.search(r'src="\.(/static/js/main[^"]+)"', home)[1]
    # 每一期的日期只写在脚本里，取最新一期
    release = max(re.findall(r'"(20\d{6})"', cached_text(f"https://livebench.ai{script}", refresh=refresh)))
    table = cached_text(f"https://livebench.ai/data/{release}/table.csv", refresh=refresh)
    return [
        make_obs(norm, "livebench", r["model"], (float(r["coding"]) + float(r["long_agentic"])) / 200.0)
        for r in csv.DictReader(io.StringIO(table))
    ]


def fetch_iac_bench(norm: ModelNormalizer, refresh: bool = False) -> list[Observation]:
    """iac-bench: OpenTofu modules checked against real plan output."""
    page = cached_text("https://www.massdriver.cloud/llm-rankings", refresh=refresh)
    release = re.search(r"iac-bench (20\d\d-\d\d)", page)[1]
    stats = json.loads(
        cached_text(
            "https://raw.githubusercontent.com/massdriver-cloud/iac-bench/main/"
            f"results/{release}/analysis/stats.json",
            refresh=refresh,
        )
    )
    # 总分里有三成是 AI 评的，评委自己也在榜上，只取程序检查的那部分
    return [
        make_obs(norm, "iac_bench", model, s["mechanical_only"] / 100.0) for model, s in stats["models"].items()
    ]


def fetch_argo_bench(norm: ModelNormalizer, refresh: bool = False) -> list[Observation]:
    """Argo-Bench: warehouse questions on a simulated company, graded by code."""
    soup = BeautifulSoup(cached_text("https://argo-bench.com/", refresh=refresh), "html.parser")
    table = next(t for t in soup.find_all("table") if "Solved" in t.find("tr").get_text())
    out = []
    for tr in table.find_all("tr")[1:]:
        cells = [td.get_text(" ", strip=True) for td in tr.find_all("td")]
        name, effort = split_effort(cells[1])
        out.append(
            make_obs(norm, "argo_bench", name, float(cells[2]) / 100.0, effort=effort, cost_usd=parse_cost(cells[4]))
        )
    return out


def fetch_aim_sql(norm: ModelNormalizer, refresh: bool = False) -> list[Observation]:
    """AIMultiple text-to-SQL, using the score that also accepts correct answers written differently."""
    page = cached_text("https://aimultiple.com/text-to-sql", refresh=refresh).replace("\\/", "/")
    link = re.search(r"https://cdn\.aimultiple\.com/benchmark_data/article5_text-to-sql_data\.zip\?v=\d+", page).group(0)
    archive = zipfile.ZipFile(io.BytesIO(cached_get(link, refresh=refresh, binary=True)))
    latest: dict[str, dict[str, str]] = {}
    with archive.open("text-to-sql-execution-match-bracket.csv") as f:
        for r in csv.DictReader(io.TextIOWrapper(f, encoding="utf-8-sig")):
            if r["question_bucket"] == "all" and r["sql_exec_match_adjudicated"]:
                if r["name"] not in latest or r["created_at"] > latest[r["name"]]["created_at"]:
                    latest[r["name"]] = r
    out = []
    for name, r in latest.items():
        # 原表的分母只含选对了库的题，这里换算成全部题目，每个模型分母一样
        total = int(r["question_count"])
        rate = float(r["sql_exec_match_adjudicated"]) * int(r["sql_exec_match_routed_n"]) / total
        out.append(
            make_obs(
                norm, "aim_sql", name, rate, date=r["created_at"], stderr=(rate * (1.0 - rate) / total) ** 0.5
            )
        )
    return out


# FrontierCS 2 里和后端沾边的类别；GPU 核函数、芯片设计、机器学习、密码学这些不取
_FCS2_CATEGORIES = {
    "Database",
    "HPC",
    "Network",
    "Programming Language",
    "Theory",
    "Software Engineering",
    "Machine Learning Systems",
}


def fetch_frontiercs(norm: ModelNormalizer, refresh: bool = False) -> list[Observation]:
    """FrontierCS 2: share of research systems where the model's version beats the published one."""
    raw = json.loads(
        cached_text(
            "https://huggingface.co/datasets/FrontierCS2/FrontierCS-2-runs/resolve/main/metadata/formal-results.json",
            refresh=refresh,
        )
    )
    wanted = {t["task"] for t in raw["tasks"] if t["category"] in _FCS2_CATEGORIES}
    passed: dict[str, list[bool]] = {}
    for run in raw["runs"]:
        if run["task"] in wanted:
            passed.setdefault(run["candidate_name"], []).append(run["verdict"] == "PASS")
    out = []
    for candidate, results in passed.items():
        # 写法是 "Claude Code · Opus 5.5 (Subscription, max effort)"：脚手架、模型、设置
        harness, _, name = re.sub(r"\s*\(.*\)$", "", candidate).replace(" - ", " · ").rpartition(" · ")
        # 官网注明这个代号就是 MiniMax M4
        name = "MiniMax M4" if name == "Happy Llama" else name
        out.append(
            make_obs(
                norm,
                "frontiercs",
                name,
                sum(results) / len(results),
                f"{sum(results)} / {len(results)}",
                harness=harness or None,
                date=raw["generated_at"],
            )
        )
    return out


def fetch_open_world_engineer(norm: ModelNormalizer, refresh: bool = False) -> list[Observation]:
    """OpenWorldEngineer's software tasks; eight attempts at each task."""
    js = cached_text("https://openworldengineer.mercor.com/assets/data.js", refresh=refresh)
    raw, _ = json.JSONDecoder().raw_decode(js, re.search(r"window\.RWE_DATA\s*=\s*", js).end())
    ids = [t["id"] for t in raw["tasks"] if t["area"] == "software"]
    out = []
    for m in raw["models"]:
        means = [sum(r["scores"]) / len(r["scores"]) for t in ids if (r := raw["results"][m["id"]].get(t))]
        if len(means) == len(ids):
            out.append(
                make_obs(
                    norm,
                    "open_world",
                    m["name"],
                    sum(means) / len(means),
                    org_hint=m["provider"],
                    effort=m["effort"],
                )
            )
    return out


# ---------------------------------------------------------------- 安全


def fetch_lscbench(norm: ModelNormalizer, refresh: bool = False) -> list[Observation]:
    """Last Secure Code Benchmark: share of tasks where the code both works and resists the replayed attack."""
    runs = json.loads(
        cached_text(
            "https://raw.githubusercontent.com/alibaba/last-secure-code-benchmark/main/traces/catalog.json",
            refresh=refresh,
        )
    )
    planned = len({(r["task"], r["tier"]) for r in runs})
    scenarios = planned / len({r["tier"] for r in runs})
    solved: dict[tuple[str, str], int] = {}
    for r in runs:
        key = (r["model"], r["agent"])
        solved[key] = solved.get(key, 0) + r["reward"]
    out = []
    for (model, agent), wins in solved.items():
        rate = wins / planned
        # 每个场景有大中小三个版本，三者几乎同进同退，误差按场景数算
        out.append(
            make_obs(norm, "lscbench", model, rate, harness=agent, stderr=(rate * (1.0 - rate) / scenarios) ** 0.5)
        )
    return out


def fetch_aikido_arena(norm: ModelNormalizer, refresh: bool = False) -> list[Observation]:
    """Aikido Arena: share of known vulnerabilities found again in one pass over the source."""
    soup = BeautifulSoup(cached_text("https://www.aikido.dev/aikido-arena", refresh=refresh), "html.parser")
    # 每个模型还有两遍、三遍合起来算的行，只取单遍的平均
    return [
        make_obs(
            norm,
            "aikido_arena",
            row["data-model"],
            float(row["data-cves-detected-percent"]) / 100.0,
            date=row["data-benchamark-date"],
        )
        for row in soup.select('.cms-model-item[data-run-count="1"]')
    ]


def fetch_endor(norm: ModelNormalizer, refresh: bool = False) -> list[Observation]:
    """Endor Labs' agent security league: share of features rebuilt without the original vulnerability."""
    soup = BeautifulSoup(
        cached_text("https://www.endorlabs.com/research/ai-code-security-benchmark", refresh=refresh), "html.parser"
    )
    out = []
    for tr in soup.select("tr[data-row]"):
        cells = [td.get_text(" ", strip=True) for td in tr.find_all("td")]
        out.append(
            make_obs(norm, "endor_league", tr["data-model"], parse_pct(cells[4]), harness=tr["data-harness"], date=cells[5])
        )
    return out


def fetch_cwe_bench(norm: ModelNormalizer, refresh: bool = False) -> list[Observation]:
    """CWE-bench v2, the score on its private half: nobody could have trained on those tasks."""
    soup = BeautifulSoup(cached_text("https://cwe-bench.com/", refresh=refresh), "html.parser")
    return [
        make_obs(
            norm,
            "cwe_bench",
            # 藏在属性里的名字少了版本号，要取页面上显示的
            tr.select_one(".lb-name").get_text(" ", strip=True),
            float(tr["data-p1-heldout"]) / 100.0,
            harness=tr.select_one(".lb-harness-cell").get_text(strip=True),
            cost_usd=parse_cost(tr["data-cost-heldout"]),
        )
        for tr in soup.select("tr[data-p1-heldout]")
    ]


def fetch_autobaxbench(norm: ModelNormalizer, refresh: bool = False) -> list[Observation]:
    """AutoBaxBench, medium and hard sets averaged: share of services that work and survive the security tests."""
    rates: dict[str, list[float]] = {}
    for level in ("medium", "hard"):
        url = f"https://raw.githubusercontent.com/eth-sri/baxbench-website/main/static/data/leaderboard_data_abb_{level}.json"
        for r in json.loads(cached_text(url, refresh=refresh)):
            # 带 * 的模型参与过出题，成绩不作数
            if "*" not in r["model"]:
                rates.setdefault(r["model"], []).append(r["sec_pass_1"])
    # 两档各 10 个场景，每个场景换 14 种框架重写；同一场景几乎同进同退，误差按 20 个场景算
    return [
        make_obs(norm, "autobaxbench", model, rate := sum(v) / 2.0, stderr=(rate * (1.0 - rate) / 20.0) ** 0.5)
        for model, v in rates.items()
        if len(v) == 2
    ]


# ---------------------------------------------------------------- Artificial Analysis

_AA = "https://artificialanalysis.ai"
# 评测页路径 -> 我们的基准；同名字段在总表、安全指数页、单项页里都可能出现
_AA_EVALUATIONS = {
    "frontiercode-2-0": "frontiercode_2_aa",
    "terminalbench-4-1": "terminal_bench_41_aa",
    "cwe-bench-aa": "cwe_bench_aa",
    "deepsecbench-aa": "deepsecbench",
}
# 拒答超过一半的安全评测只反映安全策略，不反映能力
_AA_MAX_REFUSAL = 0.5


def load_aa_model_pool(refresh: bool = False) -> list[dict[str, Any]]:
    """One record per model setup: name, lab, release date, scores and refusal rates by evaluation."""
    nav = json.loads(cached_text(f"{_AA}/api/nav", refresh=refresh))
    released = {r["slug"]: r.get("releaseDate") for r in nav["releases"]}
    pool: dict[str, dict[str, Any]] = {}

    def merge(obj: dict[str, Any], scores: dict[str, Any], refusals: dict[str, Any]) -> None:
        release = obj.get("release") or {}
        rec = pool.setdefault(obj["id"], {"scores": {}, "refusals": {}, "name": None, "lab": None, "released": None})
        rec["name"] = rec["name"] or obj.get("shortName") or obj.get("name")
        rec["lab"] = rec["lab"] or obj.get("modelCreatorName") or (obj.get("creator") or {}).get("name")
        rec["released"] = rec["released"] or obj.get("releaseDate") or released.get(release.get("slug"))
        for target, values in ((rec["scores"], scores), (rec["refusals"], refusals)):
            for key, value in values.items():
                if key in _AA_EVALUATIONS and isinstance(value, (int, float)):
                    target.setdefault(key, value)

    def objects(path: str, marker: str) -> list[dict[str, Any]]:
        html = next_payload(cached_text(f"{_AA}{path}", refresh=refresh))
        found = []
        for m in re.finditer(r'\{"id":"[0-9a-f-]{36}",' + marker, html):
            try:
                found.append(json.JSONDecoder().raw_decode(html, m.start())[0])
            except json.JSONDecodeError:
                # 页面会把长数据切成几段，被切断的那个对象在别处还有完整的一份
                continue
        return found

    # 总表模型最全；安全类评测只在安全指数页和单项页上有
    for obj in objects("/leaderboards/models", '"release":'):
        merge(obj, obj.get("scores") or {}, {})
    for obj in objects("/evaluations/artificial-analysis-cyber-index", '"slug":'):
        merge(obj, obj.get("scoreByEvaluation") or {}, obj.get("refusalRateByEvaluation") or {})
    for slug in _AA_EVALUATIONS:
        for obj in objects(f"/evaluations/{slug}", '"slug":'):
            merge(obj, {slug: obj.get("score")}, {slug: obj.get("refusalRate")})
    return [r for r in pool.values() if r["name"]]


def enrich_meta_from_aa_pool(
    norm: ModelNormalizer, meta_map: dict[str, ModelMetadata], pool: list[dict[str, Any]]
) -> None:
    """Fill in release dates no other source has."""
    for rec in pool:
        released = normalize_iso_date(rec["released"])
        if not released:
            continue
        cid, display, org, _, _, _ = norm.normalize(rec["name"], org_hint=rec["lab"])
        meta = meta_map.setdefault(cid, ModelMetadata(canonical_id=cid, display_name=display, organization=org))
        meta.release_date = meta.release_date or released


def fetch_artificial_analysis(norm: ModelNormalizer, pool: list[dict[str, Any]]) -> list[Observation]:
    """Artificial Analysis' own runs, plus the ones it stopped listing after a newer version came out."""

    def read(records: Iterable[dict[str, Any]]) -> list[Observation]:
        return [
            make_obs(
                norm,
                benchmark_id,
                rec["name"],
                rec["scores"][slug],
                org_hint=rec["lab"],
                source_type="independent_run",
                model_release_date=rec["released"],
            )
            for rec in records
            for slug, benchmark_id in _AA_EVALUATIONS.items()
            if slug in rec["scores"] and rec["refusals"].get(slug, 0.0) <= _AA_MAX_REFUSAL
        ]

    # AA 一出新版就把旧版的成绩从页面撤下，但成绩本身仍然有效，所以见过的都按它的原名存下来
    archive = {r["name"]: r for r in json.loads(AA_ARCHIVE_PATH.read_text(encoding="utf-8"))}
    for rec in pool:
        if rec["scores"]:
            old = archive.get(rec["name"], {"scores": {}, "refusals": {}})
            archive[rec["name"]] = {
                **rec,
                "scores": old["scores"] | rec["scores"],
                "refusals": old["refusals"] | rec["refusals"],
            }
    records = sorted(archive.values(), key=lambda r: r["name"])
    AA_ARCHIVE_PATH.write_text(json.dumps(records, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")

    out = read(pool)
    listed = {(o.canonical_model_id, o.benchmark_id) for o in out}
    return out + [o for o in read(records) if (o.canonical_model_id, o.benchmark_id) not in listed]


OFFICIAL_SOURCES = {
    "Cognition": fetch_frontiercode_2,
    "FrontierSWE": fetch_frontierswe,
    "Bug Hunt Bench": fetch_bughunt,
    "CursorBench": fetch_cursorbench,
    "Scale AI": fetch_swe_atlas,
    "Senior SWE-Bench": fetch_senior_swe_bench,
    "SWE-rebench": fetch_swe_rebench,
    "Surge AI": fetch_sudo_l7,
    "Agents on Rails": fetch_agents_on_rails,
    "Requesty": fetch_requesty,
    "Real-SWE": fetch_real_swe,
    "LiveBench": fetch_livebench,
    "iac-bench": fetch_iac_bench,
    "Aikido": fetch_aikido_arena,
    "Terminal-Bench": fetch_tbench,
    "Incident Arena": fetch_incident_arena,
    "Vals AI": fetch_vals,
    "Argo-Bench": fetch_argo_bench,
    "AIMultiple": fetch_aim_sql,
    "InferenceBench": fetch_inferencebench,
    "FrontierCS": fetch_frontiercs,
    "Mercor": fetch_open_world_engineer,
    "CWE-bench": fetch_cwe_bench,
    "LSCBench": fetch_lscbench,
    "Endor Labs": fetch_endor,
    "AutoBaxBench": fetch_autobaxbench,
}
