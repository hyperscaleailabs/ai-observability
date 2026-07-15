"""
CLI runner for the observability instrumentation layer.

Runs the experiment defined in a prompts JSON file and prints the trace id
and summary. Defaults to prompts/case_study.json; pass a path to run a
different experiment:

    python cli.py prompts/block_01_baseline.json
"""
import json
import sys
from pathlib import Path

import instrument

if __name__ == "__main__" and len(sys.argv) > 1:
    prompts_path = Path(sys.argv[1])
else:
    prompts_path = Path(__file__).parent / "prompts" / "case_study.json"

with open(prompts_path) as f:
    experiment = json.load(f)

trace_log, _ = instrument.run_experiment(prompts=experiment)

print(json.dumps({"trace_id": trace_log["trace_id"], "summary": trace_log["summary"]}, indent=2))
