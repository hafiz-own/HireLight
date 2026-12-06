"""Export JSON Schemas for every contract: `uv run python -m hirelight.contracts.export`."""

import json
from pathlib import Path

from hirelight.contracts import CONTRACTS

SCHEMA_DIR = Path(__file__).parent / "schemas"


def schema_files() -> dict[str, str]:
    """Return each contract's schema file name mapped to its JSON text (stable key order)."""
    return {
        f"{name}.schema.json": json.dumps(model.model_json_schema(), indent=2, sort_keys=True)
        + "\n"
        for name, model in CONTRACTS.items()
    }


def write_schemas() -> list[Path]:
    """Write every schema into `SCHEMA_DIR` and return the paths written."""
    SCHEMA_DIR.mkdir(exist_ok=True)
    paths = []
    for file_name, text in schema_files().items():
        path = SCHEMA_DIR / file_name
        path.write_text(text)
        paths.append(path)
    return paths


if __name__ == "__main__":
    for path in write_schemas():
        print(f"wrote {path}")
