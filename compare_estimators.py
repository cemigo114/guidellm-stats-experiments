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
    true_std_rps = gt.get("true_std_rps")
    true_max_rps = gt.get("true_max_rps")
    print("=" * 60)
    print("GuideLLM #602 — Wave-like (concurrent/Poisson) simulation")
    print("=" * 60)
    print(f"True process (1 s reference): mean = {true_mean_rps:.2f}", end="")
    if true_std_rps is not None:
        print(f", std = {true_std_rps:.2f}", end="")
    if true_max_rps is not None:
        print(f", max = {true_max_rps:.2f}", end="")
    print()
    print(f"n_completions = {gt['n_completions']}, duration_s = {gt['duration_s']}, empirical mean RPS = {gt['empirical_mean_rps']:.2f}")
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

    # Three-way comparison: baseline (nothing) vs 10% ITL vs fixed 10–50 ms
    baseline = comparison["threshold_1e4"]
    itl_10pct = comparison["threshold_adaptive_10pct_itl"]
    fixed_10ms = comparison["threshold_10ms"]
    fixed_50ms = comparison["threshold_50ms"]

    print("=" * 60)
    print("Three-way: baseline vs 10% ITL vs fixed 10–50 ms")
    print("=" * 60)
    print(f"Ground truth mean RPS = {true_mean_rps}")
    print()
    print(f"{'Approach':<35} {'mean RPS':>12} {'bias':>10} {'MAD':>8} {'n_samples':>10}")
    print("-" * 80)

    def row(label: str, c: dict) -> None:
        mean_rps = c["current"]["mean"]
        bias = mean_rps - true_mean_rps
        mad_val = c["MAD"]
        n = c["n_samples"]
        print(f"{label:<35} {mean_rps:>12.2f} {bias:>10.2f} {mad_val:>8.2f} {n:>10}")

    row("Baseline (1e-4, original)", baseline)
    row("10% ITL (adaptive)", itl_10pct)
    row("Fixed 10 ms", fixed_10ms)
    row("Fixed 50 ms", fixed_50ms)
    print()

    three_way = {
        "ground_truth_mean_rps": true_mean_rps,
        "baseline_1e4": {
            "label": "Baseline (original, threshold 1e-4)",
            "mean_rps": baseline["current"]["mean"],
            "bias": baseline["current"]["mean"] - true_mean_rps,
            "MAD": baseline["MAD"],
            "n_samples": baseline["n_samples"],
        },
        "adaptive_10pct_itl": {
            "label": "10% ITL",
            "mean_rps": itl_10pct["current"]["mean"],
            "bias": itl_10pct["current"]["mean"] - true_mean_rps,
            "MAD": itl_10pct["MAD"],
            "n_samples": itl_10pct["n_samples"],
        },
        "fixed_10ms": {
            "label": "Fixed 10 ms",
            "mean_rps": fixed_10ms["current"]["mean"],
            "bias": fixed_10ms["current"]["mean"] - true_mean_rps,
            "MAD": fixed_10ms["MAD"],
            "n_samples": fixed_10ms["n_samples"],
        },
        "fixed_50ms": {
            "label": "Fixed 50 ms",
            "mean_rps": fixed_50ms["current"]["mean"],
            "bias": fixed_50ms["current"]["mean"] - true_mean_rps,
            "MAD": fixed_50ms["MAD"],
            "n_samples": fixed_50ms["n_samples"],
        },
    }
    three_way_path = base / "three_way_comparison.json"
    with open(three_way_path, "w") as f:
        json.dump(three_way, f, indent=2)
    print(f"Wrote three-way comparison to {three_way_path}")

    # Issue #602 bug summary: bad measurement vs true process
    if true_std_rps is not None:
        baseline_stdev = baseline["current"]["stdev"]
        print()
        print("Issue #602: Low merge threshold (1e-4) → tiny durations → inflated rate.")
        print(f"  Reported std with 1e-4 = {baseline_stdev:.2e}  vs  true process std = {true_std_rps:.2f}  (actual max ~50).")
        print("  Sensible threshold (e.g. 1 s) recovers realistic stats; min/max/stdev/percentiles are poor for wave-like patterns.")


if __name__ == "__main__":
    main()
