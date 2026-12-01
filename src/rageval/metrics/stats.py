"""Paired bootstrap resampling and statistics."""

import random

from rageval.metrics.deterministic import VERDICT_CLASSES
from rageval.schemas import Verdict


def paired_bootstrap(
    a: list[float],
    b: list[float],
    n_resamples: int = 10000,
    seed: int = 42,
    alpha: float = 0.05,
) -> tuple[float, float, float]:
    """Paired bootstrap resampling for mean difference delta = mean(b) - mean(a).

    Returns (mean_delta, ci_low, ci_high).
    """
    if len(a) != len(b):
        raise ValueError("Inputs a and b must have the same length")
    n = len(a)
    if n == 0:
        return 0.0, 0.0, 0.0

    rng = random.Random(seed)
    deltas: list[float] = []

    for _ in range(n_resamples):
        diff_sum = 0.0
        for _ in range(n):
            idx = rng.randint(0, n - 1)
            diff_sum += b[idx] - a[idx]
        deltas.append(diff_sum / n)

    deltas.sort()
    mean_delta = sum(b) / n - sum(a) / n
    low_idx = int((alpha / 2.0) * n_resamples)
    high_idx = int((1.0 - alpha / 2.0) * n_resamples) - 1
    ci_low = deltas[max(0, low_idx)]
    ci_high = deltas[min(n_resamples - 1, high_idx)]

    return mean_delta, ci_low, ci_high


def _calculate_macro_f1(pairs: list[tuple[Verdict | None, Verdict | None]]) -> float:
    """Calculate macro-F1 on expected vs predicted pairs."""
    tp = {v: 0 for v in VERDICT_CLASSES}
    fp = {v: 0 for v in VERDICT_CLASSES}
    fn = {v: 0 for v in VERDICT_CLASSES}

    for exp, pred in pairs:
        if exp in tp:
            if pred == exp:
                tp[exp] += 1
            else:
                fn[exp] += 1
                if pred in fp:
                    fp[pred] += 1

    f1_list: list[float] = []
    for v in VERDICT_CLASSES:
        p = tp[v] / (tp[v] + fp[v]) if (tp[v] + fp[v]) > 0 else 0.0
        r = tp[v] / (tp[v] + fn[v]) if (tp[v] + fn[v]) > 0 else 0.0
        f1 = (2 * p * r) / (p + r) if (p + r) > 0 else 0.0
        f1_list.append(f1)

    return sum(f1_list) / len(VERDICT_CLASSES)


def paired_bootstrap_macro_f1(
    expected: list[Verdict | None],
    pred_a: list[Verdict | None],
    pred_b: list[Verdict | None],
    n_resamples: int = 10000,
    seed: int = 42,
    alpha: float = 0.05,
) -> tuple[float, float, float]:
    """Paired bootstrap for macro-F1 difference (macro_f1(b) - macro_f1(a)).

    Recomputes macro-F1 on each resample.
    """
    n = len(expected)
    if n == 0 or len(pred_a) != n or len(pred_b) != n:
        raise ValueError("Input lists must have identical non-zero lengths")

    base_f1_a = _calculate_macro_f1(list(zip(expected, pred_a, strict=True)))
    base_f1_b = _calculate_macro_f1(list(zip(expected, pred_b, strict=True)))
    point_delta = base_f1_b - base_f1_a

    rng = random.Random(seed)
    deltas: list[float] = []

    for _ in range(n_resamples):
        sample_a: list[tuple[Verdict | None, Verdict | None]] = []
        sample_b: list[tuple[Verdict | None, Verdict | None]] = []
        for _ in range(n):
            idx = rng.randint(0, n - 1)
            exp = expected[idx]
            sample_a.append((exp, pred_a[idx]))
            sample_b.append((exp, pred_b[idx]))

        f1_a = _calculate_macro_f1(sample_a)
        f1_b = _calculate_macro_f1(sample_b)
        deltas.append(f1_b - f1_a)

    deltas.sort()
    low_idx = int((alpha / 2.0) * n_resamples)
    high_idx = int((1.0 - alpha / 2.0) * n_resamples) - 1
    ci_low = deltas[max(0, low_idx)]
    ci_high = deltas[min(n_resamples - 1, high_idx)]

    return point_delta, ci_low, ci_high
