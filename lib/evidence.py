"""Intermediate evidence for label edits and layout decisions.

The two reports written here are deliberately derived from the same solved
layout (and, for SVG cases, read back from the written file).  They are not a
second opinion: `label_audit.json` records the text basis and character diff,
while `layout_report.json` records the measured box, the chosen strategy and
the coordinates that the renderer actually used.
"""

from datetime import datetime, timezone
import json
import pathlib
import re

from . import scripts, svg_probe, textmetrics

SCHEMA_VERSION = "1.0"
LATIN_STOP = {
    "sd",
    "sem",
    "ml",
    "mg",
    "kg",
    "ul",
    "um",
    "nm",
    "mm",
    "cm",
    "da",
    "kda",
    "ph",
    "dna",
    "rna",
    "ct",
    "min",
    "sec",
}


def utc_now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _raw_label(case, label_id):
    for index, label in enumerate(case.get("labels") or []):
        if label.get("label_id") == label_id:
            return index, label
    return None, {}


def _latin_words(text):
    words = re.findall(r"[A-Za-z]{2,}", scripts.plain(text))
    return [word for word in words if word.lower() not in LATIN_STOP]


def language_profile(text):
    """Classify by script presence, not by a CJK character ratio.

    `mL`, `SD`, `pH` and similar units/abbreviations are not evidence of an
    English phrase; a substantive Latin word is at least two letters after
    those stop words are removed.  This is the rule requested for bilingual
    detection: Chinese characters + one or more substantive Latin words.
    """
    plain = scripts.plain(str(text))
    cjk = sum(1 for char in plain if textmetrics.is_cjk(char))
    words = _latin_words(plain)
    if cjk and words:
        return {
            "profile": "bilingual",
            "cjk_chars": cjk,
            "latin_words": words,
            "neutral": False,
        }
    if cjk:
        return {"profile": "zh", "cjk_chars": cjk, "latin_words": [], "neutral": False}
    if words:
        return {"profile": "en", "cjk_chars": 0, "latin_words": words, "neutral": False}
    return {"profile": "neutral", "cjk_chars": 0, "latin_words": [], "neutral": True}


def _basis(case, label_id, language):
    index, raw = _raw_label(case, label_id)
    key = "target_%s" % language
    target = raw.get(key)
    original = raw.get("original", "")
    if target is None:
        return {
            "field": None,
            "value": None,
            "source": "missing",
            "translation_key": None,
        }
    table = case.get("translation_table") or {}
    translation_key = None
    if isinstance(table, dict):
        for source, translated in table.items():
            if str(source) == str(original) and str(translated) == str(target):
                translation_key = str(source)
                break
    if translation_key is not None:
        return {
            "field": "translation_table[%r]" % translation_key,
            "value": target,
            "source": "translation_table",
            "translation_key": translation_key,
            "label_index": index,
        }
    return {
        "field": "case.json:labels[%d].%s" % (index, key),
        "value": target,
        "source": "case_json",
        "translation_key": None,
        "label_index": index,
    }


def _action(original, target, basis):
    if str(original) == str(target):
        return "keep"
    if basis.get("source") == "translation_table":
        return "translate"
    changes = scripts.char_diff(
        scripts.marked(scripts.parse(str(original))),
        scripts.marked(scripts.parse(str(target))),
    )
    if changes and all(change["op"] == "replace" and not change["expected"].strip() and not change["actual"].strip() for change in changes):
        return "normalize_space"
    return "fix"


def _char_check(original, target, output=None):
    expected = scripts.marked(scripts.parse(str(original)))
    wanted = scripts.marked(scripts.parse(str(target)))
    actual = None if output is None else scripts.marked(scripts.parse(str(output)))
    return {
        "original": expected,
        "target": wanted,
        "output": actual,
        "original_to_target": scripts.char_diff(expected, wanted),
        "output_to_target": None if actual is None else scripts.char_diff(wanted, actual),
        "exact_original_target": expected == wanted,
        "exact_output_target": None if actual is None else wanted == actual,
        "codepoints": {
            "original": [ord(char) for char in expected],
            "target": [ord(char) for char in wanted],
            "output": None if actual is None else [ord(char) for char in actual],
        },
    }


def _text_elements(probe, label_id, language):
    if not probe:
        return []
    return [
        text
        for text in probe.get("texts") or []
        if text.get("label_id") == label_id and text.get("lang") == language
    ]


def _entry_status(expected_profile, profile, exact):
    if not exact:
        return "fail"
    if expected_profile == "bilingual":
        return "pass" if profile["profile"] == "bilingual" else "fail"
    # A declared zh/en line may legitimately contain a scientific Latin token
    # such as CD8 or MMP9.  The line's exact text and label_check's strict
    # language set decide the verdict; the script profile is recorded for
    # audit, not used to turn a correct zh line into a failure.
    return "pass"


def build_label_audit(case, label_diff, probe=None):
    entries = []
    for label in label_diff["labels"]:
        label_id = label["label_id"]
        original = str(label.get("original", ""))
        for language, payload in (label.get("languages") or {}).items():
            target = str(payload.get("target", ""))
            basis = _basis(case, label_id, language)
            elements = _text_elements(probe, label_id, language)
            output = "".join(element.get("marked", "") for element in elements) if elements else None
            profile = language_profile(target)
            expected_profile = language
            exact = output == target if output is not None else False
            status = _entry_status(expected_profile, profile, exact) if output is not None else "not_checked"
            entries.append(
                {
                    "label_id": label_id,
                    "panel_id": label.get("panel_id"),
                    "language": language,
                    "expected_profile": expected_profile,
                    "detected_profile": profile,
                    "profile_match": profile["profile"] == expected_profile,
                    "original": original,
                    "target": target,
                    "output": output,
                    "basis": basis,
                    "action": _action(original, target, basis),
                    "char_check": _char_check(original, target, output),
                    "text_elements": len(elements),
                    "coordinates": [
                        {
                            "x": element.get("x"),
                            "y": element.get("y"),
                            "size": element.get("size"),
                            "anchor": element.get("anchor"),
                        }
                        for element in elements
                    ],
                    "status": status,
                }
            )

    passed = [entry for entry in entries if entry["status"] == "pass"]
    failed = [entry for entry in entries if entry["status"] == "fail"]
    unchecked = [entry for entry in entries if entry["status"] == "not_checked"]
    status = "pass" if entries and not failed and not unchecked else ("partial" if unchecked else "fail")
    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at_utc": utc_now(),
        "case_id": case.get("case_id"),
        "language_version": case.get("language_version"),
        "source": "svg_readback" if probe else "layout_plan",
        "status": status,
        "summary": {
            "total": len(entries),
            "n_pass": len(passed),
            "n_fail": len(failed),
            "n_unchecked": len(unchecked),
            "n_profile_mismatch": sum(1 for entry in entries if not entry["profile_match"]),
            "failed_labels": sorted({entry["label_id"] for entry in failed}),
            "unchecked_labels": sorted({entry["label_id"] for entry in unchecked}),
        },
        "entries": entries,
    }


def _strategy_trace(params, typography, overflow_override=None):
    base_size = round(float(typography["font_size_ladder_pt"][0]) * float(typography["dpi"]) / 72.0, 2)
    chosen = round(float(params.get("font_size_px") or 0), 2)
    line_count = params.get("line_count") or {}
    limits = params.get("limits") or []
    overflow = bool(overflow_override) or any(str(limit).startswith("label_overflow:") for limit in limits)
    fit_test = params.get("fit_test") or {}
    fit_possible = bool(fit_test.get("fits"))
    wrapped = chosen == base_size and any(int(value) > 1 for value in line_count.values())
    shrunk = chosen < base_size
    trace = [
        {
            "stage": "fit",
            "attempted": True,
            "passed": fit_possible,
            "selected": chosen == base_size and all(int(value) == 1 for value in line_count.values()) and not overflow,
            "detail": fit_test or {"size_px": base_size, "max_lines": 1, "fits": False},
        },
        {
            "stage": "wrap",
            "attempted": True,
            "passed": chosen == base_size and wrapped,
            "selected": chosen == base_size and wrapped and not overflow,
            "detail": {"size_px": chosen, "line_count": line_count},
        },
        {
            "stage": "shrink",
            "attempted": len(typography["font_size_ladder_pt"]) > 1,
            "passed": shrunk,
            "selected": shrunk and not overflow,
            "detail": {"size_px": chosen, "attempts": params.get("size_attempts") or []},
        },
        {
            "stage": "overflow",
            "attempted": overflow,
            "passed": not overflow,
            "selected": overflow,
            "detail": {"limits": limits},
        },
    ]
    if overflow:
        strategy = "overflow"
    elif shrunk:
        strategy = "shrink"
    elif wrapped:
        strategy = "wrap"
    else:
        strategy = "fit"
    return {"strategy": strategy, "trace": trace}


def _overlaps_for(layout, label_id):
    return [
        item
        for item in layout.get("overlaps") or []
        if item.get("label_id") == label_id or item.get("other_label_id") == label_id
    ]


def build_layout_report(case, layout, primitives, probe=None):
    typography = layout.get("typography") or {}
    entries = []
    for params in layout.get("labels") or []:
        label_id = params["label_id"]
        bbox = params.get("text_bbox") or {}
        box = params.get("box") or [0, 0, 0, 0]
        inside = (
            bbox.get("x", 0) >= box[0] - 0.5
            and bbox.get("y", 0) >= box[1] - 0.5
            and bbox.get("x", 0) + bbox.get("w", 0) <= box[0] + box[2] + 0.5
            and bbox.get("y", 0) + bbox.get("h", 0) <= box[1] + box[3] + 0.5
        )
        overflow = (not inside) or any(str(limit).startswith("label_overflow:") for limit in params.get("limits") or [])
        expected = [
            primitive
            for primitive in primitives
            if (primitive.get("data") or {}).get("label-id") == label_id
        ]
        actual = []
        if probe:
            actual = [
                text
                for text in probe.get("texts") or []
                if text.get("label_id") == label_id
            ]
        coordinate_pairs = []
        for primitive in expected:
            key = (
                (primitive.get("data") or {}).get("lang"),
                (primitive.get("data") or {}).get("line"),
            )
            matched = [
                text
                for text in actual
                if (text.get("lang"), text.get("line")) == key
            ]
            actual_one = matched[0] if matched else None
            coordinate_pairs.append(
                {
                    "language": key[0],
                    "line": key[1],
                    "expected": {
                        "x": primitive.get("x"),
                        "y": primitive.get("y"),
                        "size": primitive.get("size"),
                    },
                    "actual": None
                    if actual_one is None
                    else {
                        "x": actual_one.get("x"),
                        "y": actual_one.get("y"),
                        "size": actual_one.get("size"),
                    },
                    "match": bool(
                        actual_one
                        and abs(float(primitive.get("x", 0)) - float(actual_one.get("x", 0))) <= 0.02
                        and abs(float(primitive.get("y", 0)) - float(actual_one.get("y", 0))) <= 0.02
                        and abs(float(primitive.get("size", 0)) - float(actual_one.get("size", 0))) <= 0.02
                    ),
                }
            )
        coordinates_match = all(item["match"] for item in coordinate_pairs) if coordinate_pairs else None
        line_spacing = {}
        by_language = {}
        for item in coordinate_pairs:
            by_language.setdefault(item.get("language"), []).append(item)
        for language, items in by_language.items():
            ordered = sorted(items, key=lambda item: int(item.get("line") or 0))
            if len(ordered) < 2:
                continue
            actual = round(abs(float(ordered[1]["actual"]["y"]) - float(ordered[0]["actual"]["y"])), 3)
            expected = round(float(params.get("line_height_px") or 0), 3)
            line_spacing[language] = {
                "expected_px": expected,
                "actual_px": actual,
                "delta_px": round(abs(actual - expected), 3),
                "match": abs(actual - expected) <= 0.51,
            }
        line_spacing_match = all(item["match"] for item in line_spacing.values()) if line_spacing else None
        strategy = _strategy_trace(params, typography, overflow_override=overflow)
        entries.append(
            {
                "label_id": label_id,
                "panel_id": params.get("panel_id"),
                "box": box,
                "measured": bbox,
                "font_size_px": params.get("font_size_px"),
                "font_size_pt": params.get("font_size_pt"),
                "line_height_px": params.get("line_height_px"),
                "line_count": params.get("line_count"),
                "line_spacing_ratio": round(
                    float(params.get("line_height_px") or 0) / float(params.get("font_size_px") or 1), 4
                ),
                "overlap": _overlaps_for(layout, label_id),
                "overflow": overflow,
                "inside_box": inside,
                "strategy": strategy["strategy"],
                "degrade_attempts": strategy["trace"],
                "size_attempts": params.get("size_attempts") or [],
                "coordinates": coordinate_pairs,
                "coordinates_match": coordinates_match,
                "line_spacing": line_spacing,
                "line_spacing_match": line_spacing_match,
                "requires_human": bool(overflow),
            }
        )

    counts = {stage: 0 for stage in ("fit", "wrap", "shrink", "overflow")}
    for entry in entries:
        counts[entry["strategy"]] = counts.get(entry["strategy"], 0) + 1
    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at_utc": utc_now(),
        "case_id": case.get("case_id"),
        "source": "svg_readback" if probe else "layout_plan",
        "status": "pass"
        if not any(
            entry["overflow"]
            or entry["overlap"]
            or entry["coordinates_match"] is False
            or entry["line_spacing_match"] is False
            for entry in entries
        )
        else "partial",
        "summary": {
            "labels": len(entries),
            "n_fit": counts["fit"],
            "n_wrap": counts["wrap"],
            "n_shrink": counts["shrink"],
            "n_overflow": sum(1 for entry in entries if entry["overflow"]),
            "n_overlap": sum(1 for entry in entries if entry["overlap"]),
            "n_requires_human": sum(1 for entry in entries if entry["requires_human"]),
            "coordinates_checked": sum(1 for entry in entries if entry["coordinates"]),
            "coordinates_mismatch": sum(1 for entry in entries if entry["coordinates_match"] is False),
            "line_spacing_checked": sum(1 for entry in entries if entry["line_spacing"]),
            "line_spacing_mismatch": sum(1 for entry in entries if entry["line_spacing_match"] is False),
        },
        "entries": entries,
        "text_primitives": primitives,
    }


def write_reports(out_dir, case, label_diff, layout, primitives, svg_path=None):
    out_dir = pathlib.Path(out_dir)
    probe = svg_probe.probe(svg_path) if svg_path and pathlib.Path(svg_path).is_file() else None
    audit = build_label_audit(case, label_diff, probe)
    layout_report = build_layout_report(case, layout, primitives, probe)
    (out_dir / "label_audit.json").write_text(
        json.dumps(audit, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    (out_dir / "layout_report.json").write_text(
        json.dumps(layout_report, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return audit, layout_report


def verify_svg_layout(svg_path, layout_report):
    """Compare the written SVG coordinates to the exact primitives used to solve layout."""
    try:
        probe = svg_probe.probe(svg_path)
    except Exception as exc:  # noqa: BLE001 - report a check failure, not a crash
        return {
            "name": "structure/svg_layout_coordinates",
            "status": "fail",
            "expected": "SVG readable and coordinates match layout_report",
            "actual": "unreadable: %s" % exc,
            "mismatches": [],
        }
    expected = layout_report.get("text_primitives") or []
    actual = {
        (text.get("label_id"), text.get("lang"), text.get("line")): text
        for text in probe.get("texts") or []
    }
    mismatches = []
    for primitive in expected:
        data = primitive.get("data") or {}
        key = (data.get("label-id"), data.get("lang"), data.get("line"))
        found = actual.get(key)
        if found is None:
            mismatches.append({"key": list(key), "problem": "missing_text"})
            continue
        for field in ("x", "y"):
            if abs(float(primitive.get(field, 0)) - float(found.get(field, 0))) > 0.02:
                mismatches.append(
                    {
                        "key": list(key),
                        "field": field,
                        "expected": primitive.get(field),
                        "actual": found.get(field),
                    }
                )
        if abs(float(primitive.get("size", 0)) - float(found.get("size", 0))) > 0.02:
            mismatches.append(
                {
                    "key": list(key),
                    "field": "size",
                    "expected": primitive.get("size"),
                    "actual": found.get("size"),
                }
            )
    return {
        "name": "structure/svg_layout_coordinates",
        "status": "pass" if not mismatches else "fail",
        "expected": "each <text> x/y/font-size equals the layout solver primitive",
        "actual": "%d primitives checked" % len(expected),
        "mismatches": mismatches,
    }


def write_bitmap_reports(out_dir, case_id, labels, layout_rows, language_rows, text_match):
    """Reports for the organizer-local bitmap branch.

    There is no SVG text to read back, so character checks are explicitly
    marked `not_checked`; the NCC result is kept as coarse evidence instead of
    being presented as OCR or exact text.
    """
    out_dir = pathlib.Path(out_dir)
    match_rows = (text_match or {}).get("labels") or []
    entries = []
    for index, entry in enumerate(labels):
        label_id = entry.get("label_id") or ("L%d" % (index + 1))
        original = str(entry.get("original") or "")
        targets = entry.get("targets")
        if not isinstance(targets, dict):
            targets = {}
            if entry.get("target_zh") is not None:
                targets["zh"] = str(entry["target_zh"])
            if entry.get("target_en") is not None:
                targets["en"] = str(entry["target_en"])
            if not targets and entry.get("target") is not None:
                targets[entry.get("language") or "en"] = str(entry["target"])
        languages = list(targets.keys())
        target = " / ".join(str(targets[lang]) for lang in languages)
        language = languages[0] if languages else (entry.get("language") or "zh")
        profile = language_profile(target)
        rows_by_lang = {
            row.get("language"): row
            for row in match_rows
            if row.get("label_id") == label_id
        }
        first_row = rows_by_lang.get(language) or next(iter(rows_by_lang.values()), None)
        if not rows_by_lang:
            coarse_status = "not_checked"
        elif any(row.get("status") != "pass" for row in rows_by_lang.values()):
            coarse_status = "coarse_fail"
        else:
            coarse_status = "coarse_pass"
        first_target = str(targets.get(language, target))
        char_checks = {
            lang: _char_check(original, str(text), None)
            for lang, text in targets.items()
        }
        entries.append(
            {
                "label_id": label_id,
                "index": index,
                "language": language,
                "languages": languages,
                "expected_profile": language,
                "detected_profile": profile,
                "original": original,
                "target": target,
                "targets": targets,
                "output": None,
                "basis": {
                    "field": "labels_plan.json:labels[%d]" % index,
                    "value": target,
                    "source": "labels_plan",
                    "translation_key": None,
                },
                "action": _action(original, first_target, {"source": "labels_plan"}),
                "char_check": _char_check(original, first_target, None),
                "char_checks": char_checks,
                "text_elements": 0,
                "coordinates": [],
                "coarse_text_match": first_row,
                "coarse_text_matches": rows_by_lang,
                "status": coarse_status,
            }
        )
    n_pass = sum(1 for entry in entries if entry["status"] == "coarse_pass")
    n_fail = sum(1 for entry in entries if entry["status"] == "coarse_fail")
    n_unchecked = len(entries) - n_pass - n_fail
    audit = {
        "schema_version": SCHEMA_VERSION,
        "generated_at_utc": utc_now(),
        "case_id": case_id,
        "source": "bitmap_template_readback",
        "status": "coarse_pass" if entries and n_fail == 0 and n_unchecked == 0 else (
            "coarse_fail" if n_fail else ("partial" if entries else "not_checked")
        ),
        "summary": {
            "total": len(entries),
            "n_pass": n_pass,
            "n_fail": n_fail,
            "n_unchecked": n_unchecked,
            "failed_labels": [entry["label_id"] for entry in entries if entry["status"] == "coarse_fail"],
            "unchecked_labels": [entry["label_id"] for entry in entries if entry["status"] == "not_checked"],
        },
        "entries": entries,
    }
    layout_entries = []
    for row in layout_rows:
        overflow = (not bool(row.get("box_inside_canvas"))) or row.get("status") == "fail"
        layout_entries.append(
            {
                "label_id": row.get("label_id"),
                "box": row.get("box"),
                "measured": {"ink": row.get("ink"), "bands": row.get("bands")},
                "font_size_px": row.get("font_size_px"),
                "line_height_px": None,
                "line_count": row.get("expected_lines"),
                "line_spacing_ratio": None,
                "overlap": [],
                "overflow": overflow,
                "inside_box": bool(row.get("box_inside_canvas")),
                "strategy": row.get("strategy") or "bitmap_composite",
                "status": row.get("status"),
                "degrade_attempts": [],
                "size_attempts": [],
                "coordinates": [],
                "coordinates_match": None,
                "requires_human": overflow,
            }
        )
    layout_report = {
        "schema_version": SCHEMA_VERSION,
        "generated_at_utc": utc_now(),
        "case_id": case_id,
        "source": "bitmap_composite",
        "status": "pass" if layout_entries and all(entry["status"] == "pass" for entry in layout_entries) else (
            "partial" if any(entry["overflow"] for entry in layout_entries) else ("pass" if not layout_entries else "fail")
        ),
        "summary": {
            "labels": len(layout_entries),
            "n_fit": sum(1 for entry in layout_entries if entry["strategy"] == "fit"),
            "n_wrap": sum(1 for entry in layout_entries if entry["strategy"] == "wrap"),
            "n_shrink": sum(1 for entry in layout_entries if entry["strategy"] == "shrink"),
            "n_overflow": sum(1 for entry in layout_entries if entry["overflow"]),
            "n_overlap": 0,
            "n_requires_human": sum(1 for entry in layout_entries if entry["requires_human"]),
            "coordinates_checked": 0,
            "coordinates_mismatch": 0,
        },
        "entries": layout_entries,
        "language_rows": language_rows,
        "text_primitives": [],
    }
    (out_dir / "label_audit.json").write_text(
        json.dumps(audit, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    (out_dir / "layout_report.json").write_text(
        json.dumps(layout_report, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return audit, layout_report