#!/usr/bin/env python3
"""Build the label table, solve the layout, render the text layer.

Usage:
    python render_labels.py --case case.json --out out/ [--no-png] [--base-image base.png]

Vector base (default): base shapes are copied verbatim, the text layer is rebuilt,
output is an editable SVG plus a PNG preview.

Bitmap base (--base-image): the stale text area is cleared with the case background
colour (rectangular patch, recorded as a limit) and the new text is composited.
No SVG is produced for bitmap input, because embedding the raster would require a
base64 blob, which the submission rules forbid.

Exit codes:
    0  artefacts written (PNG may be listed as a limit)
    2  case rejected by the validator
"""

import argparse
import hashlib
import json
import pathlib
import sys

PACKAGE_ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(PACKAGE_ROOT))

from lib import base_figure, evidence, layout_solver, png_writer, spec, svg_writer  # noqa: E402


def _sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def render(case_path, out_dir, want_png=True, base_image=None):
    case = spec.load_case(case_path)
    typography = spec.resolve_typography(case)
    label_diff = spec.build_label_diff(case)
    invariants = spec.build_invariants(case)

    out_dir = pathlib.Path(out_dir)
    figures_dir = out_dir / "figures"
    figures_dir.mkdir(parents=True, exist_ok=True)

    spec.write_json(out_dir / "label_diff.json", label_diff)
    spec.write_json(out_dir / "invariants.json", invariants)
    spec.write_json(out_dir / "typography.json", typography)

    solved = layout_solver.solve(case, label_diff, invariants, typography)
    primitives_text = solved.pop("primitives")
    spec.write_json(out_dir / "layout_params.json", solved)

    limits = list(solved["limits"])
    artefacts = {}
    svg_path = None

    if base_image:
        png_path = figures_dir / ("%s.png" % case["case_id"])
        limits.append("bitmap_base_vector_export_unavailable")
        try:
            import shutil

            from PIL import Image, ImageDraw

            shutil.copyfile(base_image, png_path)
            image = Image.open(png_path).convert("RGB")
            draw = ImageDraw.Draw(image)
            background = case.get("background", "#FFFFFF")
            for entry in label_diff["labels"]:
                box = entry["box"]
                draw.rectangle(
                    [box[0], box[1], box[0] + box[2], box[1] + box[3]],
                    fill=background,
                )
            image.save(png_path, format="PNG")
            from lib import png_writer as writer

            writer.draw_text_layer(case, primitives_text, png_path)
        except png_writer.PreviewUnavailable as exc:
            limits.append("png_preview_unavailable:%s" % exc)
            png_path = None
        except ImportError as exc:
            limits.append("png_preview_unavailable:pillow_missing:%s" % exc)
            png_path = None
        artefacts = {"svg": None, "png": str(png_path) if png_path else None}
    else:
        base_primitives = base_figure.to_primitives(case)
        svg_text = svg_writer.render_svg(case, base_primitives, primitives_text, typography)
        svg_path = figures_dir / ("%s.svg" % case["case_id"])
        svg_path.write_text(svg_text, encoding="utf-8")
        artefacts = {"svg": str(svg_path), "svg_sha256": _sha(svg_text), "png": None}

        if want_png:
            target = figures_dir / ("%s.png" % case["case_id"])
            try:
                png_writer.write_png(case, base_primitives + primitives_text, target)
                artefacts["png"] = str(target)
            except png_writer.PreviewUnavailable as exc:
                limits.append("png_preview_unavailable:%s" % exc)

    audit, layout_report = evidence.write_reports(
        out_dir,
        case,
        label_diff,
        solved,
        primitives_text,
        svg_path=svg_path,
    )
    artefacts["label_audit"] = str(out_dir / "label_audit.json")
    artefacts["layout_report"] = str(out_dir / "layout_report.json")

    manifest = {
        "case_id": case["case_id"],
        "language_version": case["language_version"],
        "typography_digest": svg_writer.typography_digest(typography),
        "defaulted_typography_keys": typography["defaulted_keys"],
        "label_count": label_diff["label_count"],
        "target_count": label_diff["target_count"],
        "artefacts": artefacts,
        "evidence": {
            "label_audit_status": audit["status"],
            "layout_report_status": layout_report["status"],
            "label_audit_schema": audit["schema_version"],
            "layout_report_schema": layout_report["schema_version"],
        },
        "limits": limits,
        "overlaps": solved["overlaps"],
        "fonts_declared": {
            "zh": typography["font_family_zh"],
            "en": typography["font_family_en"],
        },
    }
    spec.write_json(out_dir / "manifest.json", manifest)
    return manifest


def main(argv=None):
    parser = argparse.ArgumentParser(description="Rebuild the text layer of a figure")
    parser.add_argument("--case", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--no-png", action="store_true")
    parser.add_argument("--base-image", default=None)
    args = parser.parse_args(argv)

    try:
        manifest = render(args.case, args.out, want_png=not args.no_png, base_image=args.base_image)
    except spec.SpecError as exc:
        print(json.dumps({"status": "spec_error", "message": str(exc)}, ensure_ascii=False))
        return 2

    print(
        json.dumps(
            {
                "status": "ok",
                "case_id": manifest["case_id"],
                "language_version": manifest["language_version"],
                "labels": manifest["label_count"],
                "targets": manifest["target_count"],
                "overlaps": len(manifest["overlaps"]),
                "limits": manifest["limits"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())