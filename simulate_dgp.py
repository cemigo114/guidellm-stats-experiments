#!/usr/bin/env python3
"""
DGP for GuideLLM #602: realistic wave-like (concurrent/Poisson) throughput.

Issue: https://github.com/vllm-project/guidellm/issues/602
- "Poisson and concurrent are more wave-like patterns which is hard to
   represent with min/max/stdev/percentiles."
- Reporter: "std for the RPS metric reached ~900, even though the actual
   maximum RPS was around 50." Root cause: very low merge threshold (1e-4)
   → tiny durations → inflated rate. Real world: true RPS is bounded (max ~50).

This simulation:
1. Defines a realistic wave-like RPS curve (mean ~25, max ~50, no billions).
2. Generates completion timestamps from that process (bursty within seconds).
3. Measures with different merge thresholds: 1e-4 (buggy → reported std ~900,
   nonsensical) vs 1 s (sensible → reported stats match true process).
No artificial cap: the bug is that bad measurement produces wrong stats.
"""

import json
import random
from pathlib import Path

random.seed(42)

TRUE_MEAN_RPS = 25.0
DURATION_S = 10.0
TOKENS_PER_REQUEST = 256
ITL_S = 0.005


def wave_like_rates(duration_s: float, mean_rps: float, max_rps: float = 50.0) -> list[float]:
    """
    Per-second rates in a wave-like pattern (concurrent/Poisson style).
    Realistic: values in [~10, max_rps], mean ~ mean_rps. Matches issue:
    "actual maximum RPS was around 50", wave-like patterns hard to represent.
    """
    n_secs = int(duration_s)
    # Explicit wave: lulls (10–20) and bursts (40–50) so true std ~10–15, max ~50
    raw = [
        12, 18, 45, 50, 38, 22, 15, 42, 48, 30,
    ][:n_secs]
    if len(raw) < n_secs:
        raw = (raw * ((n_secs // len(raw)) + 1))[:n_secs]
    # Scale to match mean_rps, keep in [8, max_rps]
    current_mean = sum(raw) / len(raw)
    rates = [max(8.0, min(max_rps, r * mean_rps / current_mean)) for r in raw]
    return rates


def _poisson(lam: float) -> int:
    """Draw from Poisson(lam) using standard library (no numpy)."""
    if lam <= 0:
        return 0
    n = 0
    t = 0.0
    while t < 1.0:
        t += random.expovariate(lam)
        n += 1
    return max(0, n - 1)


def timestamps_from_rates(
    rates_per_second: list[float],
    duration_s: float,
    cluster_within_second: bool = True,
) -> list[float]:
    """
    Generate completion timestamps from per-second rates (wave-like).
    cluster_within_second: place completions in clusters within each second
    (mimics "many requests finish almost simultaneously" in concurrent mode).
    """
    times = []
    for i, r in enumerate(rates_per_second):
        n = _poisson(r)
        if n <= 0:
            continue
        base = float(i)
        if cluster_within_second:
            # Cluster: many finish close together (e.g. Beta(0.3, 0.3) → U-shaped)
            u = [random.betavariate(0.4, 0.4) for _ in range(n)]
        else:
            u = [random.random() for _ in range(n)]
        for uu in u:
            t = base + uu
            if t < duration_s:
                times.append(t)
    times.sort()
    return times


def rate_from_timings(
    timestamps: list[float],
    threshold_s: float,
    tokens_per_request: int = TOKENS_PER_REQUEST,
) -> tuple[list[float], list[float]]:
    """
    GuideLLM-style: merge events within threshold_s, rate = count/duration.
    No cap — we want to show the bug (1e-4 → inflated rate → reported std ~900).
    """
    if not timestamps:
        return [], []

    rps_list = []
    tps_list = []
    i = 0
    while i < len(timestamps):
        t_start = timestamps[i]
        count = 0
        j = i
        while j < len(timestamps) and (timestamps[j] - t_start) <= threshold_s:
            count += 1
            j += 1
        duration = max(timestamps[j - 1] - t_start, 1e-10) if j > i else 1e-10
        rps = count / duration
        tps = (count * tokens_per_request) / duration
        rps_list.append(rps)
        tps_list.append(tps)
        i = j
    return rps_list, tps_list


def adaptive_threshold_itl(itl_s: float, fraction: float = 0.1) -> float:
    return itl_s * fraction


def main() -> None:
    out_dir = Path(__file__).resolve().parent
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Realistic wave-like rate curve (true process: max ~50, mean ~25)
    rates_per_second = wave_like_rates(DURATION_S, TRUE_MEAN_RPS, max_rps=50.0)
    true_mean = sum(rates_per_second) / len(rates_per_second)
    true_var = sum((r - true_mean) ** 2 for r in rates_per_second) / len(rates_per_second)
    true_std = true_var ** 0.5
    true_max = max(rates_per_second)

    # 2. Completion timestamps from that process (clustered within second = concurrent-like)
    times = timestamps_from_rates(rates_per_second, DURATION_S, cluster_within_second=True)
    empirical_rps = len(times) / DURATION_S

    print(f"Wave-like DGP: {len(rates_per_second)} s, rates in [{min(rates_per_second):.1f}, {true_max:.1f}]")
    print(f"True (1 s reference): mean={true_mean:.2f}, std={true_std:.2f}, max={true_max:.2f}")
    print(f"Generated {len(times)} completion timestamps (empirical mean RPS = {empirical_rps:.2f})")

    thresh_1e4 = 1e-4
    thresh_1s = 1.0
    thresh_10ms = 0.01
    thresh_50ms = 0.05
    thresh_adaptive = adaptive_threshold_itl(ITL_S, 0.1)

    results = {}
    for name, thresh in [
        ("threshold_1e4", thresh_1e4),
        ("threshold_1s", thresh_1s),
        ("threshold_10ms", thresh_10ms),
        ("threshold_50ms", thresh_50ms),
        ("threshold_adaptive_10pct_itl", thresh_adaptive),
    ]:
        rps, tps = rate_from_timings(times, thresh)
        results[name] = {
            "threshold_s": thresh,
            "n_samples": len(rps),
            "rps": rps,
            "tps": tps,
            "true_mean_rps": true_mean,
            "duration_s": DURATION_S,
            "itl_s": ITL_S,
        }
        print(f"  {name}: {len(rps)} rate samples, threshold={thresh}")

    out_path = out_dir / "simulated_rates.json"
    with open(out_path, "w") as f:
        json.dump(results, f, indent=2)
    print(f"Wrote {out_path}")

    # Ground truth = stats from the true process (1 s rate curve), not from raw counts
    gt = {
        "true_mean_rps": true_mean,
        "true_std_rps": true_std,
        "true_max_rps": true_max,
        "rates_per_second": rates_per_second,
        "n_completions": len(times),
        "duration_s": DURATION_S,
        "empirical_mean_rps": len(times) / DURATION_S,
    }
    with open(out_dir / "ground_truth.json", "w") as f:
        json.dump(gt, f, indent=2)


if __name__ == "__main__":
    main()
