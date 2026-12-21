from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_monorepo_paths_exist() -> None:
    expected = [
        "apps/api/src/prism_api/main.py",
        "apps/workers/src/prism_workers/ping.py",
        "apps/web/package.json",
        "docker/odoo/docker-compose.yml",
        "experiments/run_phase1a_extraction.py",
        "benchmarks/generate_samples.py",
    ]
    for rel in expected:
        assert (ROOT / rel).is_file(), rel