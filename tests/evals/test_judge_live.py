"""Live check: `llm_judge` on the real `judge` model through OmniRoute."""

import pytest

from hirelight.evals import llm_judge


@pytest.mark.live
def test_judge_scores_with_real_model() -> None:
    judge = llm_judge("relevant", "The skills listed must suit a backend Python job.")
    result = judge({"job": "Backend Python developer"}, {"skills": "Python, FastAPI, SQL"})
    assert result["key"] == "relevant"
    assert 0 <= result["score"] <= 1
    assert result["comment"]
