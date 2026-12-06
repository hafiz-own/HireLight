"""The committed JSON Schemas match the models (rerun the export after changing a contract)."""

from hirelight.contracts.export import SCHEMA_DIR, schema_files


def test_committed_schemas_match_models() -> None:
    expected = schema_files()
    committed = {path.name: path.read_text() for path in SCHEMA_DIR.glob("*.schema.json")}

    assert committed.keys() == expected.keys()
    for name, text in expected.items():
        assert committed[name] == text, f"{name} is stale: run python -m hirelight.contracts.export"
