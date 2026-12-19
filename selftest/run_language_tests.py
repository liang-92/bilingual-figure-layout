#!/usr/bin/env python3
"""Language-dimension regression tests.

The contradiction this settles: `language_compliance` used to be computed from
"font family ok + some CJK present", which cannot fail when a bilingual figure is
submitted for an en-only case. The check is now an exact set match per label.

Two runs:

1. en-only case, en-only output  -> must pass;
2. en-only case, bilingual output (language version rewritten to `en`, Chinese
   text left in place) -> must fail on `languages/*`.

Usage:
    python selftest/run_language_tests.py [--report <path outside package>]
"""

import argparse
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile

PACKAGE_ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PACKAGE_ROOT))

import label_check  # noqa: E402
import run_case  # noqa: E402


def _render(case, out):
    run_case.run(str(case), str(out), want_png=False)


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", default=str(pathlib.Path(tempfile.gettempdir()) / "figure-label-bilingual_selftest" / "language_report.json"))
    args = parser.parse_args(argv)

    en_case = PACKAGE_ROOT / "selftest" / "cases" / "en_only.json"
    bi_case = PACKAGE_ROOT / "selftest" / "cases" / "bilingual.json"

    results = []
    with tempfile.TemporaryDirectory() as tmp:
        tmp = pathlib.Path(tmp)
        en_out = tmp / "en"
        _render(en_case, en_out)
        en_report = label_check.check(str(en_case), en_out)
        results.append(
            {
                "id": "en_only_output",
                "status": en_report["status"],
                "language_failed": en_report["summary"]["language_failed"],
                "expected": "pass",
                "verdict": "pass" if en_report["status"] == "pass" else "fail",
            }
        )

        bi_out = tmp / "bi"
        _render(bi_case, bi_out)
        mutated = tmp / "bi_as_en"
        shutil.copytree(bi_out, mutated)
        manifest_path = mutated / "manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        figures = manifest.get("figures") or manifest.get("outputs") or []
        for entry in figures:
            svg = pathlib.Path(entry["svg"])
            text = svg.read_text(encoding="utf-8").replace(
                'data-language-version="bilingual"', 'data-language-version="en"'
            )
            svg.write_text(text, encoding="utf-8")
            entry["svg"] = str(mutated / "figures" / svg.name)
            if entry.get("png"):
                entry["png"] = str(mutated / "figures" / pathlib.Path(entry["png"]).name)
        manifest["figures"] = figures
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

        mixed_report = label_check.check(str(en_case), mutated)
        failed_language = [name for name in mixed_report["summary"]["language_failed"]]
        results.append(
            {
                "id": "bilingual_output_for_en_case",
                "status": mixed_report["status"],
                "language_failed": failed_language,
                "detail": [
                    check for check in mixed_report["languages"] if check["status"] == "fail"
                ][:2],
                "expected": "fail on languages/*",
                "verdict": "pass" if mixed_report["status"] == "fail" and failed_language else "fail",
            }
        )

    ok = all(item["verdict"] == "pass" for item in results)
    report = {
        "results": results,
        "summary": {
            "status": "pass" if ok else "fail",
            "conclusion": "language_compliance now means 'exact required language set'; the naive arm "
            "passes it because it writes only the required languages, not because the check is lax",
        },
    }
    path = pathlib.Path(args.report)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    for item in results:
        print("%-32s %-5s %s" % (item["id"], item["status"], item["language_failed"]))
    print(json.dumps(report["summary"], ensure_ascii=False, indent=2))
    print("report:", path)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())