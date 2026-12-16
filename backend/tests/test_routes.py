from datetime import date

from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from app.main import app
from app.routes import (
    OUTCOME_CATEGORIES,
    filter_movements_by_date,
    generate_mock_movements,
    router,
)


client = TestClient(app)

LIST_ITEM_FIELDS = {"create_date", "amount", "operation_type"}
LISTING_ROUTES = ["/api/metrics", "/api/metrics/b2b", "/api/metrics/b2c"]


def expected_list_items(predicate):
    """Public projection of the internal movements matching ``predicate``.

    Listings no longer echo ``category`` or ``business_type``, so filters are
    verified against the internal data instead of against the response body.
    """
    return [
        {
            "create_date": movement.create_date.isoformat(),
            "amount": movement.amount,
            "operation_type": movement.operation_type,
        }
        for movement in generate_mock_movements(seed=42)
        if predicate(movement)
    ]


def test_generate_mock_movements_returns_full_year_sorted_data():
    movements = generate_mock_movements(seed=42)

    assert len(movements) == 360
    assert movements == sorted(movements, key=lambda item: item.create_date)


def test_filter_movements_by_date_includes_range_edges():
    movements = generate_mock_movements(seed=42)
    target_date = movements[0].create_date

    filtered = filter_movements_by_date(movements, target_date, target_date)

    assert filtered
    assert all(movement.create_date == target_date for movement in filtered)


def test_health_endpoint_returns_ok():
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_metrics_endpoint_respects_date_filters():
    base_response = client.get("/api/metrics")
    assert base_response.status_code == 200
    first_date = base_response.json()[0]["create_date"]

    response = client.get(
        "/api/metrics",
        params={"start_date": first_date, "end_date": first_date},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload
    assert all(item["create_date"] == first_date for item in payload)


def test_b2b_endpoint_only_returns_b2b_records():
    response = client.get("/api/metrics/b2b")

    assert response.status_code == 200
    payload = response.json()
    assert payload
    assert payload == expected_list_items(lambda m: m.business_type == "B2B")
    assert payload == sorted(payload, key=lambda item: item["create_date"])


def test_b2c_endpoint_only_returns_b2c_records():
    response = client.get("/api/metrics/b2c")

    assert response.status_code == 200
    payload = response.json()
    assert payload
    assert payload == expected_list_items(lambda m: m.business_type == "B2C")
    assert payload == sorted(payload, key=lambda item: item["create_date"])


def test_metrics_endpoint_filters_by_category():
    response = client.get("/api/metrics", params={"category": "sales"})

    assert response.status_code == 200
    payload = response.json()
    assert payload
    assert payload == expected_list_items(lambda m: m.category == "sales")


def test_metrics_endpoint_filters_by_operation_type():
    response = client.get("/api/metrics", params={"operation_type": "income"})

    assert response.status_code == 200
    payload = response.json()
    assert payload
    assert all(item["operation_type"] == "income" for item in payload)


def test_b2b_endpoint_combines_new_filters():
    response = client.get(
        "/api/metrics/b2b",
        params={"operation_type": "outcome", "category": "suppliers"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload
    assert all(item["operation_type"] == "outcome" for item in payload)
    assert payload == expected_list_items(
        lambda m: m.business_type == "B2B"
        and m.operation_type == "outcome"
        and m.category == "suppliers"
    )


def test_metrics_facets_returns_filter_options_and_date_range():
    response = client.get("/api/metrics/facets")

    assert response.status_code == 200
    payload = response.json()
    assert sorted(payload["operation_types"]) == ["income", "outcome"]
    assert payload["business_types"] == ["B2B", "B2C"]
    assert payload["categories"] == [
        "administrative",
        "operational",
        "others",
        "sales",
        "suppliers",
    ]
    assert payload["min_date"] <= payload["max_date"]


def test_metrics_summary_by_month_returns_balances():
    response = client.get("/api/metrics/summary", params={"group_by": "month"})

    assert response.status_code == 200
    payload = response.json()
    assert payload
    first = payload[0]
    assert set(first.keys()) == {"period", "income", "outcome", "net"}
    assert all(item["income"] >= 0 for item in payload)
    assert all(item["outcome"] >= 0 for item in payload)


def test_metrics_summary_by_week_honors_business_type_filter():
    response = client.get(
        "/api/metrics/summary",
        params={"group_by": "week", "business_type": "B2C"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload


def test_top_categories_returns_limited_sorted_categories():
    response = client.get(
        "/api/metrics/categories/top",
        params={"operation_type": "outcome", "limit": 3},
    )

    assert response.status_code == 200
    payload = response.json()
    assert len(payload) == 3
    assert payload[0]["total_amount"] >= payload[1]["total_amount"]
    assert all(set(item.keys()) == {"category", "total_amount"} for item in payload)
    assert all(item["category"] in OUTCOME_CATEGORIES for item in payload)


def test_metrics_comparison_returns_delta_fields():
    response = client.get(
        "/api/metrics/comparison",
        params={"start_date": "2025-03-01", "end_date": "2025-03-31"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert set(payload.keys()) == {
        "current_period",
        "previous_period",
        "delta_abs",
        "delta_pct",
    }


def test_metrics_alerts_returns_anomaly_candidates():
    response = client.get(
        "/api/metrics/alerts",
        params={"threshold": 0.2, "group_by": "month"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert isinstance(payload, list)
    if payload:
        first = payload[0]
        assert set(first.keys()) == {
            "period",
            "outcome_total",
            "baseline_average",
            "increase_ratio",
        }


def test_every_route_declares_an_explicit_response_model():
    api_routes = [route for route in router.routes if isinstance(route, APIRoute)]

    assert len(api_routes) == 9
    missing = [route.path for route in api_routes if route.response_model is None]
    assert missing == []


def test_every_documented_response_points_to_a_named_schema():
    for path, operations in app.openapi()["paths"].items():
        for method, operation in operations.items():
            schema = operation["responses"]["200"]["content"]["application/json"][
                "schema"
            ]
            target = schema["items"] if schema.get("type") == "array" else schema

            assert "$ref" in target, f"{method.upper()} {path} returns an untyped body"


def test_internal_movement_model_is_not_part_of_the_public_contract():
    public_schemas = app.openapi()["components"]["schemas"]

    assert "FinancialMovement" not in public_schemas
    assert set(public_schemas["MovementListItem"]["properties"]) == LIST_ITEM_FIELDS


def test_listing_endpoints_return_only_the_list_item_fields():
    for path in LISTING_ROUTES:
        response = client.get(path)

        assert response.status_code == 200
        payload = response.json()
        assert payload
        assert all(set(item.keys()) == LIST_ITEM_FIELDS for item in payload), path
