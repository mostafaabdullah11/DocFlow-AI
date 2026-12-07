"""D0 regression gate (AI-02 testing requirement 6).

Runs the existing D0 evaluation (``evaluate.py``, rules-only, offline) with the
default extraction profile into a temporary folder and fails (exit code 1)
unless header accuracy is 100%, row F1 >= 94.4% and no wrong value carries a
confidence >= 0.80. The committed ``ai-eval/results/evaluation_*`` files are
never touched.

    python ai-eval/d0_gate.py
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
HEADER_ACCURACY = 1.0
ROW_F1 = 0.944


def main() -> int:
    with tempfile.TemporaryDirectory() as folder:
        subprocess.run([sys.executable, str(HERE / "evaluate.py"), "--results-dir", folder], check=True,
                       stdout=subprocess.DEVNULL)
        summary = json.loads((Path(folder) / "evaluation_rules_only.json").read_text(encoding="utf-8"))["summary"]
    header = summary["header"]["accuracy"]
    row_f1 = summary["line_items"]["row_f1"]
    confident_errors = summary["high_confidence_errors"]
    ok = header >= HEADER_ACCURACY and row_f1 >= ROW_F1 - 1e-9 and confident_errors == 0
    print(f"D0 gate: header accuracy {header:.1%} (>= {HEADER_ACCURACY:.0%}), row F1 {row_f1:.1%} "
          f"(>= {ROW_F1:.1%}), wrong values >= 0.80: {confident_errors} -> {'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
