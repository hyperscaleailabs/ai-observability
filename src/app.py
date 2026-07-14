"""
Flask API exposing the observability instrumentation layer.

Endpoints:
    GET  /health      — instrument metadata (liveness probe)
    POST /experiment  — run a prompt experiment and return the trace log

Run locally:
    flask --app app run --port 5000

Run via Docker:
    docker build -t ai-observability .
    docker run -p 8080:5000 -e OPENAI_API_KEY=sk-... ai-observability
"""
import os

from flask import Flask, jsonify, request

import instrument

MAX_RUNS_PER_PROMPT = int(os.environ.get("MAX_RUNS_PER_PROMPT", "50"))

app = Flask(__name__)


@app.get("/health")
def health():
    return jsonify(instrument.info())


def _validate_experiment(body) -> str | None:
    """Return an error message for a malformed experiment body, or None."""
    if not isinstance(body, dict):
        return "request body must be a JSON object"
    prompts = body.get("prompts")
    if prompts is None:
        return "missing required field: prompts"
    if not isinstance(prompts, list) or not prompts:
        return "prompts must be a non-empty list"
    for idx, prompt in enumerate(prompts):
        if not isinstance(prompt, dict):
            return f"prompts[{idx}] must be an object"
        text = prompt.get("prompt")
        if not isinstance(text, str) or not text.strip():
            return f"prompts[{idx}].prompt must be a non-empty string"
        runs = prompt.get("runs", 1)
        if isinstance(runs, bool) or not isinstance(runs, int) or runs < 1:
            return f"prompts[{idx}].runs must be a positive integer"
        if runs > MAX_RUNS_PER_PROMPT:
            return f"prompts[{idx}].runs exceeds limit of {MAX_RUNS_PER_PROMPT}"
    return None


@app.post("/experiment")
def experiment():
    body = request.get_json(silent=True)
    if body is None:
        return jsonify({"error": "request body must be JSON"}), 400

    error = _validate_experiment(body)
    if error:
        return jsonify({"error": error}), 400

    try:
        trace_log, _ = instrument.run_experiment(prompts=body)
    except Exception as exc:
        return jsonify({"error": "experiment failed", "detail": str(exc)}), 500

    return jsonify(trace_log)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "5000")))
