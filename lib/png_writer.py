"""PNG preview for the label skill (optional, Pillow dependent)."""

import pathlib

from . import textmetrics

FONT_CANDIDATES = (
    ("C:/Windows/Fonts/msyh.ttc", "C:/Windows/Fonts/arial.ttf"),
    ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
    ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
)


class PreviewUnavailable(RuntimeError):
    pass


def write_png(case, primitives, path):
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError as exc:  # pragma: no cover - runtime dependent
        raise PreviewUnavailable("pillow_missing: %s" % exc)

    try:
        regular, fallback = _pick_fonts()
    except PreviewUnavailable:
        raise

    width = int(case["canvas"]["width_px"])
    height = int(case["canvas"]["height_px"])
    image = Image.new("RGB", (width, height), case.get("background", "#FFFFFF"))
    draw = ImageDraw.Draw(image)
    cache = {}

    def font_for(size, text):
        needs_cjk = any(ord(ch) > 0x2E80 for ch in text)
        key = (round(size, 2), needs_cjk)
        if key not in cache:
            source = regular if needs_cjk else fallback
            try:
                cache[key] = ImageFont.truetype(source, max(6, int(round(size))))
            except OSError:
                cache[key] = ImageFont.load_default()
        return cache[key]

    for primitive in primitives:
        kind = primitive["kind"]
        fill = primitive.get("fill", "none")
        stroke = primitive.get("stroke", "none")
        stroke_width = primitive.get("stroke_width", 0)
        if kind == "rect":
            draw.rounded_rectangle(
                [
                    primitive["x"],
                    primitive["y"],
                    primitive["x"] + primitive["w"],
                    primitive["y"] + primitive["h"],
                ],
                radius=max(0, primitive.get("rx", 0)),
                fill=None if fill == "none" else fill,
                outline=None if stroke == "none" else stroke,
                width=max(1, int(round(stroke_width))) if stroke != "none" else 1,
            )
        elif kind == "circle":
            draw.ellipse(
                [
                    primitive["cx"] - primitive["r"],
                    primitive["cy"] - primitive["r"],
                    primitive["cx"] + primitive["r"],
                    primitive["cy"] + primitive["r"],
                ],
                fill=None if fill == "none" else fill,
                outline=None if stroke == "none" else stroke,
                width=max(1, int(round(stroke_width))) if stroke != "none" else 1,
            )
        elif kind == "polygon":
            draw.polygon(
                [(px, py) for px, py in primitive["points"]],
                fill=None if fill == "none" else fill,
                outline=None if stroke == "none" else stroke,
            )
        elif kind == "polyline":
            draw.line(
                [(px, py) for px, py in primitive["points"]],
                fill=stroke,
                width=max(1, int(round(stroke_width))),
                joint="curve",
            )
        elif kind == "line":
            draw.line(
                [(primitive["x1"], primitive["y1"]), (primitive["x2"], primitive["y2"])],
                fill=stroke,
                width=max(1, int(round(stroke_width))),
            )
        elif kind == "text":
            _draw_text_run(draw, primitive, font_for)

    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path, format="PNG")
    return path


def draw_text_layer(case, text_primitives, path):
    """Composite the solved text layer onto an existing raster base figure."""
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError as exc:  # pragma: no cover - runtime dependent
        raise PreviewUnavailable("pillow_missing: %s" % exc)

    regular, fallback = _pick_fonts()
    image = Image.open(path).convert("RGB")
    draw = ImageDraw.Draw(image)
    cache = {}

    def font_for(size, text):
        needs_cjk = any(ord(ch) > 0x2E80 for ch in text)
        key = (round(size, 2), needs_cjk)
        if key not in cache:
            source = regular if needs_cjk else fallback
            try:
                cache[key] = ImageFont.truetype(source, max(6, int(round(size))))
            except OSError:
                cache[key] = ImageFont.load_default()
        return cache[key]

    for primitive in text_primitives:
        _draw_text_run(draw, primitive, font_for)
    image.save(path, format="PNG")
    return path


def _draw_text_run(draw, primitive, font_for):
    runs = primitive.get("runs") or [{"text": primitive.get("content", ""), "script": "normal"}]
    cursor = primitive["x"]
    size = primitive["size"]
    for run in runs:
        run_size = size * 0.72 if run["script"] != "normal" else size
        offset = 0.0
        if run["script"] == "sup":
            offset = -size * 0.35
        elif run["script"] == "sub":
            offset = size * 0.20
        font = font_for(run_size, run["text"])
        fill = primitive.get("fill")
        if not fill or fill == "none":
            fill = "#111827"
        draw.text(
            (cursor, primitive["y"] + offset),
            run["text"],
            fill=fill,
            font=font,
            anchor="ls",
        )
        # Advance with the real font metric so a superscript never collides with the
        # glyph before it in the preview.
        try:
            cursor += draw.textlength(run["text"], font=font)
        except AttributeError:  # very old Pillow
            cursor += textmetrics.text_width(run["text"], run_size, 1.0)


def _pick_fonts():
    for regular, fallback in FONT_CANDIDATES:
        if pathlib.Path(regular).exists() and pathlib.Path(fallback).exists():
            return regular, fallback
    raise PreviewUnavailable("no_usable_font_file")