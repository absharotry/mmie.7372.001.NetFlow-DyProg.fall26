"""Shared fixtures: a hand-made instance (always available) and the 344 core jobs (skipped if not downloaded)."""
from pathlib import Path

import pytest

from hmlv.data import core_paths
from hmlv.generator import build_instance, set_due_dates

TINY = Path(__file__).resolve().parent / "data" / "tiny.txt"


def jobs_of(paths, par=None):
    jobs = []
    for p in paths:
        _, js, _ = build_instance(p, par)
        set_due_dates(js)
        jobs += js
    return jobs


@pytest.fixture(scope="session")
def tiny_jobs():
    return jobs_of([TINY])


@pytest.fixture(scope="session")
def core_jobs():
    try:
        paths = core_paths()
    except FileNotFoundError:
        pytest.skip("core instances not downloaded; run scripts/fetch_data.py")
    return jobs_of(paths)
