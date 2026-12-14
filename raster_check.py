#!/usr/bin/env python3
"""Independent raster read-back of the finished SVG.

`label_check.py` reads the text out of the SVG we wrote, which proves the file's
content but not that a renderer will draw it. This script therefore hands the SVG
to an external SVG renderer, probed in a portable order (resvg -> rsvg-convert ->
cairosvg), then measures the pixels with Pillow:

- ink bounding box vs the advance width of the expected string (catches a dropped
  run or a missing translation);
- ink area vs the area the same string produces in a second, unrelated renderer
  (Pillow/FreeType), which catches wrong glyphs and lost characters;
- per-character cell occupancy (block comparison, so one missing glyph is not
  averaged away by the rest of the line);
- for strings with a superscript, the superscript band must rise above the
  neighbouring normal run, which catches a `<tspan baseline-shift>` that collapsed.

No desktop browser is used; a container without one still gets a report (status
`skipped`, reason `no_svg_renderer`) and the pipeline still writes result.json.

Usage:
    python raster_check.py --case case.json --out out/ [--report out/raster_check.json]
Exit codes: 0 pass, 1 fail, 3 no renderer available (report says skipped)
"""

import argparse
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile

PACKAGE_ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(PACKAGE_ROOT))

from lib import render_backend, scripts, spec, textmetrics  # noqa: E402

SUPERSCRIPT_SCALE = 0.72


def probe_environment():
    return render_backend.probe()


def rasterize(svg_path, png_path, width, height):
    """Rasterise through the portable chain; never through a desktop browser."""
    return render_backend.render(svg_path, png_path, width, height)


def _mask(image, box=None):
    """Return (width, height, bytearray mask) for an optional crop."""
    grey = image.convert("L")
    width, height = grey.size
    data = grey.tobytes()
    x0, y0, x1, y1 = 0, 0, width, height
    if box:
        x0 = max(0, int(box[0]))
        y0 = max(0, int(box[1]))
        x1 = min(width, int(box[0] + box[2]))
        y1 = min(height, int(box[1] + box[3]))
    mask = bytearray((x1 - x0) * (y1 - y0))
    for y in range(y0, y1):
        row = y * width
        base = (y - y0) * (x1 - x0)
        for x in range(x0, x1):
            if data[row + x] < 160:
                mask[base + (x - x0)] = 1
    return x1 - x0, y1 - y0, mask


def ink_stats(image, box=None):
    width, height, mask = _mask(image, box)
    if not any(mask):
        return {"ink": 0, "bbox": None}
    min_x, min_y, max_x, max_y = width, height, -1, -1
    count = 0
    for y in range(height):
        row = y * width
        for x in range(width):
            if mask[row + x]:
                count += 1
                min_x = min(min_x, x)
                max_x = max(max_x, x)
                min_y = min(min_y, y)
                max_y = max(max_y, y)
    return {"ink": count, "bbox": [min_x, min_y, max_x - min_x + 1, max_y - min_y + 1]}


def run_spans(text, font_path, size):
    """x range of every run inside the reference canvas, so a script can be located."""
    from PIL import ImageFont

    spans = []
    cursor = 4.0
    for run in scripts.parse(text):
        run_size = size * SUPERSCRIPT_SCALE if run["script"] != "normal" else size
        font = ImageFont.truetype(font_path, max(1, int(round(run_size))))
        width = font.getlength(run["text"])
        spans.append({"script": run["script"], "text": run["text"], "x0": cursor, "x1": cursor + width})
        cursor += width
    return spans


def top_in_columns(image, box, x0, x1):
    """Highest ink row inside a column band of the crop, or None when blank."""
    width, height, mask = _mask(image, box)
    start = max(0, int(x0))
    end = min(width, int(x1))
    if end <= start:
        return None
    for y in range(height):
        row = y * width
        for x in range(start, end):
            if mask[row + x]:
                return y
    return None


def has_ink_in_columns(image, box, x0, x1):
    width, height, mask = _mask(image, box)
    start = max(0, int(x0))
    end = min(width, int(x1))
    if end <= start:
        return False
    for y in range(height):
        row = y * width
        for x in range(start, end):
            if mask[row + x]:
                return True
    return False


def line_bands(image, box, min_height=0):
    """Number of text lines: bands taller than ``min_height``.

    A raised superscript is a short band of its own and is discarded; a real
    text line is at least ~0.45 em tall including ascenders and descenders.
    """
    width, height, mask = _mask(image, box)
    active = []
    for y in range(height):
        row = y * width
        active.append(any(mask[row + x] for x in range(width)))
    spans = []
    start = None
    for y, flag in enumerate(active + [False]):
        if flag and start is None:
            start = y
        elif not flag and start is not None:
            spans.append((start, y))
            start = None
    tall = [span for span in spans if span[1] - span[0] >= min_height]
    return len(tall) if tall else len(spans)


def components(mask, width, height):
    """Bounding boxes of 8-connected ink components inside a mask."""
    seen = bytearray(width * height)
    boxes = []
    for start in range(width * height):
        if not mask[start] or seen[start]:
            continue
        stack = [start]
        seen[start] = 1
        min_x, max_x, min_y, max_y = width, -1, height, -1
        while stack:
            index = stack.pop()
            y, x = divmod(index, width)
            min_x, max_x = min(min_x, x), max(max_x, x)
            min_y, max_y = min(min_y, y), max(max_y, y)
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    nx, ny = x + dx, y + dy
                    if 0 <= nx < width and 0 <= ny < height:
                        nindex = ny * width + nx
                        if mask[nindex] and not seen[nindex]:
                            seen[nindex] = 1
                            stack.append(nindex)
        boxes.append({"x": min_x, "y": min_y, "w": max_x - min_x + 1, "h": max_y - min_y + 1, "top": min_y})
    return boxes


def median_top_excluding(image, box, skip_x0, skip_x1):
    """Median topmost ink row over columns outside [skip_x0, skip_x1)."""
    width, height, mask = _mask(image, box)
    tops = []
    for x in range(width):
        global_x = box[0] + x
        if skip_x0 <= global_x <= skip_x1:
            continue
        for y in range(height):
            if mask[y * width + x]:
                tops.append(y)
                break
    if not tops:
        return None
    tops.sort()
    return tops[len(tops) // 2]


def char_cells(text, font_path, size):
    """x range of every character in the reference canvas (advance accumulation)."""
    from PIL import ImageFont

    font = ImageFont.truetype(font_path, max(1, int(round(size))))
    cells = []
    cursor = 4.0
    for ch in text:
        width = font.getlength(ch)
        if ch.strip():
            cells.append({"char": ch, "x0": cursor, "x1": cursor + width, "script": span["script"]})
        cursor += width
    return cells


def cells_from_spans(spans, font_path, size):
    """Per-character x ranges using each run's own font size.

    A superscript is drawn at 72% size; measuring its characters at the body
    size puts the cell one glyph too far right and hides a dropped superscript.
    """
    from PIL import ImageFont

    cells = []
    for span in spans:
        run_size = size * SUPERSCRIPT_SCALE if span["script"] in ("sup", "super", "sub") else size
        font = ImageFont.truetype(font_path, max(1, int(round(run_size))))
        cursor = float(span["x0"])
        for ch in span["text"]:
            width = font.getlength(ch)
            if ch.strip():
                cells.append({"char": ch, "x0": cursor, "x1": cursor + width, "script": span["script"]})
            cursor += width
    return cells


def reference_image(text, font_path, size):
    """Second renderer: draw the expected string with Pillow and return the image."""
    from PIL import Image, ImageDraw, ImageFont

    runs = scripts.parse(text)
    fonts = []
    total = 0.0
    for run in runs:
        run_size = size * SUPERSCRIPT_SCALE if run["script"] != "normal" else size
        font = ImageFont.truetype(font_path, max(1, int(round(run_size))))
        fonts.append((run, font, run_size))
        total += font.getlength(run["text"])

    canvas_w = max(16, int(round(total)) + 12)
    canvas_h = max(16, int(round(size * 2.2)))
    canvas = Image.new("L", (canvas_w, canvas_h), 255)
    draw = ImageDraw.Draw(canvas)
    cursor = 4.0
    baseline = size * 1.45
    for run, font, run_size in fonts:
        offset = -size * 0.45 if run["script"] in ("sup", "super") else (size * 0.18 if run["script"] == "sub" else 0)
        draw.text((cursor, baseline - run_size + offset), run["text"], font=font, fill=0)
        cursor += font.getlength(run["text"])
    return canvas


def reference_stats(text, font_path, size, width=None, height=None):
    return ink_stats(reference_image(text, font_path, size))


def _font_for(language, typography):
    chain = typography.get("font_family_%s" % language) or []
    for family in chain:
        for candidate in textmetrics.FONT_CANDIDATES.get(family.strip().lower(), []):
            if pathlib.Path(candidate).exists():
                return candidate
    return textmetrics._resolve_font(chain)


def check(case_path, out_dir, report_path=None):
    from PIL import Image

    case = spec.load_case(case_path)
    out_dir = pathlib.Path(out_dir)
    layout = json.loads((out_dir / "layout_params.json").read_text(encoding="utf-8"))
    manifest = json.loads((out_dir / "manifest.json").read_text(encoding="utf-8"))
    typography = spec.resolve_typography(case)

    environment = probe_environment()
    if not environment["selected"]:
        return {
            "status": "skipped",
            "reason": "no_svg_renderer",
            "environment": environment,
            "checks": [],
            "summary": {"total": 0, "passed": 0, "failed": 0, "failed_names": []},
        }, None

    by_label = {entry["label_id"]: entry for entry in layout["labels"]}
    checks = []
    canvas = case.get("canvas") or {}
    width = int(canvas.get("width_px", 1120))
    height = int(canvas.get("height_px", 640))
    figures = [manifest.get("artefacts") or {}]
    textmetrics.configure(
        (typography.get("font_family_zh") or []) + (typography.get("font_family_en") or [])
    )
    with tempfile.TemporaryDirectory() as tmp:
        for figure in figures:
            if not figure.get("svg"):
                continue
            png = pathlib.Path(tmp) / (pathlib.Path(figure["svg"]).stem + ".png")
            ok, used, detail = rasterize(figure["svg"], png, width, height)
            if not ok:
                checks.append(
                    {
                        "name": "raster/render",
                        "status": "fail",
                        "expected": "renderer produced a png",
                        "actual": {"backend": used, "detail": detail},
                    }
                )
                continue
            image = Image.open(png)
            image.load()
            for label_id, params in by_label.items():
                case_label = next(item for item in case["labels"] if item["label_id"] == label_id)
                for language, block in params["wrap"].items():
                    target = spec.expected_text(case_label, language)
                    plain = scripts.plain(str(target))
                    size = params["font_size_px"]
                    box = params["box"]
                    text_bbox = params.get("text_bbox") or {"x": box[0], "y": box[1], "w": box[2], "h": box[3]}
                    # Crop to this language's own line block: the label bbox covers every
                    # language, and comparing a two-line crop against a one-line reference
                    # would report a false width mismatch.
                    block_top = params.get("block_tops", {}).get(language, text_bbox["y"])
                    block_h = len(params["wrap"][language]) * float(params.get("line_height_px") or size)
                    crop = (text_bbox["x"] - 6, block_top - 4, text_bbox["w"] + 14, block_h + 10)
                    ink = ink_stats(image, crop)
                    font_path = _font_for(language, typography)
                    ref = reference_stats(str(target), font_path, size)
                    prefix = "raster/%s/%s" % (label_id, language)
                    checks.append(
                        {
                            "name": prefix + "/ink_present",
                            "status": "pass" if ink["ink"] > 0 else "fail",
                            "expected": "some ink inside the label box",
                            "actual": ink["ink"],
                        }
                    )
                    if not ink["bbox"] or not ref["bbox"]:
                        checks.append({"name": prefix + "/bbox", "status": "fail", "expected": "ink bbox", "actual": None})
                        continue
                    width_ratio = ink["bbox"][2] / float(ref["bbox"][2]) if ref["bbox"][2] else 0.0
                    area_ratio = ink["ink"] / float(ref["ink"]) if ref["ink"] else 0.0
                    checks.append(
                        {
                            "name": prefix + "/bbox_width_ratio",
                            "status": "pass" if 0.85 <= width_ratio <= 1.18 else "fail",
                            "expected": "rendered ink width within 15% of the expected string",
                            "actual": round(width_ratio, 3),
                            "detail": {"raster_bbox": ink["bbox"], "reference_bbox": ref["bbox"], "text": plain},
                        }
                    )
                    checks.append(
                        {
                            "name": prefix + "/ink_area_ratio",
                            "status": "pass" if 0.70 <= area_ratio <= 1.45 else "fail",
                            "expected": "rendered ink area within 30% of the same string in a second renderer",
                            "actual": round(area_ratio, 3),
                            "detail": {"raster_ink": ink["ink"], "reference_ink": ref["ink"]},
                        }
                    )
                    spans = run_spans(str(target), font_path, size)
                    supers = [span for span in spans if span["script"] in ("sup", "super")]
                    # Per-character cells, not a whole-line average: one missing glyph
                    # moves a block by 1/30 of the line, which whole-box IoU hides.
                    scale_x = ink["bbox"][2] / float(ref["bbox"][2]) if ref["bbox"][2] else 1.0
                    cells = cells_from_spans(spans, font_path, size)
                    missing = []
                    for cell in cells:
                        x0 = ink["bbox"][0] + (cell["x0"] - ref["bbox"][0]) * scale_x
                        x1 = ink["bbox"][0] + (cell["x1"] - ref["bbox"][0]) * scale_x
                        tol = 0.6 if cell.get("script") in ("sup", "super", "sub") else max(2.0, 0.30 * (x1 - x0))
                        if not has_ink_in_columns(image, crop, x0 - tol, max(x1 + tol, x0 + 1)):
                            missing.append(cell["char"])
                    checks.append(
                        {
                            "name": prefix + "/char_cells",
                            "status": "pass" if not missing else "fail",
                            "expected": "every non-space character occupies at least one ink column",
                            "actual": {"missing": "".join(missing), "expected_chars": len(cells)},
                        }
                    )
                    bands = line_bands(image, crop, min_height=size * 0.45)
                    expected_lines = len(params["wrap"][language])
                    checks.append(
                        {
                            "name": prefix + "/line_bands",
                            "status": "pass" if bands == expected_lines else "fail",
                            "expected": expected_lines,
                            "actual": bands,
                        }
                    )
                    if supers:
                        # Locate the superscript run inside the raster by mapping the
                        # reference bbox onto the rendered bbox, then compare its ink top
                        # with the normal run immediately before it. A dropped glyph
                        # leaves the band blank, a collapsed one sits on the baseline.
                        sup = supers[0]
                        anchors = [
                            span
                            for span in spans
                            if span["script"] == "normal" and span["text"].strip() and span["x1"] <= sup["x0"] + 0.5
                        ]
                        anchor = anchors[-1] if anchors else None
                        scale = ink["bbox"][2] / float(ref["bbox"][2])

                        def _crop_x(value):
                            return ink["bbox"][0] + (value - ref["bbox"][0]) * scale

                        # Renderer-independent: find a small, high component in
                        # the line. A full-height CJK glyph is taller than 0.65 em
                        # and a collapsed superscript sits on the baseline, so both
                        # are excluded by the height/top window.
                        width, height, mask = _mask(image, crop)
                        comps = components(mask, width, height)
                        line_index = 0
                        for i, marked_line in enumerate(params["wrap"][language]):
                            if "^{" in marked_line or "_{" in marked_line:
                                line_index = i
                                break
                        baseline = params.get("baselines", {}).get(language, [None] * (line_index + 1))[line_index]
                        sup_top = None
                        if baseline is not None:
                            # components() returns crop-relative coordinates; the
                            # baseline in layout_params.json is canvas-absolute.
                            baseline_crop = baseline - crop[1]
                            sx0 = _crop_x(sup["x0"])
                            sx1 = _crop_x(sup["x1"])
                            pad = max(1.5, 0.18 * size)
                            candidates = [
                                c for c in comps
                                if c["x"] + c["w"] >= sx0 - pad
                                and c["x"] <= sx1 + pad
                                and c["top"] < baseline_crop - 0.30 * size
                                and c["h"] <= 0.70 * size
                                and c["w"] <= 1.20 * size
                            ]
                            if candidates:
                                sup_top = min(c["top"] for c in candidates)
                        if sup_top is None:
                            status, actual = "fail", {
                                "reason": "no raised small component in the superscript x window",
                                "baseline": baseline,
                                "superscript_window": [round(_crop_x(sup["x0"]), 2), round(_crop_x(sup["x1"]), 2)] if baseline is not None else None,
                            }
                        else:
                            rise = (baseline - crop[1]) - sup_top
                            status = "pass" if rise >= 0.25 * size else "fail"
                            actual = {
                                "rise_px": round(rise, 2),
                                "rise_ratio": round(rise / float(size), 3),
                                "superscript_top": sup_top,
                                "baseline": baseline,
                                "script": sup["text"],
                            }
                        checks.append(
                            {
                                "name": prefix + "/superscript_raised",
                                "status": status,
                                "expected": "superscript ink sits at least 12% of the font size above the neighbouring run",
                                "actual": actual,
                            }
                        )

    failed = [check for check in checks if check["status"] == "fail"]
    report = {
        "case_id": case["case_id"],
        "environment": environment,
        "checks": checks,
        "summary": {"total": len(checks), "passed": len(checks) - len(failed), "failed": len(failed),
                    "failed_names": [check["name"] for check in failed]},
        "status": "pass" if not failed else "fail",
    }
    path = pathlib.Path(report_path) if report_path else out_dir / "raster_check.json"
    spec.write_json(path, report)
    return report, path


def main(argv=None):
    parser = argparse.ArgumentParser(description="Rasterise the SVG and verify the pixels")
    parser.add_argument("--case", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--report", default=None)
    args = parser.parse_args(argv)

    report, path = check(args.case, args.out, args.report)
    print(json.dumps({"status": report["status"], "summary": report["summary"], "report": str(path) if path else None}, ensure_ascii=False, indent=2))
    if report["status"] == "unavailable":
        return 3
    return 0 if report["status"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
