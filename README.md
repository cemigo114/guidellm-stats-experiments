# GuideLLM issue #602 — Throughput statistics simulation

Artifacts for validating adaptive threshold and log/MAD improvements (GitHub [vllm-project/guidellm#602](https://github.com/vllm-project/guidellm/issues/602)).

- `simulate_dgp.py` — Data-generating process: bursty completion timestamps + token counts; produces rate samples at threshold 1e-4 and adaptive (e.g. 10% ITL).
- `compare_estimators.py` — Compares current min/max/stdev/percentiles vs log(1+rate) mean/std vs MAD on simulated data.
- `before_after_example.json` — Example before (current) vs after (adaptive + log + MAD) for one run.
- Design snippet for #602: `docs/guidellm_602_design_snippet.md`.

**Run from this repo root:**

```bash
python3 simulate_dgp.py
python3 compare_estimators.py
```
