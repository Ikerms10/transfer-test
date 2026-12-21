"""kit_check.py - one command that says the kit is healthy.

  python3 tools/kit_check.py            -> unit tests + confidential scan + training job (internal release)
  python3 tools/kit_check.py --roofing  -> also the roofing engine QA fast lane (about 5 minutes)

Prints KIT: PASS or KIT: FAIL with the step that failed.
"""
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def step(name, cmd, cwd=ROOT, env=None):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, env=env)
    ok = r.returncode == 0
    tail = (r.stdout + r.stderr).strip().splitlines()[-1:] or [""]
    print(f"{'PASS' if ok else 'FAIL'}  {name}: {tail[0][:160]}")
    if not ok:
        print("\n".join((r.stdout + r.stderr).strip().splitlines()[-25:]))
    return ok


def main(argv):
    py = sys.executable
    with tempfile.TemporaryDirectory() as d:
        res = [
            step("unit tests", [py, "-m", "unittest", "discover", "-s", "tests"]),
            step("confidential scan", [py, "tools/confidential_scan.py", "."]),
            step("training job (internal release)", [py, "-m", "domains.oil_gas.run", "domains/oil_gas/sample_job", "--out", d]),
        ]
        if "--roofing" in argv:
            import os
            env = dict(os.environ, OMP_THREAD_LIMIT="1")
            res.append(step("roofing engine QA fast lane", [py, "qa_suite.py"], cwd=ROOT / "engine", env=env))
    ok = all(res)
    print(f"KIT: {'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
