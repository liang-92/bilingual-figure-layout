#!/usr/bin/env python3
"""SVG rasterisation with an explicit probe chain, no browser required.

The submission runs on a Linux container. A verification step that only works on
the author's machine (Edge + local fonts) is not verification: it cannot be rerun
where the package is graded, and any runtime dependency on it becomes a crash.
This module therefore probes, in order:

    resvg  ->  rsvg-convert  ->  cairosvg  ->  (none)

The browser is deliberately NOT in the chain. `tools/render_with_edge.py` keeps
the old Windows-only path for local spot checks; nothing in the pipeline imports
it.

`probe()` returns a JSON-able record that `run_case.py` writes into
`result.json.environment`, so the grader can see which renderer produced the
evidence.
"""

import importlib.util
import os
import pathlib
import shutil
import subprocess


def _which(name):
    path = shutil.which(name)
    return path or None


def probe():
    candidates = []
    if os.environ.get("FIGLAB_DISABLE_RENDERERS") == "1":
        return {
            "selected": None,
            "candidates": [{"name": "disabled", "available": False, "detail": "FIGLAB_DISABLE_RENDERERS=1"}],
        }

    resvg = _which("resvg")
    candidates.append({"name": "resvg", "available": bool(resvg), "detail": resvg or "not on PATH"})

    rsvg = _which("rsvg-convert")
    candidates.append({"name": "rsvg-convert", "available": bool(rsvg), "detail": rsvg or "not on PATH"})

    resvg_py_ok = False
    resvg_py_detail = "not importable"
    if importlib.util.find_spec("resvg_py") is not None:
        try:
            import resvg_py  # noqa: F401

            resvg_py_ok = True
            resvg_py_detail = "python module (bundled rust renderer)"
        except Exception as exc:  # noqa: BLE001
            resvg_py_detail = "%s: %s" % (type(exc).__name__, exc)
    candidates.append({"name": "resvg-py", "available": resvg_py_ok, "detail": resvg_py_detail})

    cairo_ok = False
    cairo_detail = "not importable"
    if importlib.util.find_spec("cairosvg") is not None:
        try:
            import cairosvg  # noqa: F401

            cairo_ok = True
            cairo_detail = "python module (native cairo loaded)"
        except Exception as exc:  # noqa: BLE001 - missing native lib is a real state
            cairo_detail = "%s: %s" % (type(exc).__name__, exc)
    candidates.append({"name": "cairosvg", "available": cairo_ok, "detail": cairo_detail})

    selected = next((item["name"] for item in candidates if item["available"]), None)
    return {"selected": selected, "candidates": candidates}


def _render_resvg(svg_path, png_path, width, height):
    command = [
        _which("resvg"),
        "--width",
        str(width),
        "--height",
        str(height),
        str(svg_path),
        str(png_path),
    ]
    subprocess.run(command, capture_output=True, text=True, timeout=120, check=False)
    return pathlib.Path(png_path).exists() and pathlib.Path(png_path).stat().st_size > 0


def _render_rsvg(svg_path, png_path, width, height):
    command = [
        _which("rsvg-convert"),
        "--width",
        str(width),
        "--height",
        str(height),
        "--output",
        str(png_path),
        str(svg_path),
    ]
    subprocess.run(command, capture_output=True, text=True, timeout=120, check=False)
    return pathlib.Path(png_path).exists() and pathlib.Path(png_path).stat().st_size > 0


def _render_resvg_py(svg_path, png_path, width, height):
    import resvg_py  # bundled Rust renderer, no system libraries

    data = resvg_py.svg_to_bytes(svg_path=str(svg_path), width=width, height=height)
    pathlib.Path(png_path).write_bytes(bytes(data))
    return pathlib.Path(png_path).exists() and pathlib.Path(png_path).stat().st_size > 0


def _render_cairosvg(svg_path, png_path, width, height):
    import cairosvg  # imported lazily: the module is optional

    cairosvg.svg2png(
        url=str(pathlib.Path(svg_path).resolve()),
        write_to=str(png_path),
        output_width=width,
        output_height=height,
    )
    return pathlib.Path(png_path).exists() and pathlib.Path(png_path).stat().st_size > 0


_RENDERERS = {
    "resvg": _render_resvg,
    "rsvg-convert": _render_rsvg,
    "resvg-py": _render_resvg_py,
    "cairosvg": _render_cairosvg,
}


def render(svg_path, png_path, width, height, backend=None):
    """Rasterise with the selected backend, falling through if it fails."""
    info = probe()
    order = [backend] if backend else [item["name"] for item in info["candidates"] if item["available"]]
    if not order:
        return False, None, "no_svg_renderer"
    detail = "no_renderer_tried"
    for name in order:
        if name not in _RENDERERS:
            detail = "unknown_renderer:%s" % name
            continue
        try:
            ok = _RENDERERS[name](svg_path, png_path, width, height)
        except Exception as exc:  # noqa: BLE001 - report, never crash the pipeline
            detail = "%s: %s" % (type(exc).__name__, exc)
            continue
        if ok:
            return True, name, "ok"
        detail = "renderer_returned_nothing:%s" % name
    return False, order[-1], detail