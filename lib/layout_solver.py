"""Typography solver: font size ladder, wrapping, bilingual stacking, overlap test.

The solver never guesses a size.  It walks the configured ladder from large to
small and takes the first size at which the measured text fits the label box.
For a bilingual label the two languages share one size (the smaller of the two
fits), which keeps the pair visually tied together instead of one line shouting
louder than the other.
"""

from . import scripts, textmetrics
from .spec import required_languages

BILINGUAL_GAP_RATIO = 0.35


def pt_to_px(pt, dpi):
    return round(float(pt) * dpi / 72.0, 2)


CLOSING_STARTS = "°%‰℃，。、；：）」』】,.;:!?)]}"
UNIT_STARTS = "µμ"


def _tokenize_run(text):
    """Latin splits on spaces/hyphens, CJK splits per character."""
    tokens = []
    buffer = ""
    for ch in text:
        if textmetrics.is_cjk(ch):
            if buffer:
                tokens.append(buffer)
                buffer = ""
            tokens.append(ch)
            continue
        buffer += ch
        if ch in " -":
            tokens.append(buffer)
            buffer = ""
    if buffer:
        tokens.append(buffer)
    return [token for token in tokens if token]


def _token_stream(runs):
    """Build atomic tokens: a super/subscript never splits from its base token."""
    atoms = []
    pending_scripts = []
    for run in runs:
        text = run.get("text", "")
        if not text:
            continue
        if run["script"] != "normal":
            if atoms:
                atoms[-1]["runs"].append({"text": text, "script": run["script"]})
            else:
                pending_scripts.append({"text": text, "script": run["script"]})
            continue
        pieces = _tokenize_run(text)
        for index, piece in enumerate(pieces):
            atom = {"runs": [{"text": piece, "script": "normal"}]}
            if pending_scripts and index == 0:
                atom["runs"] = pending_scripts + atom["runs"]
                pending_scripts = []
            atoms.append(atom)
    if pending_scripts:
        atoms.append({"runs": pending_scripts})

    # Never start a line with a unit sign or a closing bracket, and never split a
    # number from its unit: "37" / "°C" must travel together.
    glued = []
    for atom in atoms:
        first = atom["runs"][0]["text"][:1] if atom["runs"] else ""
        if glued and first and (first in CLOSING_STARTS or first in UNIT_STARTS):
            glued[-1]["runs"].extend(atom["runs"])
        else:
            glued.append(atom)
    return glued


def _flatten_atoms(atoms):
    merged = []
    for atom in atoms:
        for run in atom["runs"]:
            if not run["text"]:
                continue
            if merged and merged[-1]["script"] == run["script"]:
                merged[-1]["text"] += run["text"]
            else:
                merged.append({"text": run["text"], "script": run["script"]})
    return merged


def _runs_width(runs, size, safety, font_family=None):
    total = 0.0
    for run in runs:
        factor = 0.72 if run["script"] in ("sup", "sub") else 1.0
        total += textmetrics.measure_width(run["text"], size * factor, safety, font_family)
    return round(total, 3)


def _atoms_width(atoms, size, safety, font_family=None):
    total = 0.0
    for atom in atoms:
        total += _runs_width(atom["runs"], size, safety, font_family)
    return round(total, 3)


def _wrap_atoms(runs, size, max_width, max_lines, safety, font_family=None):
    stream = _token_stream(runs)
    lines = []
    current = []
    for atom in stream:
        candidate = current + [atom]
        if _atoms_width(candidate, size, safety, font_family) <= max_width or not current:
            if not current and _atoms_width(candidate, size, safety, font_family) > max_width:
                return None
            current = candidate
            continue
        if _atoms_width([atom], size, safety, font_family) > max_width:
            return None
        lines.append(current)
        if len(lines) >= max_lines:
            return None
        current = [atom]
    if current:
        lines.append(current)
    if len(lines) > max_lines:
        return None
    if any(_atoms_width(line, size, safety, font_family) > max_width + 1e-6 for line in lines):
        return None
    return lines


def wrap_runs(runs, size, max_width, max_lines, safety, font_family=None):
    atoms_lines = _wrap_atoms(runs, size, max_width, max_lines, safety, font_family)
    if atoms_lines is None:
        return None
    return [_flatten_atoms(line) for line in atoms_lines]


def _font_for(text, typography):
    has_cjk = any(textmetrics.is_cjk(ch) for ch in scripts.plain(text))
    key = "font_family_zh" if has_cjk else "font_family_en"
    return key, ", ".join(
        "'%s'" % name if " " in name else name for name in typography[key]
    )


def _font_stack_for(text, typography):
    has_cjk = any(textmetrics.is_cjk(ch) for ch in scripts.plain(text))
    return list(typography["font_family_zh" if has_cjk else "font_family_en"])


def _try_size(language_text, box, size, typography, max_lines, font_family):
    inner_w = box[2] - 2 * typography["padding_px"]
    runs = scripts.parse(language_text)
    return wrap_runs(
        runs,
        size,
        inner_w,
        max_lines,
        typography["text_width_safety"],
        font_family,
    )


def _height_of(lines, size, ratio):
    return round(len(lines) * size * ratio, 3)


def solve_label(label_entry, typography):
    version = None
    box = [float(value) for value in label_entry["box"]]
    languages = list(label_entry["languages"].keys())
    inner_w = box[2] - 2 * typography["padding_px"]
    inner_h = box[3] - 2 * typography["padding_px"]
    ratio = typography["line_height_ratio"]
    safety = typography["text_width_safety"]
    max_lines = typography["max_lines"]
    ladder = [pt_to_px(pt, typography["dpi"]) for pt in typography["font_size_ladder_pt"]]
    min_size = pt_to_px(typography["min_font_size_pt"], typography["dpi"])
    font_stacks = {
        language: _font_stack_for(label_entry["languages"][language]["target"], typography)
        for language in languages
    }

    # A separate single-line probe records whether the largest rung could have
    # been used without wrapping.  It does not change the chosen size; it makes
    # the fit -> wrap -> shrink -> overflow decision auditable.
    fit_lines = {}
    fit_ok = True
    base_size = ladder[0]
    for language in languages:
        text = label_entry["languages"][language]["target"]
        lines = _try_size(text, box, base_size, typography, 1, font_stacks[language])
        fit_lines[language] = lines
        if lines is None:
            fit_ok = False
    if fit_ok:
        fit_h = sum(_height_of(fit_lines[language], base_size, ratio) for language in languages)
        if len(languages) > 1:
            fit_h += base_size * BILINGUAL_GAP_RATIO
        fit_ok = fit_h <= inner_h
    else:
        fit_h = None
    fit_test = {
        "size_px": base_size,
        "max_lines": 1,
        "fits": bool(fit_ok),
        "height": None if fit_h is None else round(fit_h, 3),
        "available_height": inner_h,
        "lines": {
            language: (len(fit_lines[language]) if fit_lines[language] else None)
            for language in languages
        },
    }

    chosen = None
    attempt_log = []
    for size in ladder:
        fits = {}
        ok = True
        for language in languages:
            text = label_entry["languages"][language]["target"]
            lines = _try_size(text, box, size, typography, max_lines, font_stacks[language])
            if lines is None:
                ok = False
                attempt_log.append({"size_px": size, "language": language, "fits": False})
                break
            fits[language] = lines
            attempt_log.append({"size_px": size, "language": language, "fits": True, "lines": len(lines)})
        if ok:
            total_h = sum(_height_of(fits[language], size, ratio) for language in languages)
            if len(languages) > 1:
                total_h += size * BILINGUAL_GAP_RATIO
            if total_h <= inner_h:
                chosen = {"size": size, "lines": fits, "total_h": round(total_h, 3)}
                break
            attempt_log.append({"size_px": size, "fits": False, "reason": "height", "needed": round(total_h, 3), "available": inner_h})

    limited = []
    if chosen is None:
        # Documented floor: take the smallest size, allow a third line, and report it.
        # A strict case (naive baseline) forbids the extra line, which is how the
        # overflow becomes measurable instead of being quietly absorbed.
        floor_lines = typography["max_lines"] if typography.get("strict_max_lines") else 3
        size = min_size
        fits = {}
        for language in languages:
            text = label_entry["languages"][language]["target"]
            lines = wrap_runs(
                scripts.parse(text),
                size,
                inner_w,
                floor_lines,
                safety,
                font_stacks[language],
            ) or [[{"text": scripts.plain(text), "script": "normal"}]]
            fits[language] = lines
        total_h = sum(_height_of(fits[language], size, ratio) for language in languages)
        chosen = {"size": size, "lines": fits, "total_h": round(total_h, 3)}
        limited.append("label_at_min_size:%s" % label_entry["label_id"])
        if total_h > inner_h:
            limited.append("label_overflow:%s" % label_entry["label_id"])

    blocks = []
    cursor_y = box[1] + typography["padding_px"]
    block_gap = chosen["size"] * BILINGUAL_GAP_RATIO
    for index, language in enumerate(languages):
        lines = chosen["lines"][language]
        height = _height_of(lines, chosen["size"], ratio)
        blocks.append(
            {
                "language": language,
                "lines": lines,
                "height": height,
                "top": round(cursor_y, 3),
                "size_px": chosen["size"],
            }
        )
        cursor_y += height + (block_gap if index < len(languages) - 1 else 0)

    # Vertically centre the whole group inside the label box.
    used = sum(block["height"] for block in blocks) + block_gap * (len(blocks) - 1)
    shift = round((inner_h - used) / 2.0, 3)
    for block in blocks:
        block["top"] = round(block["top"] + shift, 3)
        block["bottom"] = round(block["top"] + block["height"], 3)

    widest = 0.0
    measured_widths = {}
    for block in blocks:
        widths = []
        for line in block["lines"]:
            line_width = _runs_width(line, block["size_px"], safety, font_stacks[block["language"]])
            widths.append(round(line_width, 2))
            widest = max(widest, line_width)
        measured_widths[block["language"]] = widths

    anchor = label_entry.get("anchor", "left")
    text_x = box[0] + typography["padding_px"]
    if anchor == "center":
        text_x = box[0] + (box[2] - widest) / 2.0

    primitives = []
    for block in blocks:
        font_key, font_stack = _font_for(label_entry["languages"][block["language"]]["target"], typography)
        block["font_key"] = font_key
        block["font"] = font_stack
        baseline = block["top"] + block["size_px"] * 0.92
        for line_index, line in enumerate(block["lines"]):
            primitives.append(
                {
                    "kind": "text",
                    "x": round(text_x, 2),
                    "y": round(baseline + line_index * block["size_px"] * ratio, 2),
                    "size": block["size_px"],
                    "font": font_stack,
                    "runs": line,
                    "cls": "label",
                    "data": {
                        "label-id": label_entry["label_id"],
                        "lang": block["language"],
                        "line": str(line_index),
                    },
                    "anchor": "middle" if anchor == "center" else "start",
                }
            )

    bbox = {
        "x": round(text_x, 2),
        "y": round(blocks[0]["top"], 2),
        "w": round(widest, 2),
        "h": round((blocks[-1]["bottom"] - blocks[0]["top"]), 2),
    }
    line_count = {block["language"]: len(block["lines"]) for block in blocks}
    overflow = any(str(limit).startswith("label_overflow:") for limit in limited)
    wrapped = chosen["size"] == base_size and any(value > 1 for value in line_count.values())
    shrunk = chosen["size"] < base_size
    if overflow:
        strategy = "overflow"
    elif shrunk:
        strategy = "shrink"
    elif wrapped:
        strategy = "wrap"
    else:
        strategy = "fit"
    strategy_trace = [
        {
            "stage": "fit",
            "attempted": True,
            "passed": bool(fit_test["fits"]),
            "selected": strategy == "fit",
            "detail": fit_test,
        },
        {
            "stage": "wrap",
            "attempted": True,
            "passed": chosen["size"] == base_size and wrapped,
            "selected": strategy == "wrap",
            "detail": {"size_px": chosen["size"], "line_count": line_count},
        },
        {
            "stage": "shrink",
            "attempted": len(ladder) > 1,
            "passed": shrunk,
            "selected": strategy == "shrink",
            "detail": {"size_px": chosen["size"], "attempts": attempt_log},
        },
        {
            "stage": "overflow",
            "attempted": overflow,
            "passed": not overflow,
            "selected": strategy == "overflow",
            "detail": {"limits": limited},
        },
    ]

    params = {
        "label_id": label_entry["label_id"],
        "panel_id": label_entry.get("panel_id"),
        "box": box,
        "languages": languages,
        "font_size_px": chosen["size"],
        "font_size_pt": round(chosen["size"] * 72.0 / typography["dpi"], 2),
        "line_height_px": round(chosen["size"] * ratio, 2),
        "line_count": line_count,
        "wrap": {
            block["language"]: [scripts.marked(line) for line in block["lines"]] for block in blocks
        },
        "block_tops": {block["language"]: block["top"] for block in blocks},
        "baselines": {
            block["language"]: [
                round(block["top"] + 0.92 * block["size_px"] + i * block["size_px"] * ratio, 2)
                for i in range(len(block["lines"]))
            ]
            for block in blocks
        },
        "block_gap_px": round(block_gap, 2),
        "font_family": {block["language"]: block["font"] for block in blocks},
        "anchor": anchor,
        "text_bbox": bbox,
        "inner_width": round(inner_w, 2),
        "measured_widths": measured_widths,
        "metrics_backend": {
            block["language"]: textmetrics.describe_stack(font_stacks[block["language"]])
            for block in blocks
        },
        "size_attempts": attempt_log,
        "fit_test": fit_test,
        "strategy": strategy,
        "strategy_trace": strategy_trace,
        "limits": limited,
    }
    return params, primitives


def _intersects(a, b, tolerance=0.5):
    return not (
        a["x"] + a["w"] <= b[0] + tolerance
        or b[0] + b[2] <= a["x"] + tolerance
        or a["y"] + a["h"] <= b[1] + tolerance
        or b[1] + b[3] <= a["y"] + tolerance
    )


def solve(case, label_diff, invariants, typography):
    params = []
    primitives = []
    overlaps = []
    limits = []

    for entry in label_diff["labels"]:
        label_params, label_primitives = solve_label(entry, typography)
        params.append(label_params)
        primitives.extend(label_primitives)
        limits.extend(label_params["limits"])

        box = label_params["box"]
        bbox = label_params["text_bbox"]
        if (
            bbox["x"] < box[0] - 0.5
            or bbox["y"] < box[1] - 0.5
            or bbox["x"] + bbox["w"] > box[0] + box[2] + 0.5
            or bbox["y"] + bbox["h"] > box[1] + box[3] + 0.5
        ):
            overlaps.append(
                {
                    "label_id": entry["label_id"],
                    "type": "outside_box",
                    "text_bbox": bbox,
                    "box": box,
                }
            )

    protect = invariants["protect_rects"]
    for label_params in params:
        bbox = label_params["text_bbox"]
        for rect in protect:
            if _intersects(bbox, [float(value) for value in rect]):
                overlaps.append(
                    {
                        "label_id": label_params["label_id"],
                        "type": "covers_protected_shape",
                        "text_bbox": bbox,
                        "protected_rect": rect,
                    }
                )

    for first_index in range(len(params)):
        for second_index in range(first_index + 1, len(params)):
            first = params[first_index]
            second = params[second_index]
            if _intersects(first["text_bbox"], [
                second["text_bbox"]["x"],
                second["text_bbox"]["y"],
                second["text_bbox"]["w"],
                second["text_bbox"]["h"],
            ]):
                overlaps.append(
                    {
                        "label_id": first["label_id"],
                        "other_label_id": second["label_id"],
                        "type": "label_label_overlap",
                        "first_bbox": first["text_bbox"],
                        "second_bbox": second["text_bbox"],
                    }
                )

    return {
        "case_id": case["case_id"],
        "language_version": case["language_version"],
        "typography": typography,
        "labels": params,
        "overlaps": overlaps,
        "limits": sorted(set(limits)),
        "primitives": primitives,
    }