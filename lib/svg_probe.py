"""Read geometric and textual facts back out of a written SVG."""

import hashlib
import json
import xml.etree.ElementTree as ET

from . import shapes as shape_canon

NS = "{http://www.w3.org/2000/svg}"


def shapes_digest(ordered_shapes):
    return shape_canon.digest_of(ordered_shapes)


def _tag(element):
    return element.tag.replace(NS, "")


def _classes(element):
    return (element.get("class") or "").split()


def _number(value, default=0.0):
    try:
        return round(float(value), 2)
    except (TypeError, ValueError):
        return default


def _text_runs(element):
    parts = []
    if element.text:
        parts.append(("normal", element.text))
    for child in element:
        shift = child.get("baseline-shift")
        declared = child.get("data-script")
        script = declared if declared in ("sup", "sub") else ("sup" if shift == "super" else "sub" if shift == "sub" else "normal")
        parts.append((script, child.text or ""))
        if child.tail:
            parts.append(("normal", child.tail))
    merged = []
    for script, text in parts:
        if not text:
            continue
        if merged and merged[-1][0] == script:
            merged[-1] = (script, merged[-1][1] + text)
        else:
            merged.append((script, text))
    return [{"text": text, "script": script} for script, text in merged]


def marked(runs):
    out = []
    for run in runs:
        if run["script"] == "sup":
            out.append("^{%s}" % run["text"])
        elif run["script"] == "sub":
            out.append("_{%s}" % run["text"])
        else:
            out.append(run["text"])
    return "".join(out)


def probe(path):
    tree = ET.parse(str(path))
    root = tree.getroot()
    shapes = []
    texts = []
    font_families = set()
    font_sizes = set()

    for element in root.iter():
        tag = _tag(element)
        if tag in ("tspan", "title", "desc", "metadata"):
            continue
        if element is root:
            continue
        classes = _classes(element)
        if "canvas" in classes:
            continue
        if tag == "text":
            family = element.get("font-family") or ""
            font_families.add(family)
            size = _number(element.get("font-size"))
            font_sizes.add(size)
            runs = _text_runs(element)
            if element.get("data-label-id"):
                texts.append(
                    {
                        "cls": classes,
                        "label_id": element.get("data-label-id"),
                        "lang": element.get("data-lang"),
                        "line": element.get("data-line"),
                        "x": _number(element.get("x")),
                        "y": _number(element.get("y")),
                        "anchor": element.get("text-anchor"),
                        "size": size,
                        "font_family": family,
                        "runs": runs,
                        "marked": marked(runs),
                    }
                )
            else:
                shapes.append(
                    {
                        "kind": "text",
                        "x": element.get("x"),
                        "y": element.get("y"),
                        "size": element.get("font-size"),
                        "font_family": family,
                        "content": marked(runs),
                        "data-role": element.get("data-role"),
                        "data-index": element.get("data-index"),
                        "data-panel-id": element.get("data-panel-id"),
                        "fill": element.get("fill"),
                    }
                )
            continue

        descriptor = {"kind": tag}
        for key in ("x", "y", "width", "height", "rx", "cx", "cy", "r", "x1", "y1", "x2", "y2", "points", "fill", "stroke", "stroke-width"):
            if element.get(key) is not None:
                descriptor[key] = element.get(key)
        for key in ("data-role", "data-panel-id", "data-index", "data-arrow"):
            if element.get(key) is not None:
                descriptor[key] = element.get(key)
        shapes.append(descriptor)

    ordered = sorted(shapes, key=lambda item: (item.get("data-index") is None, item.get("data-index", ""), json.dumps(item, sort_keys=True, default=str)))
    digest = shapes_digest(ordered)

    return {
        "path": str(path),
        "root": {
            "case_id": root.get("data-case-id"),
            "language_version": root.get("data-language-version"),
            "typography_digest": root.get("data-typography-digest"),
            "width": _number(root.get("width")),
            "height": _number(root.get("height")),
        },
        "shapes": ordered,
        "shape_count": len(ordered),
        "arrow_count": sum(1 for shape in ordered if shape.get("data-arrow") == "1"),
        "shape_digest": digest,
        "texts": texts,
        "font_families": sorted(font_families),
        "font_sizes": sorted(font_sizes),
    }


def texts_by_label(probe_result):
    grouped = {}
    for text in probe_result["texts"]:
        if not text.get("label_id"):
            continue
        key = (text["label_id"], text.get("lang"))
        grouped.setdefault(key, []).append(text)
    for key in grouped:
        grouped[key].sort(key=lambda item: int(item.get("line") or 0))
    return grouped