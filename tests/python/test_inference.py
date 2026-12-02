"""Phase 4 statistics against values worked out by hand (the working is in each comment)."""

from __future__ import annotations

import math

import pytest

from analysis.inference import (
    batch_means,
    bootstrap_diff_ci,
    compare,
    cv,
    littles_law,
    mann_whitney_u,
    mean,
    mean_concurrency,
    mean_of_percentiles,
    minimum_detectable_difference,
    mser,
    permutation_test,
    pooled_percentile,
    sample_sd,
)


def test_mean_sd_cv() -> None:
    xs = [2, 4, 4, 4, 5, 5, 7, 9]
    # mean 40/8 = 5; squared deviations 9+1+1+1+0+0+4+16 = 32; sd = sqrt(32/7)
    assert mean(xs) == 5
    assert sample_sd(xs) == pytest.approx(math.sqrt(32 / 7))
    assert cv(xs) == pytest.approx(math.sqrt(32 / 7) / 5)


def test_permutation_test_fully_separated_groups() -> None:
    # C(6,3) = 20 relabellings. Observed |2 - 5| = 3; only {1,2,3} | {4,5,6} and its mirror
    # reach 3, so p = 2/20.
    assert permutation_test([1, 2, 3], [4, 5, 6]) == pytest.approx(0.1)


def test_permutation_test_identical_groups() -> None:
    # Observed difference 0: every relabelling is at least as extreme.
    assert permutation_test([5, 5], [5, 5]) == 1.0


def test_mann_whitney_without_ties() -> None:
    # No a beats any b: U = 0, centre 3*3/2 = 4.5; U in {0, 9} is as extreme: 2 of 20 splits.
    u, p = mann_whitney_u([1, 2, 3], [4, 5, 6])
    assert u == 0
    assert p == pytest.approx(0.1)


def test_mann_whitney_with_ties() -> None:
    # a = [1, 2], b = [2, 3]: pairs 1>2 0, 1>3 0, 2=2 1/2, 2>3 0, so U = 0.5; centre 2.
    # The 6 splits of [1, 2, 2, 3] give U = 0.5, 0.5, 2, 2, 3.5, 3.5; |U - 2| >= 1.5 in 4 of 6.
    u, p = mann_whitney_u([1, 2], [2, 3])
    assert u == 0.5
    assert p == pytest.approx(4 / 6)


def test_bootstrap_interval_on_a_tiny_case() -> None:
    # Resampling a = [1, 2] gives means 1, 1.5, 2 with probabilities 1/4, 1/2, 1/4; b = [0] is
    # always 0. So the 2.5th and 97.5th percentiles of the difference are 1 and 2.
    assert bootstrap_diff_ci([1, 2], [0]) == (1, 2)


def test_bootstrap_interval_is_degenerate_for_constant_runs_and_reproducible() -> None:
    assert bootstrap_diff_ci([3, 3, 3], [1, 1, 1]) == (2, 2)
    a, b = [7.1, 7.4, 6.9, 7.2, 7.0], [7.6, 7.3, 7.9, 7.5, 7.7]
    assert bootstrap_diff_ci(a, b, seed=1) == bootstrap_diff_ci(a, b, seed=1)


def test_compare_puts_it_together() -> None:
    c = compare([1, 2, 3], [4, 5, 6])
    assert (c.mean_a, c.mean_b, c.diff) == (2, 5, -3)
    assert c.permutation_p == pytest.approx(0.1)
    assert c.mann_whitney_p == pytest.approx(0.1)
    assert c.ci[0] <= -3 <= c.ci[1]


def test_minimum_detectable_difference() -> None:
    # (1.96 + 0.84) * sd * sqrt(2 / n): sd 1, n 2 -> 2.8; sd 0.5, n 8 -> 2.8 * 0.5 * 0.5 = 0.7
    assert minimum_detectable_difference(1, 2) == pytest.approx(2.8)
    assert minimum_detectable_difference(0.5, 8) == pytest.approx(0.7)


def test_pooled_percentile_differs_from_mean_of_percentiles() -> None:
    runs = [[1, 2, 3, 4, 5], [10]]
    # Pooled [1, 2, 3, 4, 5, 10]: h = 5 * 0.5 = 2.5, so 3 + 0.5 * (4 - 3) = 3.5.
    # Per run: median 3 and 10, averaged 6.5.
    assert pooled_percentile(runs, 50) == 3.5
    assert mean_of_percentiles(runs, 50) == 6.5


def test_mean_concurrency() -> None:
    # (0, 2) and (1, 3) over [0, 4): busy 2 + 2 = 4 over 4 s -> 1.0.
    assert mean_concurrency([(0, 2), (1, 3)], 0, 4) == 1.0
    # Over [1, 2) both are in progress the whole second -> 2.0 (clipped to the window).
    assert mean_concurrency([(0, 2), (1, 3)], 1, 2) == 2.0
    with pytest.raises(ValueError, match="end must be after start"):
        mean_concurrency([], 2, 2)


def test_littles_law() -> None:
    assert littles_law(10, 0.5) == 5


def test_mser_drops_the_transient() -> None:
    # Dropping 3 leaves [5, 5, 5, 5, 5]: zero spread, the lowest possible score. d = 4 ties, and
    # ties go to the smaller d.
    assert mser([10, 8, 6, 5, 5, 5, 5, 5]) == 3
    assert mser([5, 5, 5, 5]) == 0


def test_mser_scores_by_hand() -> None:
    # x = [4, 0, 2, 2], max d = 2.
    # d=0: mean 2, sq dev 4+4+0+0 = 8, /16 = 0.5
    # d=1: [0, 2, 2] mean 4/3, sq dev 16/9 + 4/9 + 4/9 = 24/9, /9 = 0.296
    # d=2: [2, 2] -> 0
    assert mser([4, 0, 2, 2]) == 2
    # max_fraction caps it: with 0.25 only d in {0, 1} -> d = 1
    assert mser([4, 0, 2, 2], max_fraction=0.25) == 1


def test_batch_means() -> None:
    assert batch_means([1, 2, 3, 4, 5], 2) == [1.5, 3.5]


def test_after_warmup_drops_requests_sent_in_the_window() -> None:
    from analysis.raw import Request  # noqa: PLC0415
    from analysis.warmup import after_warmup, record  # noqa: PLC0415

    def req(start: float) -> Request:
        return Request(start, 1.0, True, "n", "api", "200", "", "browse", "s")

    # t0 = 1000: requests sent 10 s, 149.9 s, 150 s and 300 s in; the window is [0, 150) s.
    kept = after_warmup([req(1010), req(1149.9), req(1150), req(1300)], t0=1000)
    assert [r.start for r in kept] == [1150, 1300]
    assert record(2)["to_s"] == 150
