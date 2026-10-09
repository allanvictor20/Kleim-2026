"""Modules talk through services and events, never through each other's repositories (SDD §10).

Reading another module's models is allowed only for the documented read-only join queries
(search, recommendations, admin reports; ADR-014).
"""

import ast
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "app"
MODULES = {p.name for p in APP.iterdir() if (p / "__init__.py").exists()} - {
    "core",
    "integrations",
    "workers",
    "scripts",
}
MODEL_READERS = {"search", "recommendations", "admin", "ledger"}


def _imports(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            names.append(node.module)
            names.extend(f"{node.module}.{a.name}" for a in node.names)
        elif isinstance(node, ast.Import):
            names.extend(a.name for a in node.names)
    return names


def test_no_cross_module_repository_or_model_imports() -> None:
    violations = []
    for module in MODULES:
        for path in (APP / module).rglob("*.py"):
            if "tests" in path.parts:
                continue
            for name in _imports(path):
                parts = name.split(".")
                if len(parts) < 3 or parts[0] != "app" or parts[1] == module or parts[1] not in MODULES:
                    continue
                if parts[2] == "repository":
                    violations.append(f"{path.relative_to(APP)} imports {name}")
                if parts[2] == "models" and module not in MODEL_READERS:
                    violations.append(f"{path.relative_to(APP)} imports {name}")
    assert not violations, "\n".join(sorted(set(violations)))


def test_routers_hold_no_sql() -> None:
    """Business logic and queries stay out of routers (NFR-09)."""
    offenders = []
    for path in APP.glob("*/router.py"):
        text = path.read_text(encoding="utf-8")
        if "select(" in text or "session.execute" in text or "session.add" in text:
            offenders.append(str(path.relative_to(APP)))
    assert not offenders, offenders
