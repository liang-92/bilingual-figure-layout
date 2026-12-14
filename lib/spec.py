"""Case parsing, label diff and structural invariants for the label skill."""

import hashlib
import json
import pathlib

from . import scripts, shapes

PACKAGE_ROOT = pathlib.Path(__file__).resolve().parent.parent
TYPE_DEFAULTS_PATH = PACKAGE_ROOT / "configs" / "typography_default.json"
LANGUAGES = ("zh", "en")
VERSIONS = ("zh", "en", "bilingual")


class SpecError(ValueError):
    """Raised when a case cannot be turned into a checkable label table."""


def read_json(path):
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def write_json(path, payload):
    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2, sort_keys=True)
        handle.write("\n")


def load_typography_default():
    return read_json(TYPE_DEFAULTS_PATH)


def load_case(path):
    case = read_json(path)
    validate_case(case, source=str(path))
    return case


def _box(value, where):
    if not isinstance(value, list) or len(value) != 4:
        raise SpecError("%s: box must be [x, y, w, h]" % where)
    try:
        numbers = [float(item) for item in value]
    except (TypeError, ValueError):
        raise SpecError("%s: box values must be numbers" % where)
    if numbers[2] <= 0 or numbers[3] <= 0:
        raise SpecError("%s: box width and height must be positive" % where)
    return numbers


def expected_text(label, language):
    key = "target_%s" % language
    value = label.get(key)
    if value is None:
        return None
    return value


def validate_case(case, source="case"):
    if not isinstance(case, dict):
        raise SpecError("%s: case must be a JSON object" % source)
    if not case.get("case_id"):
        raise SpecError("%s: missing case_id" % source)
    version = case.get("language_version")
    if version not in VERSIONS:
        raise SpecError("%s: language_version must be one of %s" % (source, list(VERSIONS)))
    labels = case.get("labels")
    if not isinstance(labels, list) or not labels:
        raise SpecError("%s: labels must be a non-empty list" % source)

    seen = set()
    for label in labels:
        label_id = label.get("label_id")
        where = "%s/%s" % (source, label_id)
        if not label_id:
            raise SpecError("%s: label without label_id" % source)
        if label_id in seen:
            raise SpecError("%s: duplicate label_id" % where)
        seen.add(label_id)
        if not label.get("original"):
            raise SpecError("%s: missing original text" % where)
        _box(label.get("box"), where)

        required = ["zh", "en"] if version == "bilingual" else [version]
        for language in required:
            text = expected_text(label, language)
            if text is None or str(text).strip() == "":
                raise SpecError(
                    "%s: language_version=%s requires target_%s" % (where, version, language)
                )
        for language in required:
            text = str(expected_text(label, language))
            stripped = scripts.plain(text)
            if len(stripped) > 400:
                raise SpecError("%s/%s: label longer than 400 characters" % (where, language))


def resolve_typography(case):
    default = load_typography_default()
    case_type = case.get("typography") or {}
    typography = {
        "font_family_zh": list(case_type.get("font_family_zh") or default["font_family_zh"]),
        "font_family_en": list(case_type.get("font_family_en") or default["font_family_en"]),
        "font_size_ladder_pt": list(case_type.get("font_size_ladder_pt") or default["font_size_ladder_pt"]),
        "line_height_ratio": case_type.get("line_height_ratio", default["line_height_ratio"]),
        "padding_px": case_type.get("padding_px", default["padding_px"]),
        "max_lines": case_type.get("max_lines", default["max_lines"]),
        "min_font_size_pt": case_type.get("min_font_size_pt", default["min_font_size_pt"]),
        "dpi": case_type.get("dpi", default["dpi"]),
        "text_width_safety": case_type.get("text_width_safety", default["text_width_safety"]),
        "bilingual_order": case_type.get("bilingual_order", default["bilingual_order"]),
        "gap_ratio": case_type.get("gap_ratio", default["gap_ratio"]),
        "strict_max_lines": case_type.get("strict_max_lines", default["strict_max_lines"]),
    }
    ladder = sorted({float(value) for value in typography["font_size_ladder_pt"]}, reverse=True)
    typography["font_size_ladder_pt"] = ladder
    defaulted = [key for key in default if key not in case_type]
    typography["defaulted_keys"] = sorted(defaulted)
    return typography


def required_languages(version):
    return ["zh", "en"] if version == "bilingual" else [version]


def build_label_diff(case):
    version = case["language_version"]
    entries = []
    for label in case["labels"]:
        languages = required_languages(version)
        per_language = {}
        for language in languages:
            target = str(expected_text(label, language))
            per_language[language] = {
                "target": target,
                "canonical": scripts.marked(scripts.parse(target)),
                "changes": scripts.char_diff(
                    scripts.marked(scripts.parse(str(label["original"]))),
                    scripts.marked(scripts.parse(target)),
                ),
                "protected_tokens": scripts.protected_tokens(target),
                "numbers": scripts.significant_numbers(target),
            }
            for change in per_language[language]["changes"]:
                change["kind"] = scripts.classify_change(change["expected"], change["actual"])
        entries.append(
            {
                "label_id": label["label_id"],
                "panel_id": label.get("panel_id"),
                "box": _box(label["box"], label["label_id"]),
                "original": label["original"],
                "original_tokens": scripts.protected_tokens(str(label["original"])),
                "defect_type": label.get("defect_type", "unspecified"),
                "languages": per_language,
            }
        )

    dropped_tokens = []
    for entry in entries:
        for language, payload in entry["languages"].items():
            for token in entry["original_tokens"]:
                if token.lower() in ("in vivo", "in vitro", "ex vivo"):
                    if token not in payload["target"]:
                        dropped_tokens.append(
                            {"label_id": entry["label_id"], "language": language, "token": token}
                        )

    return {
        "case_id": case["case_id"],
        "language_version": version,
        "labels": entries,
        "label_count": len(entries),
        "target_count": sum(len(entry["languages"]) for entry in entries),
        "dropped_qualifiers_vs_original": dropped_tokens,
    }


def build_invariants(case):
    base = case.get("base_figure") or {}
    raw_shapes = base.get("shapes") or []
    descriptors = []
    for position, shape in enumerate(raw_shapes):
        canonical = shapes.canonical(shape)
        canonical["index"] = str(position)
        descriptors.append(canonical)
    arrows = [shape for shape in raw_shapes if shape.get("arrow")]
    panels = sorted({str(shape.get("panel_id")) for shape in raw_shapes if shape.get("panel_id")})
    return {
        "case_id": case["case_id"],
        "canvas": {
            "width_px": int((case.get("canvas") or {}).get("width_px", 1120)),
            "height_px": int((case.get("canvas") or {}).get("height_px", 640)),
        },
        "shape_count": len(raw_shapes),
        "arrow_count": len(arrows),
        "panel_ids": panels,
        "shape_digest": shapes.digest(descriptors),
        "shape_signature": descriptors,
        "protect_rects": base.get("protect_rects") or [],
        "label_count": len(case["labels"]),
        "language_version": case["language_version"],
    }