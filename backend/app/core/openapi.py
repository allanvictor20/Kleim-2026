"""OpenAPI document shaping.

docs/api/openapi.yaml is exported from this function (``python -m app.scripts.export_openapi``) and a
test fails when the committed contract and the code disagree. Error responses use the SDD §15.1
shape instead of FastAPI's default validation body.
"""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI
from fastapi.openapi.utils import get_openapi

DESCRIPTION = """Kleim fashion delivery and discovery platform (SDD v1.1 §15).

* All money values are integer UGX. All timestamps are ISO 8601 UTC.
* Errors always use `{"error": {"code", "message", "details", "request_id"}}`; clients branch on `code`
  (API Specification §5).
* Lists use cursor pagination: pass `next_cursor` back as `cursor`; 20 items per page.
* `POST /orders` and `POST /orders/{order_id}/pay` require an `Idempotency-Key` header (NFR-11).
* Real-time: `GET /orders/{order_id}/events` (Server-Sent Events) and `WS /rider/ws` (riders).
"""

ERROR_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["error"],
    "properties": {
        "error": {
            "type": "object",
            "required": ["code", "message", "request_id"],
            "properties": {
                "code": {"type": "string", "example": "OUT_OF_STOCK"},
                "message": {"type": "string", "example": "Selected size is no longer available"},
                "details": {"type": "object", "additionalProperties": True},
                "request_id": {"type": "string", "example": "req_8f2c1d"},
            },
        }
    },
}

PREFIX = "/api/v1"

_ERROR_REF = {"content": {"application/json": {"schema": {"$ref": "#/components/schemas/Error"}}}}


def build_openapi(app: FastAPI) -> dict[str, Any]:
    if app.openapi_schema:
        return app.openapi_schema
    spec = get_openapi(
        title=app.title,
        version=app.version,
        description=DESCRIPTION,
        routes=app.routes,
        servers=[
            {"url": "http://localhost:8000/api/v1", "description": "Local development"},
            {"url": "https://staging.example.com/api/v1", "description": "Staging (replace with real host)"},
        ],
    )
    # Paths are relative to the /api/v1 server URL, as in the original contract.
    spec["paths"] = {
        path.removeprefix(PREFIX): item
        for path, item in spec.get("paths", {}).items()
        if path.startswith(PREFIX)
    }
    schemas = spec.setdefault("components", {}).setdefault("schemas", {})
    schemas.pop("HTTPValidationError", None)
    schemas.pop("ValidationError", None)
    schemas["Error"] = ERROR_SCHEMA
    for path, item in spec.get("paths", {}).items():
        for method, op in item.items():
            if not isinstance(op, dict) or "responses" not in op:
                continue
            responses = op["responses"]
            if "422" in responses:
                responses["422"] = {
                    "description": "VALIDATION_ERROR or a business rule (see code)",
                    **_ERROR_REF,
                }
            responses.setdefault("4XX", {"description": "Error (SDD §15.1 shape)", **_ERROR_REF})
            if method == "post" and path in ("/orders", "/orders/{order_id}/pay"):
                op.setdefault("parameters", []).append(
                    {
                        "name": "Idempotency-Key",
                        "in": "header",
                        "required": True,
                        "schema": {"type": "string", "format": "uuid"},
                        "description": "Same key within 24 h returns the original response",
                    }
                )
    app.openapi_schema = spec
    return spec
