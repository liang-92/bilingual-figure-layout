"""Base figure: the non-target graphics that must stay byte-for-byte identical."""

from .spec import SpecError


def to_primitives(case):
    base = case.get("base_figure") or {}
    shapes = base.get("shapes") or []
    if not shapes:
        raise SpecError("base_figure.shapes is required: the skill only replaces the text layer")

    primitives = []
    for index, shape in enumerate(shapes):
        kind = shape.get("kind")
        data = {"role": shape.get("role", "shape"), "index": str(index)}
        if shape.get("panel_id"):
            data["panel-id"] = shape["panel_id"]
        if shape.get("arrow"):
            data["arrow"] = "1"
        common = {
            "fill": shape.get("fill", "none"),
            "stroke": shape.get("stroke", "none"),
            "stroke_width": shape.get("stroke_width", 0),
            "cls": shape.get("cls", "arrow" if shape.get("arrow") else "shape"),
            "data": data,
        }
        if kind == "rect":
            primitives.append(
                dict(common, kind="rect", x=shape["x"], y=shape["y"], w=shape["w"], h=shape["h"], rx=shape.get("rx", 0))
            )
        elif kind == "circle":
            primitives.append(dict(common, kind="circle", cx=shape["cx"], cy=shape["cy"], r=shape["r"]))
        elif kind == "line":
            primitives.append(dict(common, kind="line", x1=shape["x1"], y1=shape["y1"], x2=shape["x2"], y2=shape["y2"]))
        elif kind == "polyline":
            primitives.append(dict(common, kind="polyline", points=shape["points"]))
        elif kind == "polygon":
            primitives.append(dict(common, kind="polygon", points=shape["points"]))
        elif kind == "text":
            primitives.append(
                dict(
                    common,
                    kind="text",
                    x=shape["x"],
                    y=shape["y"],
                    size=shape.get("size", 12),
                    font=shape.get("font", "Arial, sans-serif"),
                    fill=shape.get("fill") if shape.get("fill") not in (None, "none") else "#111827",
                    runs=[{"text": shape.get("content", ""), "script": "normal"}],
                )
            )
        else:
            raise SpecError("base_figure shape #%d has unsupported kind %r" % (index, kind))
    return primitives