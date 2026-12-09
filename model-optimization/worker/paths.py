"""Separate tracked tooling from ignored Worker experiment inputs/outputs."""
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
EXPERIMENT_ROOT = REPO_ROOT / 'model-sources' / 'worker' / 'normal-bake-experiment'
