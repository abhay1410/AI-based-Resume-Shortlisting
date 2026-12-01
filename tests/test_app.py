from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from resume_scorer import MatchedSkill, MatchResult


def test_app_ranks_groq_scores_and_shows_candidate_explanations(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    uploads = [
        SimpleNamespace(name="lower.txt", size=10, getvalue=lambda: b"General office support"),
        SimpleNamespace(name="higher.txt", size=10, getvalue=lambda: b"Owned nightly ETL"),
        SimpleNamespace(name="invalid.txt", size=0, getvalue=lambda: b""),
    ]
    assessments = [
        MatchResult(score=28, matched_skills=[], missing_skills=["Pipeline maintenance"],
                    explanation="The resume gives little evidence of pipeline work."),
        MatchResult(score=86, matched_skills=[MatchedSkill(skill="Pipeline maintenance", evidence="Owned nightly ETL")],
                    missing_skills=["SQL"], explanation="Nightly ETL ownership supports the pipeline duties."),
    ]
    with patch("streamlit.file_uploader", return_value=uploads), patch(
        "resume_scorer.score_resume_against_job", side_effect=assessments,
    ) as score:
        app = AppTest.from_file(Path(__file__).resolve().parents[1] / "main.py", default_timeout=15).run()
        app.text_area[0].set_value("Maintain data pipelines").run()
        app.button[0].click().run()
        assert score.call_count == 2

    assert not app.exception
    assert [field.label for field in app.text_input] == ["Additional required skills (optional)"]
    assert list(app.dataframe[0].value["Resume"]) == ["higher.txt", "lower.txt"]
    assert [panel.label for panel in app.expander] == ["1. higher.txt · 86/100", "2. lower.txt · 28/100"]
    assert any("Nightly ETL ownership" in item.value for item in app.text)
    assert any(item.value == "SQL" for item in app.text)
    assert any("invalid.txt" in item.value for item in app.text)
