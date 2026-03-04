# GuideLLM #602 — Design snippet for throughput statistics

**Issue:** [Throughput statistics for min/max/stdev/percentiles do not give a good representation of the benchmark](https://github.com/vllm-project/guidellm/issues/602)

**Context:** In concurrent/Poisson mode, a very low merge threshold (e.g. 1e-4) yields tiny durations and inflated instantaneous rates. Throughput is a **multimodal, heavy-tailed** distribution; traditional min/max/stdev/percentiles are a poor summary. (See maintainer and #forum-psap discussion.)

---

## Recommended changes

### 1. Variance-stabilizing transform

- Compute summary statistics on **log(1 + rate)** (raw rate samples), then report **mean** and **std** in log-space (or back-transform if desired).
- Use **weights** by duration if samples are not i.i.d. (e.g. longer windows → more stable rate).
- **Rationale:** Rates from bursty processes are heavy-tailed; log(1+rate) stabilizes variance and makes mean/std interpretable.

### 2. Robust spread: MAD

- Report **MAD** = median(|x_i − median(x)|) in addition to (or instead of) stdev for throughput variability.
- **Rationale:** MAD is less sensitive to threshold choice and outliers than stdev; useful when threshold is tuned (e.g. variable = 10% ITL).

### 3. Adaptive threshold

- Prefer a **data-driven or timescale-based** merge threshold over fixed 1e-4 (noisy) or fixed 1s (over-smooth).
- **Candidate rule:** Variable threshold = fraction of ITL (e.g. 10% of inter-token latency) so the sampling timescale matches request dynamics. Validate with simulated bursty data and before/after views.
- **Rationale:** Fixed 1s hides within-second instability; 1e-4 inflates rate. A threshold tied to ITL (or request duration) balances resolution and stability.

### 4. Profile-specific reporting

- **Constant RPS:** Current approach (min/max/stdev/percentiles) is acceptable; homogeneous workload.
- **Concurrent / Poisson:** Use **log(1+rate)** summary and **MAD**; consider adaptive threshold and/or different aggregation so reported stats are stable and interpretable.

---

## Before/after (simulated example)

See `before_after_example.json` and `compare_estimators.py` output:

- **Before (threshold 1e-4):** Mean/median RPS in the billions; stdev 0 or huge; percentiles uninformative.
- **After (stable threshold + log1p + MAD):** Mean RPS ~ true rate; log1p_mean / log1p_std and MAD describe level and variability; comparable across runs.

---

## Artifacts in this repo

- `simulate_dgp.py` — DGP for bursty completion timestamps; rate samples at 1e-4, 1s, 10 ms, and adaptive (10% ITL).
- `compare_estimators.py` — Compares current stats vs log(1+rate) mean/std vs MAD; writes `comparison_output.json` and `before_after_example.json`.
- Run from repo root: `python3 simulate_dgp.py` then `python3 compare_estimators.py`.

This snippet can be pasted into a GitHub comment on #602 or used as a design doc for implementation.
