"""Public API contracts.

Every route declares one of these schemas as its ``response_model``. They are
the only shapes that leave the API: internal models such as
``app.routes.FinancialMovement`` are never returned directly, so a change to
the internal model cannot silently change what clients receive.

Each field listed here is intentional. See ``docs/serialization-audit.md`` for
the reasoning behind every schema.
"""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict

OperationType = Literal["income", "outcome"]
Category = Literal["suppliers", "sales",
                   "operational", "administrative", "others"]
BusinessType = Literal["B2B", "B2C"]
GroupBy = Literal["day", "week", "month"]


class HealthResponse(BaseModel):
    """Liveness probe result."""

    status: Literal["ok"]


class MovementListItem(BaseModel):
    """One row of a movement listing.

    Lightweight projection of the internal movement: only the fields the
    dashboard reads to build its KPIs and monthly series. ``category`` and
    ``business_type`` are left out on purpose: both remain reachable through
    the ``category`` filter and the ``/api/metrics/b2b`` and
    ``/api/metrics/b2c`` routes, where the value is already known to the caller.
    """

    model_config = ConfigDict(from_attributes=True)

    create_date: date
    amount: float
    operation_type: OperationType


class MetricsFacets(BaseModel):
    """Values available for each filter, plus the covered date range."""

    operation_types: list[OperationType]
    business_types: list[BusinessType]
    categories: list[Category]
    min_date: date
    max_date: date


class MetricsSummaryItem(BaseModel):
    """Income, outcome and net balance for one period."""

    period: str
    income: float
    outcome: float
    net: float


class TopCategoryItem(BaseModel):
    """Accumulated amount for one category.

    The operation type is not repeated on every item: it is the value the
    caller sent in the ``operation_type`` query parameter.
    """

    category: Category
    total_amount: float


class MetricsComparison(BaseModel):
    """Net balance of a period against the previous period of equal length."""

    current_period: float
    previous_period: float
    delta_abs: float
    delta_pct: float | None


class MetricsAlert(BaseModel):
    """A period whose outcome exceeds the historical average by the threshold."""

    period: str
    outcome_total: float
    baseline_average: float
    increase_ratio: float
