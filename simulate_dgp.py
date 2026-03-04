#!/usr/bin/env python3
"""
DGP for GuideLLM #602: bursty completion timestamps + token counts.
Produces rate samples with merge threshold 1e-4 (current/buggy) and
adaptive threshold (e.g. fraction of ITL) for before/after comparison.

Mimics concurrent/Poisson-like behavior: many completions in short windows
→ very small durations → inflated instantaneous rates (as in the issue).
"""

import json
import math
import random
from pathlib import Path

# Fixed seed for reproducibility
random.seed(42)

# True mean rate (requests per second) we want to recover
TRUE_MEAN_RPS = 25.0
# Simulated "run" duration in seconds
DURATION_S = 10.0
# Typical tokens per request (for token-rate calculation)
TOKENS_PER_REQUEST = 256
# Simulated ITL (inter-token latency) in seconds - for adaptive threshold
ITL_S = 0.005  # 5 ms


def bursty_completion_times(
    duration_s: float,
    mean_rps: float,
    burstiness: float = 0.3,
) -> list[float]:
    """
    Generate completion timestamps with bursty behavior.
    burstiness in (0,1): higher = more clustering (concurrent-like).
    """
    n_expected = int(duration_s * mean_rps)
    times = []
    t = 0.0
    while t < duration_s:
        # Inter-arrival: mix of short (burst) and longer gaps
        if random.random() < burstiness:
            gap = random.expovariate(mean_rps * 5)  # burst: high rate
        else:
            gap = random.expovariate(mean_rps * 0.5)  # calm: lower rate
        gap = max(gap, 1e-6)  # avoid zero
        t += gap
        if t < duration_s:
            times.append(t)
    return times


def rate_from_timings(
    timestamps: list[float],
    threshold_s: float,
    tokens_per_request: int = TOKENS_PER_REQUEST,
) -> tuple[list[float], list[float]]:
    """
    Compute instantaneous rate (count/duration) in sliding windows.
    Merges events within threshold_s (GuideLLM-style merge).
    Returns (rps_samples, tokens_per_sec_samples).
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
    """Adaptive threshold as fraction of ITL (e.g. 10%)."""
    return itl_s * fraction


def main() -> None:
    out_dir = Path(__file__).resolve().parent
    out_dir.mkdir(parents=True, exist_ok=True)

    # Generate bursty completion times
    times = bursty_completion_times(DURATION_S, TRUE_MEAN_RPS, burstiness=0.4)
    print(f"Generated {len(times)} completion timestamps over {DURATION_S}s (true mean RPS ≈ {TRUE_MEAN_RPS})")

    # Thresholds
    thresh_low = 1e-4  # current (buggy) - tiny duration → inflated rate
    thresh_1s = 1.0    # over-smooth (reporter's workaround)
    thresh_10ms = 0.01
    thresh_adaptive = adaptive_threshold_itl(ITL_S, 0.1)  # 10% of ITL

    results = {}
    for name, thresh in [
        ("threshold_1e4", thresh_low),
        ("threshold_1s", thresh_1s),
        ("threshold_10ms", thresh_10ms),
        ("threshold_adaptive_10pct_itl", thresh_adaptive),
    ]:
        rps, tps = rate_from_timings(times, thresh)
        results[name] = {
            "threshold_s": thresh,
            "n_samples": len(rps),
            "rps": rps,
            "tps": tps,
            "true_mean_rps": TRUE_MEAN_RPS,
            "duration_s": DURATION_S,
            "itl_s": ITL_S,
        }
        print(f"  {name}: {len(rps)} rate samples, threshold={thresh}")

    # Save for compare_estimators.py
    out_path = out_dir / "simulated_rates.json"
    with open(out_path, "w") as f:
        json.dump(results, f, indent=2)
    print(f"Wrote {out_path}")

    # Also write a minimal "ground truth" for bias check
    gt = {
        "true_mean_rps": TRUE_MEAN_RPS,
        "n_completions": len(times),
        "duration_s": DURATION_S,
        "empirical_mean_rps": len(times) / DURATION_S,
    }
    with open(out_dir / "ground_truth.json", "w") as f:
        json.dump(gt, f, indent=2)


if __name__ == "__main__":
    main()
