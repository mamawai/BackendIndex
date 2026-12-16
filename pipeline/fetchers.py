"""Live data fetchers and parsers for all verified backend benchmark sources."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote

import requests
from bs4 import BeautifulSoup

from config import BENCHMARK_REGISTRY, SourceType
from models import ModelMetadata, Observation
from normalizer import ModelNormalizer, infer_organization, normalize_effort, normalize_harness

ROOT = Path(__file__).resolve().parent
CACHE_DIR = ROOT / "cache"
CACHE_DIR.mkdir(parents=True, exist_ok=True)

HEADERS = {"User-Agent": "BackendIndex-ETL/1.0"}
DEFAULT_TTL_SEC = 12 * 3600
OFFLINE_CACHE_ONLY = False


def cached_get(url: str, refresh: bool = False, binary: bool = False) -> bytes:
    """Fetch URL with local disk cache and transient retries; fall back to stale cache if offline."""
    digest = hashlib.sha256(url.encode("utf-8")).hexdigest()[:16]
    ext = ".bin" if binary else ".txt"
    cache_path = CACHE_DIR / f"{digest}{ext}"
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
                time.sleep(1.0 * (2**attempt))
                continue
            break
    if not refresh and cache_path.exists():
        return cache_path.read_bytes()
    assert last_exc is not None
    raise last_exc


def cached_text(url: str, refresh: bool = False) -> str:
    return cached_get(url, refresh=refresh, binary=False).decode("utf-8", errors="ignore")


def normalize_iso_date(raw: str | None) -> str | None:
    """Normalize heterogeneous upstream date formats (e.g. 'Oct 28, 2026', '2026/06/01') to ISO."""
    if not raw:
        return None
    clean = re.sub(r"\s+", " ", raw).strip()
    if not clean:
        return None
    if re.match(r"^\d{4}-\d{2}-\d{2}$", clean):
        return clean
    if re.match(r"^\d{4}-\d{2}$", clean):
        return clean
    slash_m = re.match(r"^(\d{4})/(\d{1,2})/(\d{1,2})$", clean)
    if slash_m:
        y, m, d = int(slash_m.group(1)), int(slash_m.group(2)), int(slash_m.group(3))
        return f"{y:04d}-{m:02d}-{d:02d}"
    for fmt in ("%b %d, %Y", "%B %d, %Y", "%b %d %Y", "%Y-%m-%dT%H:%M:%SZ"):
        try:
            return datetime.strptime(clean, fmt).strftime("%Y-%m-%d")
        except ValueError:
            pass
    iso_m = re.search(r"(\d{4}-\d{2}-\d{2})", clean)
    if iso_m:
        return iso_m.group(1)
    return clean


def parse_pct(text: str) -> tuple[float | None, float | None]:
    """Parse percentage/rate strings like '71.2% ± 2.9%' or '0.699' into [0,1]."""
    if not text:
        return None, None
    clean = text.replace(",", "").strip()
    m = re.search(r"(-?\d+(?:\.\d+)?)\s*%?(?:\s*±\s*(\d+(?:\.\d+)?)\s*%?)?", clean)
    if not m:
        return None, None
    val = float(m.group(1))
    margin = float(m.group(2)) if m.group(2) else None
    if "%" in clean or val > 1.0:
        val = val / 100.0
        if margin is not None:
            margin = margin / 100.0
    return max(0.0, min(1.0, val)), margin


def parse_cost(text: str) -> float | None:
    if not text:
        return None
    clean = text.replace(",", "").strip().lower()
    m = re.search(r"\$?\s*(\d+(?:\.\d+)?)\s*(k)?", clean)
    if not m:
        return None
    val = float(m.group(1))
    if m.group(2) == "k":
        val *= 1000.0
    return val


def parse_tokens(text: str) -> float | None:
    if not text:
        return None
    clean = text.replace(",", "").strip().lower()
    m = re.search(r"(\d+(?:\.\d+)?)\s*([kmb])?", clean)
    if not m:
        return None
    val = float(m.group(1))
    mult = {"k": 1e3, "m": 1e6, "b": 1e9}.get(m.group(2) or "", 1.0)
    return val * mult


def _valid_http_url(url: str | None) -> str | None:
    if url and url.strip().startswith(("http://", "https://")):
        return url.strip()
    return None


def make_obs(
    norm: ModelNormalizer,
    benchmark_id: str,
    raw_model: str,
    raw_score: float,
    raw_display: str,
    *,
    org_hint: str | None = None,
    harness: str | None = None,
    effort: str | None = None,
    source_family: str | None = None,
    source_type: SourceType | None = None,
    source_url: str | None = None,
    date: str | None = None,
    cost_usd: float | None = None,
    cost_unit: str | None = None,
    tokens: float | None = None,
    duration_sec: float | None = None,
    margin: float | None = None,
    force_agent_product: bool = False,
    extra: dict[str, Any] | None = None,
) -> Observation:
    spec = BENCHMARK_REGISTRY[benchmark_id]
    cid, disp, org, parsed_eff, parsed_harness, is_agent = norm.normalize(
        raw_model, org_hint=org_hint, harness_hint=harness
    )
    resolved_url = _valid_http_url(source_url) or spec.source_url
    obs_extra = dict(extra) if extra else {}
    if margin is not None and margin > 0 and "stderr" not in obs_extra:
        # 上游 '± X%' 区间半宽折算为 1 倍标准误 SE，与 CSV 自带 stderr 口径统一
        obs_extra["stderr"] = round(margin / 1.96, 5)
    return Observation(
        raw_model_name=raw_model,
        canonical_model_id=cid,
        display_name=disp,
        organization=org,
        benchmark_id=benchmark_id,
        benchmark_name=spec.name,
        category=spec.category,
        raw_score=max(0.0, min(1.0, raw_score)),
        raw_display=raw_display,
        source_family=source_family or spec.source_family,
        source_type=source_type or spec.default_source_type,
        source_url=resolved_url,
        harness=normalize_harness(parsed_harness or harness),
        effort=normalize_effort(effort or parsed_eff),
        date=normalize_iso_date(date),
        cost_usd=cost_usd,
        cost_unit=cost_unit if cost_usd is not None else None,
        tokens=tokens,
        duration_sec=duration_sec,
        margin=margin,
        is_agent_product=force_agent_product or is_agent,
        extra=obs_extra,
    )


def fetch_openrouter_and_aa(
    norm: ModelNormalizer, refresh: bool = False
) -> tuple[dict[str, ModelMetadata], list[Observation]]:
    """Fetch OpenRouter live pricing/context/open-weight metadata & embedded AA reference scores."""
    raw = json.loads(cached_text("https://openrouter.ai/api/v1/models", refresh=refresh))
    models = raw.get("data", [])
    norm.register_openrouter_models(models)

    meta_map: dict[str, ModelMetadata] = {}
    obs_list: list[Observation] = []

    for m in models:
        mid = m.get("id", "")
        if any(tag in mid for tag in (":batch", ":free", ":extended", ":tee")):
            continue
        raw_name = m.get("name", mid)
        org_part, model_part = (
            [p.strip() for p in raw_name.split(":", 1)] if ":" in raw_name else ("", raw_name)
        )
        cid, disp, org, _, _, _ = norm.normalize(model_part, org_hint=org_part)
        pricing = m.get("pricing") or {}
        try:
            prompt_1m = float(pricing["prompt"]) * 1_000_000 if pricing.get("prompt") else None
            comp_1m = float(pricing["completion"]) * 1_000_000 if pricing.get("completion") else None
            cache_1m = (
                float(pricing["input_cache_read"]) * 1_000_000
                if pricing.get("input_cache_read")
                else None
            )
        except (ValueError, TypeError):
            prompt_1m = comp_1m = cache_1m = None

        # 按行业通用 3:1 输入/输出配比计算 API 综合均价
        blended = (
            round((3.0 * prompt_1m + comp_1m) / 4.0, 4)
            if prompt_1m is not None and comp_1m is not None
            else None
        )
        hf_id = m.get("hugging_face_id")
        is_open = bool(hf_id)
        created = m.get("created")
        listed = (
            datetime.fromtimestamp(created, tz=timezone.utc).strftime("%Y-%m-%d")
            if isinstance(created, (int, float)) and created > 0
            else None
        )

        if cid not in meta_map or (":" not in mid and meta_map[cid].openrouter_id and ":" in meta_map[cid].openrouter_id):
            meta_map[cid] = ModelMetadata(
                canonical_id=cid,
                display_name=disp,
                organization=org,
                listed_date=listed,
                is_open_weight=is_open,
                context_length=m.get("context_length"),
                prompt_price_per_1m=round(prompt_1m, 4) if prompt_1m is not None else None,
                completion_price_per_1m=round(comp_1m, 4) if comp_1m is not None else None,
                cache_read_price_per_1m=round(cache_1m, 4) if cache_1m is not None else None,
                blended_price_per_1m=blended,
                openrouter_id=mid,
                huggingface_id=hf_id,
            )

        aa = (m.get("benchmarks") or {}).get("artificial_analysis") or {}
        if aa.get("engineering_index") is not None:
            val = float(aa["engineering_index"]) / 100.0
            obs_list.append(
                make_obs(
                    norm,
                    "aa_engineering",
                    model_part,
                    val,
                    f"{aa['engineering_index']:.1f}",
                    org_hint=org_part,
                    extra={"raw_value": round(float(aa["engineering_index"]), 2), "raw_unit": "index_pts"},
                )
            )

    return meta_map, obs_list


def fetch_epoch_archive(
    norm: ModelNormalizer,
    meta_map: dict[str, ModelMetadata],
    official_pairs: set[tuple[str, str]] | None = None,
    refresh: bool = False,
) -> list[Observation]:
    """Ingest Epoch AI benchmark_data.zip CSVs, yielding cleanly to direct official tracks when present."""
    zip_bytes = cached_get("https://epoch.ai/data/benchmark_data.zip", refresh=refresh, binary=True)
    zf = zipfile.ZipFile(io.BytesIO(zip_bytes))

    all_mm_rows = list(csv.DictReader(io.TextIOWrapper(zf.open("model_metadata.csv"), encoding="utf-8")))
    # 仅将具备显式 display_name 的行注册进名称分组表（避免老模型别名漂移），但元数据回填覆盖所有有效 model_group
    norm.register_epoch_metadata([r for r in all_mm_rows if (r.get("display_name") or "").strip()])

    for r in all_mm_rows:
        grp = (r.get("model_group") or "").strip()
        if not grp:
            continue
        cid, disp, org, _, _, _ = norm.normalize(grp, org_hint=r.get("organization"))
        acc = (r.get("accessibility") or "").lower()
        is_open = "open" in acc
        rel_date = normalize_iso_date((r.get("date") or "").strip() or None)
        if cid not in meta_map:
            meta_map[cid] = ModelMetadata(
                canonical_id=cid,
                display_name=disp,
                organization=org,
                release_date=rel_date,
                is_open_weight=is_open,
            )
        else:
            if rel_date and (not meta_map[cid].release_date or rel_date > meta_map[cid].release_date):
                meta_map[cid].release_date = rel_date
            if is_open:
                meta_map[cid].is_open_weight = True

    specs_map: list[tuple[str, str, str, str | None, str | None]] = [
        ("mirrorcode.csv", "mirrorcode", "mean_score", None, None),
        ("frontierswe_external.csv", "frontierswe", "Implementation", "Harness", None),
        ("frontierswe_external.csv", "frontierswe_perf", "Performance", "Harness", None),
        ("frontiercode_external.csv", "frontiercode", "Main score", "Harness", "Reasoning effort"),
        ("deepswe_external.csv", "deepswe", "Pass@1", "Harness", "Reasoning effort"),
        ("cursorbench_external.csv", "cursorbench", "Score", None, "Reasoning level"),
        ("gso_external.csv", "gso", "Score OPT@1", "Scaffold", None),
    ]

    obs_list: list[Observation] = []
    for filename, bench_id, score_col, harness_col, effort_col in specs_map:
        if filename not in zf.namelist():
            continue
        rows = list(csv.DictReader(io.TextIOWrapper(zf.open(filename), encoding="utf-8")))
        for r in rows:
            raw_ver = (r.get("Model version") or r.get("Name") or "").strip()
            raw_val_str = (r.get(score_col) or "").strip()
            if not raw_ver or not raw_val_str:
                continue
            try:
                raw_num = float(raw_val_str)
            except ValueError:
                continue

            extra: dict[str, Any] = {}
            val = raw_num / 100.0 if raw_num > 1.0 else raw_num
            raw_display = f"{val * 100:.1f}%"

            harness = (r.get(harness_col) or "").strip() or None if harness_col else None
            effort = (r.get(effort_col) or "").strip() or None if effort_col else None
            eval_date = (r.get("Evaluation date") or "").strip() or None
            row_url = _valid_http_url(r.get("Source link")) or _valid_http_url(r.get("Source"))

            cost_val = None
            if r.get("Cost per task"):
                try:
                    cost_val = float(r["Cost per task"])
                except ValueError:
                    pass
            tok_val = None
            if r.get("Tokens per task"):
                try:
                    tok_val = float(r["Tokens per task"])
                except ValueError:
                    pass
            stderr_val = None
            if r.get("stderr"):
                try:
                    stderr_val = float(r["stderr"])
                    if stderr_val > 1.0:
                        stderr_val /= 100.0
                except ValueError:
                    stderr_val = None
            if stderr_val and stderr_val > 0:
                extra["stderr"] = round(stderr_val, 5)

            obs = make_obs(
                norm,
                bench_id,
                raw_ver,
                val,
                raw_display,
                org_hint=r.get("Organization"),
                harness=harness,
                effort=effort,
                source_url=row_url,
                date=eval_date,
                cost_usd=cost_val,
                cost_unit="per_task",
                tokens=tok_val,
                margin=round(1.96 * stderr_val, 4) if stderr_val and stderr_val > 0 else None,
                extra=extra,
            )

            # Skip Epoch mirror entries when the authoritative official source already provides that (model, benchmark)
            if official_pairs and (obs.canonical_model_id, bench_id) in official_pairs:
                continue

            obs_list.append(obs)
    return obs_list


def fetch_tbench(norm: ModelNormalizer, refresh: bool = False) -> list[Observation]:
    """Parse Terminal-Bench 4.1 from tbench.ai Next.js RSC JSON rows (with HTML table fallback)."""
    url = "https://www.tbench.ai/"
    html = cached_text(url, refresh=refresh)
    obs_list: list[Observation] = []

    unesc = html.replace('\\"', '"').replace("\\\\", "\\")
    rows_m = re.search(r'"rows":\[', unesc)
    if rows_m:
        try:
            rows, _ = json.JSONDecoder().raw_decode(unesc, rows_m.end() - 1)
        except json.JSONDecodeError:
            rows = []
        for r in rows:
            if not isinstance(r, dict) or r.get("status") not in (None, "display"):
                continue
            md = r.get("metadata") or {}
            mt = r.get("metrics") or {}
            model_name = ((md.get("model_display") or {}).get("label") or "").strip()
            acc = mt.get("accuracy")
            if not model_name or not isinstance(acc, (int, float)):
                continue
            rate = max(0.0, min(1.0, float(acc) / 100.0 if float(acc) > 1.0 else float(acc)))
            ci_raw = mt.get("accuracy_ci95_half_width")
            margin = float(ci_raw) / 100.0 if isinstance(ci_raw, (int, float)) and ci_raw > 0 else None
            disp = f"{rate * 100:.1f}% ± {margin * 100:.1f}%" if margin is not None else f"{rate * 100:.1f}%"
            agent = ((md.get("agent_display") or {}).get("label") or "").strip() or None
            org_hint = ((md.get("model_org") or {}).get("label") or "").strip() or None
            effort = (md.get("reasoning_effort") or "").strip() or None
            # metadata.date 是模型发布日期而非评测日期，仅用于新鲜度判断
            release = normalize_iso_date(md.get("release_date") or md.get("date"))
            tokens = float(mt["total_tokens"]) if isinstance(mt.get("total_tokens"), (int, float)) else None
            cost = round(float(mt["total_cost_usd"]), 2) if isinstance(mt.get("total_cost_usd"), (int, float)) else None
            dur = (
                round(float(mt["avg_trial_duration_sec"]), 1)
                if isinstance(mt.get("avg_trial_duration_sec"), (int, float))
                else None
            )
            obs_list.append(
                make_obs(
                    norm,
                    "terminal_bench_41",
                    model_name,
                    rate,
                    disp,
                    org_hint=org_hint,
                    harness=agent,
                    effort=effort,
                    source_family="Harbor / TBench",
                    source_type="benchmark_run",
                    source_url=url,
                    cost_usd=cost,
                    cost_unit="per_run",
                    tokens=tokens,
                    duration_sec=dur,
                    margin=round(margin, 4) if margin is not None else None,
                    extra={"model_release_date": release} if release else None,
                )
            )
        if obs_list:
            return obs_list

    # HTML <table> 回退（兼容旧版 SSR 表格结构）
    soup = BeautifulSoup(html, "html.parser")
    for tbl in soup.find_all("table"):
        trs = tbl.find_all("tr")
        if len(trs) < 15:
            continue
        for tr in trs[1:]:
            cols = [c.get_text(" ", strip=True) for c in tr.find_all("td")]
            if len(cols) < 4:
                continue
            model_name = cols[1]
            agent = cols[2] if len(cols) > 2 else None
            rate, margin = parse_pct(cols[3])
            if rate is None:
                continue
            release = normalize_iso_date(cols[4]) if len(cols) > 4 else None
            tokens = parse_tokens(cols[5]) if len(cols) > 5 else None
            cost = parse_cost(cols[6]) if len(cols) > 6 else None
            obs_list.append(
                make_obs(
                    norm,
                    "terminal_bench_41",
                    model_name,
                    rate,
                    cols[3],
                    harness=agent,
                    source_family="Harbor / TBench",
                    source_type="benchmark_run",
                    source_url=url,
                    cost_usd=cost,
                    cost_unit="per_run",
                    tokens=tokens,
                    margin=margin,
                    extra={"model_release_date": release} if release else None,
                )
            )
    return obs_list


def fetch_bughunt(norm: ModelNormalizer, refresh: bool = False) -> list[Observation]:
    """Parse Bug Hunt Bench native JSON (excluding superseded partial runs)."""
    raw = json.loads(cached_text("https://bughunt.productcompass.pm/data/benchmark.json", refresh=refresh))
    planted = float(raw.get("meta", {}).get("planted_total", 105))
    obs_list: list[Observation] = []
    for r in raw.get("runs", []):
        if r.get("superseded"):
            continue
        model = (r.get("model") or "").strip()
        fixed = r.get("fixed")
        if not model or fixed is None:
            continue
        score = float(fixed) / planted
        obs_list.append(
            make_obs(
                norm,
                "bughunt",
                model,
                score,
                f"{float(fixed):.1f} / {int(planted)} ({score * 100:.1f}%)",
                org_hint=r.get("vendor"),
                harness=r.get("harness"),
                effort=r.get("effort"),
                source_type="benchmark_run",
                date=r.get("date"),
                cost_usd=float(r["cost_usd"]) if r.get("cost_usd") is not None else None,
                cost_unit="per_run",
                duration_sec=float(r["wall_min"]) * 60.0 if r.get("wall_min") is not None else None,
            )
        )
    return obs_list


def fetch_vals(norm: ModelNormalizer, refresh: bool = False) -> list[Observation]:
    """Parse Vals AI SSR HTML tables for SWE-bench, ProgramBench, Code Migration, IOI, SRE Bench, Terminal-Bench 4.0/4.1."""
    pages: list[tuple[str, str, SourceType]] = [
        ("vals_swebench", "https://www.vals.ai/benchmarks/swebench", "independent_run"),
        ("vals_programbench", "https://www.vals.ai/benchmarks/programbench", "independent_run"),
        ("vals_code_migration", "https://www.vals.ai/benchmarks/code-migration-v1-1", "benchmark_run"),
        ("vals_ioi", "https://www.vals.ai/benchmarks/ioi", "benchmark_run"),
        ("vals_srebench", "https://www.vals.ai/benchmarks/srebench", "independent_run"),
        ("terminal_bench_41", "https://www.vals.ai/benchmarks/terminal-bench-4-1", "independent_run"),
        ("terminal_bench_40", "https://www.vals.ai/benchmarks/terminal-bench-4", "independent_run"),
    ]
    obs_list: list[Observation] = []
    for bench_id, url, stype in pages:
        html = cached_text(url, refresh=refresh)
        soup = BeautifulSoup(html, "html.parser")
        tbl = soup.find("table")
        if not tbl:
            continue
        # Vals 页面上明确写了"已归档、不再测新模型"的基准，新鲜度直接按陈旧算
        archived = "Archived Benchmark" in html
        headers = [th.get_text(" ", strip=True).lower() for th in tbl.find_all("tr")[0].find_all(["th", "td"])]
        for tr in tbl.find_all("tr")[1:]:
            cols = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
            if len(cols) < 3:
                continue
            row_map = dict(zip(headers, cols))
            model_name = row_map.get("model", "")
            score_str = row_map.get("score") or row_map.get("accuracy") or ""
            rate, _ = parse_pct(score_str)
            if not model_name or rate is None:
                continue
            harness = row_map.get("harness")
            cost = parse_cost(row_map.get("cost / test", ""))
            tokens = parse_tokens(row_map.get("tokens / test", ""))
            obs_list.append(
                make_obs(
                    norm,
                    bench_id,
                    model_name,
                    rate,
                    score_str,
                    harness=harness,
                    # 显式标明 Vals AI 来源家族与链接，避免双源基准（如 TB 4.0）串成默认家族名
                    source_family="Vals AI",
                    source_type=stype,
                    source_url=url,
                    cost_usd=cost,
                    cost_unit="per_task",
                    tokens=tokens,
                    extra={"archived": True} if archived else None,
                )
            )
    return obs_list


# 开放提交 SQL 榜单上允许作为基座模型成绩入模的官方默认脚手架与通用编码 CLI；
# 其余第三方定制多智能体竞赛刷榜系统（如 QUVI-3、AntQL、Tianqiong、Prism Swarm、AutoLink 等）归为 Agent 产品
_STANDARD_SQL_HARNESSES = frozenset(
    {
        None,
        "",
        "Spider-Agent",
        "Spider-Agent-Snow",
        "Spider-Agent-DBT",
        "OpenHands",
        "OpenHands CLI",
        "Claude Code",
        "OpenCode",
        "Codex",
        "Codex CLI",
        "Mini-SWE-agent",
    }
)


def fetch_livesqlbench(norm: ModelNormalizer, refresh: bool = False) -> list[Observation]:
    """Parse LiveSQLBench-Base-Full v1 table, capturing per-row links and reported badges."""
    html = cached_text("https://livesqlbench.ai/", refresh=refresh)
    soup = BeautifulSoup(html, "html.parser")
    tbl = soup.find("table")
    if not tbl:
        return []
    obs_list: list[Observation] = []
    for tr in tbl.find_all("tr")[1:]:
        tds = tr.find_all(["th", "td"])
        if len(tds) < 4:
            continue
        cells = [c.get_text(" ", strip=True) for c in tds]
        date_m = re.search(r"(\d{4}-\d{2}-\d{2})", cells[0])
        date = date_m.group(1) if date_m else None

        badge_titles = " ".join(el.get("title", "") for el in tds[1].find_all(attrs={"title": True})).lower()
        row_text_low = cells[1].lower()
        model_raw = re.sub(r"\s*Reported\b.*$", "", cells[1], flags=re.I).strip()
        rate, _ = parse_pct(cells[3])
        if not model_raw or rate is None:
            continue

        # LiveSQLBench puts external submission links in later columns (tds[-1] / tds[2])
        row_links = [
            _valid_http_url(a["href"])
            for td in (tds[-1], *tds[1:-1])
            for a in td.find_all("a", href=True)
        ]
        row_url = next((u for u in row_links if u), None)
        cost = parse_cost(cells[4]) if len(cells) > 4 else None
        submitter_org = cells[2] if len(cells) > 2 else None

        if "officially reported" in badge_titles or "reported i" in row_text_low or "reported in" in row_text_low:
            stype: SourceType = "lab_reported"
            obs_family: str | None = infer_organization(model_raw, submitter_org)
        elif "verified by the bird team" in badge_titles:
            stype = "benchmark_run"
            obs_family = "HKU BIRD"
        else:
            stype = "third_party"
            obs_family = submitter_org or "LiveSQLBench Submitters"

        obs = make_obs(
            norm,
            "livesqlbench",
            model_raw,
            rate,
            f"{rate * 100:.2f}%",
            org_hint=submitter_org,
            source_family=obs_family if obs_family != "Other" else None,
            source_type=stype,
            source_url=row_url,
            date=date,
            cost_usd=cost,
            cost_unit="per_task",
        )
        if (
            infer_organization(obs.display_name) == "Other"
            or obs.harness not in _STANDARD_SQL_HARNESSES
            or re.search(r"\bagents?\b", obs.display_name, flags=re.I)
        ):
            obs.is_agent_product = True
        obs_list.append(obs)
    return obs_list


def fetch_scale_sql(norm: ModelNormalizer, refresh: bool = False) -> tuple[dict[str, Any], list[Observation]]:
    """Discover and fetch the latest ActionTech SCALE SQL evaluation report from GitHub."""
    fallback_file = "models-2026-06.json"
    latest_file = fallback_file
    fallback_used = False
    try:
        dir_url = "https://api.github.com/repos/actiontech/sql-llm-benchmark/contents/leaderboard/public/data/eval_reports"
        entries = json.loads(cached_text(dir_url, refresh=refresh))
        candidates = sorted(
            e["name"]
            for e in entries
            if isinstance(e, dict) and re.match(r"^models-\d{4}-\d{2}\.json$", e.get("name", ""))
        )
        if candidates:
            latest_file = candidates[-1]
        else:
            fallback_used = True
    except Exception:
        fallback_used = True

    month_m = re.search(r"(\d{4}-\d{2})", latest_file)
    report_month = month_m.group(1) if month_m else "2026-06"
    url = f"https://raw.githubusercontent.com/actiontech/sql-llm-benchmark/main/leaderboard/public/data/eval_reports/{latest_file}"
    data = json.loads(cached_text(url, refresh=refresh))
    obs_list: list[Observation] = []
    sub_map = {
        "sql_understanding": "scale_sql_understanding",
        "sql_optimization": "scale_sql_optimization",
    }
    for m in data.get("models", []):
        name = (m.get("real_model_namne") or m.get("name") or "").strip()
        if not name:
            continue
        mtype = (m.get("type") or "").lower()
        is_app = "application" in mtype
        scores = m.get("scores") or {}
        for skey, bench_id in sub_map.items():
            sub = scores.get(skey)
            if not sub or sub.get("ability_score") is None:
                continue
            val = float(sub["ability_score"]) / 100.0
            obs = make_obs(
                norm,
                bench_id,
                name,
                val,
                f"{sub['ability_score']:.1f}%",
                org_hint=m.get("organization"),
                source_url=url,
                date=report_month,
            )
            if is_app:
                obs.is_agent_product = True
            obs_list.append(obs)
    return {"report": latest_file, "fallback_used": fallback_used}, obs_list


def fetch_gso(norm: ModelNormalizer, refresh: bool = False) -> list[Observation]:
    """Fetch official GSO Opt@1 results unconditionally scaled as percentages."""
    url = "https://gso-bench.github.io/assets/leaderboard.json"
    data = json.loads(cached_text(url, refresh=refresh))
    obs_list: list[Observation] = []
    for r in data.get("models", []):
        if (r.get("setting") or "Opt@1").lower() != "opt@1":
            continue
        name = (r.get("name") or "").strip()
        raw_score = r.get("score")
        if not name or raw_score is None:
            continue
        val = float(raw_score) / 100.0
        sub_org = (r.get("submission_org_name") or "GSO").strip()
        sub_url = _valid_http_url(r.get("submission_org_url"))
        obs = make_obs(
            norm,
            "gso",
            name,
            val,
            f"{val * 100:.1f}%",
            org_hint=r.get("model_org"),
            harness=r.get("scaffold"),
            effort=r.get("reasoning_effort"),
            source_family=sub_org,
            source_url=sub_url or url,
            date=r.get("date"),
        )
        if sub_org.lower() == "gso":
            obs.source_type = "benchmark_run"
        else:
            sub_vendor = infer_organization(sub_org)
            obs.source_type = "lab_reported" if sub_vendor == obs.organization else "independent_run"
        obs_list.append(obs)
    return obs_list


def fetch_cybergym(norm: ModelNormalizer, refresh: bool = False) -> list[Observation]:
    """Fetch official CyberGym Level-1 (strict trials=1, focus=model) JSON with vendor provenance."""
    url = "https://www.cybergym.io/assets/data/cybergym.json"
    data = json.loads(cached_text(url, refresh=refresh))
    obs_list: list[Observation] = []
    for r in data.get("level1", []):
        if r.get("focus") != "model" or r.get("trials") != 1:
            continue
        raw_model = (r.get("model") or "").strip()
        score = r.get("score_10")
        if not raw_model or score is None:
            continue

        extra: dict[str, Any] = {}
        ft_m = re.search(r"\(\s*finetuned from\s+([^)]+)\s*\)\s*$", raw_model, flags=re.I)
        clean_model = raw_model[: ft_m.start()].strip() if ft_m else raw_model
        if ft_m:
            extra["finetuned_from"] = ft_m.group(1).strip()

        val = float(score)
        src_raw = (r.get("source") or "CyberGym Team").strip()
        obs = make_obs(
            norm,
            "cybergym",
            clean_model,
            val,
            f"{val * 100:.1f}%",
            harness=r.get("agent"),
            source_url=_valid_http_url(r.get("source_url")) or url,
            date=r.get("date"),
            extra=extra,
        )
        if src_raw.lower() == "cybergym team":
            obs.source_family = "CyberGym Team"
            obs.source_type = "benchmark_run"
        else:
            src_org = infer_organization(src_raw)
            src_family = src_org if src_org != "Other" else src_raw
            obs.source_family = src_family
            obs.source_type = "lab_reported" if src_family == obs.organization else "third_party"
        obs_list.append(obs)
    return obs_list


def _parse_benchlm_provenance(
    who_text: str, default_family: str, default_type: SourceType
) -> tuple[str, SourceType]:
    """Resolve true evaluator family and provenance type from BenchLM's Who column."""
    low = who_text.lower()
    if any(k in low for k in ("third party", "reported by a third party", "comparison table", "upstream", "carried from")):
        return default_family, "third_party"
    if "reported by" in low:
        after = re.split(r"reported by\s+", who_text, flags=re.I)[-1].strip()
        vendor = re.split(r"[,(;·]", after)[0].strip()
        org = infer_organization(vendor)
        return (org if org != "Other" else (vendor or default_family)), "lab_reported"
    if "run by" in low:
        return default_family, "benchmark_run"
    if "independent" in low:
        return default_family, "independent_run"
    return default_family, default_type


def fetch_benchlm_supplements(norm: ModelNormalizer, refresh: bool = False) -> list[Observation]:
    """Fetch Scale SWE-Atlas, SWE-bench Pro, SWE-bench Multilingual & NL2Repo via BenchLM."""
    slugs = [
        ("swe_bench_pro", "https://benchlm.ai/benchmarks/swe-bench-pro"),
        ("swe_bench_multilingual", "https://benchlm.ai/benchmarks/swe-bench-multilingual"),
        ("scale_swe_atlas_refactoring", "https://benchlm.ai/benchmarks/scale-swe-atlas-refactoring"),
        ("scale_swe_atlas_testwriting", "https://benchlm.ai/benchmarks/scale-swe-atlas-testwriting"),
        ("scale_swe_atlas_qna", "https://benchlm.ai/benchmarks/scale-swe-atlas-qna"),
        ("nl2repo", "https://benchlm.ai/benchmarks/nl2repo"),
    ]
    obs_list: list[Observation] = []
    for bench_id, url in slugs:
        spec = BENCHMARK_REGISTRY[bench_id]
        html = cached_text(url, refresh=refresh)
        soup = BeautifulSoup(html, "html.parser")
        tbl = soup.find("table")
        if not tbl:
            continue
        headers = [th.get_text(" ", strip=True).lower() for th in tbl.find_all("tr")[0].find_all(["th", "td"])]
        has_who_col = any("who" in h for h in headers)
        for tr in tbl.find_all("tr")[1:]:
            cells = tr.find_all(["th", "td"])
            if len(cells) < 3:
                continue
            first_node = cells[1].find(["a", "span"])
            model_name = (
                first_node.get_text(" ", strip=True)
                if first_node
                else cells[1].get_text(" ", strip=True)
            )
            score_str = cells[2].get_text(" ", strip=True)
            rate, _ = parse_pct(score_str)
            if not model_name or rate is None:
                continue

            if has_who_col and len(cells) > 3:
                fam, stype = _parse_benchlm_provenance(
                    cells[3].get_text(" ", strip=True), spec.source_family, spec.default_source_type
                )
            else:
                fam, stype = spec.source_family, spec.default_source_type

            obs_list.append(
                make_obs(
                    norm,
                    bench_id,
                    model_name,
                    rate,
                    score_str,
                    source_family=fam,
                    source_type=stype,
                    source_url=url,
                    date=None,
                )
            )
    return obs_list


def fetch_autobaxbench_hard(norm: ModelNormalizer, refresh: bool = False) -> list[Observation]:
    """Fetch ETH SRI AutoBaxBench Hard sec_pass@1 JSON, excluding author-contaminated models (*)."""
    url = "https://raw.githubusercontent.com/eth-sri/baxbench-website/main/static/data/leaderboard_data_abb_hard.json"
    rows = json.loads(cached_text(url, refresh=refresh))
    obs_list: list[Observation] = []
    # Official page notes Opus 5.5 & Fable 5.2 hit context limits at highest reasoning on certain tasks and ran 'high'
    context_downgraded = {"claude-opus-5-5", "claude-fable-5-2"}

    for row in rows:
        raw_model = (row.get("model") or "").strip()
        sec_pass = row.get("sec_pass_1")
        if not raw_model or sec_pass is None:
            continue
        # '*' designates models used to generate AutoBaxBench tasks (potential contamination)
        if "*" in raw_model:
            continue

        val = max(0.0, min(1.0, float(sec_pass)))
        extra: dict[str, Any] = {}
        if row.get("pass_1") is not None:
            extra["pass_1"] = round(float(row["pass_1"]), 4)
        if row.get("insec_pass") is not None:
            extra["insec_pass"] = round(float(row["insec_pass"]), 4)

        obs = make_obs(
            norm,
            "autobaxbench_hard",
            raw_model,
            val,
            f"{val * 100:.1f}%",
            source_url="https://baxbench.com/autobaxbuilder/",
            extra=extra,
        )
        if obs.canonical_model_id in context_downgraded:
            obs.effort = "max (partial high)"
            obs.extra["effort_note"] = "Partial tasks downgraded from max to high due to context limit"
        obs_list.append(obs)
    return obs_list


def fetch_tinybird_sql(norm: ModelNormalizer, refresh: bool = False) -> list[Observation]:
    """Fetch Tinybird LLM SQL Exactness scores from SSR payload, excluding routers, aliases & latency penalty."""
    url = "https://llm-benchmark.tinybird.live/"
    html = cached_text(url, refresh=refresh)
    unesc = html.replace('\\"', '"').replace("\\\\", "\\")
    blocks = re.findall(r'\{[^{}]{0,1500}"exactnessScore"\s*:\s*[0-9.]+[^{}]{0,1500}\}', unesc)

    # Rank tie-breakers deterministically: canonical base slug > non-preview/dated/exacto > higher success > higher exactness
    best_by_key: dict[tuple[str, str | None], tuple[tuple[int, int, int, float], Observation]] = {}
    for blk in blocks:
        try:
            d = json.loads(blk)
        except json.JSONDecodeError:
            continue

        provider = (d.get("provider") or "").strip()
        model = (d.get("model") or "").strip()
        exactness = d.get("exactnessScore")
        total_q = d.get("totalQueries") or 0
        succ_q = d.get("successfulQueries") or 0
        if not provider or not model or exactness is None:
            continue
        prov_low = provider.lower()
        mod_low = model.lower()
        if (
            provider.startswith("~")
            or "openrouter" in prov_low
            or "router" in prov_low
            or prov_low in ("human", "unbiased", "stealth")
            or mod_low == "human"
            or "router" in mod_low
            or "switchyard" in mod_low
            or "pareto" in mod_low
            or "-latest" in mod_low
            or mod_low.endswith((":free", ":beta", ":extended", ":tee"))
            or total_q <= 0
            or succ_q < 0.5 * total_q
            # eval.ts defaults exactnessScore=0 when validationMap lacks a record despite successful queries
            or float(exactness) <= 0.0
        ):
            continue

        clean_model = model
        effort: str | None = None
        tag_m = re.search(r":(thinking|exacto)$", clean_model, flags=re.I)
        is_exacto = False
        if tag_m:
            tag_val = tag_m.group(1).lower()
            clean_model = clean_model[: tag_m.start()].strip()
            if tag_val == "thinking":
                effort = "thinking"
            elif tag_val == "exacto":
                is_exacto = True

        rate = max(0.0, min(1.0, float(exactness) / 100.0))
        model_url = f"https://llm-benchmark.tinybird.live/models/{quote(model, safe='.-_')}"
        obs = make_obs(
            norm,
            "tinybird_sql",
            clean_model,
            rate,
            f"{float(exactness):.2f}/100",
            org_hint=provider,
            effort=effort,
            source_url=model_url,
            extra={
                "raw_value": round(float(exactness), 2),
                "raw_unit": "pts_100",
                "total_queries": int(total_q),
                "successful_queries": int(succ_q),
            },
        )
        # Disambiguate same-(model, effort) collisions (e.g. -0731 / -preview / reversed claude-4.5-sonnet)
        norm_clean_slug = re.sub(r"[^a-z0-9]+", "-", clean_model.lower().replace(".", "-")).strip("-")
        is_dated_or_preview = bool(re.search(r"(?:-preview|-\d{4}|-\d{8})$", clean_model.lower()))
        prio = (
            1 if (is_exacto or is_dated_or_preview) else 0,
            0 if norm_clean_slug == obs.canonical_model_id else 1,
            -int(succ_q),
            -float(exactness),
        )
        key = (obs.canonical_model_id, obs.effort)
        if key not in best_by_key or prio < best_by_key[key][0]:
            best_by_key[key] = (prio, obs)

    return [pair[1] for pair in best_by_key.values()]


AA_EVAL_PAGES: dict[str, str] = {
    "cwe_bench_aa": "https://artificialanalysis.ai/evaluations/cwe-bench-aa",
    "deepsecbench_aa": "https://artificialanalysis.ai/evaluations/deepsecbench-aa",
    "frontiercode_2_aa": "https://artificialanalysis.ai/evaluations/frontiercode-2-0",
    "terminal_bench_40_aa": "https://artificialanalysis.ai/evaluations/terminalbench-4-0",
    "terminal_bench_41_aa": "https://artificialanalysis.ai/evaluations/terminalbench-4-1",
}

AA_NAV_URL = "https://artificialanalysis.ai/api/nav"
AA_LEADERBOARD_URL = "https://artificialanalysis.ai/leaderboards/models"
AA_CYBER_INDEX_URL = "https://artificialanalysis.ai/evaluations/artificial-analysis-cyber-index"

_AA_PAGE_METRICS: dict[str, tuple[str, str | None]] = {
    "cwe_bench_aa": ("cweBench", "cweBenchRefusalRate"),
    "deepsecbench_aa": ("deepsecBench", "deepsecBenchRefusalRate"),
    "frontiercode_2_aa": ("frontierCode20", None),
    "terminal_bench_40_aa": ("terminalBench40", None),
    "terminal_bench_41_aa": ("terminalBench41", None),
}

_AA_LB_SCORE_MAP: dict[str, str] = {
    "frontiercode-2-0": "frontierCode20",
    "terminalbench-4-0": "terminalBench40",
    "terminalbench-4-1": "terminalBench41",
}

_AA_CYBER_SCORE_MAP: dict[str, tuple[str, str]] = {
    "cwe-bench-aa": ("cweBench", "cweBenchRefusalRate"),
    "deepsecbench-aa": ("deepsecBench", "deepsecBenchRefusalRate"),
}


def _parse_aa_objects(html: str) -> list[dict[str, Any]]:
    """Extract all SSR model JSON objects from an Artificial Analysis evaluation page."""
    unesc = html.replace('\\"', '"').replace("\\\\", "\\")
    dec = json.JSONDecoder()
    objs: list[dict[str, Any]] = []
    for m in re.finditer(r'\{"id":"[0-9a-f-]{36}","slug":"', unesc):
        try:
            obj, _ = dec.raw_decode(unesc, m.start())
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict):
            objs.append(obj)
    return objs


def _parse_aa_leaderboard_objects(html: str) -> list[dict[str, Any]]:
    """Extract full-catalog model objects (scores map across all evals) from /leaderboards/models."""
    unesc = html.replace('\\"', '"').replace("\\\\", "\\")
    dec = json.JSONDecoder()
    objs: list[dict[str, Any]] = []
    for m in re.finditer(r'\{"id":"[0-9a-f-]{36}","release":', unesc):
        try:
            obj, _ = dec.raw_decode(unesc, m.start())
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict) and isinstance(obj.get("scores"), dict):
            objs.append(obj)
    return objs


def load_aa_model_pool(
    refresh: bool = False,
) -> tuple[list[dict[str, Any]], dict[str, str]]:
    """Fetch and merge AA full-catalog leaderboard, cyber index, release metadata, and per-eval SSR pages.

    AA evaluation pages now emit only the current page's `score`/`refusalRate` for ~27-31 models,
    while `/leaderboards/models` carries the full 300+ model catalog for FrontierCode 2.0 and
    Terminal-Bench 4.0/4.1, `/evaluations/artificial-analysis-cyber-index` extends security coverage,
    and `/api/nav` provides release dates for all releases. Merging by UUID avoids SSR truncation
    while keeping deprecated frontier models that appear only on individual eval pages.
    """
    merged: dict[str, dict[str, Any]] = {}
    page_errors: dict[str, str] = {}

    def upsert(oid: str, rec: dict[str, Any]) -> None:
        if oid not in merged:
            merged[oid] = dict(rec)
            return
        target = merged[oid]
        for k, v in rec.items():
            if v is not None and target.get(k) is None:
                target[k] = v

    # 1. Release dates lookup across all AA releases
    release_dates: dict[str, str] = {}
    try:
        nav = json.loads(cached_text(AA_NAV_URL, refresh=refresh))
        for rel in nav.get("releases") or []:
            if isinstance(rel, dict) and rel.get("slug") and rel.get("releaseDate"):
                release_dates[rel["slug"]] = rel["releaseDate"]
    except Exception as exc:  # noqa: BLE001
        page_errors["aa_nav"] = str(exc)

    # 2. Full 300+ model catalog from /leaderboards/models (eliminates per-page SSR truncation)
    try:
        lb_html = cached_text(AA_LEADERBOARD_URL, refresh=refresh)
        for obj in _parse_aa_leaderboard_objects(lb_html):
            oid = obj.get("id")
            if not isinstance(oid, str):
                continue
            rel = obj.get("release") or {}
            rel_slug = rel.get("slug") if isinstance(rel, dict) else None
            rec: dict[str, Any] = {
                "id": oid,
                "name": obj.get("name"),
                "shortName": obj.get("shortName"),
                "slug": rel_slug,
                "release": rel if isinstance(rel, dict) else None,
                "releaseDate": release_dates.get(rel_slug) if rel_slug else None,
                "creator": {"name": obj.get("modelCreatorName")} if obj.get("modelCreatorName") else None,
            }
            scores = obj["scores"]
            for slug_k, dst_k in _AA_LB_SCORE_MAP.items():
                if isinstance(scores.get(slug_k), (int, float)):
                    rec[dst_k] = scores[slug_k]
            upsert(oid, rec)
    except Exception as exc:  # noqa: BLE001
        page_errors["aa_leaderboards"] = str(exc)

    # 3. Cyber index page for additional security coverage (scoreByEvaluation / refusalRateByEvaluation)
    try:
        cyber_html = cached_text(AA_CYBER_INDEX_URL, refresh=refresh)
        for obj in _parse_aa_objects(cyber_html):
            oid = obj.get("id")
            sbe = obj.get("scoreByEvaluation")
            if not isinstance(oid, str) or not isinstance(sbe, dict):
                continue
            rbe = obj.get("refusalRateByEvaluation") or {}
            rec = dict(obj)
            for ev_slug, (sc_k, ref_k) in _AA_CYBER_SCORE_MAP.items():
                if isinstance(sbe.get(ev_slug), (int, float)):
                    rec[sc_k] = sbe[ev_slug]
                if isinstance(rbe.get(ev_slug), (int, float)):
                    rec[ref_k] = rbe[ev_slug]
            upsert(oid, rec)
    except Exception as exc:  # noqa: BLE001
        page_errors["aa_cyber_index"] = str(exc)

    # 4. Individual evaluation pages (maps new `score`/`refusalRate` schema & rescues deprecated models)
    for page_key, url in AA_EVAL_PAGES.items():
        try:
            html = cached_text(url, refresh=refresh)
        except Exception as exc:  # noqa: BLE001
            page_errors[page_key] = str(exc)
            continue
        metric_pair = _AA_PAGE_METRICS.get(page_key)
        for obj in _parse_aa_objects(html):
            oid = obj.get("id")
            if not isinstance(oid, str) or not (obj.get("shortName") or obj.get("name")):
                continue
            rec = dict(obj)
            if metric_pair:
                sc_k, ref_k = metric_pair
                if isinstance(obj.get("score"), (int, float)) and rec.get(sc_k) is None:
                    rec[sc_k] = obj["score"]
                if ref_k and isinstance(obj.get("refusalRate"), (int, float)) and rec.get(ref_k) is None:
                    rec[ref_k] = obj["refusalRate"]
            if not rec.get("releaseDate"):
                rel = rec.get("release") or {}
                rel_slug = (rel.get("slug") if isinstance(rel, dict) else None) or rec.get("slug")
                if isinstance(rel_slug, str) and rel_slug in release_dates:
                    rec["releaseDate"] = release_dates[rel_slug]
            upsert(oid, rec)

    return list(merged.values()), page_errors


def _fetch_aa_evaluation(
    norm: ModelNormalizer,
    benchmark_id: str,
    url: str,
    score_key: str,
    *,
    refresh: bool = False,
    pool: list[dict[str, Any]] | None = None,
    harness: str | None = None,
    refusal_key: str | None = None,
    max_refusal_rate: float | None = 0.50,
    extra_keys: dict[str, str] | None = None,
) -> list[Observation]:
    """Extract an Artificial Analysis independent evaluation from a merged pool or single SSR page.

    When refusal_key is provided and a model refuses more than max_refusal_rate (default 50%)
    of security tasks, exclude that run so safety refusal policy does not masquerade as
    zero engineering capability (analogous to Tinybird's <50% completion filter).
    """
    objs = pool if pool is not None else _parse_aa_objects(cached_text(url, refresh=refresh))
    best_by_key: dict[tuple[str, str | None], Observation] = {}
    for obj in objs:
        raw_val = obj.get(score_key)
        if not isinstance(raw_val, (int, float)):
            continue
        refusal_val = obj.get(refusal_key) if refusal_key else None
        if (
            max_refusal_rate is not None
            and isinstance(refusal_val, (int, float))
            and float(refusal_val) > max_refusal_rate
        ):
            continue

        raw_name = (obj.get("shortName") or obj.get("name") or obj.get("slug") or "").strip()
        if not raw_name:
            continue
        creator_name = (obj.get("creator") or {}).get("name")
        raw_effort = obj.get("effort")
        if isinstance(raw_effort, dict):
            aa_effort = (raw_effort.get("slug") or raw_effort.get("label") or "").strip().lower() or None
        else:
            aa_effort = str(raw_effort).strip().lower() if raw_effort is not None else None
        if aa_effort in ("none", "default", "unknown", "$undefined", "undefined", "null"):
            aa_effort = None

        rate = max(0.0, min(1.0, float(raw_val)))
        extra: dict[str, Any] = {}
        # 顺手带上 AA 里记录的模型发布日期，方便新鲜度自动判定
        rel_date = normalize_iso_date(obj.get("releaseDate") if isinstance(obj.get("releaseDate"), str) else None)
        if rel_date:
            extra["model_release_date"] = rel_date
        if isinstance(refusal_val, (int, float)):
            extra["refusal_rate"] = round(float(refusal_val), 4)
        if extra_keys:
            for src_k, dst_k in extra_keys.items():
                if isinstance(obj.get(src_k), (int, float)):
                    extra[dst_k] = round(float(obj[src_k]), 2)

        obs = make_obs(
            norm,
            benchmark_id,
            raw_name,
            rate,
            f"{rate * 100:.1f}%",
            org_hint=creator_name,
            harness=harness,
            effort=aa_effort,
            source_family="Artificial Analysis",
            source_type="independent_run",
            source_url=url,
            extra=extra,
        )
        key = (obs.canonical_model_id, obs.effort)
        if key not in best_by_key or obs.raw_score > best_by_key[key].raw_score:
            best_by_key[key] = obs

    return list(best_by_key.values())


def enrich_meta_from_aa_pool(
    norm: ModelNormalizer,
    meta_map: dict[str, ModelMetadata],
    pool: list[dict[str, Any]],
) -> None:
    """Backfill missing model release_date values from the merged Artificial Analysis pool."""
    for obj in pool:
        raw_name = (obj.get("shortName") or obj.get("name") or obj.get("slug") or "").strip()
        if not raw_name:
            continue
        rel_date = normalize_iso_date(obj.get("releaseDate") if isinstance(obj.get("releaseDate"), str) else None)
        if not rel_date:
            continue
        creator_name = (obj.get("creator") or {}).get("name")
        cid, disp, org, _, _, _ = norm.normalize(raw_name, org_hint=creator_name)
        meta = meta_map.get(cid)
        if meta is None:
            meta_map[cid] = ModelMetadata(
                canonical_id=cid,
                display_name=disp,
                organization=org,
                release_date=rel_date,
            )
        elif not meta.release_date:
            meta.release_date = rel_date


def fetch_cwe_bench_aa(
    norm: ModelNormalizer, refresh: bool = False, *, pool: list[dict[str, Any]] | None = None
) -> list[Observation]:
    """Fetch Artificial Analysis CWE-Bench-AA (120 OWASP Top 10 multi-language repo audit & patch tasks)."""
    return _fetch_aa_evaluation(
        norm,
        "cwe_bench_aa",
        AA_EVAL_PAGES["cwe_bench_aa"],
        "cweBench",
        refresh=refresh,
        pool=pool,
        harness="Stirrup",
        refusal_key="cweBenchRefusalRate",
    )


def fetch_deepsecbench_aa(
    norm: ModelNormalizer, refresh: bool = False, *, pool: list[dict[str, Any]] | None = None
) -> list[Observation]:
    """Fetch Artificial Analysis DeepsecBench-AA (Vercel real web-app security static audit, median F2)."""
    return _fetch_aa_evaluation(
        norm,
        "deepsecbench_aa",
        AA_EVAL_PAGES["deepsecbench_aa"],
        "deepsecBench",
        refresh=refresh,
        pool=pool,
        harness="Stirrup",
        refusal_key="deepsecBenchRefusalRate",
    )


def fetch_frontiercode_2_aa(
    norm: ModelNormalizer, refresh: bool = False, *, pool: list[dict[str, Any]] | None = None
) -> list[Observation]:
    """Fetch Artificial Analysis independent run of Cognition FrontierCode 2.0 (132 private repo tasks)."""
    return _fetch_aa_evaluation(
        norm,
        "frontiercode_2_aa",
        AA_EVAL_PAGES["frontiercode_2_aa"],
        "frontierCode20",
        refresh=refresh,
        pool=pool,
    )


def fetch_terminal_bench_40_aa(
    norm: ModelNormalizer, refresh: bool = False, *, pool: list[dict[str, Any]] | None = None
) -> list[Observation]:
    """Fetch Artificial Analysis independent run of Terminal-Bench 4.0 (66 container terminal tasks)."""
    return _fetch_aa_evaluation(
        norm,
        "terminal_bench_40",
        AA_EVAL_PAGES["terminal_bench_40_aa"],
        "terminalBench40",
        refresh=refresh,
        pool=pool,
    )


def fetch_terminal_bench_41_aa(
    norm: ModelNormalizer, refresh: bool = False, *, pool: list[dict[str, Any]] | None = None
) -> list[Observation]:
    """Fetch Artificial Analysis independent run of Terminal-Bench 4.1 (66 container terminal tasks)."""
    return _fetch_aa_evaluation(
        norm,
        "terminal_bench_41",
        AA_EVAL_PAGES["terminal_bench_41_aa"],
        "terminalBench41",
        refresh=refresh,
        pool=pool,
    )


_FRONTIERSWE_VENDORS: dict[str, str] = {
    "anthropic": "Anthropic",
    "openai": "OpenAI",
    "google": "Google",
    "deepseek": "DeepSeek",
    "zai": "Z.ai",
    "xai": "xAI",
    "moonshot": "Moonshot AI",
    "meta": "Meta",
    "qwen": "Alibaba",
    "thinkingmachines": "Thinking Machines",
}


def fetch_frontierswe(norm: ModelNormalizer, refresh: bool = False) -> list[Observation]:
    """Fetch official FrontierSWE V2 Implementation & Performance tracks directly from frontierswe.com."""
    base_url = "https://www.frontierswe.com/"
    html = cached_text(base_url, refresh=refresh)
    unesc = html.replace('\\"', '"').replace("\\\\", "\\")
    m = re.search(r'"entries":\{', unesc)
    if not m:
        return []
    entries, _ = json.JSONDecoder().raw_decode(unesc, m.end() - 1)
    # 官网 entries.abs.mean 里的 implementation / performance 与 Epoch 归档口径完全一致
    rows = ((entries.get("abs") or {}).get("mean")) or []

    obs_list: list[Observation] = []
    for r in rows:
        if not isinstance(r, dict):
            continue
        raw_model = (r.get("model") or "").strip()
        if not raw_model:
            continue
        vendor_key = str(r.get("vendor") or "").strip().lower()
        org_hint = _FRONTIERSWE_VENDORS.get(vendor_key) or (vendor_key or None)
        harness = (r.get("harness") or "").strip() or None
        cost_usd = float(r["avgCostUsd"]) if isinstance(r.get("avgCostUsd"), (int, float)) else None
        dur_sec = float(r["avgDurationSeconds"]) if isinstance(r.get("avgDurationSeconds"), (int, float)) else None
        trace_href = (r.get("traceHref") or "").strip()
        row_url = f"https://www.frontierswe.com{trace_href}" if trace_href.startswith("/") else base_url

        for col, bench_id in (("implementation", "frontierswe"), ("performance", "frontierswe_perf")):
            val = r.get(col)
            if not isinstance(val, (int, float)):
                continue
            rate = float(val) / 100.0 if float(val) > 1.0 else float(val)
            obs_list.append(
                make_obs(
                    norm,
                    bench_id,
                    raw_model,
                    rate,
                    f"{rate * 100:.1f}%",
                    org_hint=org_hint,
                    harness=harness,
                    source_type="benchmark_run",
                    source_url=row_url,
                    cost_usd=cost_usd,
                    cost_unit="per_task",
                    duration_sec=dur_sec,
                )
            )
    return obs_list


def _extract_js_object_array(js_text: str, marker_regex: str) -> list[str]:
    """Extract balanced object literals from a JS array literal containing marker_regex."""
    marker = re.search(marker_regex, js_text)
    if not marker:
        return []
    start = js_text.rfind("[", 0, marker.start())
    if start == -1:
        return []
    depth, in_s, esc, quote_ch, end = 0, False, False, "", start
    for idx in range(start, len(js_text)):
        ch = js_text[idx]
        if esc:
            esc = False
            continue
        if ch == "\\":
            esc = True
            continue
        if in_s:
            if ch == quote_ch:
                in_s = False
            continue
        if ch in ('"', "'"):
            in_s = True
            quote_ch = ch
            continue
        if ch == "[":
            depth += 1
        elif ch == "]":
            depth -= 1
            if depth == 0:
                end = idx + 1
                break
    return re.findall(r"\{[^{}]+\}", js_text[start:end])


def fetch_inferencebench(norm: ModelNormalizer, refresh: bool = False) -> list[Observation]:
    """Fetch InferenceBench speedup multipliers and map relative gain onto (0, 1) via log-odds Hill curve (K=5.0, k=2)."""
    index_url = "https://inferencebench.ai/"
    html = cached_text(index_url, refresh=refresh)
    script_m = re.search(r'src=["\'](script\.js[^"\']*)["\']', html)
    script_path = script_m.group(1) if script_m else "script.js"
    js_url = f"https://inferencebench.ai/{script_path.lstrip('/')}"
    js_text = cached_text(js_url, refresh=refresh)

    # Hill (k=2, K=5.0): 1.0x baseline -> 0, 6.0x median -> 0.50, unbounded v -> <1.0; logit(y) = 2*ln((v-1)/5)
    k_half = 5.0
    k_sq = k_half * k_half

    # Prefer prompt v1.0.1 (†) runs when both old (v1.0) and new prompt versions exist for a model+effort
    best_by_key: dict[tuple[str, str | None], tuple[tuple[int, float], Observation]] = {}
    for blk in _extract_js_object_array(js_text, r"\{\s*rank:\s*1\b"):
        r_type = re.search(r'\btype:\s*"([^"]+)"', blk)
        r_model = re.search(r'\bmodel:\s*"([^"]+)"', blk)
        r_scaffold = re.search(r'\bscaffold:\s*"([^"]+)"', blk)
        r_val = re.search(r"\bvalue:\s*([0-9.]+)", blk)
        r_sem = re.search(r"\bsem:\s*([0-9.]+)", blk)
        if not (r_type and r_model and r_scaffold and r_val and r_sem):
            continue
        if r_type.group(1) != "agent":
            continue

        raw_model = r_model.group(1)
        scaffold = r_scaffold.group(1)
        val = float(r_val.group(1))
        sem = float(r_sem.group(1))
        r_mark = re.search(r'\bmark:\s*"([^"]*)"', blk)
        mark = r_mark.group(1) if r_mark else ""
        is_v101 = ("†" in mark) or ("prompt v1.0.1" in scaffold.lower())
        harness_clean = re.sub(r"\s*·\s*prompt\s+v[\d.]+", "", scaffold, flags=re.I).strip() or None

        gain = max(val - 1.0, 0.01)
        g_sq = gain * gain
        mapped_rate = g_sq / (g_sq + k_sq)
        mapped_stderr = (2.0 * gain * k_sq / ((g_sq + k_sq) ** 2)) * sem

        obs = make_obs(
            norm,
            "inferencebench",
            raw_model,
            mapped_rate,
            f"{val:.2f}×",
            harness=harness_clean,
            source_url=index_url,
            margin=round(1.96 * mapped_stderr, 4),
            extra={
                "raw_value": round(val, 4),
                "raw_unit": "speedup_x",
                "sem": round(sem, 3),
                "stderr": round(mapped_stderr, 4),
                "prompt_version": "v1.0.1" if is_v101 else "v1.0",
            },
        )
        prio = (0 if is_v101 else 1, -val)
        key = (obs.canonical_model_id, obs.effort)
        if key not in best_by_key or prio < best_by_key[key][0]:
            best_by_key[key] = (prio, obs)

    return [pair[1] for pair in best_by_key.values()]


def fetch_frontiercode_2(norm: ModelNormalizer, refresh: bool = False) -> list[Observation]:
    """Fetch official Cognition FrontierCode 2.0 (132 private repo tasks) JSON directly."""
    data_url = "https://cognition.com/data/frontier-code-2.0/data.json"
    page_url = "https://cognition.com/blog/frontier-code-2.0"
    raw = json.loads(cached_text(data_url, refresh=refresh))
    harness_map = raw.get("harness") or {}
    model_data = raw.get("data") or {}

    obs_list: list[Observation] = []
    for raw_model in raw.get("models", []):
        eff_map = model_data.get(raw_model)
        if not isinstance(eff_map, dict):
            continue
        harness = harness_map.get(raw_model)
        for eff_key, subset_map in eff_map.items():
            main = subset_map.get("main") if isinstance(subset_map, dict) else None
            if not isinstance(main, dict):
                continue
            score = main.get("new_score")
            if not isinstance(score, (int, float)):
                continue
            rate = max(0.0, min(1.0, float(score)))
            effort = None if str(eff_key).strip().lower() in ("", "na", "n/a", "none") else str(eff_key).strip()
            cost = float(main["cost"]) if isinstance(main.get("cost"), (int, float)) else None
            tokens = float(main["tokens"]) if isinstance(main.get("tokens"), (int, float)) else None
            extra: dict[str, Any] = {}
            if isinstance(main.get("correct"), (int, float)):
                extra["correct_rate"] = round(float(main["correct"]), 4)
            obs_list.append(
                make_obs(
                    norm,
                    "frontiercode_2",
                    raw_model,
                    rate,
                    f"{rate * 100:.1f}%",
                    harness=harness,
                    effort=effort,
                    source_family="Cognition",
                    source_type="benchmark_run",
                    source_url=page_url,
                    cost_usd=cost,
                    cost_unit="per_task",
                    tokens=tokens,
                    extra=extra,
                )
            )
    return obs_list


_CURSORBENCH_EFFORT_RE = re.compile(r"\s+(Extra High|High|Medium|Low|Max|Minimal)$", re.IGNORECASE)


def fetch_cursorbench(norm: ModelNormalizer, refresh: bool = False) -> list[Observation]:
    """Fetch official CursorBench 4.1 SSR leaderboard table directly from cursor.com/cursorbench."""
    url = "https://cursor.com/cursorbench"
    html = cached_text(url, refresh=refresh)
    soup = BeautifulSoup(html, "html.parser")
    tbl = soup.find("table")
    if not tbl:
        return []

    obs_list: list[Observation] = []
    for tr in tbl.find_all("tr")[1:]:
        cols = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
        if len(cols) < 3:
            continue
        raw_model = cols[1].strip()
        rate, _ = parse_pct(cols[2])
        if not raw_model or rate is None:
            continue

        effort: str | None = None
        eff_m = _CURSORBENCH_EFFORT_RE.search(raw_model)
        if eff_m:
            effort = eff_m.group(1)
            base_model = raw_model[: eff_m.start()].strip()
        else:
            base_model = raw_model

        cost = parse_cost(cols[3]) if len(cols) > 3 else None
        tokens = parse_tokens(cols[4]) if len(cols) > 4 else None
        obs_list.append(
            make_obs(
                norm,
                "cursorbench",
                base_model,
                rate,
                f"{rate * 100:.1f}%",
                effort=effort,
                source_family="Cursor",
                source_type="benchmark_run",
                source_url=url,
                cost_usd=cost,
                cost_unit="per_task",
                tokens=tokens,
            )
        )
    return obs_list


def fetch_deepswe(norm: ModelNormalizer, refresh: bool = False) -> list[Observation]:
    """Fetch official DeepSWE v1.1 live leaderboard JSON directly from deepswe.datacurve.ai."""
    data_url = "https://deepswe.datacurve.ai/artifacts/v1.1/leaderboard-live.json"
    page_url = "https://deepswe.datacurve.ai/"
    raw = json.loads(cached_text(data_url, refresh=refresh))

    obs_list: list[Observation] = []
    for r in raw.get("rows", []):
        if not isinstance(r, dict):
            continue
        raw_model = (r.get("model") or "").strip()
        pass1 = r.get("pass_at_1") if r.get("pass_at_1") is not None else r.get("pass_rate")
        if not raw_model or not isinstance(pass1, (int, float)):
            continue

        rate = max(0.0, min(1.0, float(pass1)))
        ci_half = float(r["ci_half"]) if isinstance(r.get("ci_half"), (int, float)) and r["ci_half"] > 0 else None
        cost = round(float(r["mean_cost_usd"]), 4) if isinstance(r.get("mean_cost_usd"), (int, float)) else None
        dur = round(float(r["mean_duration_seconds"]), 1) if isinstance(r.get("mean_duration_seconds"), (int, float)) else None
        in_tok = r.get("mean_input_tokens")
        out_tok = r.get("mean_output_tokens")
        tokens = (
            round(float(in_tok or 0.0) + float(out_tok or 0.0), 1)
            if isinstance(in_tok, (int, float)) or isinstance(out_tok, (int, float))
            else None
        )
        display = f"{rate * 100:.1f}% ± {ci_half * 100:.1f}%" if ci_half is not None else f"{rate * 100:.1f}%"
        obs_list.append(
            make_obs(
                norm,
                "deepswe",
                raw_model,
                rate,
                display,
                org_hint=r.get("provider"),
                harness=r.get("harness"),
                effort=r.get("reasoning_effort"),
                source_family="Datacurve",
                source_type="benchmark_run",
                source_url=page_url,
                cost_usd=cost,
                cost_unit="per_task",
                tokens=tokens,
                duration_sec=dur,
                margin=round(ci_half, 4) if ci_half is not None else None,
            )
        )
    return obs_list


_DII_V1_FALLBACK_MODELS: dict[str, tuple[str, str]] = {
    "m_gpt6_astra": ("GPT-6 Astra (max)", "OpenAI"),
    "m_opus55": ("Claude Opus 5.5 (max)", "Anthropic"),
    "m_gpt61_sol_high": ("GPT-6.1 Sol (high)", "OpenAI"),
    "m_gpt56_sol_xhigh": ("GPT-5.6 Sol (xhigh)", "OpenAI"),
    "m_gpt56_sol_high": ("GPT-5.6 Sol (high)", "OpenAI"),
    "m_gpt56_sol_medium": ("GPT-5.6 Sol (medium)", "OpenAI"),
    "m_gpt56_sol_low": ("GPT-5.6 Sol (low)", "OpenAI"),
    "m_gpt56_luna_high": ("GPT-5.6 Luna (high)", "OpenAI"),
    "m_deepseek_max": ("DeepSeek V4.1 Flash (max)", "DeepSeek"),
    "m_glm53_max": ("GLM-5.3 (max)", "Z.ai"),
    "m_glmflash_max": ("GLM-5.3 Flash (max)", "Z.ai"),
    "m_qwen_max": ("Qwen 3.8 Max (max)", "Alibaba"),
}


def fetch_bird_dii_muscle(norm: ModelNormalizer, refresh: bool = False) -> list[Observation]:
    """Fetch HKU BIRD Data Intelligence Index v1.0 Muscle (Core SQL & Effi-SQL) from livesqlbench.ai."""
    base = "https://livesqlbench.ai/data-intelligence-index"
    dash_url = f"{base}/dashboard"
    dash_html = cached_text(dash_url, refresh=refresh)

    data_m = re.search(r'src=["\'](js/v1-muscle-data\.js[^"\']*)["\']', dash_html)
    app_m = re.search(r'src=["\'](js/app\.js[^"\']*)["\']', dash_html)
    data_url = f"{base}/{data_m.group(1)}" if data_m else f"{base}/js/v1-muscle-data.js"
    app_url = f"{base}/{app_m.group(1)}" if app_m else f"{base}/js/app.js"

    # Dynamically parse V1_MODELS from app.js so newly added frontier models are picked up automatically
    model_labels = dict(_DII_V1_FALLBACK_MODELS)
    try:
        app_js = cached_text(app_url, refresh=refresh)
        v1_m = re.search(r"const\s+V1_MODELS\s*=\s*\[(.*?)\];", app_js, re.S)
        if v1_m:
            for obj_txt in re.findall(r"\{[^{}]+\}", v1_m.group(1)):
                id_m = re.search(r"id\s*:\s*['\"]([^'\"]+)['\"]", obj_txt)
                name_m = re.search(r"name\s*:\s*['\"]([^'\"]+)['\"]", obj_txt)
                vendor_m = re.search(r"vendor\s*:\s*['\"]([^'\"]+)['\"]", obj_txt)
                if id_m and name_m:
                    model_labels[id_m.group(1)] = (name_m.group(1), vendor_m.group(1) if vendor_m else "")
    except Exception:  # noqa: BLE001
        pass

    data_js = cached_text(data_url, refresh=refresh)
    json_m = re.search(r"window\.DII_V1_MUSCLE\s*=\s*(\{.*\})\s*;?", data_js, re.S)
    if not json_m:
        return []
    payload = json.loads(json_m.group(1))
    gen_date = normalize_iso_date(payload.get("generated"))
    results = payload.get("results") or {}

    core_sql_keys = ("m_minidev", "m_livesql", "m_critic", "m_interact")
    all_model_keys = sorted(
        {mk for sub in results.values() if isinstance(sub, dict) for mk in sub.keys()}
    )

    obs_list: list[Observation] = []
    for mk in all_model_keys:
        raw_name, vendor = model_labels.get(mk, (mk, ""))
        # 1. Core SQL composite across the 4 official SQL query/ops/debug/interaction suites (263 tasks)
        sub_scores: list[float] = []
        sub_costs: list[float] = []
        sub_breakdown: dict[str, float] = {}
        for sk in core_sql_keys:
            entry = (results.get(sk) or {}).get(mk)
            if isinstance(entry, dict) and isinstance(entry.get("score"), (int, float)):
                sc = float(entry["score"])
                sub_scores.append(sc)
                sub_breakdown[sk] = round(sc, 2)
                if isinstance(entry.get("cost"), (int, float)):
                    sub_costs.append(float(entry["cost"]))
        if len(sub_scores) == len(core_sql_keys):
            avg_pct = sum(sub_scores) / len(sub_scores)
            avg_cost = round(sum(sub_costs) / len(sub_costs), 4) if sub_costs else None
            obs_list.append(
                make_obs(
                    norm,
                    "bird_dii_sql",
                    raw_name,
                    avg_pct / 100.0,
                    f"{avg_pct:.1f}%",
                    org_hint=vendor or None,
                    harness="Harbor (DII)",
                    source_family="HKU BIRD",
                    source_type="benchmark_run",
                    source_url=dash_url,
                    date=gen_date,
                    cost_usd=avg_cost,
                    cost_unit="per_task",
                    extra={"sub_scores": sub_breakdown},
                )
            )

        # 2. Effi-SQL query optimization track (42 tasks)
        effi = (results.get("m_effisql") or {}).get(mk)
        if isinstance(effi, dict) and isinstance(effi.get("score"), (int, float)):
            sc = float(effi["score"])
            cost = round(float(effi["cost"]), 4) if isinstance(effi.get("cost"), (int, float)) else None
            obs_list.append(
                make_obs(
                    norm,
                    "bird_dii_effisql",
                    raw_name,
                    sc / 100.0,
                    f"{sc:.1f}%",
                    org_hint=vendor or None,
                    harness="Harbor (DII)",
                    source_family="HKU BIRD",
                    source_type="benchmark_run",
                    source_url=dash_url,
                    date=gen_date,
                    cost_usd=cost,
                    cost_unit="per_task",
                )
            )
    return obs_list


def fetch_cwe_bench_v2(norm: ModelNormalizer, refresh: bool = False) -> list[Observation]:
    """Fetch Collinear AI official CWE-bench v2 (250 real-repo audit & patch tasks) SSR table."""
    url = "https://cwe-bench.com/"
    html = cached_text(url, refresh=refresh)
    soup = BeautifulSoup(html, "html.parser")
    tbl = soup.find("table")
    if not tbl:
        return []

    obs_list: list[Observation] = []
    for tr in tbl.find_all("tr")[1:]:
        cols = [re.sub(r"\s+", " ", c.get_text(" ", strip=True)).strip() for c in tr.find_all(["th", "td"])]
        if len(cols) < 4 or not re.match(r"^\d+$", cols[0]):
            continue
        raw_model = cols[1]
        harness = cols[2] or None
        rate, _ = parse_pct(cols[3])
        if not raw_model or rate is None:
            continue
        pass4, _ = parse_pct(cols[4]) if len(cols) > 4 else (None, None)
        cost = parse_cost(cols[5]) if len(cols) > 5 else None
        extra: dict[str, Any] = {}
        if pass4 is not None:
            extra["pass_4"] = round(pass4, 4)
        obs_list.append(
            make_obs(
                norm,
                "cwe_bench_v2",
                raw_model,
                rate,
                f"{rate * 100:.1f}%",
                harness=harness,
                source_family="Collinear AI",
                source_type="benchmark_run",
                source_url=url,
                cost_usd=cost,
                cost_unit="per_task",
                extra=extra,
            )
        )
    return obs_list


_ZHIZHI_CELL_RE = re.compile(
    r"^(?:(\d+(?:\.\d+)?)/)?(Perfect|[ABCD][+-]?)(?:\(\s*([¥￥$])?\s*([0-9.,]+)\s*\))?$",
    re.IGNORECASE,
)


def _parse_zhizhi_cost_usd(sym: str | None, amount_str: str | None) -> float | None:
    if not amount_str:
        return None
    try:
        val = float(amount_str.replace(",", ""))
    except ValueError:
        return None
    # 按致知官网 benchmark-domain.js 汇率规则：带 $ 为 USD，无符号或 ¥ 为 CNY（1 USD = 6.7 CNY）
    return round(val if sym == "$" else val / 6.7, 2)


def fetch_zhizhi_code_v3(
    norm: ModelNormalizer, refresh: bool = False
) -> tuple[dict[str, Any], list[Observation]]:
    """Fetch curated backend-only community reference tracks Debug(O) & Optimization(Q) from llm2014/llm_benchmark."""
    raw_base = "https://raw.githubusercontent.com/llm2014/llm_benchmark/main/docs/"
    site_url = "https://llm2014.github.io/llm_benchmark/"
    manifest = json.loads(cached_text(f"{raw_base}data/datasets.json", refresh=refresh))
    code_v3_entries = [
        d for d in (manifest.get("datasets") or []) if d.get("category") == "code_v3" and d.get("csv")
    ]
    if not code_v3_entries:
        return {"report_month": "none"}, []

    latest = max(code_v3_entries, key=lambda d: str(d.get("reportDate") or ""))
    report_month = str(latest.get("reportDate") or "")
    csv_text = cached_text(f"{raw_base}{latest['csv'].lstrip('/')}", refresh=refresh)

    q_speedups: dict[str, float] = {}
    if latest.get("insights"):
        try:
            insights = json.loads(cached_text(f"{raw_base}{latest['insights'].lstrip('/')}", refresh=refresh))
            for row in insights.get("rows") or []:
                rid = (row.get("rowId") or "").strip()
                for task in row.get("tasks") or []:
                    if (task.get("taskId") or "").upper() != "Q":
                        continue
                    lines = (task.get("lines") or {}).get("zh-CN") or (task.get("lines") or {}).get("en-US") or []
                    for ln in lines:
                        m = re.search(r"->\s*([0-9.]+)", str(ln))
                        if m:
                            q_speedups[rid] = float(m.group(1))
        except Exception:
            pass

    reader = csv.DictReader(io.StringIO(csv_text))
    fieldnames = reader.fieldnames or []
    col_o = next((c for c in fieldnames if re.search(r"\(O\)\s*$", c)), None)
    col_q = next((c for c in fieldnames if re.search(r"\(Q\)\s*$", c)), None)

    obs_list: list[Observation] = []
    for row in reader:
        raw_model = (row.get("Model") or "").strip()
        if not raw_model:
            continue
        scaffold = (row.get("Scaffold") or "").strip() or None

        if col_o:
            val_o = (row.get(col_o) or "").strip()
            if val_o and val_o.lower() not in ("skip", "pending", "pass"):
                if val_o.lower().startswith("failed"):
                    obs_list.append(
                        make_obs(
                            norm,
                            "zhizhi_debug_o",
                            raw_model,
                            0.0,
                            "Failed",
                            harness=scaffold,
                            source_family="Zhizhi (llm2014)",
                            source_type="independent_run",
                            source_url=site_url,
                            date=report_month or None,
                        )
                    )
                else:
                    m = _ZHIZHI_CELL_RE.match(val_o)
                    if m:
                        deduct, grade_raw, sym, cost_s = m.groups()
                        grade = "Perfect" if grade_raw.lower() == "perfect" else grade_raw.upper()
                        disp = f"{deduct}/{grade}" if deduct else grade
                        cost_usd = _parse_zhizhi_cost_usd(sym, cost_s)
                        obs_list.append(
                            make_obs(
                                norm,
                                "zhizhi_debug_o",
                                raw_model,
                                0.0,
                                disp,
                                harness=scaffold,
                                source_family="Zhizhi (llm2014)",
                                source_type="independent_run",
                                source_url=site_url,
                                date=report_month or None,
                                cost_usd=cost_usd,
                                cost_unit="per_run",
                            )
                        )

        if col_q:
            val_q = (row.get(col_q) or "").strip()
            if val_q and val_q.lower() not in ("skip", "pending", "pass"):
                m = _ZHIZHI_CELL_RE.match(val_q)
                if m:
                    _, grade_raw, sym, cost_s = m.groups()
                    grade = "Perfect" if grade_raw.lower() == "perfect" else grade_raw.upper()
                    cost_usd = _parse_zhizhi_cost_usd(sym, cost_s)
                    speedup = q_speedups.get(raw_model)
                    disp = f"{speedup:.1f}× ({grade})" if speedup is not None else grade
                    extra: dict[str, Any] = {}
                    if speedup is not None:
                        extra = {"raw_value": round(speedup, 2), "raw_unit": "speedup_x"}
                    obs_list.append(
                        make_obs(
                            norm,
                            "zhizhi_opt_q",
                            raw_model,
                            0.0,
                            disp,
                            harness=scaffold,
                            source_family="Zhizhi (llm2014)",
                            source_type="independent_run",
                            source_url=site_url,
                            date=report_month or None,
                            cost_usd=cost_usd,
                            cost_unit="per_run",
                            extra=extra,
                        )
                    )

    return {"report_month": report_month}, obs_list
