"""The committed API contract matches the code (gate G1), and errors use the SDD shape."""

import pytest

from app.main import app
from app.scripts.export_openapi import TARGET, render


@pytest.mark.skipif(not TARGET.exists(), reason="docs/ is not mounted")
def test_openapi_yaml_is_current() -> None:
    assert TARGET.read_text(encoding="utf-8") == render(), (
        "docs/api/openapi.yaml is out of date: run python -m app.scripts.export_openapi"
    )


def test_error_responses_use_standard_shape() -> None:
    spec = app.openapi()
    assert "HTTPValidationError" not in spec["components"]["schemas"]
    for path, item in spec["paths"].items():
        for op in item.values():
            if isinstance(op, dict) and "422" in op.get("responses", {}):
                ref = op["responses"]["422"]["content"]["application/json"]["schema"]["$ref"]
                assert ref.endswith("/Error"), path


def test_every_api_route_is_in_the_contract() -> None:
    documented = set(app.openapi()["paths"])
    for route in app.routes:
        path = getattr(route, "path", "")
        if path.startswith("/api/v1/") and getattr(route, "include_in_schema", True):
            assert path.removeprefix("/api/v1") in documented, path
