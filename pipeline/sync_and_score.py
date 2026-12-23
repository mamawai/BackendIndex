"""Orchestrator: fetch every benchmark source, keep current models and live tests, score them, emit data/snapshot.json."""

from __future__ import annotations

import argparse
import json
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import fetchers
from config import (
    BENCHMARK_REGISTRY,
    CATEGORY_META,
    CATEGORY_WEIGHTS,
    LEFT_OUT,
    MAX_MODEL_AGE_DAYS,
    MAX_TEST_AGE_DAYS,
    PENDING_DAYS,
    UNAVAILABLE,
    WEIGHT_SOURCES,
)
from irt_scorer import INDEPENDENT_TYPES, Runs, score_all_models, select_runs, task_set
from models import ModelMetadata, Observation
from normalizer import ModelNormalizer

SNAPSHOT_PATH = Path(__file__).resolve().parent.parent / "data" / "snapshot.json"


def parse_day(value: str | None) -> date | None:
    try:
        return date.fromisoformat((value or "")[:10])
    except ValueError:
        return None


def collect(refresh: bool) -> tuple[list[Observation], dict[str, ModelMetadata], list[str]]:
    """Run every fetcher. A test that cannot be read is reported and skipped; without the model lists there is no board."""
    norm = ModelNormalizer()
    meta_map = fetchers.fetch_openrouter(norm, refresh=refresh)
    observations: list[Observation] = []
    problems: list[str] = []

    def ingest(name: str, fetch: Callable[[], list[Observation]]) -> None:
        try:
            rows = fetch()
        except Exception as exc:  # noqa: BLE001
            problems.append(f"{name}: {type(exc).__name__}: {exc}"[:200])
            return
        observations.extend(rows)
        if not rows:
            problems.append(f"{name}: no results")

    # Epoch 排最前：后面各家的模型名要靠它登记的写法来对应
    ingest("Epoch AI", lambda: fetchers.fetch_epoch_archive(norm, meta_map, refresh=refresh))
    with ThreadPoolExecutor(8) as threads:
        jobs = {name: threads.submit(fetch, norm, refresh) for name, fetch in fetchers.OFFICIAL_SOURCES.items()}
    for name, job in jobs.items():
        ingest(name, job.result)
    pool = fetchers.load_aa_model_pool(refresh=refresh)
    fetchers.enrich_meta_from_aa_pool(norm, meta_map, pool)
    ingest("Artificial Analysis", lambda: fetchers.fetch_artificial_analysis(norm, pool))
    return observations, meta_map, problems


def release_days(observations: list[Observation], meta_map: dict[str, ModelMetadata]) -> dict[str, date]:
    """Release day per model: metadata first, then the date printed next to it on a benchmark page."""
    days: dict[str, date] = {}
    for o in observations:
        mid = o.canonical_model_id
        meta = meta_map.get(mid)
        day = parse_day(meta.release_date or meta.listed_date) if meta else None
        day = day or parse_day(o.model_release_date)
        if day:
            days.setdefault(mid, day)
    return days


def test_status(observations: list[Observation], released: dict[str, date], today: date) -> dict[str, dict[str, Any]]:
    """Is each benchmark still alive? Judged by the newest model somebody independent has run on it."""
    newest: dict[str, tuple[date, str]] = {}
    seen: set[str] = set()
    for o in observations:
        seen.add(o.benchmark_id)
        day = released.get(o.canonical_model_id)
        if o.source_type in INDEPENDENT_TYPES and day and day <= today:
            newest[o.benchmark_id] = max(newest.get(o.benchmark_id, (day, "")), (day, o.display_name))
    out: dict[str, dict[str, Any]] = {}
    for bid in BENCHMARK_REGISTRY:
        day, name = newest.get(bid, (None, None))
        if day is None:
            status = "claims_only" if bid in seen else "no_data"
        else:
            status = "counted" if (today - day).days <= MAX_TEST_AGE_DAYS else "stale"
        out[bid] = {"status": status, "newest_model": name, "newest_release": day.isoformat() if day else None}
    return out


def best_results(runs: Runs, models: set[str]) -> dict[str, dict[str, dict[str, Any]]]:
    """Per model and benchmark: the run that counts and how close it is to the record."""
    record: dict[str, float] = {}
    for (_, bid), o in runs.items():
        record[bid] = max(record.get(bid, 0.0), o.raw_score)
    out: dict[str, dict[str, dict[str, Any]]] = {}
    for (mid, bid), o in runs.items():
        if mid in models:
            out.setdefault(mid, {})[bid] = {
                "display": o.raw_display,
                "value": round(o.raw_score * 100.0, 2),
                "of_record": round(o.raw_score / record[bid], 3),
            }
    return out


def ledger_rows(observations: list[Observation], counted: set[int]) -> list[dict[str, Any]]:
    """Every raw result of one model, best first inside each benchmark, without exact repeats."""
    rows, seen = [], set()
    for o in sorted(observations, key=lambda o: (o.category, o.benchmark_id, -o.raw_score, o.source_family)):
        key = (o.benchmark_id, o.raw_display, o.source_family, o.harness, o.effort)
        if key in seen:
            continue
        seen.add(key)
        rows.append(
            {
                "benchmark": o.benchmark_id,
                "display": o.raw_display,
                "counted": id(o) in counted,
                "claim": o.source_type not in INDEPENDENT_TYPES,
                "source": o.source_family,
                "url": o.source_url,
                "harness": o.harness,
                "effort": o.effort,
                "date": o.date,
                "cost_usd": o.cost_usd,
                "cost_unit": o.cost_unit,
            }
        )
    return rows


def run_pipeline(refresh: bool = False, offline: bool = False) -> Path:
    fetchers.OFFLINE_CACHE_ONLY = offline
    now = datetime.now(timezone.utc)
    today = now.date()
    raw, meta_map, problems = collect(refresh)

    released = release_days(raw, meta_map)
    oldest = today - timedelta(days=MAX_MODEL_AGE_DAYS)
    # 太老的模型直接不要；查不到发布日期的也没法判断新旧，一并不收
    current = [o for o in raw if not o.is_agent_product and released.get(o.canonical_model_id, date.min) >= oldest]
    tests = test_status(current, released, today)
    # 用不上的模型到这里才拿掉：测过它们，照样说明一项测试还活着
    live = [
        o
        for o in current
        if tests[o.benchmark_id]["status"] == "counted" and o.canonical_model_id not in UNAVAILABLE
    ]

    print(f"Scoring {len(live)} of {len(raw)} results...")
    ranked, fitted, validation = score_all_models(live)
    for bid, t in tests.items():
        if t["status"] == "counted" and bid not in fitted:
            t["status"] = "too_few"
    runs = {k: o for k, o in select_runs(live).items() if k[1] in fitted}
    results = best_results(runs, set(ranked))

    by_model: dict[str, list[Observation]] = {}
    for o in current:
        by_model.setdefault(o.canonical_model_id, []).append(o)

    models = []
    for mid, score in ranked.items():
        meta = meta_map.get(mid)
        first = by_model[mid][0]
        counted = {id(o) for (m, _), o in runs.items() if m == mid}
        models.append(
            {
                "id": mid,
                "name": meta.display_name if meta else first.display_name,
                "lab": meta.organization if meta else first.organization,
                "released": released[mid].isoformat(),
                "open_weights": bool(meta and meta.is_open_weight),
                "context": meta.context_length if meta else None,
                "price": meta.blended_price_per_1m if meta else None,
                **score,
                "results": results[mid],
                "ledger": ledger_rows(by_model[mid], counted),
            }
        )

    # 刚发布、已经有独立成绩、但还没攒够门槛的模型，单独列出来
    pending = []
    for mid, rows in by_model.items():
        tested = any((mid, o.benchmark_id) in runs for o in rows)
        if mid not in ranked and tested and (today - released[mid]).days <= PENDING_DAYS:
            meta = meta_map.get(mid)
            pending.append(
                {
                    "name": meta.display_name if meta else rows[0].display_name,
                    "lab": meta.organization if meta else rows[0].organization,
                    "released": released[mid].isoformat(),
                }
            )
    pending.sort(key=lambda p: (p["released"], p["name"]), reverse=True)

    snapshot = {
        "generated_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "rules": {
            "max_model_age_days": MAX_MODEL_AGE_DAYS,
            "max_test_age_days": MAX_TEST_AGE_DAYS,
        },
        "validation": validation,
        "categories": {cid: {**CATEGORY_META[cid], "weight": CATEGORY_WEIGHTS[cid]} for cid in CATEGORY_WEIGHTS},
        "weight_sources": [
            {
                **{k: s[k] for k in ("name", "url", "zh", "en")},
                "shares": {c: round(h / sum(s["hours"].values()), 3) for c, h in s["hours"].items()},
            }
            for s in WEIGHT_SOURCES
        ],
        "benchmarks": {
            bid: {
                "id": bid,
                "name": spec.name,
                "short": spec.short,
                "category": spec.category,
                "task_set": task_set(bid),
                "runner": spec.source_family,
                "url": spec.source_url,
                "zh": spec.zh,
                "en": spec.en,
                "public_tasks": spec.public_tasks,
                "status": tests[bid]["status"],
                "newest_model": tests[bid]["newest_model"],
                **({"n_models": fitted[bid]["n_models"]} if bid in fitted else {}),
            }
            for bid, spec in BENCHMARK_REGISTRY.items()
        },
        "summary": {
            "models": len(models),
            "tests": len({task_set(b) for b in fitted}),
            "results": sum(len(r) for r in results.values()),
        },
        "models": models,
        "pending": pending,
        "left_out": LEFT_OUT,
    }
    SNAPSHOT_PATH.write_text(json.dumps(snapshot, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")

    print(f"Saved {SNAPSHOT_PATH}")
    for problem in problems:
        print(f"  ! {problem}")
    # OpenRouter 上买不到的闭源模型，可能已经停用，核实后加进 UNAVAILABLE
    for m in models:
        if m["price"] is None and not m["open_weights"]:
            print(f"  ? {m['name']}: not sold on OpenRouter, check whether anyone can still use it")
    # agreement：藏起这项测试后，用其余的猜中它的比例；长期垫底的测试值得复查
    for bid, t in sorted(tests.items(), key=lambda x: fitted.get(x[0], {}).get("agreement") or 0.0):
        fit = fitted.get(bid, {"n_models": 0, "agreement": None})
        print(f"  {bid:<24}{t['status']:<12}{fit['n_models']:>4} models  agreement {fit['agreement']}  newest {t['newest_model']} ({t['newest_release']})")
    print(f"Models {len(models)} | waiting {len(pending)} | tests {snapshot['summary']['tests']} | {validation}")
    for m in models[:25]:
        cats = " ".join("  -- " if v is None else f"{v:5.1f}" for v in m["category_scores"].values())
        place = f"{m['rank_range'][0]}-{m['rank_range'][1]}"
        print(f"{m['rank'] or '--':<4}{m['name'][:28]:<30}{m['score']:5.1f}  #{place:<6}{cats}")
    return SNAPSHOT_PATH


def main() -> None:
    parser = argparse.ArgumentParser(description="Sync backend benchmarks and score current models.")
    parser.add_argument("--refresh", action="store_true", help="Ignore the local HTTP cache and fetch fresh data.")
    parser.add_argument("--offline", action="store_true", help="Use the local HTTP cache only, no network requests.")
    args = parser.parse_args()
    run_pipeline(refresh=args.refresh, offline=args.offline)


if __name__ == "__main__":
    main()
