#!/usr/bin/env python3
"""Self test for the label skill: four mock cases x three runs plus negatives.

Each run executes the real pipeline (diff table -> typography solve -> render ->
label_check -> result.json -> contract) in a temporary directory outside the
package, then removes it. The JSON report is written outside the package too, so
running the test never rewrites a file that ships in the submission.

Negative fixtures cover the three ways this task usually breaks:
1. a bilingual case missing one translation (validator must refuse to guess);
2. a zero-width label box (validator must refuse to guess);
3. a zh case whose "Chinese" target is still English (label_check must fail it).

Usage:
    python selftest/run_selftest.py [--runs 3] [--report <path outside package>]
Exit codes: 0 all as expected, 1 otherwise.
"""

import argparse
import json
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone

SELFTEST_DIR = pathlib.Path(__file__).resolve().parent
PACKAGE_ROOT = SELFTEST_DIR.parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(PACKAGE_ROOT))

import label_check  # noqa: E402
import render_labels  # noqa: E402
import run_case  # noqa: E402
from lib import spec  # noqa: E402

REPORT_ROOT = pathlib.Path(tempfile.gettempdir()) / "figure-label-bilingual_selftest"
DEFAULT_REPORT = REPORT_ROOT / "test_report.json"

POSITIVE_CASES = ("bilingual.json", "mono_zh.json", "long_label.json", "long_label_unicode.json")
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
                "evidence": payload["result"].get("evidence"),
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


def check_trace_order(entries):
    """Require the literal four-stage order and exactly one selected stage."""
    details = []
    ok = True
    expected = ["fit", "wrap", "shrink", "overflow"]
    for entry in entries:
        attempts = entry.get("degrade_attempts") or []
        sequence = [stage.get("stage") for stage in attempts]
        selected = [bool(stage.get("selected")) for stage in attempts]
        good = sequence == expected and sum(selected) == 1
        ok = ok and good
        details.append(
            {
                "label_id": entry.get("label_id"),
                "sequence": sequence,
                "selected": selected,
                "status": "pass" if good else "fail",
            }
        )
    return bool(entries) and ok, details


def run_evidence_contract(case_path, workdir):
    """Read the two intermediate reports and the SVG back, not just the verdict."""
    out_dir = workdir / ("evidence_" + case_path.stem)
    payload = run_case.run(case_path, out_dir)
    try:
        audit = json.loads((out_dir / "label_audit.json").read_text(encoding="utf-8"))
        layout = json.loads((out_dir / "layout_report.json").read_text(encoding="utf-8"))
        svg_path = payload["result"]["artefacts"].get("svg")
        if svg_path:
            svg_path = pathlib.Path(svg_path)
            if not svg_path.is_absolute():
                svg_path = out_dir / svg_path
        svg_text = pathlib.Path(svg_path).read_text(encoding="utf-8") if svg_path else ""
        checks = []

        def add(name, ok, expected, actual):
            checks.append({"name": name, "status": "pass" if ok else "fail", "expected": expected, "actual": actual})

        stamp = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
        add("evidence/schema_versions", audit.get("schema_version") == "1.0" and layout.get("schema_version") == "1.0", "1.0", [audit.get("schema_version"), layout.get("schema_version")])
        add("evidence/utc_timestamps", bool(stamp.match(str(audit.get("generated_at_utc")))) and bool(stamp.match(str(layout.get("generated_at_utc")))), "UTC YYYY-MM-DDTHH:MM:SSZ", [audit.get("generated_at_utc"), layout.get("generated_at_utc")])
        add("svg/text_not_outlined", "<text" in svg_text and "<image" not in svg_text, "text elements, no raster image", {"text": svg_text.count("<text"), "image": svg_text.count("<image")})
        audited = audit.get("entries") or []
        needs_scripts = any("^{" in str(entry.get("target", "")) or "_{" in str(entry.get("target", "")) for entry in audited)
        add("svg/tspan_scripts", (not needs_scripts) or ("<tspan" in svg_text and 'data-script="sup"' in svg_text), "tspan only when the target has script markup", {"tspan": svg_text.count("<tspan"), "sup": svg_text.count('data-script="sup"'), "needed": needs_scripts})
        entries = layout.get("entries") or []
        add("layout/coordinates_match", bool(entries) and all(entry.get("coordinates_match") is True for entry in entries), "all text coordinates match primitives", sum(1 for entry in entries if entry.get("coordinates_match") is True))
        add("layout/line_spacing_match", all(entry.get("line_spacing_match") is not False for entry in entries), "line spacing equals solved line height where multi-line", sum(1 for entry in entries if (entry.get("line_spacing") or {})))
        sequence_ok, stages = check_trace_order(entries)
        add("layout/four_stage_trace", sequence_ok, "each label exactly fit,wrap,shrink,overflow with one selected", stages)
        tampered = json.loads(json.dumps(entries))
        if tampered and tampered[0].get("degrade_attempts"):
            tampered[0]["degrade_attempts"] = list(reversed(tampered[0]["degrade_attempts"]))
        tampered_ok, tampered_details = check_trace_order(tampered)
        add(
            "layout/four_stage_trace_reordered_rejected",
            not tampered_ok,
            "a reversed stage sequence must fail",
            tampered_details,
        )
        audited = audit.get("entries") or []
        add("audit/character_exact", bool(audited) and all((entry.get("char_check") or {}).get("exact_output_target") is True for entry in audited), "all output strings exact", sum(1 for entry in audited if (entry.get("char_check") or {}).get("exact_output_target") is True))
        return {
            "case": case_path.name,
            "checks": checks,
            "status": "pass" if all(check["status"] == "pass" for check in checks) else "fail",
        }
    finally:
        shutil.rmtree(out_dir, ignore_errors=True)


def run_bitmap_contract(workdir):
    """Exercise the organizer-local bitmap branch and its two reports."""
    root = workdir / "bitmap_contract"
    shutil.rmtree(root, ignore_errors=True)
    root.mkdir(parents=True, exist_ok=True)
    try:
        from PIL import Image, ImageDraw
    except ImportError as exc:
        return {"case": "bitmap_contract", "status": "skip", "reason": "Pillow unavailable: %s" % exc}
    image = Image.new("RGB", (400, 220), "white")
    ImageDraw.Draw(image).text((30, 40), "Tumor cell 37 C", fill="black")
    image.save(root / "original.png")
    case = {
        "case_id": "g04-selftest-bitmap",
        "input_files": [{"path": "original.png"}],
        "output_contract": {
            "figure": {"type": "path", "required": True, "value": "figure.png"},
            "labels_check": {"type": "path", "required": True, "value": "labels_check.json"},
        },
    }
    plan = {
        "language_version": "en",
        "labels": [
            {
                "label_id": "L1",
                "box": [20, 20, 300, 80],
                "original": "Tumor cell 37 C",
                "target": "Tumour cell 37 °C",
                "language": "en",
                "lines": 1,
            }
        ],
    }
    (root / "case.json").write_text(json.dumps(case, ensure_ascii=False, indent=2), encoding="utf-8")
    (root / "labels_plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    out = root / "out"
    payload = run_case.run(root / "case.json", out)
    checks = []
    for name in ("label_audit.json", "layout_report.json", "labels_check.json", "result.json"):
        checks.append({"name": "file/" + name, "status": "pass" if (out / name).is_file() else "fail"})
    for name in ("label_audit.json", "layout_report.json"):
        path = out / name
        if path.is_file():
            data = json.loads(path.read_text(encoding="utf-8"))
            checks.append(
                {
                    "name": "schema/" + name,
                    "status": "pass"
                    if data.get("schema_version") == "1.0" and re.match(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$", str(data.get("generated_at_utc")))
                    else "fail",
                }
            )
    checks.append({"name": "contract/pass", "status": "pass" if payload["contract"]["status"] == "pass" else "fail"})
    checks.append({"name": "branch/result_written", "status": "pass" if payload["result"].get("case_id") and payload["result"].get("status") in ("partial", "ok", "fail") else "fail"})
    shutil.rmtree(root, ignore_errors=True)
    return {
        "case": "bitmap_contract",
        "status": "pass" if all(check["status"] == "pass" for check in checks) else "fail",
        "checks": checks,
    }


def run_spec_negative(case_path, expected_fragment, work_root):
    out = work_root / "_neg"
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


def run_language_negative(case_path, work_root):
    out = work_root / "_lang"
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


def run_duplicate_label_probe(work_root):
    """The CLI must reject a duplicate label_id with rc=2 and name the label."""
    case = json.loads((SELFTEST_DIR / "cases" / "bilingual.json").read_text(encoding="utf-8"))
    case["case_id"] = "g04-duplicate-label"
    case["labels"][1]["label_id"] = case["labels"][0]["label_id"]
    case_path = work_root / "duplicate_label.json"
    out_dir = work_root / "duplicate_label_out"
    spec.write_json(case_path, case)
    command = [sys.executable, "-B", str(PACKAGE_ROOT / "render_labels.py"), "--case", str(case_path), "--out", str(out_dir)]
    completed = subprocess.run(command, cwd=str(PACKAGE_ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace")
    observed = (completed.stdout or "") + (completed.stderr or "")
    label_id = case["labels"][0]["label_id"]
    ok = completed.returncode == 2 and ("%s: duplicate label_id" % label_id) in observed
    shutil.rmtree(out_dir, ignore_errors=True)
    return {
        "exit_code": completed.returncode,
        "expected": "rc=2 and %s: duplicate label_id" % label_id,
        "observed": observed.strip()[-800:],
        "status": "pass" if ok else "fail",
    }


def build_reconciliation(report):
    files = sorted(path for path in PACKAGE_ROOT.rglob("*") if path.is_file())
    total_bytes = sum(path.stat().st_size for path in files)
    binary = 0
    for path in files:
        try:
            head = path.read_bytes()[:4096]
        except OSError:
            continue
        if b"\x00" in head:
            binary += 1
    submission = PACKAGE_ROOT / "SUBMISSION.md"
    text = submission.read_text(encoding="utf-8") if submission.is_file() else ""
    runs_claim = re.search(r"(\d+)\s*次运行", text)
    cases_claim = re.search(r"(\d+)\s*案例", text)
    file_claim = re.search(r"对账口径[^\n]*?(\d+)\s*文件\s*/\s*([\d,]+)\s*字节", text)
    measured = {
        "files": len(files),
        "bytes": total_bytes,
        "text_files": len(files) - binary,
        "binary_files": binary,
        "scope": "all files in package",
    }
    claims = {
        "runs": int(runs_claim.group(1)) if runs_claim else None,
        "cases": int(cases_claim.group(1)) if cases_claim else None,
        "deterministic": "deterministic=true" in text or "deterministic: true" in text,
        "files": int(file_claim.group(1)) if file_claim else None,
        "bytes": int(file_claim.group(2).replace(",", "")) if file_claim else None,
    }
    summary = report["summary"]
    checks = {
        "runs": claims["runs"] == summary["runs"],
        "cases": claims["cases"] == summary["cases"],
        "deterministic": (not claims["deterministic"]) or summary["deterministic"],
        "files": claims["files"] == measured["files"],
        "bytes": claims["bytes"] == measured["bytes"],
    }
    match = all(checks.values())
    return {
        "checked_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "measured": measured,
        "submission_claims": claims,
        "checks": checks,
        "match": match,
        "package_match": match,
        "selftest_claims": {
            "cases": summary["cases"],
            "runs": summary["runs"],
            "deterministic": summary["deterministic"],
            "evidence_cases": summary["evidence_cases"],
            "bitmap_contract": summary["bitmap_contract"],
            "degrade_probe": summary["degrade_probe"],
        },
    }


def run_degrade_probe(workdir):
    """Exercise the shrink and overflow rungs on one tight bilingual label."""
    base = {
        "case_id": "g04-degrade-probe",
        "task": "label_fix",
        "language_version": "bilingual",
        "canvas": {"width_px": 520, "height_px": 320},
        "background": "#FFFFFF",
        "base_figure": {
            "shapes": [
                {"kind": "rect", "x": 20, "y": 20, "w": 480, "h": 280, "rx": 4, "fill": "#FAFCFE", "stroke": "#C7D5E2", "stroke_width": 1, "panel_id": "a", "role": "panel"}
            ],
            "protect_rects": [],
        },
        "labels": [
            {
                "label_id": "T1",
                "panel_id": "a",
                "box": [40, 60, 110, 90],
                "original": "Tumor-infiltrating CD8+ T cell (in vivo, pH 7.4, 37 °C)",
                "target_en": "Tumour-infiltrating CD8+ T cell (in vivo, pH 7.4, 37 °C)",
                "target_zh": "肿瘤浸润性CD8+ T细胞（体内，pH 7.4，37 °C）",
                "defect_type": "long_label",
            }
        ],
        "typography": {"font_size_ladder_pt": [10, 9, 8, 7], "max_lines": 2},
        "output_contract": {
            "required_fields": {
                "case_id": "string",
                "labels": "list",
                "dimensions": "object",
                "limits": "list",
            }
        },
    }
    results = {}
    for name, box in (("shrink", [40, 60, 110, 90]), ("overflow", [40, 60, 80, 34])):
        case = json.loads(json.dumps(base))
        case["case_id"] = "g04-degrade-" + name
        case["labels"][0]["box"] = box
        case_path = workdir / ("degrade_%s.json" % name)
        case_path.write_text(json.dumps(case, ensure_ascii=False, indent=2), encoding="utf-8")
        out_dir = workdir / ("degrade_%s" % name)
        payload = run_case.run(case_path, out_dir)
        layout = json.loads((out_dir / "layout_report.json").read_text(encoding="utf-8"))
        entry = (layout.get("entries") or [{}])[0]
        results[name] = {
            "strategy": entry.get("strategy"),
            "overflow": entry.get("overflow"),
            "requires_human": entry.get("requires_human"),
            "font_size_px": entry.get("font_size_px"),
            "line_count": entry.get("line_count"),
            "result_status": payload["result"]["status"],
            "limits": payload["result"]["limits"],
            "layout_summary": layout.get("summary"),
        }
        shutil.rmtree(out_dir, ignore_errors=True)
    expected = results["shrink"]["strategy"] == "shrink" and results["overflow"]["strategy"] == "overflow" and results["overflow"]["requires_human"] is True
    return {"status": "pass" if expected else "fail", "cases": results}


def main(argv=None):
    parser = argparse.ArgumentParser(description="Run the label skill self test")
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--report", default=str(DEFAULT_REPORT))
    args = parser.parse_args(argv)

    report_path = pathlib.Path(args.report).expanduser().resolve()
    try:
        report_path.relative_to(PACKAGE_ROOT)
    except ValueError:
        pass
    else:
        print("--report must stay outside the package: %s" % report_path, file=sys.stderr)
        return 2

    work_root = pathlib.Path(tempfile.mkdtemp(prefix="figure-label-bilingual_selftest_"))

    positive = []
    for name in POSITIVE_CASES:
        case_path = SELFTEST_DIR / "cases" / name
        positive.append(run_positive(case_path, work_root / case_path.stem, args.runs))

    evidence_contract = []
    for name in POSITIVE_CASES:
        case_path = SELFTEST_DIR / "cases" / name
        evidence_contract.append(run_evidence_contract(case_path, work_root))

    spec_negative = []
    for name, fragment in SPEC_NEGATIVES:
        spec_negative.append(run_spec_negative(SELFTEST_DIR / "cases" / "negative" / name, fragment, work_root))

    language_negative = run_language_negative(
        SELFTEST_DIR / "cases" / "negative" / "negative_wrong_language.json", work_root
    )
    duplicate_probe = run_duplicate_label_probe(work_root)
    bitmap_contract = run_bitmap_contract(work_root)
    degrade_probe = run_degrade_probe(work_root)

    shutil.rmtree(work_root, ignore_errors=True)

    status = "pass"
    if (
        any(entry["status"] == "fail" for entry in positive)
        or any(entry["status"] == "fail" for entry in evidence_contract)
        or any(entry["status"] == "fail" for entry in spec_negative)
        or language_negative["status"] == "fail"
        or duplicate_probe["status"] == "fail"
        or bitmap_contract["status"] == "fail"
        or degrade_probe["status"] == "fail"
    ):
        status = "fail"

    report = {
        "package": "figure-label-bilingual",
        "runs_per_case": args.runs,
        "positive_cases": positive,
        "evidence_contract": evidence_contract,
        "bitmap_contract": bitmap_contract,
        "degrade_probe": degrade_probe,
        "duplicate_label_probe": duplicate_probe,
        "negative_cases": spec_negative + [language_negative],
        "summary": {
            "cases": len(positive),
            "runs": len(positive) * args.runs,
            "deterministic": all(entry["deterministic"] for entry in positive),
            "evidence_cases": len(evidence_contract),
            "evidence_failed": [entry["case"] for entry in evidence_contract if entry["status"] == "fail"],
            "bitmap_contract": bitmap_contract["status"],
            "degrade_probe": degrade_probe["status"],
            "duplicate_label_probe": duplicate_probe["status"],
            "status": status,
        },
    }
    reconciliation = build_reconciliation(report)
    report["reconciliation"] = reconciliation
    if not reconciliation["match"]:
        status = "fail"
        report["summary"]["status"] = "fail"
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
                "evidence": [{"case": entry["case"], "status": entry["status"]} for entry in evidence_contract],
                "bitmap_contract": bitmap_contract["status"],
                "degrade_probe": degrade_probe["status"],
                "reconciliation": report["reconciliation"],
                "report": args.report,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0 if status == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())