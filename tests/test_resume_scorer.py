import json

import httpx
import pytest
from groq import Groq

from resume_scorer import MODEL, ScoringError, score_resume_against_job

JOB = "Maintain reliable batch data pipelines and know SQL."
RESUME = "Owned daily ETL workflows, repaired failed runs, and backfilled data."
ASSESSMENT = {
    "score": 73,
    "matched_skills": [{"skill": "Batch pipeline operations", "passage_id": 1}],
    "missing_skills": ["SQL"],
    "explanation": "Daily ETL operations map to the pipeline duties, with no SQL evidence.",
}


def mock_client(handler):
    return Groq(api_key="test-key", max_retries=0, http_client=httpx.Client(transport=httpx.MockTransport(handler)))


def completion(payload=ASSESSMENT):
    return httpx.Response(200, json={
        "choices": [{"message": {"role": "assistant", "content": json.dumps(payload)}, "finish_reason": "stop"}],
    })


def test_semantic_result_and_rank_score_come_from_groq():
    def handle(request):
        body = json.loads(request.content)
        assert request.url.path == "/openai/v1/chat/completions"
        assert body["model"] == MODEL
        assert body["response_format"]["json_schema"]["strict"] is True
        assert body["reasoning_effort"] == "medium"
        assert list(body["response_format"]["json_schema"]["schema"]["properties"])[-1] == "score"
        assert json.loads(body["messages"][1]["content"]) == {
            "job_description": JOB, "resume_passages": f"1: {RESUME}", "additional_required_skills": ["Airflow"],
        }
        return completion()

    with mock_client(handle) as client:
        result = score_resume_against_job(client, JOB, RESUME, ["Airflow"])
    assert result.score == 73
    assert result.matched_skills[0].skill == "Batch pipeline operations"
    assert result.matched_skills[0].evidence == RESUME
    assert result.missing_skills == ["SQL"]
    assert result.explanation == ASSESSMENT["explanation"]


@pytest.mark.parametrize("invalid_fields", [
    {"score": 101},
    {"score": "73"},
    {"explanation": ""},
    {"matched_skills": [{"skill": "SQL", "passage_id": 2}]},
])
def test_unsupported_model_output_is_unscored(invalid_fields):
    with mock_client(lambda _: completion({**ASSESSMENT, **invalid_fields})) as client:
        with pytest.raises(ScoringError, match="unsupported assessment"):
            score_resume_against_job(client, JOB, RESUME)


@pytest.mark.parametrize(("status", "message"), [(401, "rejected"), (429, "rate limit"), (503, "unavailable")])
def test_provider_failures_are_reported_instead_of_assigning_scores(status, message):
    with mock_client(lambda _: httpx.Response(status, json={"error": {"message": "test"}})) as client:
        with pytest.raises(ScoringError, match=message):
            score_resume_against_job(client, JOB, RESUME)


def test_duplicate_labels_keep_the_supported_match_once():
    assessment = {**ASSESSMENT, "missing_skills": ["Batch Pipeline Operations", "SQL", "sql"]}
    with mock_client(lambda _: completion(assessment)) as client:
        result = score_resume_against_job(client, JOB, RESUME)
    assert result.missing_skills == ["SQL"]
