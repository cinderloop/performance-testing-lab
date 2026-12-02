"""Comparing configurations with the run as the unit (ADR 0007), and the other Phase 4 statistics.

Pure Python on purpose: the inputs are a handful of per-run numbers, and every function here has a
unit test with values small enough to check by hand (tests/python/test_inference.py).
"""

from __future__ import annotations

import itertools
import math
import random
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from analysis.stats import percentile

EPS = 1e-12  # float tolerance when comparing a resampled statistic with the observed one


def mean(xs: Sequence[float]) -> float:
    if not xs:
        raise ValueError("mean of no values")
    return sum(xs) / len(xs)


def sample_sd(xs: Sequence[float]) -> float:
    """Standard deviation with n - 1 in the denominator."""
    if len(xs) < 2:
        raise ValueError("need at least two values")
    m = mean(xs)
    return math.sqrt(sum((x - m) ** 2 for x in xs) / (len(xs) - 1))


def cv(xs: Sequence[float]) -> float:
    """Coefficient of variation: sample SD / mean."""
    return sample_sd(xs) / mean(xs)


# --- run-level comparison (ADR 0007) --------------------------------------------------------------


def bootstrap_diff_ci(
    a: Sequence[float],
    b: Sequence[float],
    *,
    stat: Callable[[Sequence[float]], float] = mean,
    resamples: int = 10_000,
    confidence: float = 0.95,
    seed: int = 0,
) -> tuple[float, float]:
    """Percentile bootstrap interval for stat(a) - stat(b), resampling runs within each group."""
    if not a or not b:
        raise ValueError("both groups need runs")
    rng = random.Random(seed)
    diffs = [
        stat(rng.choices(a, k=len(a))) - stat(rng.choices(b, k=len(b))) for _ in range(resamples)
    ]
    tail = (1 - confidence) / 2 * 100
    return percentile(diffs, tail), percentile(diffs, 100 - tail)


def permutation_test(a: Sequence[float], b: Sequence[float]) -> float:
    """Exact two-sided permutation test on the difference of means.

    Every way of relabelling the pooled runs into groups of len(a) and len(b) is enumerated
    (252 for 5 + 5); p is the share whose |difference| is at least the observed one.
    """
    pooled = list(a) + list(b)
    n, k = len(pooled), len(a)
    total = sum(pooled)
    observed = abs(mean(a) - mean(b))
    extreme = count = 0
    for idx in itertools.combinations(range(n), k):
        sa = sum(pooled[i] for i in idx)
        d = abs(sa / k - (total - sa) / (n - k))
        extreme += d >= observed - EPS
        count += 1
    return extreme / count


def mann_whitney_u(a: Sequence[float], b: Sequence[float]) -> tuple[float, float]:
    """U statistic for `a` (pairs where a > b, ties count 1/2) and its exact two-sided p.

    p is computed by enumerating every split of the pooled values, so ties are handled exactly.
    """

    def u_of(xs: Sequence[float], ys: Sequence[float]) -> float:
        return sum(1.0 if x > y else 0.5 if x == y else 0.0 for x in xs for y in ys)

    pooled = list(a) + list(b)
    n, k = len(pooled), len(a)
    centre = k * (n - k) / 2
    u = u_of(a, b)
    observed = abs(u - centre)
    extreme = count = 0
    for idx in itertools.combinations(range(n), k):
        chosen = set(idx)
        xs = [pooled[i] for i in idx]
        ys = [pooled[i] for i in range(n) if i not in chosen]
        extreme += abs(u_of(xs, ys) - centre) >= observed - EPS
        count += 1
    return u, extreme / count


@dataclass(frozen=True)
class Comparison:
    mean_a: float
    mean_b: float
    diff: float  # mean_a - mean_b
    ci: tuple[float, float]
    permutation_p: float
    mann_whitney_u: float
    mann_whitney_p: float


def compare(a: Sequence[float], b: Sequence[float], seed: int = 0) -> Comparison:
    """Everything ADR 0007 asks for, on one per-run statistic per configuration."""
    u, p_u = mann_whitney_u(a, b)
    return Comparison(
        mean_a=mean(a),
        mean_b=mean(b),
        diff=mean(a) - mean(b),
        ci=bootstrap_diff_ci(a, b, seed=seed),
        permutation_p=permutation_test(a, b),
        mann_whitney_u=u,
        mann_whitney_p=p_u,
    )


def minimum_detectable_difference(
    sd: float, n: int, z_alpha: float = 1.96, z_power: float = 0.84
) -> float:
    """Smallest true difference in means two groups of n runs detect with 80% power at 5%.

    Normal approximation: (z_alpha + z_power) * sd * sqrt(2 / n). With n = 5 it's optimistic
    (a t-based figure is about 20% larger), which the experiment doc says.
    """
    if n < 1 or sd < 0:
        raise ValueError("need n >= 1 and sd >= 0")
    return (z_alpha + z_power) * sd * math.sqrt(2 / n)


# --- percentiles across runs (Phase 4.3) ----------------------------------------------------------


def pooled_percentile(runs: Sequence[Sequence[float]], q: float) -> float:
    """The percentile of all runs' raw values together (ADR 0007 rule 4)."""
    return percentile([v for run in runs for v in run], q)


def mean_of_percentiles(runs: Sequence[Sequence[float]], q: float) -> float:
    """The (wrong) average of each run's own percentile, for comparison."""
    return mean([percentile(run, q) for run in runs])


# --- Little's Law (Phase 4.4) ---------------------------------------------------------------------


def mean_concurrency(intervals: Sequence[tuple[float, float]], start: float, end: float) -> float:
    """Time-averaged number of intervals in progress over [start, end): their overlap / length."""
    if end <= start:
        raise ValueError("end must be after start")
    busy = sum(max(0.0, min(e, end) - max(s, start)) for s, e in intervals)
    return busy / (end - start)


def littles_law(throughput_per_s: float, mean_time_s: float) -> float:
    """L = lambda * W: the concurrency a stable system must have."""
    return throughput_per_s * mean_time_s


# --- warm-up (Phase 4.5) --------------------------------------------------------------------------


def mser(values: Sequence[float], max_fraction: float = 0.5) -> int:
    """MSER truncation point: how many leading values to drop.

    For each d up to max_fraction * n, the kept tail x[d:] scores
    sum((x - mean(x[d:]))^2) / (n - d)^2, its squared standard error up to a constant.
    The d with the lowest score is the warm-up. Ties go to the smaller d. (White, 1997;
    MSER-5 is this applied to means of batches of 5.)
    """
    n = len(values)
    if n < 2:
        return 0
    best_d, best = 0, math.inf
    for d in range(int(n * max_fraction) + 1):
        tail = values[d:]
        if len(tail) < 2:
            break
        m = mean(tail)
        score = sum((x - m) ** 2 for x in tail) / len(tail) ** 2
        if score < best - EPS:
            best_d, best = d, score
    return best_d


def batch_means(values: Sequence[float], size: int) -> list[float]:
    """Means of consecutive batches of `size`; a trailing partial batch is dropped."""
    if size < 1:
        raise ValueError("batch size must be >= 1")
    return [mean(values[i : i + size]) for i in range(0, len(values) - size + 1, size)]
