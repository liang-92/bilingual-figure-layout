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

It cannot prove the characters are correct. Every check is marked `coarse: true`;
the caller writes top-level `status=partial` and dimension status
`coarse_pass`/`coarse_fail`, with the reason in `status_detail`. It never writes
top-level `pass`.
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


def _render_reference(text, font_path, size):
    """Render one target string with Pillow/FreeType, scripts as separate runs."""
    from PIL import Image, ImageDraw, ImageFont

    from lib import scripts

    runs = scripts.parse(text)
    sized = []
    total = 0.0
    for run in runs:
        run_size = max(1, int(round(size * (0.72 if run["script"] != "normal" else 1.0))))
        font = ImageFont.truetype(font_path, run_size)
        width = font.getlength(run["text"])
        sized.append((run, font, run_size, width))
        total += width
    canvas = Image.new("L", (max(8, int(round(total)) + 12), max(8, int(round(size * 2.6)))), 255)
    draw = ImageDraw.Draw(canvas)
    cursor = 6.0
    baseline = size * 1.8
    for run, font, run_size, width in sized:
        if run["script"] == "sup":
            offset = -size * 0.45
        elif run["script"] == "sub":
            offset = size * 0.18
        else:
            offset = 0.0
        draw.text((cursor, baseline - run_size + offset), run["text"], font=font, fill=0)
        cursor += width
    return canvas


def _cells(text, font_path, size):
    """Expected character cells in the reference canvas, including scripts."""
    from PIL import ImageFont

    from lib import scripts

    cells = []
    cursor = 6.0
    for run in scripts.parse(text):
        run_size = max(1, int(round(size * (0.72 if run["script"] != "normal" else 1.0))))
        font = ImageFont.truetype(font_path, run_size)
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
                    }
                )
            cursor += width
    return cells


def text_match(image_path, labels, fonts):
    """Independent read-back of the rendered text, no OCR and no model.

    The expected string is rendered with the same font stack and compared to the
    output crop by normalized cross-correlation.  A second pass cuts the line
    into per-character cells (superscripts get their own smaller cell) and runs
    the same NCC on each cell.  This catches "the pixels say something else"
    instead of re-reading the plan that produced the pixels.
    """
    from PIL import Image

    from lib import textmetrics

    font_path = textmetrics._resolve_font(fonts)
    if not font_path:
        return {"status": "not_checked", "reason": "no_readable_font", "labels": [], "summary": {"total": 0, "passed": 0, "failed": 0}}
    image = Image.open(image_path)
    image.load()
    rows = []
    for entry in labels:
        box = entry.get("box")
        target = entry.get("target") or entry.get("target_zh") or entry.get("target_en")
        if not box or len(box) != 4 or not target:
            continue
        size = int(entry.get("font_size_px") or max(10, round(box[3] * 0.45)))
        crop = image.crop((int(box[0]), int(box[1]), int(box[0] + box[2]), int(box[1] + box[3]))).convert("L")
        out_box = _text_bbox(crop)
        if not out_box:
            rows.append({"label_id": entry.get("label_id"), "target": target, "ncc": 0.0, "status": "fail", "reason": "blank_target_box", "chars": []})
            continue
        out_crop = crop.crop(out_box)
        reference = _render_reference(str(target), font_path, size)
        ref_box = _text_bbox(reference)
        if not ref_box:
            rows.append({"label_id": entry.get("label_id"), "target": target, "ncc": 0.0, "status": "fail", "reason": "reference_render_failed", "chars": []})
            continue
        ref_crop = reference.crop(ref_box)
        if ref_crop.width < 2 or ref_crop.height < 2 or out_crop.width < 2 or out_crop.height < 2:
            rows.append({"label_id": entry.get("label_id"), "target": target, "ncc": 0.0, "status": "fail", "reason": "degenerate_crop", "chars": []})
            continue
        # Scale the reference to the rendered ink box.  NCC is invariant to
        # brightness/contrast but not to size, so this is the alignment step.
        aligned = ref_crop.resize(out_crop.size, Image.LANCZOS)
        ncc = round(_ncc(out_crop, aligned), 4)
        scale_x = out_crop.width / float(ref_crop.width)
        char_rows = []
        for cell in _cells(str(target), font_path, size):
            char_ref = _render_reference(
                ("^{%s}" % cell["char"]) if cell["script"] == "sup" else (
                    ("_{%s}" % cell["char"]) if cell["script"] == "sub" else cell["char"]
                ),
                font_path,
                size,
            )
            char_box = _text_bbox(char_ref)
            if not char_box:
                char_rows.append({"char": cell["char"], "script": cell["script"], "ncc": 0.0})
                continue
            char_crop = char_ref.crop(char_box)
            scale_y = out_crop.height / float(ref_crop.height)
            target_w = max(2, min(out_crop.width, int(round(char_crop.width * scale_x))))
            target_h = max(2, min(out_crop.height, int(round(char_crop.height * scale_y))))
            target_image = char_crop.resize((target_w, target_h), Image.LANCZOS)
            expected = int(round((cell["x0"] - ref_box[0]) * scale_x))
            expected_y = int(round((char_box[1] - ref_box[1]) * scale_y))
            expected_y = max(0, min(out_crop.height - target_h, expected_y))
            span = max(3, int(round(0.65 * size * scale_x)))
            best = 0.0
            low = max(0, expected - span)
            high = min(out_crop.width - target_w, expected + span)
            for start in range(low, high + 1):
                piece = out_crop.crop((start, expected_y, start + target_w, expected_y + target_h))
                best = max(best, _ncc(piece, target_image))
            char_rows.append({"char": cell["char"], "script": cell["script"], "ncc": round(best, 4)})
        missing = [row["char"] for row in char_rows if row["ncc"] < 0.55]
        superscript = [row for row in char_rows if row["script"] in ("sup", "sub")]
        status = "pass" if ncc >= 0.85 and not missing else "fail"
        rows.append(
            {
                "label_id": entry.get("label_id"),
                "target": target,
                "ncc": ncc,
                "status": status,
                "chars": char_rows,
                "missing_chars": missing,
                "superscript": superscript,
                "font": pathlib.Path(font_path).name,
                "font_size_px": size,
            }
        )
    failed = [row for row in rows if row["status"] != "pass"]
    return {
        "status": "pass" if rows and not failed else ("fail" if rows else "not_checked"),
        "labels": rows,
        "summary": {"total": len(rows), "passed": len(rows) - len(failed), "failed": len(failed)},
        "thresholds": {"full_ncc": 0.85, "char_ncc": 0.55},
    }
