"""SVG writer for the label skill: base shapes plus a script-aware text layer."""

import hashlib
import json

XML_ESCAPE = {
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&apos;",
}


def num(value):
    value = round(float(value), 2)
    if abs(value - round(value)) < 1e-9:
        return str(int(round(value)))
    return ("%.2f" % value).rstrip("0").rstrip(".")


def esc(text):
    return "".join(XML_ESCAPE.get(ch, ch) for ch in str(text))


def _attrs(pairs):
    return " ".join('%s="%s"' % (key, esc(value)) for key, value in pairs)


def typography_digest(typography):
    payload = {key: value for key, value in typography.items() if key != "defaulted_keys"}
    blob = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(blob).hexdigest()[:16]


def render_svg(case, base_primitives, text_primitives, typography):
    width = int(case["canvas"]["width_px"])
    height = int(case["canvas"]["height_px"])
    background = case.get("background", "#FFFFFF")
    header = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<svg xmlns="http://www.w3.org/2000/svg" version="1.1" '
        + _attrs(
            [
                ("width", str(width)),
                ("height", str(height)),
                ("viewBox", "0 0 %d %d" % (width, height)),
                ("data-case-id", case["case_id"]),
                ("data-language-version", case["language_version"]),
                ("data-typography-digest", typography_digest(typography)),
            ]
        )
        + ">\n"
    )
    lines = [header]
    lines.append(
        '  <rect class="canvas" x="0" y="0" width="%d" height="%d" fill="%s"/>\n' % (width, height, esc(background))
    )

    for primitive in base_primitives:
        lines.append("  " + _element(primitive) + "\n")

    for primitive in text_primitives:
        lines.append("  " + _element(primitive) + "\n")

    lines.append("</svg>\n")
    return "".join(lines)


def _element(primitive):
    kind = primitive["kind"]
    cls = primitive.get("cls", "")
    data = [(("data-" + key), value) for key, value in sorted((primitive.get("data") or {}).items())]

    if kind == "rect":
        pairs = [
            ("class", cls),
            ("x", num(primitive["x"])),
            ("y", num(primitive["y"])),
            ("width", num(primitive["w"])),
            ("height", num(primitive["h"])),
            ("rx", num(primitive.get("rx", 0))),
            ("fill", primitive.get("fill", "none")),
            ("stroke", primitive.get("stroke", "none")),
            ("stroke-width", num(primitive.get("stroke_width", 0))),
        ] + data
        return "<rect " + _attrs(pairs) + "/>"
    if kind == "circle":
        pairs = [
            ("class", cls),
            ("cx", num(primitive["cx"])),
            ("cy", num(primitive["cy"])),
            ("r", num(primitive["r"])),
            ("fill", primitive.get("fill", "none")),
            ("stroke", primitive.get("stroke", "none")),
            ("stroke-width", num(primitive.get("stroke_width", 0))),
        ] + data
        return "<circle " + _attrs(pairs) + "/>"
    if kind in ("polygon", "polyline"):
        pairs = [
            ("class", cls),
            ("points", " ".join("%s,%s" % (num(px), num(py)) for px, py in primitive["points"])),
            ("fill", primitive.get("fill", "none") if kind == "polygon" else "none"),
            ("stroke", primitive.get("stroke", "none")),
            ("stroke-width", num(primitive.get("stroke_width", 0))),
        ] + data
        return "<%s %s/>" % (kind, _attrs(pairs))
    if kind == "line":
        pairs = [
            ("class", cls),
            ("x1", num(primitive["x1"])),
            ("y1", num(primitive["y1"])),
            ("x2", num(primitive["x2"])),
            ("y2", num(primitive["y2"])),
            ("stroke", primitive.get("stroke", "none")),
            ("stroke-width", num(primitive.get("stroke_width", 0))),
        ] + data
        return "<line " + _attrs(pairs) + "/>"
    if kind == "text":
        pairs = [
            ("class", cls),
            ("x", num(primitive["x"])),
            ("y", num(primitive["y"])),
            ("font-family", primitive["font"]),
            ("font-size", num(primitive["size"])),
            ("fill", primitive.get("fill", "#111827")),
            ("xml:space", "preserve"),
        ]
        if primitive.get("anchor") == "middle":
            pairs.append(("text-anchor", "middle"))
        pairs.extend(data)
        body = _text_body(primitive.get("runs") or [{"text": primitive.get("content", ""), "script": "normal"}], primitive["y"], primitive["size"])
        return "<text " + _attrs(pairs) + ">" + body + "</text>"
    raise ValueError("unsupported primitive kind: %r" % kind)


def _text_body(runs, baseline_y, size):
    parts = []
    for run in runs:
        if run["script"] == "sup":
            parts.append(
                '<tspan data-script="sup" y="%s" font-size="72%%">%s</tspan>' % (num(baseline_y - 0.45 * size), esc(run["text"]))
            )
        elif run["script"] == "sub":
            parts.append(
                '<tspan data-script="sub" y="%s" font-size="72%%">%s</tspan>' % (num(baseline_y + 0.16 * size), esc(run["text"]))
            )
        else:
            parts.append(esc(run["text"]))
    return "".join(parts)