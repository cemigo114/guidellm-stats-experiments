# GuideLLM issue #602 — Throughput statistics simulation

Artifacts for [vllm-project/guidellm#602](https://github.com/vllm-project/guidellm/issues/602): *"Throughput statistics for min/max/stdev/percentiles do not give a good representation of the benchmark."*

**Context (from issue):** Poisson and concurrent runs are wave-like; reporter saw **std ~900** while **actual max RPS was around 50**. Root cause: very low merge threshold (1e-4) → tiny durations → inflated rate. RPS in the billions does not occur in the real world — the *measurement* is wrong.

**This simulation:**
- **True process:** Wave-like per-second rates (mean ~25, max ~50, std ~10). Completion timestamps are generated from this process with clustering within each second (concurrent-like). No artificial cap; the underlying RPS is realistic.
- **Bug:** With merge threshold 1e-4, the *same* timestamps yield inflated rate samples (duration ≈ 1e-4 → rate in millions/billions) → reported mean/std nonsensical (e.g. reported std ~1e9).
- **Sensible measurement:** With threshold 1 s, reported stats match the scale of the true process (mean and std in the tens).

- `simulate_dgp.py` — Wave-like DGP; rate samples at 1e-4, 1 s, 10 ms, 50 ms, 10% ITL.
- `compare_estimators.py` — Compares thresholds; prints three-way table and **Issue #602 bug summary** (reported std vs true process std).
- `three_way_comparison.json`, `before_after_example.json` — Outputs (generated; see .gitignore).
- Design snippet: `docs/guidellm_602_design_snippet.md`.

**Run from this repo root:**
```bash
python3 simulate_dgp.py
python3 compare_estimators.py
```
