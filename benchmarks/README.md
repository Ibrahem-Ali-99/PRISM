# Benchmarks

Synthetic documents for Phase 1A extraction experiments live under `benchmarks/samples/`.

Regenerate samples:

```powershell
python benchmarks/generate_samples.py
```

Evaluation metrics are emitted by `experiments/run_phase1a_extraction.py` into `experiments/output/extraction_results.json`.