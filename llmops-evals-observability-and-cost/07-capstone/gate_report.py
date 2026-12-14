"""Check promptfoo pass-rate threshold, report failing cases, and exit non-zero on regression."""
import argparse
import json
import os
import sys
from pathlib import Path


def extract_rows(data: dict) -> list[dict]:
    """Extract test result rows from a promptfoo JSON report."""
    results_obj = data.get("results")
    if isinstance(results_obj, dict) and isinstance(results_obj.get("results"), list):
        return results_obj["results"]
    if isinstance(results_obj, list):
        return results_obj
    return []


def clip(text: str, limit: int = 160) -> str:
    """Collapse newlines and truncate long output for readable CI logs."""
    cleaned = " ".join((text or "").split())
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[: limit - 3] + "..."


def write_step_summary(lines: list[str]) -> None:
    """Append Markdown summary to GITHUB_STEP_SUMMARY when running in GitHub Actions."""
    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if not summary_path:
        return
    with open(summary_path, "a", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")


def main() -> int:
    parser = argparse.ArgumentParser(description="Enforce a pass-rate gate on promptfoo JSON output.")
    parser.add_argument("results_file", help="Path to promptfoo JSON output (e.g. results-ci.json)")
    parser.add_argument("--threshold", type=float, default=80.0, help="Minimum pass rate percentage (default: 80.0)")
    args = parser.parse_args()

    path = Path(args.results_file)
    if not path.is_file():
        print(f"GATE FAILED: results file not found: {path}", file=sys.stderr)
        return 1

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"GATE FAILED: could not parse {path}: {exc}", file=sys.stderr)
        return 1

    rows = extract_rows(data)
    total = len(rows)
    if total == 0:
        print("GATE FAILED: 0 test cases found in results file (refusing empty suite).", file=sys.stderr)
        return 1

    passed = sum(1 for r in rows if r.get("success"))
    failures = [r for r in rows if not r.get("success")]
    pass_rate = (passed / total) * 100.0
    verdict = "PASS" if pass_rate >= args.threshold else "FAIL"

    print("")
    print("=== LLM Eval Quality Gate ===")
    print(f"Pass rate: {passed}/{total} ({pass_rate:.1f}%) | Threshold: {args.threshold:.1f}% | Gate: {verdict}")

    md_lines = [
        "### LLM Eval Quality Gate",
        f"- **Pass rate:** {passed}/{total} ({pass_rate:.1f}%)",
        f"- **Threshold:** {args.threshold:.1f}%",
        f"- **Result:** {verdict}",
    ]

    if failures:
        print(f"\nFailing cases ({len(failures)}):")
        md_lines.append("")
        md_lines.append("| Test case | Failure reason | Output preview |")
        md_lines.append("| --- | --- | --- |")
        for idx, row in enumerate(failures, 1):
            desc = row.get("description") or row.get("vars", {}).get("query") or f"case-{idx}"
            reason = row.get("error") or (row.get("gradingResult") or {}).get("reason") or "Assertion failed"
            output = (row.get("response") or {}).get("output") or ""
            print(f"  [{idx}] {desc}")
            print(f"      Reason: {clip(reason)}")
            print(f"      Output: {clip(output)}")
            md_lines.append(f"| {clip(desc, 60)} | {clip(reason, 90)} | {clip(output, 90)} |")

    write_step_summary(md_lines)

    if pass_rate < args.threshold:
        print(f"\nGATE FAILED: pass rate {pass_rate:.1f}% is below threshold {args.threshold:.1f}%.", file=sys.stderr)
        return 1

    print(f"\nGATE PASSED: pass rate {pass_rate:.1f}% meets threshold {args.threshold:.1f}%.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
