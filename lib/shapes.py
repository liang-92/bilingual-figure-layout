"""Canonical shape form shared by the case reader and the SVG probe.

The two sides describe the same rectangle with different attribute names (the case
file says `w`, the SVG says `width`), so both are normalised here before a digest
is taken.  Without this, a "structure unchanged" check would compare spellings
instead of geometry.
"""

import hashlib
import json

NUMERIC = ("x", "y", "w", "h", "rx", "cx", "cy", "r", "x1", "y1", "x2", "y2")


def _num(value, default=0.0):
    try:
        return round(float(value), 2)
    except (TypeError, ValueError):
        return default


def _points(value):
    if isinstance(value, str):
        pairs = []
        for chunk in value.replace(",", " ").split():
            pairs.append(chunk)
        if len(pairs) % 2 != 0:
            return []
        return [[_num(pairs[i]), _num(pairs[i + 1])] for i in range(0, len(pairs), 2)]
    if isinstance(value, (list, tuple)):
        return [[_num(pair[0]), _num(pair[1])] for pair in value]
    return []


def canonical(shape):
    kind = str(shape.get("kind"))
    out = {"kind": kind}
    if kind == "rect":
        out["x"] = _num(shape.get("x"))
        out["y"] = _num(shape.get("y"))
        out["w"] = _num(shape.get("w", shape.get("width")))
        out["h"] = _num(shape.get("h", shape.get("height")))
        out["rx"] = _num(shape.get("rx", 0))
    elif kind == "circle":
        out["cx"] = _num(shape.get("cx"))
        out["cy"] = _num(shape.get("cy"))
        out["r"] = _num(shape.get("r"))
    elif kind == "line":
        for key in ("x1", "y1", "x2", "y2"):
            out[key] = _num(shape.get(key))
    elif kind in ("polyline", "polygon"):
        out["points"] = _points(shape.get("points"))
    elif kind == "text":
        out["x"] = _num(shape.get("x"))
        out["y"] = _num(shape.get("y"))
        out["size"] = _num(shape.get("size"))
        out["content"] = str(shape.get("content", ""))
        out["font_family"] = str(shape.get("font", shape.get("font_family", "Arial, sans-serif")))

    out["fill"] = str(shape.get("fill", "none")).upper()
    out["stroke"] = str(shape.get("stroke", "none")).upper()
    if kind == "text" and out["fill"] == "NONE":
        # Invisible text is never intended; both writers default text to the ink colour,
        # so the comparison uses the colour that actually lands on the page.
        out["fill"] = "#111827"
    out["stroke_width"] = _num(shape.get("stroke_width", shape.get("stroke-width", 0)))
    out["panel_id"] = shape.get("panel_id", shape.get("data-panel-id"))
    out["role"] = shape.get("role", shape.get("data-role"))
    arrow = shape.get("arrow")
    if arrow is None:
        arrow = str(shape.get("data-arrow", "0")) == "1"
    out["arrow"] = bool(arrow)
    out["index"] = str(shape.get("index", shape.get("data-index", "")))
    return out


def digest(canonical_shapes):
    ordered = sorted(canonical_shapes, key=lambda item: (item.get("index", ""), json.dumps(item, sort_keys=True)))
    blob = json.dumps(ordered, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def digest_of(raw_shapes):
    return digest([canonical(shape) for shape in raw_shapes])