#!/usr/bin/env python3
"""Coarse, honest scoring for a bitmap base.

A raster base has no text nodes, so exact character comparison is impossible.
Leaving four dimensions `not_checked` is honest but useless to the grader; this
module extracts what a bitmap *can* prove:

- the label region is not blank;
- the number of rendered lines equals the number of laid-out lines;
- the ink stays inside the label box;
- line spacing is consistent with the layout's line height;
- outside the target-label mask, the output is pixel-identical to the input
  (max channel difference plus a masked block SSIM).

It cannot prove unresolved font/anti-alias differences beyond the template NCC,
so every check is marked `coarse: true`, and label_check lists the limits.  The
caller writes `coarse_pass` dimensions and only writes top-level `ok` when all
delivered artifacts and checks are complete; missing plan/target stays
`partial`/`fail` and never claims exact OCR.
"""

import json
import pathlib

PACKAGE_ROOT = pathlib.Path(__file__).resolve().parent


def _mask(image, box):
    grey = image.convert("L")
    width, height = grey.size
    data = grey.tobytes()
    x0 = max(0, int(box[0]))
    y0 = max(0, int(box[1]))
    x1 = min(width, int(box[0] + box[2]))
    y1 = min(height, int(box[1] + box[3]))
    mask = bytearray(max(0, x1 - x0) * max(0, y1 - y0))
    out_w = max(0, x1 - x0)
    for y in range(y0, y1):
        row = y * width
        base = (y - y0) * out_w
        for x in range(x0, x1):
            if data[row + x] < 200:
                mask[base + (x - x0)] = 1
    return out_w, max(0, y1 - y0), mask


def _stats(image, box):
    width, height, mask = _mask(image, box)
    if not any(mask):
        return {"ink": 0, "bbox": None, "bands": []}
    min_x, min_y, max_x, max_y = width, height, -1, -1
    active_rows = []
    ink = 0
    for y in range(height):
        row = y * width
        row_active = False
        for x in range(width):
            if mask[row + x]:
                ink += 1
                row_active = True
                min_x = min(min_x, x)
                max_x = max(max_x, x)
                min_y = min(min_y, y)
                max_y = max(max_y, y)
        active_rows.append(row_active)
    bands = []
    start = None
    for y, flag in enumerate(active_rows):
        if flag and start is None:
            start = y
        elif not flag and start is not None:
            bands.append((start, y - 1))
            start = None
    if start is not None:
        bands.append((start, height - 1))
    return {
        "ink": ink,
        "bbox": [min_x, min_y, max_x - min_x + 1, max_y - min_y + 1],
        "bands": bands,
    }


def _non_target(base_path, out_path, boxes, pad=8, pads=None):
    """Mask every target label box, then compare the rest pixel by pixel.

    Two numbers are reported: the maximum absolute channel difference outside
    the mask, and a block SSIM averaged only over 8x8 blocks that do not touch
    the mask.  Blocks are skipped rather than inpainted so a changed arrow or
    panel border can never be hidden inside a text box.
    """
    from PIL import Image, ImageChops

    base = Image.open(base_path).convert("RGB")
    out = Image.open(out_path).convert("RGB")
    if base.size != out.size:
        return {
            "status": "fail",
            "reason": "canvas_size_changed",
            "base_size": list(base.size),
            "output_size": list(out.size),
        }
    width, height = base.size
    mask = bytearray(width * height)
    if pads is None:
        pads = [pad] * len(boxes)
    if len(pads) != len(boxes):
        raise ValueError("pads must match boxes")
    for box, box_pad in zip(boxes, pads):
        x0 = max(0, int(box[0]) - box_pad)
        y0 = max(0, int(box[1]) - box_pad)
        x1 = min(width, int(box[0] + box[2]) + box_pad)
        y1 = min(height, int(box[1] + box[3]) + box_pad)
        for y in range(y0, y1):
            row = y * width
            mask[row + x0:row + x1] = b"\x01" * max(0, x1 - x0)

    base_bytes = base.tobytes()
    out_bytes = out.tobytes()
    max_diff = 0
    changed = 0
    outside = 0
    for index, inside in enumerate(mask):
        if inside:
            continue
        outside += 1
        offset = index * 3
        delta = max(
            abs(base_bytes[offset] - out_bytes[offset]),
            abs(base_bytes[offset + 1] - out_bytes[offset + 1]),
            abs(base_bytes[offset + 2] - out_bytes[offset + 2]),
        )
        if delta:
            changed += 1
            if delta > max_diff:
                max_diff = delta

    c1 = (0.01 * 255) ** 2
    c2 = (0.03 * 255) ** 2
    ssim_total = 0.0
    blocks = 0
    block = 8
    for by in range(0, height - block + 1, block):
        for bx in range(0, width - block + 1, block):
            touched = False
            for yy in range(by, by + block):
                row = yy * width
                if any(mask[row + bx:row + bx + block]):
                    touched = True
                    break
            if touched:
                continue
            sum_a = sum_b = sum_aa = sum_bb = sum_ab = 0.0
            for yy in range(by, by + block):
                for xx in range(bx, bx + block):
                    offset = (yy * width + xx) * 3
                    a = 0.299 * base_bytes[offset] + 0.587 * base_bytes[offset + 1] + 0.114 * base_bytes[offset + 2]
                    b = 0.299 * out_bytes[offset] + 0.587 * out_bytes[offset + 1] + 0.114 * out_bytes[offset + 2]
                    sum_a += a
                    sum_b += b
                    sum_aa += a * a
                    sum_bb += b * b
                    sum_ab += a * b
            n = float(block * block)
            mean_a = sum_a / n
            mean_b = sum_b / n
            var_a = sum_aa / n - mean_a * mean_a
            var_b = sum_bb / n - mean_b * mean_b
            cov = sum_ab / n - mean_a * mean_b
            numerator = (2 * mean_a * mean_b + c1) * (2 * cov + c2)
            denominator = (mean_a * mean_a + mean_b * mean_b + c1) * (var_a + var_b + c2)
            ssim_total += numerator / denominator if denominator else 1.0
            blocks += 1

    ssim = round(ssim_total / blocks, 6) if blocks else None
    return {
        "status": "pass" if max_diff <= 3 and ssim is not None and ssim >= 0.995 else "fail",
        "mask_padding_px": pads if len(set(pads)) > 1 else pads[0],
        "mask_padding_rule": "max(8, 0.20*font_size_px)",
        "mask_coverage": round((sum(mask) / float(width * height)) * 100, 3),
        "outside_pixels": outside,
        "outside_changed_pixels": changed,
        "max_abs_diff": max_diff,
        "ssim": ssim,
        "ssim_blocks": blocks,
        "thresholds": {"max_abs_diff": 3, "ssim": 0.995},
    }


def check(case, out_dir, layout, image_path, base_image=None):
    from PIL import Image

    image = Image.open(image_path)
    image.load()
    checks = []
    if base_image:
        boxes = [entry["box"] for entry in layout["labels"]]
        pads = [max(8, int(round(0.20 * float(entry.get("font_size_px") or entry["box"][3] * 0.45)))) for entry in layout["labels"]]
        invariance = _non_target(base_image, image_path, boxes, pads=pads)
        checks.append(
            {
                "name": "bitmap/non_target/max_abs_diff",
                "status": "pass" if invariance.get("max_abs_diff", 999) <= 3 else "fail",
                "coarse": True,
                "expected": "<= 3 / 255 outside the target mask",
                "actual": invariance.get("max_abs_diff"),
                "detail": invariance,
            }
        )
        checks.append(
            {
                "name": "bitmap/non_target/ssim",
                "status": "pass" if (invariance.get("ssim") or 0) >= 0.995 else "fail",
                "coarse": True,
                "expected": ">= 0.995 outside the target mask",
                "actual": invariance.get("ssim"),
                "detail": {"ssim_blocks": invariance.get("ssim_blocks")},
            }
        )
    for entry in layout["labels"]:
        label_id = entry["label_id"]
        box = entry["box"]
        for language, lines in entry["wrap"].items():
            text_bbox = entry.get("text_bbox") or {"x": box[0], "y": box[1], "w": box[2], "h": box[3]}
            top = entry.get("block_tops", {}).get(language, text_bbox["y"])
            line_h = float(entry.get("line_height_px") or entry["font_size_px"])
            crop = (text_bbox["x"], top - 2, text_bbox["w"], line_h * len(lines) + 4)
            stats = _stats(image, crop)
            prefix = "bitmap/%s/%s" % (label_id, language)
            checks.append(
                {
                    "name": prefix + "/ink_present",
                    "status": "pass" if stats["ink"] > 0 else "fail",
                    "coarse": True,
                    "expected": "label region is not blank",
                    "actual": stats["ink"],
                }
            )
            checks.append(
                {
                    "name": prefix + "/line_count",
                    "status": "pass" if len(stats["bands"]) == len(lines) else "fail",
                    "coarse": True,
                    "expected": len(lines),
                    "actual": len(stats["bands"]),
                }
            )
            if not stats["bbox"]:
                continue
            inside = (
                stats["bbox"][0] >= -2
                and stats["bbox"][1] >= -2
                and stats["bbox"][0] + stats["bbox"][2] <= crop[2] + 2
                and stats["bbox"][1] + stats["bbox"][3] <= crop[3] + 2
            )
            checks.append(
                {
                    "name": prefix + "/inside_box",
                    "status": "pass" if inside else "fail",
                    "coarse": True,
                    "expected": "ink inside the label box",
                    "actual": stats["bbox"],
                }
            )
            if len(stats["bands"]) >= 2:
                centres = [(start + end) / 2.0 for start, end in stats["bands"]]
                gaps = [round(centres[i + 1] - centres[i], 2) for i in range(len(centres) - 1)]
                consistent = all(abs(gap - line_h) <= max(3.0, line_h * 0.35) for gap in gaps)
                checks.append(
                    {
                        "name": prefix + "/line_spacing",
                        "status": "pass" if consistent else "fail",
                        "coarse": True,
                        "expected": round(line_h, 2),
                        "actual": gaps,
                    }
                )
    failed = [check for check in checks if check["status"] == "fail"]
    return {
        "mode": "coarse",
        "checks": checks,
        "summary": {
            "total": len(checks),
            "passed": len(checks) - len(failed),
            "failed": len(failed),
            "failed_names": [check["name"] for check in failed],
        },
    }

def _text_bbox(image):
    """Ink bbox of a grayscale crop, or None when the crop is blank."""
    grey = image.convert("L")
    mask = grey.point(lambda value: 255 if value < 245 else 0)
    return mask.getbbox()


def _ncc(left, right):
    """Normalized cross-correlation of two same-size grayscale images."""
    a = list(left.convert("L").getdata())
    b = list(right.convert("L").getdata())
    if len(a) != len(b) or not a:
        return 0.0
    mean_a = sum(a) / float(len(a))
    mean_b = sum(b) / float(len(b))
    num = 0.0
    den_a = 0.0
    den_b = 0.0
    for x, y in zip(a, b):
        dx = x - mean_a
        dy = y - mean_b
        num += dx * dy
        den_a += dx * dx
        den_b += dy * dy
    if den_a <= 0 or den_b <= 0:
        return 0.0
    return num / ((den_a ** 0.5) * (den_b ** 0.5))


def _needs_cjk(text):
    return any(ord(ch) > 0x2E80 for ch in str(text))


def _run_font_path(text, primary_font, fallback_font=None):
    """Mirror png_writer.draw_text_layer: CJK runs use the regular font, ASCII runs fallback."""
    if fallback_font and not _needs_cjk(text):
        return fallback_font
    return primary_font


def _render_reference(text, font_path, size, fallback_font=None):
    """Render one target string with Pillow/FreeType, scripts as separate runs."""
    from PIL import Image, ImageDraw, ImageFont

    from lib import scripts

    runs = scripts.parse(text)
    sized = []
    total = 0.0
    for run in runs:
        run_size = max(1, int(round(size * (0.72 if run["script"] != "normal" else 1.0))))
        font = ImageFont.truetype(_run_font_path(run["text"], font_path, fallback_font), run_size)
        width = font.getlength(run["text"])
        sized.append((run, font, run_size, width))
        total += width
    canvas = Image.new("L", (max(8, int(round(total)) + 12), max(8, int(round(size * 2.6)))), 255)
    draw = ImageDraw.Draw(canvas)
    cursor = 6.0
    baseline = size * 1.8
    for run, font, run_size, width in sized:
        if run["script"] == "sup":
            offset = -size * 0.35
        elif run["script"] == "sub":
            offset = size * 0.20
        else:
            offset = 0.0
        draw.text((cursor, baseline + offset), run["text"], font=font, fill=0, anchor="ls")
        cursor += width
    return canvas


def _cells(text, font_path, size, fallback_font=None):
    """Expected character cells in the reference canvas, including scripts."""
    from PIL import ImageFont

    from lib import scripts

    cells = []
    cursor = 6.0
    for run in scripts.parse(text):
        run_size = max(1, int(round(size * (0.72 if run["script"] != "normal" else 1.0))))
        selected_font = _run_font_path(run["text"], font_path, fallback_font)
        font = ImageFont.truetype(selected_font, run_size)
        for ch in run["text"]:
            width = font.getlength(ch)
            if ch.strip():
                cells.append(
                    {
                        "char": ch,
                        "script": run["script"],
                        "x0": cursor,
                        "x1": cursor + width,
                        "size": run_size,
                        "font_path": selected_font,
                    }
                )
            cursor += width
    return cells


def _targets_for_entry(entry, language_version):
    """Return [(language, target)] restricted to the case's language version."""
    if entry.get("target") is not None and entry.get("target_zh") is None and entry.get("target_en") is None:
        lang = entry.get("language") or (language_version if language_version in ("zh", "en") else "en")
        return [(lang, str(entry["target"]))]
    targets = []
    include_unknown = language_version not in ("zh", "en", "bilingual")
    if include_unknown or language_version in ("zh", "bilingual"):
        if entry.get("target_zh") is not None:
            targets.append(("zh", str(entry["target_zh"])))
    if include_unknown or language_version in ("en", "bilingual"):
        if entry.get("target_en") is not None:
            targets.append(("en", str(entry["target_en"])))
    if not targets and entry.get("target") is not None:
        lang = entry.get("language") or (language_version if language_version in ("zh", "en") else "en")
        targets.append((lang, str(entry["target"])))
    return targets


def _compare_region(crop, text, font_path, size, fallback_font=None):
    """Compare one text line rendered in `crop` against a target string."""
    from PIL import Image

    out_box = _text_bbox(crop)
    if not out_box:
        return {"ncc": 0.0, "status": "fail", "reason": "blank_target_box", "chars": [], "missing_chars": [], "superscript": []}
    out_crop = crop.crop(out_box)
    reference = _render_reference(str(text), font_path, size, fallback_font=fallback_font)
    ref_box = _text_bbox(reference)
    if not ref_box:
        return {"ncc": 0.0, "status": "fail", "reason": "reference_render_failed", "chars": [], "missing_chars": [], "superscript": []}
    ref_crop = reference.crop(ref_box)
    if ref_crop.width < 2 or ref_crop.height < 2 or out_crop.width < 2 or out_crop.height < 2:
        return {"ncc": 0.0, "status": "fail", "reason": "degenerate_crop", "chars": [], "missing_chars": [], "superscript": []}
    # When both crops are already at the same font scale (normal for our own
    # Pillow composite), allow a 1-2 px anti-alias boundary shift instead of
    # resampling 16 px glyphs to 17 px.  Larger size gaps still use resize.
    padded_ncc = None
    if abs(out_crop.width - ref_crop.width) <= 3 and abs(out_crop.height - ref_crop.height) <= 3:
        from PIL import Image as _Image

        canvas_w = max(out_crop.width, ref_crop.width)
        canvas_h = max(out_crop.height, ref_crop.height)
        best = -1.0
        for out_y in range(0, canvas_h - out_crop.height + 1):
            for out_x in range(0, canvas_w - out_crop.width + 1):
                for ref_y in range(0, canvas_h - ref_crop.height + 1):
                    for ref_x in range(0, canvas_w - ref_crop.width + 1):
                        left = _Image.new("L", (canvas_w, canvas_h), 255)
                        right = _Image.new("L", (canvas_w, canvas_h), 255)
                        left.paste(out_crop, (out_x, out_y))
                        right.paste(ref_crop, (ref_x, ref_y))
                        best = max(best, _ncc(left, right))
        padded_ncc = best
    if padded_ncc is not None:
        aligned = None
        ncc = round(padded_ncc, 4)
    else:
        aligned = ref_crop.resize(out_crop.size, Image.LANCZOS)
        ncc = round(_ncc(out_crop, aligned), 4)
    scale_x = out_crop.width / float(ref_crop.width)
    scale_y = scale_x if padded_ncc is not None else out_crop.height / float(ref_crop.height)
    char_rows = []
    for cell in _cells(str(text), font_path, size, fallback_font=fallback_font):
        char_ref = _render_reference(
            ("^{%s}" % cell["char"]) if cell["script"] == "sup" else (
                ("_{%s}" % cell["char"]) if cell["script"] == "sub" else cell["char"]
            ),
            cell.get("font_path") or font_path,
            size,
            fallback_font=None,
        )
        char_box = _text_bbox(char_ref)
        if not char_box:
            char_rows.append({"char": cell["char"], "script": cell["script"], "ncc": 0.0})
            continue
        char_crop = char_ref.crop(char_box)
        target_w = max(2, int(round(char_crop.width * scale_x)))
        target_h = max(2, int(round(char_crop.height * scale_y)))
        target_image = char_crop.resize((target_w, target_h), Image.LANCZOS)
        expected = int(round((cell["x0"] - ref_box[0]) * scale_x))
        expected_y = int(round((char_box[1] - ref_box[1]) * scale_y))
        span = max(3, int(round(0.65 * size * scale_x)))
        span_y = 3 if padded_ncc is not None else 1
        best = 0.0
        low = max(0, expected - span)
        high = out_crop.width - target_w + (span if padded_ncc is not None else 0)
        for start in range(low, max(low, high) + 1):
            for y_start in range(max(0, expected_y - span_y), expected_y + span_y + 1):
                if start < 0 or y_start < 0:
                    continue
                piece = out_crop.crop((start, y_start, start + target_w, y_start + target_h))
                if piece.size != (target_w, target_h):
                    canvas = Image.new("L", (target_w, target_h), 255)
                    canvas.paste(piece, (0, 0))
                    piece = canvas
                best = max(best, _ncc(piece, target_image))
        char_rows.append({"char": cell["char"], "script": cell["script"], "ncc": round(best, 4)})
    missing = [row["char"] for row in char_rows if row["ncc"] < 0.55]
    superscript = [row for row in char_rows if row["script"] in ("sup", "sub")]
    return {
        "ncc": ncc,
        "status": "pass" if ncc >= 0.85 and not missing else "fail",
        "chars": char_rows,
        "missing_chars": missing,
        "superscript": superscript,
    }


def text_match(image_path, labels, fonts, layout_by_label=None, language_version=None, render_fonts=None):
    """Independent read-back of the rendered text, no OCR and no model.

    Each required language is checked separately (a bilingual label produces two
        rows).  A wrapped line is compared against its own band using the layout's
    block top and line height, so a line break is not misread as a mismatch.
    The reference glyphs use exactly the same font selection as the renderer
    when `render_fonts` is supplied (CJK runs regular, ASCII runs fallback);
    this avoids false NCC failures on mixed script lines and superscripts.
    """
    from PIL import Image

    from lib import scripts, textmetrics

    render_regular = None
    render_fallback = None
    if isinstance(render_fonts, (list, tuple)) and len(render_fonts) == 2:
        render_regular, render_fallback = str(render_fonts[0]), str(render_fonts[1])
    if isinstance(fonts, dict):
        font_for = lambda lang: textmetrics._resolve_font(fonts.get(lang) or [])
    else:
        single_font = textmetrics._resolve_font(fonts)
        font_for = lambda lang: single_font
    image = Image.open(image_path)
    image.load()
    rows = []
    for entry in labels:
        box = entry.get("box")
        if not box or len(box) != 4:
            continue
        layout_entry = (layout_by_label or {}).get(entry.get("label_id"), {})
        for language, target in _targets_for_entry(entry, language_version):
            font_path = render_regular or font_for(language)
            fallback_font = render_fallback if render_regular else None
            if not font_path:
                rows.append({"label_id": entry.get("label_id"), "language": language, "target": target, "ncc": 0.0, "status": "fail", "reason": "no_readable_font", "chars": []})
                continue
            size = int(round(float(
                layout_entry.get("font_size_px")
                or entry.get("font_size_px")
                or max(10, round(box[3] * 0.45))
            )))
            wrap = (layout_entry.get("wrap") or {}).get(language)
            line_targets = [str(item) for item in wrap] if wrap else [target]
            top = (layout_entry.get("block_tops") or {}).get(language)
            layout_languages = layout_entry.get("languages") or []
            has_block_geometry = top is not None and (len(line_targets) > 1 or len(layout_languages) > 1)
            if len(line_targets) == 1 and not has_block_geometry:
                crop = image.crop((int(box[0]), int(box[1]), int(box[0] + box[2]), int(box[1] + box[3]))).convert("L")
                result = _compare_region(crop, line_targets[0], font_path, size, fallback_font=fallback_font)
                rows.append({
                    "label_id": entry.get("label_id"),
                    "language": language,
                    "target": target,
                    "lines": 1,
                    "ncc": result["ncc"],
                    "status": result["status"],
                    "reason": result.get("reason"),
                    "chars": result["chars"],
                    "missing_chars": result["missing_chars"],
                    "superscript": result["superscript"],
                    "font": pathlib.Path(font_path).name,
                    "font_fallback": pathlib.Path(fallback_font).name if fallback_font else None,
                    "font_size_px": size,
                })
                continue
            line_h = float(layout_entry.get("line_height_px") or size * 1.28)
            if top is None:
                rows.append({"label_id": entry.get("label_id"), "language": language, "target": target, "lines": len(line_targets), "ncc": 0.0, "status": "fail", "reason": "wrapped_layout_geometry_missing", "chars": []})
                continue
            line_results = []
            for index, line_target in enumerate(line_targets):
                y0 = max(0, int(round(float(top) + index * line_h - 2)))
                y1 = min(image.height, int(round(float(top) + (index + 1) * line_h + 2)))
                x0 = max(0, int(box[0]))
                x1 = min(image.width, int(box[0] + box[2]))
                band = image.crop((x0, y0, x1, y1)).convert("L")
                line_results.append(_compare_region(band, line_target, font_path, size, fallback_font=fallback_font))
            ncc = round(min(item["ncc"] for item in line_results), 4)
            missing = [char for item in line_results for char in item["missing_chars"]]
            chars = [char for item in line_results for char in item["chars"]]
            superscript = [char for item in line_results for char in item["superscript"]]
            status = "pass" if all(item["status"] == "pass" for item in line_results) else "fail"
            rows.append({
                "label_id": entry.get("label_id"),
                "language": language,
                "target": target,
                "lines": len(line_targets),
                "ncc": ncc,
                "status": status,
                "chars": chars,
                "missing_chars": missing,
                "superscript": superscript,
                "font": pathlib.Path(font_path).name,
                "font_fallback": pathlib.Path(fallback_font).name if fallback_font else None,
                "font_size_px": size,
            })
    failed = [row for row in rows if row["status"] != "pass"]
    return {
        "status": "pass" if rows and not failed else ("fail" if rows else "not_checked"),
        "labels": rows,
        "summary": {"total": len(rows), "passed": len(rows) - len(failed), "failed": len(failed)},
        "thresholds": {"full_ncc": 0.85, "char_ncc": 0.55},
    }
