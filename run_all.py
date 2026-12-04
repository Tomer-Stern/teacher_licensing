"""Run the full replication: download IPEDS, build all data, produce tables and figures.

    python run_all.py              # full run (1,000 bootstrap replications, ~5 min after download)
    python run_all.py --reps 0     # point estimates and Ns only
    python run_all.py --final-code # tables/figures with the final do-file specifications
"""
import argparse
import subprocess
import sys
from pathlib import Path

CODE = Path(__file__).resolve().parent / "code"
BUILD = ["00_download_ipeds.py", "01_build_ipeds.py", "02_build_state_controls.py",
         "03_build_treatment.py", "04_build_panels.py", "05_build_state_panels.py"]
OUTPUT = ["06_tables.py", "07_figures.py"]


def run(script, *args):
    print(f"\n=== {script} {' '.join(args)}", flush=True)
    subprocess.run([sys.executable, script, *args], cwd=CODE, check=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--reps", type=int, default=None, help="bootstrap replications (default 1000)")
    ap.add_argument("--final-code", action="store_true")
    a = ap.parse_args()
    opts = ([] if a.reps is None else ["--reps", str(a.reps)]) + (["--final-code"] if a.final_code else [])
    for s in BUILD:
        run(s)
    for s in OUTPUT:
        run(s, *opts)
