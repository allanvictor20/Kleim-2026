"""Write docs/api/openapi.yaml from the application (run after changing routes or schemas).

python -m app.scripts.export_openapi          # write the file
python -m app.scripts.export_openapi --check  # exit 1 if the committed file is out of date
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import yaml

from app.main import app

TARGET = Path(__file__).resolve().parents[3] / "docs" / "api" / "openapi.yaml"
HEADER = (
    "# Kleim API contract (OpenAPI 3.1). Generated from the FastAPI app:\n"
    "#   docker compose exec api python -m app.scripts.export_openapi\n"
    "# Do not edit by hand; change the route or Pydantic schema, export, and open a contract PR (gate G1).\n"
)


def render() -> str:
    body = yaml.safe_dump(app.openapi(), sort_keys=False, allow_unicode=True, width=110)
    return HEADER + body


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    text = render()
    if args.check:
        current = TARGET.read_text(encoding="utf-8") if TARGET.exists() else ""
        if current != text:
            print(
                "docs/api/openapi.yaml is out of date; run python -m app.scripts.export_openapi",
                file=sys.stderr,
            )
            return 1
        return 0
    TARGET.write_text(text, encoding="utf-8", newline="\n")
    print(f"Wrote {TARGET}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
