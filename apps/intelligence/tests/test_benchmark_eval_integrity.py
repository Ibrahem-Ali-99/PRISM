from pathlib import Path


def test_no_ground_truth_disambiguation_in_benchmark_scripts():
    paths = [
        Path("experiments/benchmark_eval.py"),
        Path("experiments/run_phase5c_readiness_evaluation.py"),
        Path("experiments/run_phase5b_calibration_metrics.py"),
    ]
    root = Path(__file__).resolve().parents[3]
    banned = ("benchmark_family_disambiguation", "_supplier_id_for_entry", "ground_truth_catalog_id")
    for rel in paths:
        text = (root / rel).read_text(encoding="utf-8")
        for token in banned:
            assert token not in text, f"{rel} must not contain oracle helper {token}"