from datetime import date, timedelta

from fastapi.testclient import TestClient

import app.routes as routes
from app.cache import TTLCache
from app.main import app


client = TestClient(app)


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


def test_value_is_reused_until_the_ttl_runs_out():
    clock = FakeClock()
    cache = TTLCache(ttl_seconds=60, clock=clock)
    calls = []

    def compute():
        calls.append(1)
        return len(calls)

    assert cache.get_or_compute("k", compute) == (1, False)
    clock.now = 59
    assert cache.get_or_compute("k", compute) == (1, True)
    clock.now = 60
    assert cache.get_or_compute("k", compute) == (2, False)


def test_clear_forces_a_recompute():
    cache = TTLCache(ttl_seconds=60)
    cache.get_or_compute("k", lambda: "old")
    cache.clear()

    assert cache.get_or_compute("k", lambda: "new") == ("new", False)


def test_cache_never_grows_past_its_limit():
    cache = TTLCache(ttl_seconds=60, max_entries=3)
    for key in range(10):
        cache.get_or_compute(key, lambda: key)

    assert len(cache) == 3
    # The oldest entries were the ones dropped.
    assert cache.get_or_compute(9, lambda: "recomputed") == (9, True)
    assert cache.get_or_compute(0, lambda: "recomputed") == ("recomputed", False)


def test_second_identical_request_is_served_from_cache():
    first = client.get("/api/metrics")
    second = client.get("/api/metrics")

    assert first.headers["X-Cache"] == "MISS"
    assert second.headers["X-Cache"] == "HIT"
    assert second.json() == first.json()


def test_different_filters_do_not_share_a_cache_entry():
    everything = client.get("/api/metrics")
    only_income = client.get("/api/metrics", params={"operation_type": "income"})

    assert only_income.headers["X-Cache"] == "MISS"
    assert len(only_income.json()) < len(everything.json())
    assert all(item["operation_type"] == "income" for item in only_income.json())


def test_summary_is_cached_per_grouping():
    by_month = client.get("/api/metrics/summary", params={"group_by": "month"})
    by_week = client.get("/api/metrics/summary", params={"group_by": "week"})
    by_month_again = client.get("/api/metrics/summary", params={"group_by": "month"})

    assert by_month.headers["X-Cache"] == "MISS"
    assert by_week.headers["X-Cache"] == "MISS"
    assert by_month_again.headers["X-Cache"] == "HIT"
    assert by_month_again.json() == by_month.json()
    assert by_week.json() != by_month.json()


def test_dataset_is_generated_once_for_several_endpoints(monkeypatch):
    calls = []
    original = routes.generate_mock_movements

    def counting(seed=None):
        calls.append(seed)
        return original(seed=seed)

    monkeypatch.setattr(routes, "generate_mock_movements", counting)

    for path in ["/api/metrics", "/api/metrics/b2b", "/api/metrics/facets", "/api/metrics/alerts"]:
        assert client.get(path).status_code == 200

    assert calls == [42]


def test_invalidation_makes_the_next_request_read_fresh_data(monkeypatch):
    before = client.get("/api/metrics").json()
    assert len(before) == 360

    # The underlying data changes: from now on there are only ten movements.
    original = routes.generate_mock_movements
    monkeypatch.setattr(
        routes, "generate_mock_movements", lambda seed=None: original(seed=seed)[:10]
    )

    still_cached = client.get("/api/metrics")
    assert still_cached.headers["X-Cache"] == "HIT"
    assert len(still_cached.json()) == 360

    routes.invalidate_metrics_cache()

    fresh = client.get("/api/metrics")
    assert fresh.headers["X-Cache"] == "MISS"
    assert len(fresh.json()) == 10


def test_a_new_day_does_not_reuse_yesterdays_entries(monkeypatch):
    class Tomorrow(date):
        @classmethod
        def today(cls):
            return date.today() + timedelta(days=1)

    assert client.get("/api/metrics").headers["X-Cache"] == "MISS"
    assert client.get("/api/metrics").headers["X-Cache"] == "HIT"

    monkeypatch.setattr(routes, "date", Tomorrow)

    assert client.get("/api/metrics").headers["X-Cache"] == "MISS"
