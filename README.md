# Production AI/LLM Systems and Platforms: AI Observability, Validation, Failure Recovery Case Study
---

Author: Constantine (Kostyantyn) Gurnov
Org: Hyperscale.AI
Version: 0.1 Apr 28, 2026

---

## Executive Summary

Large Language Models (LLMs) are increasingly being integrated into business workflows, internal tooling, customer support systems, analytics pipelines, and decision-support environments. While these systems often demonstrate strong semantic capability, many production deployments encounter a common challenge: outputs may be useful to humans, but insufficiently reliable for machine-driven workflows.
Unlike traditional deterministic software components, LLM systems are probabilistic by nature. The same request may produce variable formatting, inconsistent structure, omitted fields, excessive verbosity, or responses that are operationally difficult to consume downstream. This creates risk when LLM outputs are embedded inside business-critical systems.

This paper presents a practical reliability framework centered on three control layers:

1. **Observability** — making model behavior visible through structured telemetry
2. **Validation** — detecting outputs that violate expected constraints
3. **Failure Recovery** — applying lightweight interventions such as retries, normalization, and controlled output shaping

A prototype reliability harness was developed to demonstrate how repeated prompts, structured logging, validation checks, and progressive controls can move an LLM pipeline from best-effort behavior toward controlled system behavior.

The goal of this paper is practical: to help engineering teams safely scale LLM-powered workflows without silent failures, brittle integrations, or hidden operational drift.

# Content

## Documents

* Whitepaper: [Reliable LLM Systems in Production: Observability, Validation, and Failure Recovery](docs/Whitepaper-AI-Observability.md)

* Articles:

| Article | Perspective |
| --- | --- |
| [Reliable LLM Systems in Production: Observability Patterns for Structured Outputs](docs/articles/Reliable%20LLM%20Systems%20in%20Production%20-%20Observability%20Patterns%20for%20Structured%20Outputs.md) | Engineering deep dive |
| [Why Most AI Pilots Fail Quietly](docs/articles/Why%20Most%20AI%20Pilots%20Fail%20Quietly.md) | CTO — reliability, observability, and the hidden gap between demo success and production readiness |
| [Reliability Before Features in LLM Systems](docs/articles/Reliability%20Before%20Features%20in%20LLM%20Systems.md) | VP Engineering |
| [Faster AI Launches Through Better Controls](docs/articles/Faster%20AI%20Launches%20Through%20Better%20Controls.md) | Founders |
| [Retry Logic Is Not a Strategy](docs/articles/Retry%20Logic%20Is%20Not%20A%20Strategy.md) | Architect — failure recovery, system stability, and why repeating uncertainty often makes it worse |
| [Production Reliability for LLM Workloads: A Practical Observability Framework](docs/articles/Production%20Reliability%20for%20LLM%20Workloads%20-%20A%20Practical%20Observability%20Framework.md) | Principal Engineer |
| [Observability for Non-Deterministic Services](docs/articles/Observability%20for%20Non-Deterministic%20Services.md) | Infrastructure Engineering |
| [Why "Mostly Works" Fails in Production](docs/articles/Why%20Mostly%20Works%20Fails%20in%20Production.md) | Project Management |
| [A Practical AI Reliability Case Study: Skills That Matter in Production](docs/articles/A%20Practical%20AI%20Reliability%20Case%20Study%20-%20Skills%20That%20Matter%20in%20Production.md) | Creating Effective Teams |
| [Schema Validation for LLM Outputs](docs/articles/Schema%20Validation%20for%20LLM%20Outputs.md) | Data Engineering |
| [Logging Without Leaking Sensitive Data](docs/articles/Logging%20Without%20Leaking%20Sensitive%20Data.md) | Security |

## Software

* Observability instrumentation library — [src/instrument.py](src/instrument.py): LLM calls, structured telemetry, validators, JSON normalization, trace logs
* Instrumentation Flask API — [src/app.py](src/app.py): `GET /health`, `POST /experiment`
* Experiment CLI — [src/cli.py](src/cli.py): runs a prompts JSON file through the instrument layer
* FastAPI microservice — [microservice/](microservice): self-contained observability service (`GET /health`, `POST /api/v1/experiments`, OpenAPI docs at `/docs`)
* Analysis notebook — [src/analysis.ipynb](src/analysis.ipynb)
* Experiment prompt configurations — [src/prompts/](src/prompts)

## Data Artifacts, Logs, Schemas

* sample logs are representative excerpts
* full raw run history was kept separately during experimentation
* published samples were sanitized
* **Code and curated evidence** → repo
* **Raw experiment history** → separate archive
* **Narrative and results** → case study writeup

# Usage

## Run with docker-compose

Prerequisites: Docker with the compose plugin, and an OpenAI API key.

```bash
# 1. Configure the API key (docker compose reads .env automatically)
cp .env.template .env
#    ... then set OPENAI_API_KEY in .env

# 2. Build and start both services
docker compose up --build -d

# 3. Check they are healthy
curl http://localhost:8080/health   # instrumentation Flask API
curl http://localhost:8000/health   # FastAPI microservice
```

| Service | Port | Endpoints |
| --- | --- | --- |
| `instrumentation-api` (Flask, `src/`) | 8080 | `GET /health`, `POST /experiment` |
| `microservice` (FastAPI, `microservice/`) | 8000 | `GET /health`, `POST /api/v1/experiments`, `GET /docs` |

Run an experiment against either service:

```bash
# Instrumentation Flask API
curl -X POST http://localhost:8080/experiment \
  -H "Content-Type: application/json" \
  -d '{
        "code": "demo",
        "prompts": [{
          "prompt": "Return a JSON object with keys: concept, risks, benefit.",
          "runs": 3,
          "validators": ["validate_output_json_object"],
          "apply_json_normalization": true
        }]
      }'

# FastAPI microservice (same body shape)
curl -X POST http://localhost:8000/api/v1/experiments \
  -H "Content-Type: application/json" \
  -d '{
        "code": "demo",
        "prompts": [{
          "prompt": "Return a JSON object with keys: concept, risks, benefit.",
          "runs": 3,
          "validators": ["validate_output_json_object"],
          "apply_json_normalization": true
        }]
      }'
```

Both return a trace log: per-run telemetry (`latency`, `status`, `is_valid`, `issues`) plus an aggregated `summary`. Trace logs are persisted inside the containers under `/app/logs` (named volumes `instrumentation-logs` / `microservice-logs`).

Stop everything:

```bash
docker compose down
```

## Run locally without Docker

```bash
cd src
pip install -r requirements-dev.txt
cp .env.template .env.local        # set OPENAI_API_KEY and LOGS_ROOT_DIR (e.g. logs)
mkdir -p logs/system logs/samples

python cli.py prompts/case_study.json   # CLI experiment run
flask --app app run --port 5000         # Flask API
```

## Run the tests

```bash
(cd src && pip install -r requirements-dev.txt && mkdir -p logs/system && \
 LOGS_ROOT_DIR=logs OPENAI_API_KEY=test-sk-not-real pytest tests/ -v)

(cd microservice && pip install -r requirements-dev.txt && \
 OPENAI_API_KEY=test-sk-not-real LOGS_ROOT_DIR=/tmp/svc-test-logs pytest tests/ -v)
```

CI (GitHub Actions) runs both test suites and both Docker builds on every push and pull request — see [.github/workflows/ci.yml](.github/workflows/ci.yml).

---

Author: Constantine (Kostyantyn) Gurnov
Org: Hyperscale.AI
License:
* Software: Apache 2.0
* Paper & Articles: CC BY-NC

---
