import sys
from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import pytest


@pytest.fixture(autouse=True)
def clean_cache():
    """Every test starts with an empty cache so they cannot affect each other."""
    from app.routes import invalidate_metrics_cache

    invalidate_metrics_cache()
    yield
    invalidate_metrics_cache()
