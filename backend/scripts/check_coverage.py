"""Verify independent statement and branch coverage gates from coverage.json."""

import json
import sys
from pathlib import Path


def check_coverage_thresholds(
    report_path: Path = Path("coverage.json"),
    *,
    min_statements: float = 90.0,
    min_branches: float = 90.0,
) -> int:
    """Enforce independent statement and branch coverage minimums."""
    if not report_path.exists():
        print(f"Coverage report not found: {report_path}", file=sys.stderr)
        return 1

    data = json.loads(report_path.read_text(encoding="utf-8"))
    totals = data["totals"]

    total_stmts = int(totals["num_statements"])
    covered_stmts = int(totals["covered_lines"])
    total_branches = int(totals["num_branches"])
    covered_branches = int(totals["covered_branches"])

    stmt_pct = (covered_stmts / total_stmts * 100.0) if total_stmts > 0 else 100.0
    branch_pct = (covered_branches / total_branches * 100.0) if total_branches > 0 else 100.0

    print(f"Statements: {covered_stmts}/{total_stmts} ({stmt_pct:.2f}% >= {min_statements:.1f}%)")
    print(
        f"Branches:   {covered_branches}/{total_branches} "
        f"({branch_pct:.2f}% >= {min_branches:.1f}%)"
    )

    if stmt_pct < min_statements or branch_pct < min_branches:
        print("FAILED: Independent coverage threshold not met.", file=sys.stderr)
        return 1

    print("PASSED: Independent statement and branch coverage thresholds satisfied.")
    return 0


if __name__ == "__main__":
    raise SystemExit(check_coverage_thresholds())
