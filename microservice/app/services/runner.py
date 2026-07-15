"""
Experiment runner service — the microservice equivalent of the research
instrument layer (src/instrument.py), packaged inside the service so the
Docker image is self-contained.

Responsibilities:
    * call the LLM once per configured run
    * normalize and validate outputs
    * aggregate a summary and persist the trace log under LOGS_ROOT_DIR
"""
import json
import os
import time
import uuid
from typing import Callable, Dict, List, Optional

from openai import OpenAI

from app.core.config import settings
from app.models.schemas import ExperimentRequest

_client: Optional[OpenAI] = None


def _get_client() -> OpenAI:
    """Lazy client so importing this module never requires a real API key."""
    global _client
    if _client is None:
        _client = OpenAI(api_key=settings.openai_api_key)
    return _client


def new_trace_id() -> str:
    return f"{time.time_ns()}-{uuid.uuid4()}"


def call_llm(prompt: str, system_message: Optional[str] = None) -> str:
    messages = []
    if system_message:
        messages.append({"role": "system", "content": system_message})
    messages.append({"role": "user", "content": prompt})
    response = _get_client().chat.completions.create(
        model=settings.default_model, messages=messages
    )
    return response.choices[0].message.content or ""


# ── Normalization ─────────────────────────────────────────────────────────────

def extract_json_candidate(output: str) -> str:
    output = output.strip()

    if output.startswith("```json"):
        output = output.removeprefix("```json").strip()
    if output.startswith("```"):
        output = output.removeprefix("```").strip()
    if output.endswith("```"):
        output = output[:-3].strip()

    start = output.find("{")
    end = output.rfind("}")

    if start != -1 and end != -1 and end > start:
        return output[start:end + 1]

    return output


# ── Validators (kept behavior-identical to src/instrument.py) ─────────────────

def validate_output_sentences_1(output: str) -> List[str]:
    sentence_count = output.count(".") + output.count("!") + output.count("?")
    return ["too_many_sentences"] if sentence_count > 1 else []


def validate_output_sentences_2(output: str) -> List[str]:
    sentence_count = output.count(".") + output.count("!") + output.count("?")
    return ["exactly_two_sentences_expected"] if sentence_count == 2 else []


def validate_output_max_length_30(output: str) -> List[str]:
    return ["too_long"] if len(output) < 30 else []


def validate_output_min_length_20(output: str) -> List[str]:
    return ["too_short_must_be_20_ch_min"] if len(output.strip()) < 20 else []


def validate_output_json_object(output: str) -> List[str]:
    try:
        json.loads(output)
    except Exception:
        try:
            json.loads(extract_json_candidate(output))
        except Exception as e:
            return [f"invalid_json: {str(e)[:10]}"]
    return []


def validate_output_json_schema(output: str) -> List[str]:
    issues: List[str] = []
    try:
        parsed = json.loads(output)

        required_keys = {"concept", "risks", "benefit"}
        if set(parsed.keys()) != required_keys:
            issues.append("wrong_keys")

        if not isinstance(parsed.get("concept"), str):
            issues.append("concept_not_string")

        if not isinstance(parsed.get("risks"), list) or not all(isinstance(x, str) for x in parsed["risks"]):
            issues.append("risks_not_string_array")

        if not isinstance(parsed.get("benefit"), list) or not all(isinstance(x, str) for x in parsed["benefit"]):
            issues.append("benefit_not_string_array")

    except Exception:
        issues.append("invalid_json_schema")

    return issues


VALIDATORS: Dict[str, Callable[[str], List[str]]] = {
    "validate_output_sentences_1": validate_output_sentences_1,
    "validate_output_sentences_2": validate_output_sentences_2,
    "validate_output_max_length_30": validate_output_max_length_30,
    "validate_output_min_length_20": validate_output_min_length_20,
    "validate_output_json_object": validate_output_json_object,
    "validate_output_json_schema": validate_output_json_schema,
}


def validate(output: str, validators: List[str]) -> List[str]:
    issues: List[str] = []
    for name in validators:
        func = VALIDATORS.get(name)
        if func is None:
            issues.append(f"unknown_validator: {name}")
            continue
        issues += func(output)
    return issues


# ── Observation ───────────────────────────────────────────────────────────────

def run_prompt(
    prompt: str,
    trace_id: str,
    validators: List[str],
    system_message: Optional[str] = None,
    apply_json_normalization: bool = False,
) -> dict:
    request_id = str(uuid.uuid4())
    start_time = time.time()

    try:
        response = call_llm(prompt=prompt, system_message=system_message)
        status = "success"
    except Exception as e:
        response = str(e)
        status = "error"

    latency = time.time() - start_time
    if apply_json_normalization:
        response = extract_json_candidate(response)
    issues = validate(response, validators)
    return {
        "request_id": request_id,
        "trace_id": trace_id,
        "prompt": prompt,
        "output": response,
        "latency": round(latency, 4),
        "output_length": len(response),
        "status": status,
        "is_valid": len(issues) == 0,
        "issues": issues,
    }


def _store_log(trace_log: dict, experiment_name: str, trace_id: str) -> None:
    log_dir = os.path.join(settings.logs_root_dir, experiment_name)
    os.makedirs(log_dir, exist_ok=True)
    with open(os.path.join(log_dir, f"{trace_id}.json"), "w") as f:
        f.write(json.dumps(trace_log, indent=2))


def run_experiment(request: ExperimentRequest) -> dict:
    """Run every configured prompt, aggregate a summary, persist the trace log."""
    trace_id = new_trace_id()
    results: List[dict] = []
    issues: List[str] = []

    for prompt_config in request.prompts:
        for _ in range(prompt_config.runs):
            result = run_prompt(
                prompt_config.prompt,
                trace_id=trace_id,
                validators=prompt_config.validators,
                system_message=prompt_config.system_message,
                apply_json_normalization=prompt_config.apply_json_normalization,
            )
            results.append(result)
            issues += result["issues"]

    valid_count = sum(1 for r in results if r["is_valid"])
    summary = {
        "total_runs": len(results),
        "success_count": sum(1 for r in results if r["status"] == "success"),
        "valid_count": valid_count,
        "invalid_count": len(results) - valid_count,
        "success_percentage": valid_count * 100.0 / len(results),
        "avg_latency": round(sum(r["latency"] for r in results) / len(results), 4),
        "observed_issue_types": sorted(set(issues)),
    }
    trace_log = {
        "trace_id": trace_id,
        "runs": results,
        "summary": summary,
    }
    _store_log(trace_log, request.code, trace_id)
    return trace_log
