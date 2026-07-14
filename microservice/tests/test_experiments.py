"""
Tests for POST /api/v1/experiments.

Request validation is exercised through Pydantic / FastAPI; execution tests
mock app.services.runner.run_experiment so no LLM calls are made.
"""
from unittest.mock import patch

TRACE_LOG = {
    "trace_id": "svc-test-trace",
    "runs": [
        {
            "request_id": "r1",
            "trace_id": "svc-test-trace",
            "prompt": "test prompt",
            "output": "{}",
            "latency": 0.5,
            "output_length": 2,
            "status": "success",
            "is_valid": True,
            "issues": [],
        }
    ],
    "summary": {
        "total_runs": 1,
        "success_count": 1,
        "valid_count": 1,
        "invalid_count": 0,
        "success_percentage": 100.0,
        "avg_latency": 0.5,
        "observed_issue_types": [],
    },
}


class TestExperimentValidation:
    """Pydantic / FastAPI input validation fires before the handler."""

    def test_empty_body_returns_422(self, client):
        resp = client.post("/api/v1/experiments", json={})
        assert resp.status_code == 422

    def test_missing_prompts_field_returns_422(self, client):
        resp = client.post("/api/v1/experiments", json={"code": "test"})
        assert resp.status_code == 422

    def test_empty_prompts_list_returns_422(self, client):
        resp = client.post("/api/v1/experiments", json={"prompts": []})
        assert resp.status_code == 422

    def test_prompt_too_short_returns_422(self, client):
        resp = client.post("/api/v1/experiments", json={
            "prompts": [{"prompt": "", "runs": 1}]
        })
        assert resp.status_code == 422

    def test_runs_zero_returns_422(self, client):
        resp = client.post("/api/v1/experiments", json={
            "prompts": [{"prompt": "test", "runs": 0}]
        })
        assert resp.status_code == 422

    def test_runs_exceeds_max_returns_422(self, client):
        # Pydantic le=50 catches this before the handler's settings check
        resp = client.post("/api/v1/experiments", json={
            "prompts": [{"prompt": "test", "runs": 51}]
        })
        assert resp.status_code == 422

    def test_runs_exceeds_server_limit_returns_422(self, client):
        # Within Pydantic's le=50 but above settings.max_runs_per_prompt (20)
        resp = client.post("/api/v1/experiments", json={
            "prompts": [{"prompt": "test", "runs": 30}]
        })
        assert resp.status_code == 422
        assert "limit" in resp.json()["detail"]


class TestExperimentSuccess:
    def test_valid_minimal_request_returns_200(self, client):
        with patch("app.services.runner.run_experiment", return_value=TRACE_LOG):
            resp = client.post("/api/v1/experiments", json={
                "prompts": [{"prompt": "Return valid JSON.", "runs": 1}]
            })
        assert resp.status_code == 200

    def test_valid_full_request_returns_200(self, client):
        with patch("app.services.runner.run_experiment", return_value=TRACE_LOG):
            resp = client.post("/api/v1/experiments", json={
                "code": "ci_test",
                "description": "CI scaffold test",
                "prompts": [
                    {
                        "prompt": "Return only valid JSON.",
                        "runs": 2,
                        "validators": ["validate_output_json_object"],
                        "system_message": "Be precise.",
                        "apply_json_normalization": True,
                        "scenario": "baseline",
                    }
                ],
            })
        assert resp.status_code == 200

    def test_response_contains_trace_id(self, client):
        with patch("app.services.runner.run_experiment", return_value=TRACE_LOG):
            data = client.post("/api/v1/experiments", json={
                "prompts": [{"prompt": "p", "runs": 1}]
            }).json()
        assert data["trace_id"] == "svc-test-trace"

    def test_response_contains_summary_and_runs(self, client):
        with patch("app.services.runner.run_experiment", return_value=TRACE_LOG):
            data = client.post("/api/v1/experiments", json={
                "prompts": [{"prompt": "p", "runs": 1}]
            }).json()
        assert data["summary"]["total_runs"] == 1
        assert isinstance(data["runs"], list)

    def test_request_body_passed_to_runner(self, client):
        with patch("app.services.runner.run_experiment", return_value=TRACE_LOG) as mock_run:
            client.post("/api/v1/experiments", json={
                "code": "my_exp",
                "prompts": [{"prompt": "do something", "runs": 2}],
            })
        body = mock_run.call_args[0][0]
        assert body.code == "my_exp"
        assert body.prompts[0].runs == 2


class TestExperimentErrors:
    def test_runner_exception_returns_500(self, client):
        with patch("app.services.runner.run_experiment", side_effect=Exception("LLM down")):
            resp = client.post("/api/v1/experiments", json={
                "prompts": [{"prompt": "p", "runs": 1}]
            })
        assert resp.status_code == 500

    def test_500_has_detail(self, client):
        with patch("app.services.runner.run_experiment", side_effect=Exception("boom")):
            resp = client.post("/api/v1/experiments", json={
                "prompts": [{"prompt": "p", "runs": 1}]
            })
        assert "detail" in resp.json()
