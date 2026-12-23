"""Scoring: put every test on one scale, read a level per dimension from that dimension's own tests, average the levels."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np

from config import BENCHMARK_REGISTRY, CATEGORY_WEIGHTS, CategoryId
from models import Observation

CATS: list[CategoryId] = list(CATEGORY_WEIGHTS)
CAT_WEIGHTS = np.array([CATEGORY_WEIGHTS[c] for c in CATS])

# 只有维护方实测和第三方独立复测能进分数，厂商自报的只留在台账里
INDEPENDENT_TYPES = ("benchmark_run", "independent_run")
# 一项测试至少有这么多现役模型做过，才估得出它的难度
MIN_MODELS_PER_BENCHMARK = 8
# 上榜门槛：至少 3 项测试、2 个维度。三个维度都考过的才给名次
MIN_TASK_SETS, MIN_CATEGORIES = 3, 2

Runs = dict[tuple[str, str], Observation]


def task_set(benchmark_id: str) -> str:
    return BENCHMARK_REGISTRY[benchmark_id].task_set or benchmark_id


def sigmoid(x: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-np.clip(x, -30.0, 30.0)))


def select_runs(observations: list[Observation]) -> Runs:
    """Best independently measured run per (model, benchmark); ties go to the newest."""
    best: Runs = {}
    for o in observations:
        if o.is_agent_product or o.source_type not in INDEPENDENT_TYPES:
            continue
        key = (o.canonical_model_id, o.benchmark_id)
        if key not in best or (o.raw_score, o.date or "") > (best[key].raw_score, best[key].date or ""):
            best[key] = o
    return best


def _prune(runs: Runs) -> Runs:
    """Drop models seen on a single test and benchmarks with too few models, until both rules hold."""
    while True:
        sets: dict[str, set[str]] = {}
        for mid, bid in runs:
            sets.setdefault(mid, set()).add(task_set(bid))
        kept = {k: o for k, o in runs.items() if len(sets[k[0]]) >= 2}
        counts: dict[str, int] = {}
        for _, bid in kept:
            counts[bid] = counts.get(bid, 0) + 1
        kept = {k: o for k, o in kept.items() if counts[k[1]] >= MIN_MODELS_PER_BENCHMARK}
        if len(kept) == len(runs):
            return runs
        runs = kept


@dataclass
class Fit:
    """The results as arrays (models × benchmarks), each benchmark's curve, and one general level per model."""

    models: list[str]
    benchmarks: list[str]
    category: np.ndarray
    rate: np.ndarray
    stderr: np.ndarray
    done: np.ndarray
    share: np.ndarray
    intercept: np.ndarray
    slope: np.ndarray
    noise: np.ndarray
    general: np.ndarray

    def votes(self, level: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        """Straighten the pass-rate curve around `level`: (result on the straight scale, its weight, p(1-p), noise part)."""
        eta = self.intercept + self.slope * level
        # 下限要放得够低：本来就该几乎全错的题得了零分，不能算发挥失常
        p = np.clip(sigmoid(eta), 0.0005, 0.9995)
        q = p * (1.0 - p)
        misfit = self.noise / (q * self.share)
        weight = np.where(self.done, 1.0 / (misfit + (self.stderr / q) ** 2), 0.0)
        return eta + (self.rate - p) / q, weight, q, misfit


def calibrate(runs: Runs, max_iter: int = 200) -> Fit:
    """Marginal ML for pass rate = sigmoid(intercept + slope · level), with its own noise for every benchmark."""
    runs = _prune(runs)
    models = sorted({m for m, _ in runs})
    benchmarks = sorted({b for _, b in runs})
    row = {m: i for i, m in enumerate(models)}
    col = {b: j for j, b in enumerate(benchmarks)}
    rate, stderr = np.zeros((len(models), len(benchmarks))), np.zeros((len(models), len(benchmarks)))
    done = np.zeros_like(rate, dtype=bool)
    for (mid, bid), o in runs.items():
        i, j = row[mid], col[bid]
        rate[i, j], done[i, j], stderr[i, j] = o.raw_score, True, o.stderr or 0.0

    # 同一套题被几家各跑一遍，对一个模型来说也只算一份证据：几条成绩平分这一份权重
    share = np.ones_like(rate)
    sets = [task_set(b) for b in benchmarks]
    for s in set(sets):
        js = [j for j in range(len(sets)) if sets[j] == s]
        share[:, js] = 1.0 / np.maximum(done[:, js].sum(axis=1, keepdims=True), 1)

    n = done.sum(axis=0)
    base = np.clip((rate * done).sum(axis=0) / n, 0.01, 0.99)
    fit = Fit(
        models,
        benchmarks,
        np.array([CATS.index(BENCHMARK_REGISTRY[b].category) for b in benchmarks]),
        rate,
        stderr,
        done,
        share,
        intercept=np.log(base / (1.0 - base)),
        slope=np.full(len(benchmarks), 0.9),
        noise=np.full(len(benchmarks), 0.03),
        general=np.zeros(len(models)),
    )
    # 数据少的测试，斜率和噪声各自向全体典型值靠拢一点；噪声那份相当于多加 8 个模型的数据，斜率那份不到 1 个
    slope_prior, noise_prior = 6.0, 8.0
    for _ in range(max_iter):
        previous = fit.general
        z, w, q, misfit = fit.votes(fit.general[:, None])
        # E 步：每个模型的水平
        var = 1.0 / (1.0 + (w * fit.slope**2).sum(axis=1))
        level = var * (w * fit.slope * (z - fit.intercept)).sum(axis=1)

        # M 步：每项测试的难度、斜率、噪声
        t, v = level[:, None], var[:, None]
        sw, st, sy = w.sum(axis=0), (w * t).sum(axis=0), (w * z).sum(axis=0)
        stt = (w * (t**2 + v)).sum(axis=0) + slope_prior
        sty = (w * t * z).sum(axis=0) + slope_prior * np.exp(np.average(np.log(fit.slope), weights=n))
        det = sw * stt - st**2
        intercept = (stt * sy - st * sty) / det
        slope = np.clip((sw * sty - st * sy) / det, 0.1, 6.0)
        resid = (z - intercept - slope * t) ** 2 + slope**2 * v
        frac = misfit * w
        spread = np.where(done, frac**2 * resid * q * share + (1.0 - frac) * fit.noise, 0.0).sum(axis=0)
        fit.noise = np.maximum((spread + noise_prior * spread.sum() / n.sum()) / (n + noise_prior), 1e-4)

        # 刻度固定为全体模型均值 0、方差 1
        shift, scale = level.mean(), np.sqrt(level.var() + var.mean())
        fit.intercept, fit.slope, fit.general = intercept + slope * shift, slope * scale, (level - shift) / scale
        if np.abs(fit.general - previous).max() < 1e-4:
            break
    return fit


@dataclass
class Levels:
    """Level per model and dimension, with how each dimension's random error spreads into all of them."""

    value: np.ndarray
    tested: np.ndarray
    # (模型, 维度, 维度)：第 j 个维度的成绩抖动一个标准误，第 k 个维度的水平跟着动多少
    error: np.ndarray

    @property
    def weights(self) -> np.ndarray:
        """Fixed dimension weights, shared out among the dimensions a model was tested in."""
        w = self.tested * CAT_WEIGHTS
        return w / w.sum(axis=1, keepdims=True)

    @property
    def total(self) -> np.ndarray:
        return (self.weights * self.value).sum(axis=1)

    @property
    def total_se(self) -> np.ndarray:
        return np.linalg.norm(np.einsum("mk,mkj->mj", self.weights, self.error), axis=1)


def read_levels(fit: Fit) -> Levels:
    """A dimension's level comes from its own tests; the model's general level joins in with weight 1 (a typical test weighs over 10)."""
    value = np.repeat(fit.general[:, None], len(CATS), axis=1)
    info = np.zeros_like(value)
    for k in range(len(CATS)):
        mine = fit.category == k
        for _ in range(25):
            z, w, _, _ = fit.votes(value[:, [k]])
            w = w * mine
            info[:, k] = (w * fit.slope**2).sum(axis=1)
            own = (w * fit.slope * (z - fit.intercept)).sum(axis=1)
            value[:, k] = (own + fit.general) / (info[:, k] + 1.0)
    root = np.sqrt(info)
    through_general = root / (1.0 + info.sum(axis=1, keepdims=True))
    error = (root[:, :, None] * np.eye(len(CATS)) + through_general[:, None, :]) / (info[:, :, None] + 1.0)
    return Levels(value, info > 0, error)


def score_curve(fit: Fit) -> tuple[np.ndarray, np.ndarray]:
    """(level, 0-100 score): the average pass rate to expect from a model of that level if it sat every counted test."""
    grid = np.linspace(-8.0, 8.0, 3201)
    rate = sigmoid(fit.intercept[:, None] + fit.slope[:, None] * grid)
    sets = np.array([task_set(b) for b in fit.benchmarks])
    curve = np.zeros_like(grid)
    for k, weight in enumerate(CAT_WEIGHTS):
        mine = sorted({s for s, c in zip(sets, fit.category) if c == k})
        curve += weight * np.mean([rate[sets == s].mean(axis=0) for s in mine], axis=0)
    return grid, 100.0 * curve


def _rank_corr(x: np.ndarray, y: np.ndarray) -> float:
    return float(np.corrcoef(np.argsort(np.argsort(x)), np.argsort(np.argsort(y)))[0, 1])


def split_half(runs: Runs, repeats: int = 40) -> tuple[float, float]:
    """Rank twice with disjoint random halves of the tests: (rank agreement, real spread / stated error)."""
    sets = sorted({task_set(b) for _, b in runs})
    rng = np.random.default_rng(0)
    agreement, spread = [], []
    for _ in range(repeats):
        half = set(rng.permutation(sets)[: len(sets) // 2])
        fits = [calibrate({k: o for k, o in runs.items() if (task_set(k[1]) in half) == side}) for side in (True, False)]
        common = sorted(set(fits[0].models) & set(fits[1].models))
        (x, sx), (y, sy) = [
            (lv.total[idx], lv.total_se[idx])
            for lv, idx in ((read_levels(f), [f.models.index(m) for m in common]) for f in fits)
        ]
        # 两次拟合各有各的刻度，先对齐再比差值
        w = 1.0 / (sx**2 + sy**2)
        mx, my = np.average(x, weights=w), np.average(y, weights=w)
        k = np.sqrt(np.average((x - mx) ** 2, weights=w) / np.average((y - my) ** 2, weights=w))
        agreement.append(_rank_corr(x, y))
        spread.append(float(np.std((x - mx - k * (y - my)) / np.sqrt(sx**2 + (k * sy) ** 2))))
    return float(np.mean(agreement)), float(np.mean(spread))


def predict_hidden_test(runs: Runs, hidden: str) -> float | None:
    """Hide one test, rank with the rest, return the share of model pairs whose order on the hidden test is right."""
    fit = calibrate({k: o for k, o in runs.items() if task_set(k[1]) != hidden})
    total = dict(zip(fit.models, read_levels(fit).total))
    shares = []
    for bid in {b for _, b in runs if task_set(b) == hidden}:
        got = [(total[m], o.raw_score) for (m, b), o in runs.items() if b == bid and m in total]
        if len(got) < MIN_MODELS_PER_BENCHMARK:
            continue
        t, y = np.array(got).T
        a, b = np.triu_indices(len(t), 1)
        decided = y[a] != y[b]
        shares.append(float(np.mean(((t[a] - t[b]) * (y[a] - y[b]))[decided] > 0)))
    return float(np.mean(shares)) if shares else None


def score_all_models(observations: list[Observation]) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]], dict[str, Any]]:
    """Return (ranked models, fitted benchmarks, validation figures)."""
    runs = _prune(select_runs(observations))
    fit = calibrate(runs)
    levels = read_levels(fit)
    grid, curve = score_curve(fit)
    agreement, spread = split_half(runs)
    # 对半分的两次结果差得比标称误差大多少，误差就按多少倍放宽
    inflation = max(1.0, spread)

    # 各维度先留一位小数再加权，照着页面上的数字自己算一遍也对得上
    scores = np.round(np.interp(levels.value, grid, curve), 1)
    total = (levels.weights * scores).sum(axis=1)
    n_sets = [len({task_set(fit.benchmarks[j]) for j in np.flatnonzero(fit.done[i])}) for i in range(len(fit.models))]
    n_cats = levels.tested.sum(axis=1)
    listed = [i for i in range(len(fit.models)) if n_sets[i] >= MIN_TASK_SETS and n_cats[i] >= MIN_CATEGORIES]
    # 三个维度都考过的排在前面，缺一科的跟在后面
    listed.sort(key=lambda i: (n_cats[i] < len(CATS), -total[i]))
    n_ranked = sum(n_cats[i] == len(CATS) for i in listed)

    # 让每个模型的成绩在误差范围内随机抖动，反复重排，看名次会在哪个范围里晃
    noise = inflation * np.random.default_rng(0).standard_normal((4000, len(listed), len(CATS)))
    draws = np.interp(levels.value[listed] + np.einsum("mkj,smj->smk", levels.error[listed], noise), grid, curve)
    totals = (levels.weights[listed] * draws).sum(axis=2)

    models: dict[str, dict[str, Any]] = {}
    for pos, i in enumerate(listed):
        ahead = (totals[:, :n_ranked] > totals[:, [pos]]).sum(axis=1)
        models[fit.models[i]] = {
            "rank": pos + 1 if pos < n_ranked else None,
            "rank_range": [int(r) for r in np.percentile(1 + ahead, [5, 95])],
            # 加上一丁点，正好卡在一半的才会往上进
            "score": round(float(total[i]) + 1e-9, 1),
            "category_scores": {
                c: round(float(scores[i, k]), 1) if levels.tested[i, k] else None for k, c in enumerate(CATS)
            },
        }

    # 换一套权重会怎样：三个维度一样重，或者让其中一个占一半，看前 20 名里挪动最大的挪了几位
    weight_shift = 0
    for mix in ([1, 1, 1], [2, 1, 1], [1, 2, 1], [1, 1, 2]):
        place = np.argsort(np.argsort(-(scores[listed[:n_ranked]] @ np.array(mix))))
        weight_shift = max(weight_shift, int(np.abs(place - np.arange(n_ranked))[:20].max()))

    hidden = {s: predict_hidden_test(runs, s) for s in sorted({task_set(b) for b in fit.benchmarks})}
    benchmarks = {
        b: {
            "n_models": int(fit.done[:, j].sum()),
            "agreement": None if hidden[task_set(b)] is None else round(hidden[task_set(b)], 3),
        }
        for j, b in enumerate(fit.benchmarks)
    }
    validation = {
        "hidden_test_accuracy": round(float(np.mean([v for v in hidden.values() if v is not None])), 3),
        "split_half_agreement": round(agreement, 3),
        "error_inflation": round(inflation, 2),
        "weight_shift": weight_shift,
    }
    return models, benchmarks, validation
