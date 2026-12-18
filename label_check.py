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
import re
import sys

PACKAGE_ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(PACKAGE_ROOT))

from lib import layout_solver, scripts, spec, svg_probe, textmetrics  # noqa: E402


def _has_prose_latin_word(text):
    """Detect ordinary Latin-script words that should have been localized.

    Scientific abbreviations and symbols such as MAPs, MMPs, TNF-alpha, CD8+,
    EC50 or mRNA are not prose: they may legitimately appear in a zh target with
    zero CJK characters. A normal word (including a capitalised word such as
    Tumour or cell) is attributable natural-language text and therefore means a
    zh line actually lacks Chinese.
    """
    for token in re.findall(r"[A-Za-z]+", str(text or "")):
        if len(token) < 3:
            continue
        upper = sum(1 for ch in token if ch.isupper())
        lower = sum(1 for ch in token if ch.islower())
        if lower >= 2 and upper <= 1:
            return True
    return False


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
    layout_by_id = {entry["label_id"]: entry for entry in layout.get("labels") or []}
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

            expected_plain = scripts.plain(payload["target"])
            expected_cjk = [ch for ch in expected_plain if textmetrics.is_cjk(ch)]
            prose_latin = _has_prose_latin_word(expected_plain)
            label_layout = layout_by_id.get(label_id) or {"box": [0, 0, 0, 0]}
            layout_family = (label_layout.get("font_family") or {}).get(language)
            layout_stack = (
                _font_stack(layout_family)
                if isinstance(layout_family, (list, tuple))
                else (str(layout_family) if layout_family else None)
            )
            families = {text["font_family"] for text in texts if text["font_family"]}
            symbolic_target = language == "zh" and len(expected_cjk) == 0 and not prose_latin
            if symbolic_target:
                allowed_stacks = {expected_font["zh"], expected_font["en"]}
                if layout_stack:
                    expected_font_value = layout_stack
                    font_ok = families == {layout_stack}
                    declared_font_names = (
                        typography["font_family_en"]
                        if layout_stack == expected_font["en"]
                        else typography["font_family_zh"]
                    )
                else:
                    expected_font_value = sorted(allowed_stacks)
                    font_ok = bool(families) and families <= allowed_stacks
                    declared_font_names = (
                        typography["font_family_en"]
                        if expected_font["en"] in families
                        else typography["font_family_zh"]
                    )
                font_rule = "symbolic_target_allows_shared_symbol_font_stack"
            else:
                expected_font_value = expected_font[language]
                font_ok = families == {expected_font_value}
                declared_font_names = typography["font_family_" + language]
                font_rule = "language_font_stack"
            checks.append(
                _check(
                    "font_family",
                    font_ok,
                    expected_font_value,
                    sorted(families),
                    detail={
                        "rule": font_rule,
                        "target_cjk_chars": len(expected_cjk),
                        "layout_font_stack": layout_stack,
                    },
                )
            )

            bad_sizes = sorted(
                {text["size"] for text in texts if not any(abs(text["size"] - allowed) <= 0.05 for allowed in ladder_px)}
            )
            checks.append(
                _check("font_size_ladder", not bad_sizes, sorted(ladder_px), sorted({text["size"] for text in texts}),
                       detail=None if not bad_sizes else "sizes outside the configured ladder")
            )

            label_box = label_layout.get("box") or [0, 0, 0, 0]
            inner_width = float(label_box[2]) - 2 * typography["padding_px"]
            line_widths = []
            for text in texts:
                width = 0.0
                for run in text["runs"]:
                    factor = 0.72 if run["script"] in ("sup", "sub") else 1.0
                    width += textmetrics.measure_width(
                        run["text"],
                        text["size"] * factor,
                        typography["text_width_safety"],
                        declared_font_names,
                    )
                line_widths.append(round(width, 2))
            widest_line = max(line_widths) if line_widths else 0.0
            checks.append(
                _check(
                    "measured_width_fits",
                    bool(texts) and widest_line <= inner_width + 0.01,
                    round(inner_width, 2),
                    round(widest_line, 2),
                    detail={"line_widths_px": line_widths, "font_stack": declared_font_names},
                )
            )

            if language in ("zh", "en"):
                actual_cjk = [ch for ch in actual_plain if textmetrics.is_cjk(ch)]
                if language == "en":
                    script_ok = not actual_cjk
                    expectation = "no CJK characters in an English line"
                    observed = {"cjk_chars": len(actual_cjk)}
                elif not expected_cjk and prose_latin:
                    script_ok = bool(actual_cjk)
                    expectation = "CJK characters required: zh target contains ordinary Latin-script words"
                    observed = {
                        "cjk_chars": len(actual_cjk),
                        "target_cjk_chars": 0,
                        "rule": "ordinary_latin_words_require_cjk",
                    }
                elif not expected_cjk:
                    script_ok = True
                    expectation = "CJK characters not required for a pure symbol/numeric/scientific target"
                    observed = {
                        "cjk_chars": len(actual_cjk),
                        "target_cjk_chars": 0,
                        "rule": "symbolic_or_numeric_target",
                    }
                else:
                    script_ok = bool(actual_cjk)
                    expectation = "CJK characters present in a Chinese line"
                    observed = {"cjk_chars": len(actual_cjk), "target_cjk_chars": len(expected_cjk)}
                checks.append(_check("language_script", script_ok, expectation, observed))

            glyphs = textmetrics.missing_glyphs(actual_plain, declared_font_names)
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
    overflow_labels = [
        label["label_id"]
        for label in layout["labels"]
        if any(str(limit).startswith("label_overflow:") for limit in (label.get("limits") or []))
    ]
    layout_checks.append(_check("layout/overflow_free", not overflow_labels, 0, len(overflow_labels), detail=overflow_labels or None))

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