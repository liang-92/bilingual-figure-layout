#!/usr/bin/env python3
"""Controlled scripted baseline: naive translate + fixed 10 pt, no wrap, vs the verified path.

Both arms are rendered to real files and measured by the same label_check.py, so
the numbers describe artefacts.  The naive arm is a simulation of a rushed
workflow (word-by-word translation, qualifiers dropped, one fixed font size, no
wrapping); it is not an evaluation of any particular translation model or
agent.  No real agent arm is executed: the report is a non-agent scripted
baseline and the gain is not an agent gain.

The default report is written outside the package (system temp dir).  The
frozen snapshot shipped at the package root is reproduced byte-for-byte with:
    python -B baseline_compare.py --case selftest/cases/long_label.json \
        --workdir /tmp/g04_gain_work --report gain_report.json

Usage:
    python baseline_compare.py --case case.json --workdir tmp/baseline [--report <path>]

Exit codes: 0 report written, 2 case rejected.
"""

import argparse
import json
import pathlib
import shutil
import sys
import tempfile

PACKAGE_ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(PACKAGE_ROOT))

import label_check  # noqa: E402
import render_labels  # noqa: E402
import run_case  # noqa: E402
from lib import layout_solver, naive_translate, scripts, spec  # noqa: E402

DEFAULT_REPORT = pathlib.Path(tempfile.gettempdir()) / "figure-label-bilingual_selftest" / "gain_report.json"

NAIVE_TYPOGRAPHY = {
    "font_size_ladder_pt": [10],
    "max_lines": 1,
    "min_font_size_pt": 10,
    "strict_max_lines": True,
}


def capacity_rate(case, typography):
    """Share of required labels that the given typography can actually place.

    Measured on the *required* text, so a workflow cannot buy "it fits" by
    shortening or translating the label away.
    """
    version = case["language_version"]
    size = layout_solver.pt_to_px(typography["font_size_ladder_pt"][0], typography["dpi"])
    ratio = typography["line_height_ratio"]
    total = 0
    fitted = 0
    for label in case["labels"]:
        box = [float(value) for value in label["box"]]
        inner_w = box[2] - 2 * typography["padding_px"]
        inner_h = box[3] - 2 * typography["padding_px"]
        for language in spec.required_languages(version):
            text = spec.expected_text(label, language)
            if not text:
                continue
            total += 1
            lines = layout_solver.wrap_runs(
                scripts.parse(str(text)),
                size,
                inner_w,
                typography["max_lines"],
                typography["text_width_safety"],
            )
            if lines and len(lines) * size * ratio <= inner_h:
                fitted += 1
    return round(fitted / float(total), 4) if total else 0.0


def rates(report):
    targets = 0
    exact = 0
    text_number_symbol_pass = 0
    text_number_symbol_total = 0
    for label in report["labels"]:
        for payload in label["languages"].values():
            targets += 1
            for check in payload["checks"]:
                if check["name"] in ("exact_text", "numbers", "scripts", "protected_tokens"):
                    text_number_symbol_total += 1
                    if check["status"] == "pass":
                        text_number_symbol_pass += 1
                if check["name"] == "exact_text" and check["status"] == "pass":
                    exact += 1
    # Language compliance is the exact-set check (`languages/*`), not "some CJK text
    # exists": an en-only case carrying a Chinese line fails it, as the language
    # regression run shows.
    language_checks = report.get("languages") or []
    language_pass = sum(1 for check in language_checks if check["status"] == "pass")
    structure_checks = report["structure"]
    structure = sum(1 for check in structure_checks if check["status"] == "pass") / float(len(structure_checks))
    layout_checks = report["layout"]
    layout = sum(1 for check in layout_checks if check["status"] == "pass") / float(len(layout_checks))
    return {
        "text_accuracy": round(exact / float(targets), 4) if targets else 0.0,
        "text_number_symbol_accuracy": (
            round(text_number_symbol_pass / float(text_number_symbol_total), 4)
            if text_number_symbol_total
            else 0.0
        ),
        "layout_readability": round(layout, 4),
        "structure_preserved": round(structure, 4),
        "language_compliance": round(language_pass / float(len(language_checks)), 4) if language_checks else 0.0,
        "targets": targets,
    }


def naive_case(case, path):
    clone = json.loads(json.dumps(case))
    clone["typography"] = dict(clone.get("typography") or {}, **NAIVE_TYPOGRAPHY)
    for label in clone["labels"]:
        if "target_zh" in label:
            translated = naive_translate.naive_zh(str(label.get("target_en") or label.get("original")))
            label["target_zh"] = translated or str(label.get("original") or "")
        if "target_en" in label:
            label["target_en"] = naive_translate.naive_en(str(label["target_en"]))
    spec.write_json(path, clone)
    return path


def compare(case_path, workdir, report_path=None):
    case = spec.load_case(case_path)
    workdir = pathlib.Path(workdir)
    if workdir.exists():
        shutil.rmtree(workdir)
    workdir.mkdir(parents=True)

    skill_out = workdir / "skill"
    run_case.run(str(case_path), skill_out, want_png=False)
    skill_report = label_check.check(str(case_path), skill_out)

    naive_case_path = naive_case(case, workdir / "naive_case.json")
    naive_out = workdir / "naive"
    render_labels.render(str(naive_case_path), naive_out, want_png=False)
    naive_report = label_check.check(str(case_path), naive_out)

    skill_rates = rates(skill_report)
    naive_rates = rates(naive_report)

    # Layout is compared as typographic capacity on the required text, because the naive
    # arm shortens its labels and would otherwise appear to fit perfectly.
    skill_typography = spec.resolve_typography(case)
    skill_rates["layout_readability"] = capacity_rate(case, skill_typography)
    naive_rates["layout_readability"] = capacity_rate(case, dict(skill_typography, **NAIVE_TYPOGRAPHY))
    gain = {
        key: round(skill_rates[key] - naive_rates[key], 4)
        for key in (
            "text_accuracy",
            "text_number_symbol_accuracy",
            "layout_readability",
            "structure_preserved",
            "language_compliance",
        )
    }
    no_difference_reason = {}
    if gain["language_compliance"] == 0:
        no_difference_reason["language_compliance"] = (
            "both arms emit only the languages required by the case; this is an exact-set "
            "contract gate, not a translation-quality score"
        )
    if gain["layout_readability"] == 0:
        no_difference_reason["layout_readability"] = (
            "both typographies place every required label inside its box in this case; the "
            "long-label case is the one that separates the two arms"
        )
    if gain["structure_preserved"] == 0:
        no_difference_reason["structure_preserved"] = (
            "both arms copy the same base figure; this dimension is a hard invariant, so a "
            "zero gain is expected when neither arm alters shapes or arrows"
        )

    report = {
        "case_id": case["case_id"],
        "evaluation_mode": "non_agent_scripted_baseline",
        "agent_arms_executed": False,
        "usage_gain_is_agent_gain": False,
        "honesty_note": (
            "scripted baseline only: both arms are local scripted pipelines (not an LLM or "
            "agent run); gain is the difference between the package pipeline and a naive "
            "translation script, and must not be reported as real agent or platform gain."
        ),
        "simulation_note": (
            "naive arm = word-by-word translation with parenthetical qualifiers and units "
            "dropped, one fixed 10 pt size, single line, no wrapping. Both arms are measured "
            "from the written SVG by label_check.py against the case's required targets."
        ),
        "metric_definitions": {
            "text_accuracy": "exact_text check pass rate over every required language target",
            "text_number_symbol_accuracy": (
                "exact_text + numbers + scripts + protected_tokens check pass rate; covers "
                "characters, numbers, units and superscript/subscript runs"
            ),
            "layout_readability": "share of required labels that fit with the arm's typography",
            "structure_preserved": "shape_digest / shape_count / arrow_count / canvas pass rate",
            "language_compliance": "languages/label:* and languages/case exact-set pass rate",
        },
        "skill": skill_rates,
        "naive": naive_rates,
        "gain": gain,
        "no_difference_reason": no_difference_reason,
        "naive_case_limits": json.loads((naive_out / "manifest.json").read_text(encoding="utf-8"))["limits"],
    }
    if report_path:
        report_path = pathlib.Path(report_path)
        spec.write_json(report_path, report)
        report["report_path"] = str(report_path)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description="Compare naive translation against the verified path")
    parser.add_argument("--case", required=True, nargs="+")
    parser.add_argument("--workdir", default="tmp/baseline")
    parser.add_argument("--report", default=None)
    args = parser.parse_args(argv)

    per_case = []
    try:
        for index, case_path in enumerate(args.case):
            per_case.append(compare(case_path, pathlib.Path(args.workdir) / ("case_%02d" % index), None))
    except spec.SpecError as exc:
        print(json.dumps({"status": "spec_error", "message": str(exc)}, ensure_ascii=False))
        return 2

    aggregate = {"skill": {}, "naive": {}, "gain": {}}
    metric_names = (
        "text_accuracy",
        "text_number_symbol_accuracy",
        "layout_readability",
        "structure_preserved",
        "language_compliance",
    )
    for arm in ("skill", "naive", "gain"):
        for metric in metric_names:
            values = [entry[arm][metric] for entry in per_case]
            aggregate[arm][metric] = round(sum(values) / len(values), 4)

    final = {
        "cases": [entry["case_id"] for entry in per_case],
        "evaluation_mode": "non_agent_scripted_baseline",
        "agent_arms_executed": False,
        "usage_gain_is_agent_gain": False,
        "honesty_note": per_case[0]["honesty_note"],
        "simulation_note": per_case[0]["simulation_note"],
        "metric_definitions": per_case[0]["metric_definitions"],
        "per_case": per_case,
        "aggregate": aggregate,
    }
    report_path = pathlib.Path(args.report) if args.report else DEFAULT_REPORT
    for entry in per_case:
        entry["report_path"] = str(args.report if args.report else report_path)
    spec.write_json(report_path, final)
    print(
        json.dumps(
            {"cases": final["cases"], "aggregate": aggregate, "report": str(report_path)},
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())