#!/usr/bin/env python3
"""Self test for the label skill: three mock cases x three runs plus negatives.

Each run executes the real pipeline (diff table -> typography solve -> render ->
label_check -> result.json -> contract) inside selftest/.runs/, then the directory
is removed.  The report keeps per-run verdicts and SVG hashes.

Negative fixtures cover the three ways this task usually breaks:
1. a bilingual case missing one translation (validator must refuse to guess);
2. a zero-width label box (validator must refuse to guess);
3. a zh case whose "Chinese" target is still English (label_check must fail it).

Usage:
    python selftest/run_selftest.py [--runs 3] [--report selftest/reports/test_report.json]
Exit codes: 0 all as expected, 1 otherwise.
"""

import argparse
import json
import pathlib
import shutil
import sys

SELFTEST_DIR = pathlib.Path(__file__).resolve().parent
PACKAGE_ROOT = SELFTEST_DIR.parent
sys.path.insert(0, str(PACKAGE_ROOT))

import label_check  # noqa: E402
import render_labels  # noqa: E402
import run_case  # noqa: E402
from lib import spec  # noqa: E402

POSITIVE_CASES = ("bilingual.json", "mono_zh.json", "long_label.json")
SPEC_NEGATIVES = (
    ("negative_missing_translation.json", "requires target_en"),
    ("negative_bad_box.json", "must be positive"),
)


def run_positive(case_path, workdir, runs):
    case = spec.load_case(case_path)
    results = []
    hashes = []
    for index in range(runs):
        out_dir = workdir / ("run_%d" % (index + 1))
        payload = run_case.run(case_path, out_dir)
        svg = payload["result"]["artefacts"].get("svg")
        digest = payload["result"]["artefacts"].get("svg_sha256")
        hashes.append(digest)
        results.append(
            {
                "run": index + 1,
                "contract": payload["contract"]["status"],
                "dimensions": {name: value["status"] for name, value in payload["result"]["dimensions"].items()},
                "failed_checks": payload["result"]["failures"],
                "limits": payload["result"]["limits"],
                "svg": pathlib.Path(svg).name if svg else None,
                "svg_sha256": digest,
            }
        )
        shutil.rmtree(out_dir, ignore_errors=True)

    deterministic = all(digest == hashes[0] for digest in hashes) and hashes[0] is not None
    passed = all(
        entry["contract"] == "pass"
        and not entry["failed_checks"]
        and all(status != "fail" for status in entry["dimensions"].values())
        for entry in results
    )
    return {
        "case_id": case["case_id"],
        "language_version": case["language_version"],
        "labels": len(case["labels"]),
        "runs": results,
        "deterministic": deterministic,
        "status": "pass" if passed and deterministic else "fail",
    }


def run_spec_negative(case_path, expected_fragment):
    out = SELFTEST_DIR / ".runs" / "_neg"
    try:
        render_labels.render(str(case_path), str(out), want_png=False)
    except spec.SpecError as exc:
        return {
            "case": case_path.name,
            "expected": expected_fragment,
            "raised": str(exc),
            "status": "pass" if expected_fragment in str(exc) else "fail",
        }
    finally:
        shutil.rmtree(out, ignore_errors=True)
    return {"case": case_path.name, "expected": expected_fragment, "raised": "no error", "status": "fail"}


def run_language_negative(case_path):
    out = SELFTEST_DIR / ".runs" / "_lang"
    try:
        render_labels.render(str(case_path), str(out), want_png=True)
        report = label_check.check(str(case_path), out)
    except (spec.SpecError, SystemExit) as exc:
        return {"case": case_path.name, "expected": "language_script failure", "raised": str(exc), "status": "fail"}
    finally:
        pass
    failed = []
    for label in report["labels"]:
        for payload in label["languages"].values():
            for check in payload["checks"]:
                if check["status"] == "fail":
                    failed.append(check["name"])
    shutil.rmtree(out, ignore_errors=True)
    return {
        "case": case_path.name,
        "expected": "language_script failure",
        "raised": "failures=%s" % failed,
        "status": "pass" if "language_script" in failed else "fail",
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description="Run the label skill self test")
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--report", default=str(SELFTEST_DIR / "reports" / "test_report.json"))
    args = parser.parse_args(argv)

    work_root = SELFTEST_DIR / ".runs"
    shutil.rmtree(work_root, ignore_errors=True)
    work_root.mkdir(parents=True, exist_ok=True)

    positive = []
    for name in POSITIVE_CASES:
        case_path = SELFTEST_DIR / "cases" / name
        positive.append(run_positive(case_path, work_root / case_path.stem, args.runs))

    spec_negative = []
    for name, fragment in SPEC_NEGATIVES:
        spec_negative.append(run_spec_negative(SELFTEST_DIR / "cases" / "negative" / name, fragment))

    language_negative = run_language_negative(SELFTEST_DIR / "cases" / "negative" / "negative_wrong_language.json")

    shutil.rmtree(work_root, ignore_errors=True)

    status = "pass"
    if (
        any(entry["status"] == "fail" for entry in positive)
        or any(entry["status"] == "fail" for entry in spec_negative)
        or language_negative["status"] == "fail"
    ):
        status = "fail"

    report = {
        "package": "figure-label-bilingual",
        "runs_per_case": args.runs,
        "positive_cases": positive,
        "negative_cases": spec_negative + [language_negative],
        "summary": {
            "cases": len(positive),
            "runs": len(positive) * args.runs,
            "deterministic": all(entry["deterministic"] for entry in positive),
            "status": status,
        },
    }
    spec.write_json(args.report, report)
    print(
        json.dumps(
            {
                "summary": report["summary"],
                "cases": [
                    {"case_id": entry["case_id"], "status": entry["status"], "deterministic": entry["deterministic"]}
                    for entry in positive
                ],
                "negative": [{"case": entry["case"], "status": entry["status"]} for entry in report["negative_cases"]],
                "report": args.report,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0 if status == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())