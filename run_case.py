#!/usr/bin/env python3
"""One-shot case runner for the label skill: render -> verify -> result.json.

Usage:
    python run_case.py --case case.json --out out/ [--no-png] [--base-image base.png] [--figure edited.png]

Exit codes:
    0  result.json written and contract-valid
    1  result.json written but a dimension failed
    5  result.json written but contract-invalid
"""

import argparse
import hashlib
import json
import pathlib
import shutil
import sys

PACKAGE_ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(PACKAGE_ROOT))

import bitmap_check  # noqa: E402
import contract_guard  # noqa: E402
import label_check  # noqa: E402
import raster_check  # noqa: E402
import render_labels  # noqa: E402
from lib import evidence, render_backend, spec, textmetrics  # noqa: E402

TEXT_CHECKS = {"presence", "exact_text", "scripts", "numbers", "protected_tokens", "glyphs"}
LANGUAGE_CHECKS = {"font_family", "language_script"}
LAYOUT_CHECKS = {"font_size_ladder"}


def textmetrics_backend():
    try:
        return textmetrics.describe()
    except Exception as exc:  # noqa: BLE001 - diagnostics only
        return {"backend": "unknown", "detail": str(exc)}


def _file_sha(path):
    if not path or not pathlib.Path(path).is_file():
        return None
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()


def _relpath(path, out_dir):
    if not path:
        return None
    try:
        return pathlib.Path(path).resolve().relative_to(pathlib.Path(out_dir).resolve()).as_posix()
    except ValueError:
        return pathlib.Path(path).name


def _probe_bitmap(path):
    if not path:
        return {"readable": False, "reason": "no png artefact"}
    try:
        from PIL import Image

        image = Image.open(path)
        image.load()
        return {
            "readable": True,
            "size": list(image.size),
            "mode": image.mode,
            "has_alpha": image.mode in ("RGBA", "LA") or "transparency" in image.info,
            "path": str(path),
        }
    except Exception as exc:  # noqa: BLE001 - report, never hide
        return {"readable": False, "reason": str(exc), "path": str(path)}


def _external_status(dimensions, failures=None):
    """Top-level status means delivery completeness, not check precision.

    `ok` = declared artefacts written and no hard check failure; coarse checks
    are recorded in `status_detail` and each dimension's `confidence`.
    `partial` = delivery is incomplete; `fail` = a hard check failed.
    """
    failures = failures or []
    statuses = [value.get("status") for value in dimensions.values()]
    if failures or any(status in ("fail", "coarse_fail", "failed") for status in statuses):
        return "fail"
    if any(status in ("partial", "not_checked") for status in statuses):
        return "partial"
    return "ok"


def _status_detail(dimensions, failures=None):
    failures = failures or []
    failed = [name for name, value in dimensions.items() if value.get("status") in ("fail", "coarse_fail", "failed")]
    coarse = [
        name
        for name, value in dimensions.items()
        if value.get("status") in ("coarse_pass", "partial", "not_checked")
    ]
    if failed or failures:
        names = sorted(set(failed + list(failures)))
        if any(name in ("glyphs", "text_match", "text_accuracy") for name in names):
            return "图已密封，五维已检，文字粗检未过：%s" % ", ".join(names)
        if any(name in ("structure_preserved", "max_abs_diff", "ssim") for name in names):
            return "图已密封，五维已检，结构粗检未过：%s" % ", ".join(names)
        return "图已密封，五维已检，失败项：%s" % ", ".join(names)
    if coarse:
        return "图已密封，五维已检；文字与语言为模板 NCC 粗检（confidence=coarse），两维部分达成；其余维度在契约内通过"
    return "图已密封，五维全过"


def _normalize_alpha_like_source(source_path, target_path):
    """Keep the bitmap output's alpha channel consistent with the source image."""
    try:
        from PIL import Image

        with Image.open(source_path) as source:
            source.load()
            has_alpha = source.mode in ("RGBA", "LA") or "transparency" in source.info
        with Image.open(target_path) as target:
            target.load()
            target.convert("RGBA" if has_alpha else "RGB").save(target_path, format="PNG")
        return has_alpha
    except Exception:
        return None


def _collect(report):
    grouped = {
        "text_accuracy": [],
        "language_version": [],
        "layout_readability": [],
        "structure_preserved": [],
        "delivery_compliance": [],
    }
    for label in report["labels"]:
        for language, payload in label["languages"].items():
            for check in payload["checks"]:
                if check["name"] in TEXT_CHECKS:
                    grouped["text_accuracy"].append(check)
                elif check["name"] in LANGUAGE_CHECKS:
                    grouped["language_version"].append(check)
                elif check["name"] in LAYOUT_CHECKS:
                    grouped["layout_readability"].append(check)
    for check in report["structure"]:
        if check["name"] == "structure/language_version":
            grouped["language_version"].append(check)
        else:
            grouped["structure_preserved"].append(check)
    for check in report["layout"]:
        grouped["layout_readability"].append(check)
    return grouped


def _dimension(checks):
    failed = [check["name"] for check in checks if check["status"] == "fail"]
    return {
        "status": "pass" if not failed else "fail",
        "checks_total": len(checks),
        "checks_failed": failed,
        "evidence": sorted({check["name"] for check in checks}),
    }


def _resolve_original(case_path, case):
    """Find the organizer-local bitmap input next to case.json or under /input."""
    for item in case.get("input_files") or []:
        if pathlib.Path(str(item.get("path", ""))).name != "original.png":
            continue
        declared = pathlib.Path(str(item["path"]))
        candidates = [
            pathlib.Path(case_path).parent / declared.name,
            pathlib.Path(case_path).parent / "inputs" / declared.name,
            pathlib.Path("/input") / declared.name,
            pathlib.Path(declared),
        ]
        for candidate in candidates:
            if candidate.is_file():
                return candidate
    for candidate in (
        pathlib.Path(case_path).parent / "original.png",
        pathlib.Path(case_path).parent / "inputs" / "original.png",
        pathlib.Path("/input/original.png"),
    ):
        if candidate.is_file():
            return candidate
    return None


def _load_labels_plan(case_path, raw):
    """Optional sidecar written by the agent after reading task.md and the image."""
    if isinstance(raw.get("labels_plan"), dict):
        return raw["labels_plan"]
    for candidate in (
        pathlib.Path(case_path).parent / "labels_plan.json",
        pathlib.Path(case_path).parent / "inputs" / "labels_plan.json",
        pathlib.Path("/app/work/labels_plan.json"),
    ):
        if candidate.is_file():
            return json.loads(candidate.read_text(encoding="utf-8"))
    return {}


def run_platform_contract(case_path, out_dir, figure=None):
    """Handle organizer-local-v1 cases whose contract names figure.png directly.

    The case is a bitmap edit task: a model or an external editor produces
    figure.png, and this runner only seals it with a contract-valid
    labels_check.json and result.json.  It must never invent a pass for text
    that was not actually edited.
    """
    raw = json.loads(pathlib.Path(case_path).read_text(encoding="utf-8"))
    out = pathlib.Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    contract = raw.get("output_contract") or {}
    figure_name = "figure.png"
    labels_name = "labels_check.json"
    for key, descriptor in contract.items():
        if isinstance(descriptor, dict) and descriptor.get("value"):
            if key == "figure":
                figure_name = descriptor["value"]
            elif key == "labels_check":
                labels_name = descriptor["value"]

    original = _resolve_original(case_path, raw)
    source = pathlib.Path(figure) if figure else original
    figure_path = out / figure_name
    limits = []
    if source and source.is_file():
        if source.resolve() != figure_path.resolve():
            shutil.copyfile(source, figure_path)
        figure_ok = True
    else:
        figure_ok = False
        limits.append("figure_input_missing")
    if not figure:
        limits.append("original_copied_without_text_edit")
    if figure_ok and original:
        _normalize_alpha_like_source(original, figure_path)

    plan = _load_labels_plan(case_path, raw)
    labels = plan.get("labels") or raw.get("labels") or []
    language_version = plan.get("language_version") or raw.get("language_version") or "from_task_md"
    non_target = None
    glyph_rows = []
    if labels:
        default_fonts = spec.load_typography_default()
        fonts = list(plan.get("font_family") or (default_fonts["font_family_zh"] + default_fonts["font_family_en"]))
        for entry in labels:
            candidates = []
            if entry.get("target"):
                candidates.append((entry.get("language") or language_version, entry["target"]))
            for key in ("target_zh", "target_en"):
                if entry.get(key):
                    candidates.append((key.split("_", 1)[1], entry[key]))
            seen_text = set()
            for language, text in candidates:
                if str(text) in seen_text:
                    continue
                seen_text.add(str(text))
                result = textmetrics.missing_glyphs(str(text), fonts)
                glyph_rows.append(
                    {
                        "label_id": entry.get("label_id"),
                        "language": language,
                        "missing": result["missing"],
                        "fonts_checked": result["fonts_checked"],
                        "status": "pass" if result["complete"] else "fail",
                    }
                )
    text_match = None
    if labels and figure_ok:
        text_match = bitmap_check.text_match(figure_path, labels, fonts)

    layout_rows = []
    language_rows = []
    if labels and figure_ok:
        from PIL import Image

        image = Image.open(figure_path)
        image.load()
        canvas_w, canvas_h = image.size
        for entry in labels:
            box = entry.get("box")
            if box and len(box) == 4:
                stats = bitmap_check._stats(image, box)
                expected_lines = max(1, int(entry.get("lines") or 1))
                inside = (
                    box[0] >= 0
                    and box[1] >= 0
                    and box[0] + box[2] <= canvas_w
                    and box[1] + box[3] <= canvas_h
                )
                bands = len(stats.get("bands") or [])
                layout_rows.append(
                    {
                        "label_id": entry.get("label_id"),
                        "box": box,
                        "ink": stats.get("ink", 0),
                        "bands": bands,
                        "expected_lines": expected_lines,
                        "box_inside_canvas": inside,
                        "status": "pass" if inside and stats.get("ink", 0) > 0 and bands <= expected_lines + 1 else "fail",
                    }
                )
            target = entry.get("target") or entry.get("target_zh") or entry.get("target_en")
            language = entry.get("language") or language_version
            if target and language in ("zh", "en", "bilingual"):
                cjk = sum(1 for ch in str(target) if "\u4e00" <= ch <= "\u9fff")
                latin = sum(1 for ch in str(target) if ch.isascii() and ch.isalpha())
                ok = (language == "zh" and cjk > 0) or (language == "en" and cjk == 0) or (
                    language == "bilingual" and cjk > 0 and latin > 0
                )
                language_rows.append(
                    {
                        "label_id": entry.get("label_id"),
                        "language": language,
                        "cjk": cjk,
                        "latin": latin,
                        "status": "pass" if ok else "fail",
                    }
                )

    if labels and original and figure_ok and _file_sha(original) != _file_sha(figure_path):
        label_entries = [entry for entry in labels if entry.get("box")]
        boxes = [entry.get("box") for entry in label_entries]
        if boxes:
            pads = [max(8, int(round(0.20 * float(entry.get("font_size_px") or entry["box"][3] * 0.45)))) for entry in label_entries]
            non_target = bitmap_check._non_target(original, figure_path, boxes, pads=pads)

    coarse_failed = bool(
        (non_target and non_target.get("status") != "pass")
        or any(row.get("status") == "fail" for row in glyph_rows)
        or (text_match and text_match.get("status") == "fail")
        or any(row.get("status") == "fail" for row in layout_rows)
        or any(row.get("status") == "fail" for row in language_rows)
    )
    labels_check = {
        "case_id": raw.get("case_id"),
        "status": "coarse_fail" if coarse_failed else (
            "coarse_pass" if (non_target and non_target.get("status") == "pass") or labels else "needs_labels_plan"
        ),
        "reason": "organizer_local_bitmap" if labels else "labels_plan_not_supplied",
        "language_version": language_version,
        "labels": labels,
        "checks": [],
        "non_target": non_target,
        "glyphs": glyph_rows,
        "text_match": text_match,
        "layout": layout_rows,
        "language": language_rows,
        "limits": limits
        + ["bitmap_label_edits_must_be_verified_after_model_edit"]
        + ([] if labels else ["labels_plan_not_supplied"]),
    }
    spec.write_json(out / labels_name, labels_check)

    dimensions = {
        name: {
            "status": "not_checked",
            "reason": labels_check["reason"],
            "checks_total": 0,
            "checks_failed": [],
            "evidence": [figure_name, labels_name],
        }
        for name in ("text_accuracy", "language_version", "layout_readability", "structure_preserved")
    }
    glyph_failed = [row for row in glyph_rows if row.get("status") == "fail"]
    match_rows = (text_match or {}).get("labels") or []
    match_failed = [row for row in match_rows if row.get("status") != "pass"]
    if glyph_rows or match_rows:
        reasons = []
        failures = []
        if glyph_failed:
            reasons.append("missing_glyphs")
            failures.extend(
                "%s/%s:%s" % (row.get("label_id"), row.get("language"), ",".join(item["codepoint"] for item in row["missing"]))
                for row in glyph_failed
            )
        if match_failed:
            reasons.append("template_ncc_mismatch")
            failures.extend(str(row.get("label_id")) for row in match_failed)
        dimensions["text_accuracy"] = {
            "status": "coarse_fail" if (glyph_failed or match_failed) else "coarse_pass",
            "reason": "+".join(reasons) if reasons else "template_ncc",
            "checks_total": len(glyph_rows) + len(match_rows),
            "checks_failed": failures,
            "evidence": [labels_name + "#glyphs", labels_name + "#text_match"],
            "coarse": True,
        }
    if language_rows:
        language_failed = [row for row in language_rows if row.get("status") == "fail"]
        dimensions["language_version"] = {
            "status": "coarse_fail" if language_failed else "coarse_pass",
            "reason": "target_script_and_template_ncc" if text_match and text_match.get("status") == "pass" else "target_text_script_not_bitmap_ocr",
            "checks_total": len(language_rows),
            "checks_failed": [str(row.get("label_id")) for row in language_failed],
            "evidence": [labels_name + "#labels", labels_name + "#text_match"],
            "coarse": True,
        }
    if layout_rows:
        layout_failed = [row for row in layout_rows if row.get("status") == "fail"]
        dimensions["layout_readability"] = {
            "status": "coarse_fail" if layout_failed else "coarse_pass",
            "reason": "target_box_ink_and_band_count",
            "checks_total": len(layout_rows),
            "checks_failed": [str(row.get("label_id")) for row in layout_failed],
            "evidence": [labels_name + "#labels", figure_name],
            "coarse": True,
        }
    dimensions["delivery_compliance"] = {
        "status": "pass" if figure_ok else "fail",
        "reason": "contract_files_written" if figure_ok else "figure_input_missing",
        "checks_total": 1,
        "checks_failed": [] if figure_ok else ["figure.png"],
        "evidence": [figure_name, labels_name],
    }
    if non_target:
        dimensions["structure_preserved"] = {
            "status": "coarse_pass" if non_target.get("status") == "pass" else "coarse_fail",
            "reason": "masked_outside_pixels_compared",
            "checks_total": 2,
            "checks_failed": [] if non_target.get("status") == "pass" else ["max_abs_diff", "ssim"],
            "evidence": ["labels_check.json#non_target"],
            "coarse": True,
        }
    source_sha = _file_sha(original)
    figure_sha = _file_sha(figure_path) if figure_ok else None
    changed_from_input = bool(source_sha and figure_sha and source_sha != figure_sha)
    if figure and not changed_from_input:
        limits.append("provided_figure_is_byte_identical_to_input")
    image_probe = None
    if figure_ok:
        from PIL import Image

        probe_image = Image.open(figure_path)
        probe_image.load()
        bands = "".join(probe_image.getbands())
        source_probe = _probe_bitmap(original) if original else {}
        image_probe = {
            "path": figure_name,
            "size": list(probe_image.size),
            "mode": probe_image.mode,
            "alpha": "A" in bands or "transparency" in probe_image.info,
            "alpha_basis": (
                "figure.png alpha follows source original.png: source_mode=%s, output_mode=%s"
                % (source_probe.get("mode"), probe_image.mode)
            ),
        }
    audit, layout_report = evidence.write_bitmap_reports(
        out,
        raw.get("case_id"),
        labels,
        layout_rows,
        language_rows,
        text_match,
    )
    result = {
        "case_id": raw.get("case_id"),
        "skill": "figure-label-bilingual",
        "status": "partial" if figure_ok else "fail",
        "status_detail": (
            "图已密封，五维已检；文字与语言为模板 NCC 粗检，两维部分达成"
            if figure_ok
            else "图未写出，交付维度失败"
        ),
        "figure_sha256": figure_sha,
        "input_sha256": source_sha,
        "changed_from_input": changed_from_input,
        "input_kind": "raster",
        "output_contract": contract,
        "artefacts": {
            "figure": figure_name,
            "labels_check": labels_name,
            "label_audit": "label_audit.json",
            "layout_report": "layout_report.json",
        },
        "evidence": {
            "label_audit_status": audit["status"],
            "layout_report_status": layout_report["status"],
            "label_audit_schema": audit["schema_version"],
            "layout_report_schema": layout_report["schema_version"],
        },
        "image_probe": image_probe,
        "environment": {
            "svg_renderer": render_backend.probe(),
            "metrics_backend": textmetrics_backend(),
        },
        "dimensions": dimensions,
        "limits": limits,
        "failures": [] if figure_ok else ["figure_input_missing"],
    }
    if non_target and non_target.get("status") != "pass":
        result["failures"].append("structure_preserved")
    if any(row["status"] == "fail" for row in glyph_rows):
        result["failures"].append("glyphs")
    if (text_match or {}).get("status") == "fail":
        result["failures"].append("text_match")
    for value in dimensions.values():
        value.setdefault("confidence", "coarse" if value.get("coarse") else "exact")
    result["status"] = _external_status(dimensions, result["failures"])
    result["status_detail"] = _status_detail(dimensions, result["failures"])
    result_path = out / "result.json"
    spec.write_json(result_path, result)
    verdict = contract_guard.check(case_path, result_path)
    if verdict["status"] != "pass":
        result["dimensions"]["delivery_compliance"]["status"] = "fail"
        result["dimensions"]["delivery_compliance"]["contract_errors"] = verdict["errors"]
        result["status"] = "fail"
        result["status_detail"] = "图已写出，但 result.json 未通过 output_contract：%s" % (
            "; ".join(str(item.get("path")) for item in verdict.get("errors", [])) or "unknown"
        )
        spec.write_json(result_path, result)
        verdict = contract_guard.check(case_path, result_path)
    return {
        "result": result,
        "result_path": str(result_path),
        "contract": verdict,
        "label_report": None,
        "raster": True,
    }


def run(case_path, out_dir, want_png=True, base_image=None, figure=None):
    raw = json.loads(pathlib.Path(case_path).read_text(encoding="utf-8"))
    if "input_files" in raw and "output_contract" in raw and "labels" not in raw:
        return run_platform_contract(case_path, out_dir, figure=figure or base_image)
    case = spec.load_case(case_path)
    manifest = render_labels.render(case_path, out_dir, want_png=want_png, base_image=base_image)
    if base_image:
        # A bitmap base has no text nodes, so nothing can be read back structurally.
        # Say so in the result instead of borrowing a pass from the vector path.
        result = {
            "case_id": case["case_id"],
            "skill": "figure-label-bilingual",
            "language_version": case["language_version"],
            "status": "partial",
            "status_detail": "位图输入已读，文字与排版为粗检，结构仅按可用区域比对",
            "input_kind": "raster",
            "dimensions": {
                name: {
                    "status": "not_checked",
                    "reason": "raster_no_text_nodes",
                    "checks_total": 0,
                    "checks_failed": [],
                    "evidence": ["manifest.json", "layout_params.json"],
                }
                for name in ("language_version", "structure_preserved")
            },
            "artefacts": manifest["artefacts"],
            "limits": manifest["limits"] + ["bitmap_checks_are_coarse"],
            "failures": [],
            "raster_probe": _probe_bitmap(manifest["artefacts"].get("png")),
        }
        layout = json.loads((pathlib.Path(out_dir) / "layout_params.json").read_text(encoding="utf-8"))
        coarse = bitmap_check.check(case, out_dir, layout, manifest["artefacts"]["png"], base_image=base_image)
        spec.write_json(pathlib.Path(out_dir) / "bitmap_check.json", coarse)
        result["bitmap_check"] = coarse
        text_checks = [check for check in coarse["checks"] if check["name"].endswith(("/ink_present", "/line_count"))]
        layout_checks = [
            check
            for check in coarse["checks"]
            if check["name"].endswith(("/inside_box", "/line_spacing"))
        ]
        result["coarse_status"] = "pass" if not coarse["summary"]["failed"] else "fail"
        result["dimensions"]["text_accuracy"] = {
            "status": "coarse_pass" if not any(c["status"] == "fail" for c in text_checks) else "coarse_fail",
            "checks_total": len(text_checks),
            "checks_failed": [c["name"] for c in text_checks if c["status"] == "fail"],
            "evidence": ["bitmap_check.json"],
            "coarse": True,
        }
        result["dimensions"]["layout_readability"] = {
            "status": "coarse_pass" if not any(c["status"] == "fail" for c in layout_checks) else "coarse_fail",
            "checks_total": len(layout_checks),
            "checks_failed": [c["name"] for c in layout_checks if c["status"] == "fail"],
            "evidence": ["bitmap_check.json"],
            "coarse": True,
        }
        structure_checks = [
            check for check in coarse["checks"] if check["name"].startswith("bitmap/non_target/")
        ]
        result["dimensions"]["structure_preserved"] = {
            "status": (
                "coarse_pass"
                if structure_checks and not any(c["status"] == "fail" for c in structure_checks)
                else "coarse_fail"
            ),
            "checks_total": len(structure_checks),
            "checks_failed": [c["name"] for c in structure_checks if c["status"] == "fail"],
            "evidence": ["bitmap_check.json"],
            "coarse": True,
        }
        result["failures"] = sorted(
            {name for dimension in result["dimensions"].values() for name in dimension.get("checks_failed", [])}
        )
        result["labels"] = []
        for entry in layout["labels"]:
            label_id = entry["label_id"]
            label_checks = [check for check in coarse["checks"] if check["name"].startswith("bitmap/%s/" % label_id)]
            result["labels"].append(
                {
                    "label_id": label_id,
                    "languages": sorted(entry["wrap"].keys()),
                    "status": "coarse_pass" if not any(c["status"] == "fail" for c in label_checks) else "coarse_fail",
                    "checks_total": len(label_checks),
                    "coarse": True,
                }
            )
        result["dimensions"]["delivery_compliance"] = {
            "status": "pass" if result["raster_probe"].get("readable") else "fail",
            "checks_total": 1,
            "checks_failed": [] if result["raster_probe"].get("readable") else ["figure.png"],
            "evidence": ["figure.png", "labels_check.json"],
        }
        result["status"] = _external_status(result["dimensions"], result.get("failures"))
        result["status_detail"] = _status_detail(result["dimensions"], result.get("failures"))
        out = pathlib.Path(out_dir)
        figure_path = out / "figure.png"
        rendered = manifest["artefacts"].get("png")
        if rendered and pathlib.Path(rendered).is_file() and pathlib.Path(rendered).resolve() != figure_path.resolve():
            shutil.copyfile(rendered, figure_path)
        labels_check = {
            "case_id": case["case_id"],
            "status": result["status"],
            "language_version": case["language_version"],
            "labels": [
                {
                    "label_id": entry["label_id"],
                    "languages": sorted(entry["wrap"].keys()),
                    "box": entry["box"],
                    "status": "not_checked",
                }
                for entry in layout["labels"]
            ],
            "checks": coarse["checks"],
            "summary": coarse["summary"],
            "limits": result["limits"],
        }
        spec.write_json(out / "labels_check.json", labels_check)
        result["artefacts"] = {"figure": "figure.png", "labels_check": "labels_check.json"}
        result_path = out / "result.json"
        spec.write_json(result_path, result)
        verdict = contract_guard.check(case_path, result_path)
        return {
            "result": result,
            "result_path": str(result_path),
            "contract": verdict,
            "label_report": None,
            "raster": True,
        }

    report = label_check.check(case_path, out_dir)
    layout_report_path = pathlib.Path(out_dir) / "layout_report.json"
    layout_report = None
    if layout_report_path.is_file() and manifest["artefacts"].get("svg"):
        layout_report = json.loads(layout_report_path.read_text(encoding="utf-8"))
        svg_layout_check = evidence.verify_svg_layout(manifest["artefacts"]["svg"], layout_report)
        report["structure"].append(svg_layout_check)
        if svg_layout_check["status"] == "fail":
            report["summary"]["structure_failed"].append(svg_layout_check["name"])
            report["summary"]["status"] = "fail"
    grouped = _collect(report)

    dimensions = {name: _dimension(checks) for name, checks in grouped.items() if name != "delivery_compliance"}

    artefacts = manifest["artefacts"]
    svg_ok = bool(artefacts.get("svg")) and pathlib.Path(artefacts["svg"]).exists()
    artefacts_expected = [
        "label_diff.json",
        "layout_params.json",
        "invariants.json",
        "typography.json",
        "manifest.json",
        "label_check.json",
        "label_audit.json",
        "layout_report.json",
    ]
    missing = [name for name in artefacts_expected if not (pathlib.Path(out_dir) / name).exists()]
    dimensions["delivery_compliance"] = {
        "status": "pass" if not missing and (svg_ok or base_image) else ("partial" if not missing else "fail"),
        "checks_total": 2 + len(artefacts_expected),
        "checks_failed": [] if not missing else missing,
        "evidence": ["manifest.json", "label_check.json"] + artefacts_expected,
    }

    result = {
        "case_id": case["case_id"],
        "skill": "figure-label-bilingual",
        "language_version": case["language_version"],
        "status": "ok" if report.get("status", "pass") == "pass" else "fail",
        "status_detail": "图已渲染，标签检查已执行" if report.get("status", "pass") == "pass" else "图已渲染，标签检查失败",
        "environment": {
            "svg_renderer": render_backend.probe(),
            "metrics_backend": textmetrics_backend(),
        },
        "labels": [
            {
                "label_id": label["label_id"],
                "status": label["status"],
                "languages": {
                    language: {
                        "expected": payload["expected"],
                        "rendered": payload["rendered"],
                        "status": payload["status"],
                    }
                    for language, payload in label["languages"].items()
                },
            }
            for label in report["labels"]
        ],
        "artefacts": {
            key: _relpath(value, out_dir) if isinstance(value, str) and pathlib.Path(value).is_absolute() else value
            for key, value in artefacts.items()
        },
        "evidence": {
            "label_audit": json.loads((pathlib.Path(out_dir) / "label_audit.json").read_text(encoding="utf-8")).get("summary"),
            "layout_report": json.loads((pathlib.Path(out_dir) / "layout_report.json").read_text(encoding="utf-8")).get("summary"),
        },
        "dimensions": dimensions,
        "limits": manifest["limits"]
        + (["layout_overflow_requires_human"] if layout_report and layout_report.get("summary", {}).get("n_overflow") else []),
        "failures": sorted(
            {name for dimension in dimensions.values() for name in dimension["checks_failed"]}
        ),
        "dropped_qualifiers_vs_original": report.get("dropped_qualifiers_vs_original", []),
    }
    for value in dimensions.values():
        value.setdefault("confidence", "coarse" if value.get("coarse") else "exact")
    result["status"] = _external_status(dimensions, result["failures"])
    result["status_detail"] = _status_detail(dimensions, result["failures"])

    result_path = pathlib.Path(out_dir) / "result.json"
    try:
        raster_report, _ = raster_check.check(case_path, out_dir)
        result["raster_check"] = {
            "status": raster_report.get("status"),
            "summary": raster_report.get("summary"),
            "environment": raster_report.get("environment"),
        }
    except Exception as exc:  # noqa: BLE001 - a raster failure must not lose result.json
        result["raster_check"] = {"status": "error", "detail": "%s: %s" % (type(exc).__name__, exc)}
    spec.write_json(result_path, result)
    verdict = contract_guard.check(case_path, result_path)
    if verdict["status"] != "pass":
        dimensions["delivery_compliance"]["status"] = "fail"
        dimensions["delivery_compliance"]["contract_errors"] = verdict["errors"]
        result["dimensions"] = dimensions
        result["status"] = "fail"
        result["status_detail"] = "图已渲染，但 result.json 未通过 output_contract：%s" % (
            "; ".join(str(item.get("path")) for item in verdict.get("errors", [])) or "unknown"
        )
        spec.write_json(result_path, result)
        verdict = contract_guard.check(case_path, result_path)

    return {
        "result": result,
        "result_path": str(result_path),
        "contract": verdict,
        "label_report": report,
    }


def run_failed(case_path, out_dir, exc):
    """Any bad input still gets a result.json: the platform needs something to score."""
    out = pathlib.Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    case_id = None
    try:
        case_id = json.loads(pathlib.Path(case_path).read_text(encoding="utf-8")).get("case_id")
    except Exception:  # noqa: BLE001 - the case itself may be unreadable
        case_id = None
    result = {
        "case_id": case_id,
        "skill": "figure-label-bilingual",
        "status": "fail",
        "status_detail": "输入校验失败，未进入渲染：%s" % exc,
        "error_code": "spec_error" if isinstance(exc, spec.SpecError) else "internal_error",
        "failed_segment": "input_validation",
        "error_message": str(exc),
        "completed_segments": [],
        "skipped_segments": [
            "label_diff",
            "layout",
            "render",
            "label_check",
            "raster_check",
            "delivery_compliance",
        ],
        "dimensions": {
            name: {"status": "not_checked", "reason": "upstream_failed", "checks_failed": []}
            for name in (
                "text_accuracy",
                "language_version",
                "layout_readability",
                "structure_preserved",
                "delivery_compliance",
            )
        },
        "environment": {"svg_renderer": render_backend.probe()},
        "limits": ["result_emitted_for_failed_input"],
        "failures": ["input_validation"],
    }
    path = out / "result.json"
    spec.write_json(path, result)
    return result, path


def main(argv=None):
    parser = argparse.ArgumentParser(description="Run one label case end to end")
    parser.add_argument("--case", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--no-png", action="store_true")
    parser.add_argument("--base-image", default=None)
    parser.add_argument("--figure", default=None, help="model- or editor-produced figure.png to seal")
    args = parser.parse_args(argv)

    try:
        payload = run(args.case, args.out, want_png=not args.no_png, base_image=args.base_image, figure=args.figure)
    except (spec.SpecError, OSError, ValueError, KeyError) as exc:
        result, path = run_failed(args.case, args.out, exc)
        print(
            json.dumps(
                {
                    "case_id": result["case_id"],
                    "result": str(path),
                    "status": result["status"],
                    "error_code": result["error_code"],
                    "message": result["error_message"],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 2
    dimensions = payload["result"]["dimensions"]
    print(
        json.dumps(
            {
                "case_id": payload["result"]["case_id"],
                "result": payload["result_path"],
                "contract": payload["contract"]["status"],
                "dimensions": {name: value["status"] for name, value in dimensions.items()},
                "limits": payload["result"]["limits"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    if payload["contract"]["status"] != "pass":
        return 5
    if any(value["status"] == "fail" for value in dimensions.values()):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())