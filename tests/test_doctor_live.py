"""Live doctor run against this machine's OmniRoute and Ollama."""

import pytest

from hirelight.doctor import run_checks


@pytest.mark.live
def test_doctor_reaches_omniroute_and_ollama() -> None:
    results = {result.name: result for result in run_checks()}

    assert results["OmniRoute"].status == "ok", results["OmniRoute"]
    assert results["Ollama"].status == "ok", results["Ollama"]
