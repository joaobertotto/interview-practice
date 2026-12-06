"""
Run the whole pipeline for every spec: generate -> validate -> report.

    python run_pipeline.py                 # all specs in specs/
    python run_pipeline.py specs/x.json    # just one

This is a tiny version of the "repeatable and observable" pipeline in the job
description:
  - each spec is a JOB with its own id
  - each STAGE is timed and logged as one JSON line (easy to search/aggregate)
  - transient failures are RETRIED with exponential backoff
  - bad input is NOT retried (it will fail the same way every time)
  - every job ends with a status and a report you can inspect: out/<id>.report.json

In production the loop below would be a job queue (BullMQ, Celery, Temporal),
the logs would go to a log service, and the reports into the database.
"""

import json
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path

from validate_asset import validate

HERE = Path(__file__).parent
OUT = HERE / "out"

MAX_ATTEMPTS = 3
SPEC_ERROR_EXIT_CODE = 2   # generate_table.py uses this for "bad spec, don't retry"


def log(job_id: str, stage: str, **fields) -> None:
    """Structured log: one JSON object per line, always with job and stage."""
    print(json.dumps({"ts": round(time.time(), 3), "job": job_id, "stage": stage, **fields}))


def generator_command(spec: Path, glb: Path) -> list[str]:
    """Use real Blender if it's installed, otherwise the pip `bpy` module."""
    script = str(HERE / "generate_table.py")
    if shutil.which("blender"):
        return ["blender", "-b", "--factory-startup", "-P", script, "--", str(spec), str(glb)]
    return [sys.executable, script, str(spec), str(glb)]


def generate_with_retries(job_id: str, spec: Path, glb: Path) -> tuple[bool, str]:
    for attempt in range(1, MAX_ATTEMPTS + 1):
        t0 = time.perf_counter()
        proc = subprocess.run(generator_command(spec, glb), capture_output=True, text=True)
        ms = round((time.perf_counter() - t0) * 1000)

        if proc.returncode == 0:
            log(job_id, "generate", status="ok", attempt=attempt, ms=ms)
            return True, ""

        # Last line of stderr is usually the useful error message.
        err = (proc.stderr.strip().splitlines() or ["unknown error"])[-1]

        if proc.returncode == SPEC_ERROR_EXIT_CODE:
            # Permanent failure: retrying a broken spec wastes time and money.
            log(job_id, "generate", status="spec_error", attempt=attempt, ms=ms, error=err)
            return False, err

        # Anything else might be transient (crash, out of memory, timeout).
        backoff = 2 ** (attempt - 1)          # 1s, 2s, 4s...
        log(job_id, "generate", status="retry", attempt=attempt, ms=ms,
            error=err, next_try_in_s=backoff if attempt < MAX_ATTEMPTS else None)
        if attempt < MAX_ATTEMPTS:
            time.sleep(backoff)

    return False, f"failed after {MAX_ATTEMPTS} attempts: {err}"


def run_job(spec: Path) -> dict:
    job_id = uuid.uuid4().hex[:8]
    glb = OUT / f"{spec.stem}.glb"
    log(job_id, "start", spec=spec.name)

    ok, error = generate_with_retries(job_id, spec, glb)
    if not ok:
        status = "rejected_spec" if "SPEC ERROR" in error else "failed"
        report = {"spec": spec.stem, "passed": False, "status": status, "error": error}
    else:
        t0 = time.perf_counter()
        report = validate(str(spec), str(glb))
        failed = [c["check"] for c in report["checks"] if not c["passed"]]
        report["status"] = "published" if report["passed"] else "needs_review"
        log(job_id, "validate", status=report["status"], failed_checks=failed,
            ms=round((time.perf_counter() - t0) * 1000))

    report["job"] = job_id
    (OUT / f"{spec.stem}.report.json").write_text(json.dumps(report, indent=2))
    log(job_id, "done", status=report["status"])
    return report


def main(paths: list[str]) -> None:
    OUT.mkdir(exist_ok=True)
    specs = [Path(p) for p in paths] or sorted((HERE / "specs").glob("*.json"))
    reports = [run_job(s) for s in specs]

    # Human-readable summary at the end.
    print("\nSUMMARY")
    for r in reports:
        print(f"  {r['spec']:20} {r['status']}")


if __name__ == "__main__":
    main(sys.argv[1:])
