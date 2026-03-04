#!/usr/bin/env python3
"""
Compare estimators on simulated rate data (GuideLLM #602).
- Current: min, max, mean, median, stdev, p50, p95, p99
- log(1+rate): mean and std on transformed data (variance-stabilizing)
- MAD = median(|x_i - median(x)|) (robust spread)

Reads simulated_rates.json and ground_truth.json from same directory.
"""

import json
import math
from pathlib import Path


def mad(x: list[float]) -> float:
    """Median absolute deviation."""
    if not x:
        return float("nan")
    m = median(x)
    return median([abs(xi - m) for xi in x])


def median(x: list[float]) -> float:
    """Sample median."""
    if not x:
        return float("nan")
    s = sorted(x)
    n = len(s)
    return (s[(n - 1) // 2] + s[n // 2]) / 2


def percentile(x: list[float], p: float) -> float:
    """Approximate p-th percentile (0-100)."""
    if not x:
        return float("nan")
    s = sorted(x)
    k = (len(s) - 1) * p / 100
    f = int(math.floor(k))
    c = math.ceil(k)
    if f == c:
        return s[f]
    return s[f] + (k - f) * (s[c] - s[f])


def current_stats(rates: list[float]) -> dict:
    """Current-style stats (min, max, mean, median, stdev, p50, p95, p99)."""
    if not rates:
        return {k: float("nan") for k in ["min", "max", "mean", "median", "stdev", "p50", "p95", "p99"]}
    n = len(rates)
    mean = sum(rates) / n
    variance = sum((r - mean) ** 2 for r in rates) / n if n > 1 else 0.0
    return {
        "min": min(rates),
        "max": max(rates),
        "mean": mean,
        "median": median(rates),
        "stdev": math.sqrt(variance),
        "p50": percentile(rates, 50),
        "p95": percentile(rates, 95),
        "p99": percentile(rates, 99),
    }


def log_transform_stats(rates: list[float]) -> dict:
    """Summary on log(1+rate): mean and std (variance-stabilizing)."""
    if not rates:
        return {"log1p_mean": float("nan"), "log1p_std": float("nan")}
    y = [math.log1p(r) for r in rates]
    n = len(y)
    mean_y = sum(y) / n
    var_y = sum((yi - mean_y) ** 2 for yi in y) / n if n > 1 else 0.0
    return {"log1p_mean": mean_y, "log1p_std": math.sqrt(var_y)}


def main() -> None:
    base = Path(__file__).resolve().parent
    with open(base / "simulated_rates.json") as f:
        data = json.load(f)
    with open(base / "ground_truth.json") as f:
        gt = json.load(f)

    true_mean_rps = gt["true_mean_rps"]
    print("=" * 60)
    print("GuideLLM #602 — Estimator comparison (simulated bursty rates)")
    print("=" * 60)
    print(f"Ground truth: true_mean_rps = {true_mean_rps}, n_completions = {gt['n_completions']}, duration_s = {gt['duration_s']}")
    print(f"Empirical mean RPS (completions/duration) = {gt['empirical_mean_rps']:.2f}")
    print()

    comparison = {}
    for name, payload in data.items():
        rps = payload["rps"]
        cur = current_stats(rps)
        log_s = log_transform_stats(rps)
        mad_rps = mad(rps)
        comparison[name] = {
            "current": cur,
            "log1p": log_s,
            "MAD": mad_rps,
            "n_samples": len(rps),
            "threshold_s": payload["threshold_s"],
        }
        bias_mean = cur["mean"] - true_mean_rps
        bias_median = cur["median"] - true_mean_rps
        print(f"--- {name} (threshold={payload['threshold_s']}, n={len(rps)}) ---")
        print(f"  Current: mean={cur['mean']:.2f}, median={cur['median']:.2f}, stdev={cur['stdev']:.2f}, min={cur['min']:.2f}, max={cur['max']:.2f}")
        print(f"  Bias(mean)={bias_mean:.2f}, Bias(median)={bias_median:.2f}")
        print(f"  log(1+rate): mean={log_s['log1p_mean']:.4f}, std={log_s['log1p_std']:.4f}")
        print(f"  MAD={mad_rps:.2f}")
        print()

    # Before/after: use threshold_1e4 (buggy) vs threshold_1s (stable) so "after" is interpretable
    before = comparison["threshold_1e4"]
    after = comparison["threshold_1s"]
    table = {
        "before": {
            "method": "current (threshold 1e-4)",
            "current_stats": before["current"],
            "log1p": before["log1p"],
            "MAD": before["MAD"],
            "n_samples": before["n_samples"],
        },
        "after": {
            "method": "higher threshold (1s) + report log(1+rate) mean/std + MAD",
            "current_stats": after["current"],
            "log1p": after["log1p"],
            "MAD": after["MAD"],
            "n_samples": after["n_samples"],
        },
        "ground_truth_mean_rps": true_mean_rps,
    }
    out_path = base / "comparison_output.json"
    with open(out_path, "w") as f:
        json.dump(table, f, indent=2)
    print(f"Wrote comparison table to {out_path}")

    # Standalone before/after example for #602 (copy to before_after_example.json)
    example = {
        "description": "GuideLLM #602 before/after: same synthetic bursty run, different reporting",
        "before": {
            "label": "Current (merge threshold 1e-4)",
            "summary": "mean/median/stdev and percentiles on raw instantaneous rate",
            "stats": before["current"],
            "note": "Bursty completions → tiny durations → inflated rate; stdev and percentiles uninformative.",
        },
        "after": {
            "label": "Proposed (stable threshold + log1p + MAD)",
            "summary": "Either raise threshold for rate sampling and/or report log(1+rate) mean/std and MAD",
            "stats": {
                "current_mean_median_stdev": after["current"],
                "log1p_mean": after["log1p"]["log1p_mean"],
                "log1p_std": after["log1p"]["log1p_std"],
                "MAD": after["MAD"],
            },
            "note": "Stable mean ~ true RPS; MAD and log1p_std describe variability robustly.",
        },
        "ground_truth_mean_rps": true_mean_rps,
    }
    example_path = base / "before_after_example.json"
    with open(example_path, "w") as f:
        json.dump(example, f, indent=2)
    print(f"Wrote before/after example to {example_path}")


if __name__ == "__main__":
    main()
