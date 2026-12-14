#!/usr/bin/env python3
"""Character-level label verification plus structure preservation check.

Usage:
    python label_check.py --case case.json --out out/ [--report out/label_check.json]

What is compared, for every label and every required language:
- the exact character sequence, including spaces, upper/lower case and scripts;
- super/subscript runs, so a lost ^{6} is a failure, not a cosmetic difference;
- significant numbers, so 7.4 does not silently become 7.40 or 74;
- protected tokens (pH 7.4, 37 °C, mean ± SD, n = 3, in vivo ...);
- the font family and font size that actually landed in the file.

Structure is checked separately: the base shape digest must be unchanged, so the
non-target graphics and the arrow relations cannot be redrawn.

Exit codes:
    0  every check passed
    1  at least one check failed
    2  artefacts missing
"""

import argparse
import json
import pathlib
import sys

PACKAGE_ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(PACKAGE_ROOT))

from lib import layout_solver, scripts, spec, svg_probe, textmetrics  # noqa: E402


def _check(name, ok, expected, actual, detail=None):
    payload = {
        "name": name,
        "status": "pass" if ok else "fail",
        "expected": expected,
        "actual": actual,
    }
    if detail:
        payload["detail"] = detail
    return payload


def _font_stack(names):
    return ", ".join("'%s'" % name if " " in name else name for name in names)


def check(case_path, out_dir, report_path=None):
    case = spec.load_case(case_path)
    typography = spec.resolve_typography(case)
    out_dir = pathlib.Path(out_dir)
    # The case is authoritative: expected text always comes from the case file, never
    # from a label table found in the output directory.  A stale or self-invented
    # table then shows up as a failure instead of silently validating itself.
    label_diff = spec.build_label_diff(case)
    stored_diff = json.loads((out_dir / "label_diff.json").read_text(encoding="utf-8"))
    invariants = json.loads((out_dir / "invariants.json").read_text(encoding="utf-8"))
    layout = json.loads((out_dir / "layout_params.json").read_text(encoding="utf-8"))
    manifest = json.loads((out_dir / "manifest.json").read_text(encoding="utf-8"))
    svg_path = manifest["artefacts"].get("svg")
    if not svg_path or not pathlib.Path(svg_path).exists():
        raise SystemExit("no SVG artefact to check: run render_labels.py on a vector base first")

    probe = svg_probe.probe(svg_path)
    grouped = svg_probe.texts_by_label(probe)
    ladder_px = {layout_solver.pt_to_px(pt, typography["dpi"]) for pt in typography["font_size_ladder_pt"]}
    expected_font = {"zh": _font_stack(typography["font_family_zh"]), "en": _font_stack(typography["font_family_en"])}

    structure_checks = [
        _check(
            "artefacts/label_diff_matches_case",
            stored_diff.get("labels") == json.loads(json.dumps(label_diff["labels"])),
            "label_diff.json built from this case",
            "matches" if stored_diff.get("labels") == json.loads(json.dumps(label_diff["labels"])) else "differs",
            detail=None
            if stored_diff.get("labels") == json.loads(json.dumps(label_diff["labels"]))
            else "the rendered label table does not match the case targets",
        ),
        _check("structure/shape_digest", invariants["shape_digest"] == probe["shape_digest"],
               invariants["shape_digest"], probe["shape_digest"]),
        _check("structure/shape_count", invariants["shape_count"] == probe["shape_count"],
               invariants["shape_count"], probe["shape_count"]),
        _check("structure/arrow_count", invariants["arrow_count"] == probe["arrow_count"],
               invariants["arrow_count"], probe["arrow_count"]),
        _check("structure/canvas",
               [invariants["canvas"]["width_px"], invariants["canvas"]["height_px"]] == [probe["root"]["width"], probe["root"]["height"]],
               [invariants["canvas"]["width_px"], invariants["canvas"]["height_px"]],
               [probe["root"]["width"], probe["root"]["height"]]),
        _check("structure/language_version", case["language_version"] == probe["root"]["language_version"],
               case["language_version"], probe["root"]["language_version"]),
    ]

    label_reports = []
    for entry in label_diff["labels"]:
        label_id = entry["label_id"]
        per_language = {}
        for language, payload in entry["languages"].items():
            texts = grouped.get((label_id, language), [])
            rendered_marked = "".join(text["marked"] for text in texts)
            rendered_runs = []
            for text in texts:
                rendered_runs.extend(text["runs"])
            expected_marked = payload["canonical"]
            checks = []

            checks.append(_check("presence", bool(texts), "one or more text elements",
                                 "%d element(s)" % len(texts)))
            checks.append(_check("exact_text", expected_marked == rendered_marked, expected_marked, rendered_marked))

            expected_scripts = [(run["script"], run["text"]) for run in scripts.parse(payload["target"]) if run["script"] != "normal"]
            actual_scripts = [(run["script"], run["text"]) for run in rendered_runs if run["script"] != "normal"]
            checks.append(_check("scripts", expected_scripts == actual_scripts, expected_scripts, actual_scripts))

            expected_numbers = scripts.significant_numbers(payload["target"])
            actual_numbers = scripts.significant_numbers(rendered_marked)
            checks.append(_check("numbers", expected_numbers == actual_numbers, expected_numbers, actual_numbers))

            expected_tokens = payload["protected_tokens"]
            actual_plain = scripts.plain(rendered_marked)
            missing_tokens = [token for token in expected_tokens if token not in actual_plain]
            checks.append(
                _check(
                    "protected_tokens",
                    not missing_tokens,
                    expected_tokens,
                    expected_tokens if not missing_tokens else missing_tokens,
                    detail="missing scientific qualifiers" if missing_tokens else None,
                )
            )

            families = {text["font_family"] for text in texts if text["font_family"]}
            checks.append(
                _check("font_family", families == {expected_font[language]}, expected_font[language], sorted(families))
            )

            bad_sizes = sorted(
                {text["size"] for text in texts if not any(abs(text["size"] - allowed) <= 0.05 for allowed in ladder_px)}
            )
            checks.append(
                _check("font_size_ladder", not bad_sizes, sorted(ladder_px), sorted({text["size"] for text in texts}),
                       detail=None if not bad_sizes else "sizes outside the configured ladder")
            )

            if language == "zh":
                has_cjk = any(textmetrics.is_cjk(ch) for ch in actual_plain)
                checks.append(_check("language_script", has_cjk, "CJK characters present", has_cjk))

            glyphs = textmetrics.missing_glyphs(actual_plain, typography["font_family_" + language])
            checks.append(
                _check(
                    "glyphs",
                    glyphs["complete"],
                    "every code point has a glyph in the declared font stack",
                    {"missing_count": len(glyphs["missing"]), "fonts_checked": glyphs["fonts_checked"]},
                    detail={"missing": glyphs["missing"][:20]},
                )
            )

            per_language[language] = {
                "expected": payload["target"],
                "rendered": rendered_marked,
                "char_diff": scripts.char_diff(expected_marked, rendered_marked),
                "checks": checks,
                "status": "pass" if all(check["status"] == "pass" for check in checks) else "fail",
            }

        label_reports.append(
            {
                "label_id": label_id,
                "panel_id": entry.get("panel_id"),
                "defect_type": entry.get("defect_type"),
                "languages": per_language,
                "status": "pass" if all(item["status"] == "pass" for item in per_language.values()) else "fail",
            }
        )

    # Language set is checked as an exact match, not as "some CJK text is present":
    # an en-only case that carries a Chinese translation is a defect, not a bonus.
    language_checks = []
    actual_languages = {}
    for text in probe["texts"]:
        if text.get("label_id") and text.get("lang"):
            actual_languages.setdefault(text["label_id"], set()).add(text["lang"])
    case_languages = set()
    for entry in label_diff["labels"]:
        expected = set(entry["languages"].keys())
        case_languages |= expected
        actual = actual_languages.get(entry["label_id"], set())
        extra = sorted(actual - expected)
        missing = sorted(expected - actual)
        language_checks.append(
            _check(
                "languages/label:%s" % entry["label_id"],
                actual == expected,
                sorted(expected),
                sorted(actual),
                detail=None if not (extra or missing) else {"extra": extra, "missing": missing},
            )
        )
    required = set(spec.required_languages(case["language_version"]))
    observed = set()
    for languages in actual_languages.values():
        observed |= languages
    language_checks.append(
        _check(
            "languages/case",
            observed == required,
            sorted(required),
            sorted(observed),
            detail=None if observed == required else {"extra": sorted(observed - required), "missing": sorted(required - observed)},
        )
    )

    layout_checks = []
    overlaps = layout.get("overlaps") or []
    layout_checks.append(_check("layout/overlaps", not overlaps, 0, len(overlaps), detail=overlaps or None))
    for label in layout["labels"]:
        box = label["box"]
        bbox = label["text_bbox"]
        inside = (
            bbox["x"] >= box[0] - 0.5
            and bbox["y"] >= box[1] - 0.5
            and bbox["x"] + bbox["w"] <= box[0] + box[2] + 0.5
            and bbox["y"] + bbox["h"] <= box[1] + box[3] + 0.5
        )
        layout_checks.append(
            _check("layout/inside_box:%s" % label["label_id"], inside, box, bbox)
        )

    labels_failed = [entry["label_id"] for entry in label_reports if entry["status"] == "fail"]
    structure_failed = [check["name"] for check in structure_checks if check["status"] == "fail"]
    layout_failed = [check["name"] for check in layout_checks if check["status"] == "fail"]
    language_failed = [check["name"] for check in language_checks if check["status"] == "fail"]
    failed = bool(labels_failed or structure_failed or layout_failed or language_failed)

    report = {
        "case_id": case["case_id"],
        "language_version": case["language_version"],
        "labels": label_reports,
        "structure": structure_checks,
        "layout": layout_checks,
        "languages": language_checks,
        "dropped_qualifiers_vs_original": label_diff.get("dropped_qualifiers_vs_original", []),
        "summary": {
            "labels": len(label_reports),
            "label_targets": sum(len(entry["languages"]) for entry in label_reports),
            "labels_failed": labels_failed,
            "structure_failed": structure_failed,
            "layout_failed": layout_failed,
            "language_failed": language_failed,
            "status": "fail" if failed else "pass",
        },
        "status": "fail" if failed else "pass",
    }
    report_path = pathlib.Path(report_path) if report_path else out_dir / "label_check.json"
    spec.write_json(report_path, report)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description="Verify labels character by character and structure by digest")
    parser.add_argument("--case", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--report", default=None)
    args = parser.parse_args(argv)

    report = check(args.case, args.out, args.report)
    print(
        json.dumps(
            {
                "status": report["status"],
                "summary": report["summary"],
                "report": args.report or str(pathlib.Path(args.out) / "label_check.json"),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0 if report["status"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())