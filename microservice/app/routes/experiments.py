"""
Experiment endpoint — POST /api/v1/experiments.

Delegates execution to app.services.runner, the self-contained equivalent of
the research instrument layer (src/instrument.py).
"""
from fastapi import APIRouter, HTTPException, status

from app.core.config import settings
from app.models.schemas import ExperimentRequest, ExperimentResponse
from app.services import runner

router = APIRouter()


@router.post(
    "/experiments",
    response_model=ExperimentResponse,
    status_code=status.HTTP_200_OK,
    summary="Run an observability experiment",
)
def run_experiment(body: ExperimentRequest) -> ExperimentResponse:
    """
    Accepts a prompt configuration, runs each prompt for the requested number of
    iterations, validates outputs, applies normalization and recovery logic, and
    returns a full trace log with per-run results and a summary.

    **Runs per prompt** are capped at `MAX_RUNS_PER_PROMPT` (default: 20).
    """
    # ── cap runs ──────────────────────────────────────────────────────────────
    for p in body.prompts:
        if p.runs > settings.max_runs_per_prompt:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"'runs' value {p.runs} exceeds server limit of {settings.max_runs_per_prompt}",
            )

    try:
        trace_log = runner.run_experiment(body)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"experiment failed: {exc}",
        )

    return ExperimentResponse(**trace_log)
