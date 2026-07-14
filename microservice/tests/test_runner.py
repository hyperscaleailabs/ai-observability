"""
Unit tests for app.services.runner — pure functions plus run_experiment with
call_llm patched, so no network calls are made.
"""
import json
import os
from unittest.mock import patch

from app.models.schemas import ExperimentRequest
from app.services import runner


# ── extract_json_candidate ────────────────────────────────────────────────────

class TestExtractJsonCandidate:
    def test_plain_json_passthrough(self):
        assert runner.extract_json_candidate('{"a": 1}') == '{"a": 1}'

    def test_strips_json_fence(self):
        assert runner.extract_json_candidate('```json\n{"a": 1}\n```') == '{"a": 1}'

    def test_strips_bare_fence(self):
        assert runner.extract_json_candidate('```\n{"a": 1}\n```') == '{"a": 1}'

    def test_extracts_object_from_prose(self):
        text = 'Here is your JSON: {"a": 1} hope it helps'
        assert runner.extract_json_candidate(text) == '{"a": 1}'

    def test_no_json_returns_input(self):
        assert runner.extract_json_candidate("no json here") == "no json here"


# ── validators ────────────────────────────────────────────────────────────────

class TestValidators:
    def test_sentences_1_flags_multiple(self):
        assert runner.validate_output_sentences_1("One. Two.") == ["too_many_sentences"]

    def test_sentences_1_passes_single(self):
        assert runner.validate_output_sentences_1("One sentence.") == []

    def test_sentences_2_flags_exactly_two(self):
        assert runner.validate_output_sentences_2("One. Two.") == ["exactly_two_sentences_expected"]

    def test_min_length_20_flags_short(self):
        assert runner.validate_output_min_length_20("short") == ["too_short_must_be_20_ch_min"]

    def test_min_length_20_passes_long(self):
        assert runner.validate_output_min_length_20("x" * 25) == []

    def test_json_object_valid(self):
        assert runner.validate_output_json_object('{"a": 1}') == []

    def test_json_object_valid_after_normalization(self):
        assert runner.validate_output_json_object('```json\n{"a": 1}\n```') == []

    def test_json_object_invalid(self):
        issues = runner.validate_output_json_object("not json at all")
        assert len(issues) == 1
        assert issues[0].startswith("invalid_json")

    def test_json_schema_valid(self):
        output = json.dumps({"concept": "c", "risks": ["r"], "benefit": ["b"]})
        assert runner.validate_output_json_schema(output) == []

    def test_json_schema_wrong_keys(self):
        assert "wrong_keys" in runner.validate_output_json_schema('{"foo": 1}')

    def test_json_schema_invalid_json(self):
        assert runner.validate_output_json_schema("nope") == ["invalid_json_schema"]

    def test_validate_dispatches_by_name(self):
        issues = runner.validate("short", ["validate_output_min_length_20"])
        assert issues == ["too_short_must_be_20_ch_min"]

    def test_validate_unknown_validator_reported(self):
        issues = runner.validate("anything", ["no_such_validator"])
        assert issues == ["unknown_validator: no_such_validator"]


# ── run_experiment ────────────────────────────────────────────────────────────

class TestRunExperiment:
    def _request(self, runs=2):
        return ExperimentRequest(
            code="unit_test_exp",
            prompts=[
                {
                    "prompt": "Return valid JSON.",
                    "runs": runs,
                    "validators": ["validate_output_json_object"],
                }
            ],
        )

    def test_runs_prompt_configured_times(self):
        with patch("app.services.runner.call_llm", return_value='{"ok": true}') as mock_llm:
            trace_log = runner.run_experiment(self._request(runs=3))
        assert mock_llm.call_count == 3
        assert trace_log["summary"]["total_runs"] == 3

    def test_valid_outputs_counted(self):
        with patch("app.services.runner.call_llm", return_value='{"ok": true}'):
            trace_log = runner.run_experiment(self._request())
        assert trace_log["summary"]["valid_count"] == 2
        assert trace_log["summary"]["success_percentage"] == 100.0

    def test_invalid_outputs_counted(self):
        with patch("app.services.runner.call_llm", return_value="not json"):
            trace_log = runner.run_experiment(self._request())
        assert trace_log["summary"]["invalid_count"] == 2
        assert any(i.startswith("invalid_json") for i in trace_log["summary"]["observed_issue_types"])

    def test_llm_error_recorded_not_raised(self):
        with patch("app.services.runner.call_llm", side_effect=Exception("LLM down")):
            trace_log = runner.run_experiment(self._request(runs=1))
        assert trace_log["summary"]["success_count"] == 0
        assert trace_log["runs"][0]["status"] == "error"

    def test_trace_log_persisted(self):
        with patch("app.services.runner.call_llm", return_value='{"ok": true}'):
            trace_log = runner.run_experiment(self._request(runs=1))
        from app.core.config import settings
        path = os.path.join(settings.logs_root_dir, "unit_test_exp", f"{trace_log['trace_id']}.json")
        assert os.path.exists(path)
        with open(path) as f:
            stored = json.load(f)
        assert stored["trace_id"] == trace_log["trace_id"]
