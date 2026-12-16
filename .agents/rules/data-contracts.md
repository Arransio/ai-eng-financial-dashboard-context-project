# Data contracts and mock data

Keep API and UI representations aligned before changing financial fields or categories.

- Mirror changes across the public Pydantic schemas in `backend/app/schemas.py` and TypeScript types in `frontend/src/lib/financial-types.ts`.
- Every route declares a `response_model` from `backend/app/schemas.py`; never return the internal `FinancialMovement` model from `backend/app/routes.py` directly.
- Keep the existing literal values aligned: operations (`income`, `outcome`), categories (`suppliers`, `sales`, `operational`, `administrative`, `others`) and business types (`B2B`, `B2C`).
- Preserve deterministic mock generation using seed `42` for routes that generate dashboard data; it is required for reproducible results and tests.
- Do not replace the mock provider with database assumptions or unrequested persistence.
- If an API shape changes, add or update the corresponding backend and frontend tests.

Evidence: `backend/app/schemas.py`, `backend/app/routes.py`, `docs/serialization-audit.md`, `frontend/src/lib/financial-types.ts`, `backend/tests/test_routes.py`, `frontend/src/lib/financial-utils.test.ts`.
