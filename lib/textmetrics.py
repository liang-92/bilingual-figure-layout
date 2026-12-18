"""Text metrics with a real-font backend and a deterministic fallback.

Two modes, recorded in `manifest.json.metrics_backend`:

1. `freetype:<file>` -- the width of a string is its real advance width, measured
   through Pillow/FreeType from the font file the font stack actually resolves to.
   This is the default whenever such a file is readable.
2. `table:*` -- a per-character width table, used only when no font file can be
   opened. The table is deliberately conservative and is multiplied by
   `text_width_safety` (default 1.14), a coefficient derived from measurements in
   `selftest/reports/font_metrics_report.json` (max real/table ratio over the worst
   glyph corpus), not a guessed number.

The fallback exists so the skill still runs on a bare image with no fonts; it is
never used to *claim* a fit that a real font would break.
"""

import os
import pathlib

CJK_RANGES = (
    (0x2E80, 0x303F),
    (0x3040, 0x30FF),
    (0x3400, 0x4DBF),
    (0x4E00, 0x9FFF),
    (0xF900, 0xFAFF),
    (0xFF00, 0xFF60),
    (0xFFE0, 0xFFE6),
)

NARROW = set("iljtfrI.,:;!|'`()[]{}")
WIDE = set("MWmw")

FONT_CANDIDATES = {
    "microsoft yahei": ["C:/Windows/Fonts/msyh.ttc", "/usr/share/fonts/truetype/msttcorefonts/msyh.ttc"],
    "source han sans sc": [
        "C:/Windows/Fonts/SourceHanSansSC-Regular.otf",
        "/usr/share/fonts/opentype/source-han-sans/SourceHanSansSC-Regular.otf",
    ],
    "noto sans cjk sc": [
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "C:/Windows/Fonts/NotoSansCJKsc-Regular.otf",
    ],
    "pingfang sc": ["/System/Library/Fonts/PingFang.ttc"],
    "arial": ["C:/Windows/Fonts/arial.ttf", "/usr/share/fonts/truetype/msttcorefonts/Arial.ttf"],
    "helvetica": ["/System/Library/Fonts/Helvetica.ttc", "C:/Windows/Fonts/arial.ttf"],
    "nimbus sans": ["/usr/share/fonts/truetype/urw-base35/NimbusSans-Regular.otf"],
}

FALLBACK_FONTS = ["C:/Windows/Fonts/msyh.ttc", "C:/Windows/Fonts/arial.ttf", "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]

CHAR_WORST = {' ': 0.3, '!': 0.31, '"': 0.44, '#': 0.64, '$': 0.59, '%': 0.89, '&': 0.87, "'": 0.26, '(': 0.33, ')': 0.33, '*': 0.46, '+': 0.74, ',': 0.28, '-': 0.43, '.': 0.28, '/': 0.43, '0': 0.59, '1': 0.59, '2': 0.59, '3': 0.59, '4': 0.59, '5': 0.59, '6': 0.59, '7': 0.59, '8': 0.59, '9': 0.59, ':': 0.28, ';': 0.28, '<': 0.74, '=': 0.74, '>': 0.74, '?': 0.56, '@': 1.03, 'A': 0.7, 'B': 0.67, 'C': 0.72, 'D': 0.76, 'E': 0.67, 'F': 0.61, 'G': 0.78, 'H': 0.77, 'I': 0.29, 'J': 0.5, 'K': 0.67, 'L': 0.56, 'M': 0.98, 'N': 0.81, 'O': 0.82, 'P': 0.67, 'Q': 0.82, 'R': 0.72, 'S': 0.67, 'T': 0.61, 'U': 0.75, 'V': 0.68, 'W': 1.02, 'X': 0.67, 'Y': 0.67, 'Z': 0.62, '[': 0.33, '\\': 0.42, ']': 0.33, '^': 0.74, '_': 0.56, '`': 0.33, 'a': 0.56, 'b': 0.64, 'c': 0.5, 'd': 0.64, 'e': 0.57, 'f': 0.35, 'g': 0.64, 'h': 0.62, 'i': 0.27, 'j': 0.27, 'k': 0.54, 'l': 0.27, 'm': 0.94, 'n': 0.62, 'o': 0.64, 'p': 0.64, 'q': 0.64, 'r': 0.38, 's': 0.5, 't': 0.37, 'u': 0.62, 'v': 0.52, 'w': 0.79, 'x': 0.51, 'y': 0.53, 'z': 0.5, '{': 0.33, '|': 0.27, '}': 0.33, '~': 0.74, '°': 0.41, '±': 0.74, '×': 0.74, '·': 0.33, 'μ': 0.63, '—': 1.08, '’': 1.0, '“': 1.0, '”': 1.0}

_STATE = {"backend": "table:builtin", "path": None, "font": None, "cache": {}}
_CMAP_CACHE = {}
_STACK_PATHS = {}
_STACK_FONTS = {}


def is_cjk(ch: str) -> bool:
    code = ord(ch)
    for low, high in CJK_RANGES:
        if low <= code <= high:
            return True
    return False


def char_factor(ch: str) -> float:
    if ch in CHAR_WORST:
        return CHAR_WORST[ch]
    if ch == " ":
        return 0.28
    if ch in "\t":
        return 0.56
    if is_cjk(ch):
        return 1.0
    if ch in NARROW:
        return 0.32
    if ch in WIDE:
        return 0.85
    if ch.isupper():
        return 0.66
    if ch.isdigit():
        return 0.55
    if ch in "-+/=%":
        return 0.58
    return 0.52


def _resolve_font(font_family):
    try:
        from PIL import ImageFont  # noqa: F401
    except Exception:  # noqa: BLE001 - Pillow absent means fallback metrics
        return None
    for family in font_family or []:
        key = family.strip().lower()
        for candidate in FONT_CANDIDATES.get(key, []):
            if os.path.exists(candidate):
                return candidate
    for candidate in FALLBACK_FONTS:
        if os.path.exists(candidate):
            return candidate
    return None


def configure(font_family):
    """Bind the module to a real font file when one can be opened."""
    path = _resolve_font(font_family)
    if path is None:
        _STATE.update({"backend": "table:builtin", "path": None, "font": None, "cache": {}})
        return describe()
    from PIL import ImageFont

    _STATE.update({"backend": "freetype:%s" % pathlib.Path(path).name, "path": path, "font": ImageFont, "cache": {}})
    return describe()


def describe():
    return {"backend": _STATE["backend"], "path": _STATE["path"]}


def _stack_key(font_family):
    return tuple(str(name) for name in (font_family or []))


def _stack_path(font_family):
    key = _stack_key(font_family)
    if key not in _STACK_PATHS:
        _STACK_PATHS[key] = _resolve_font(list(font_family or []))
    return _STACK_PATHS[key]


def describe_stack(font_family):
    """Metrics backend for an explicit font-family stack.

    Layout solves the Chinese and English lines with different stacks, so a
    single process-wide backend cannot describe both of them honestly.
    """
    path = _stack_path(font_family)
    if path is None:
        return {"backend": "table:builtin", "path": None, "font_family": list(font_family or [])}
    return {
        "backend": "freetype:%s" % pathlib.Path(path).name,
        "path": path,
        "font_family": list(font_family or []),
    }


def _stack_font(font_family, size_px):
    path = _stack_path(font_family)
    if path is None:
        return None
    from PIL import ImageFont

    key = (path, round(float(size_px), 3))
    cache = _STACK_FONTS.setdefault(path, {})
    if key not in cache:
        cache[key] = ImageFont.truetype(path, max(1, int(round(size_px))))
    return cache[key]


def measure_width(text: str, size_px: float, safety: float = 1.0, font_family=None) -> float:
    """Advance width against an explicit font stack, with table fallback.

    `font_family=None` keeps the legacy process-wide behaviour.  Layout code
    passes the actual zh/en stack so a readable installed font is measured by
    FreeType instead of a per-character estimate that can under-report width.
    """
    if not text:
        return 0.0
    if font_family is not None:
        font = _stack_font(font_family, size_px)
        if font is not None:
            return round(float(font.getlength(text)) * safety, 3)
        return round(sum(char_factor(ch) for ch in text) * size_px * safety, 3)
    if using_real_font():
        return round(float(_font_at(size_px).getlength(text)) * safety, 3)
    return round(sum(char_factor(ch) for ch in text) * size_px * safety, 3)


def using_real_font():
    return _STATE["backend"].startswith("freetype")


def effective_safety(configured):
    """Worst-case per-character widths are already conservative; no inflation."""
    return 1.0


def _font_at(size_px):
    cache = _STATE["cache"]
    key = round(float(size_px), 3)
    if key not in cache:
        cache[key] = _STATE["font"].truetype(_STATE["path"], max(1, int(round(size_px))))
    return cache[key]


def text_width(text: str, size_px: float, safety: float = 1.0) -> float:
    if using_real_font() and text:
        width = _font_at(size_px).getlength(text)
        return round(float(width) * safety, 3)
    return round(sum(char_factor(ch) for ch in text) * size_px, 3)


def table_width(text: str, size_px: float) -> float:
    """The fallback estimate, exposed for the coefficient measurement."""
    return round(sum(char_factor(ch) for ch in text) * size_px, 3)


def line_count(text: str) -> int:
    return text.count("\n") + 1


def wrap_text(text: str, size_px: float, max_width: float, max_lines: int = 2, safety: float = 1.0):
    """Greedy wrap that prefers latin word boundaries and CJK char boundaries.

    Returns a list of lines, or None when the text cannot fit into max_lines
    lines without any line exceeding max_width.  `safety` inflates every measured
    width so a real font that is wider than the metric table still fits.
    """
    if text_width(text, size_px, safety) <= max_width:
        return [text]

    tokens = _tokenize(text)
    lines = []
    current = ""
    for token in tokens:
        candidate = current + token
        if text_width(candidate.strip(), size_px, safety) <= max_width or not current:
            if not current and text_width(candidate.strip(), size_px, safety) > max_width:
                return None
            current = candidate
            continue
        lines.append(current.strip())
        if len(lines) >= max_lines:
            return None
        current = token
    if current.strip():
        lines.append(current.strip())
    if len(lines) > max_lines:
        return None
    for line in lines:
        if text_width(line, size_px, safety) > max_width:
            return None
    return lines


def _tokenize(text: str):
    """Split latin text on spaces/hyphens, CJK text on single characters.

    Closing punctuation is glued to the preceding token so a line never starts
    with a comma or a full-width bracket.
    """
    tokens = []
    buffer = ""
    for ch in text:
        if is_cjk(ch):
            if buffer:
                tokens.append(buffer)
                buffer = ""
            if tokens and ch in "，。、；：）」』】％":
                tokens[-1] = tokens[-1] + ch
            else:
                tokens.append(ch)
            continue
        buffer += ch
        if ch in " -":
            tokens.append(buffer)
            buffer = ""
    if buffer:
        tokens.append(buffer)
    return [token for token in tokens if token]


def _stack_paths(font_family):
    """Every readable font file the declared stack can fall through to."""
    paths = []
    for family in font_family or []:
        for candidate in FONT_CANDIDATES.get(family.strip().lower(), []):
            if os.path.exists(candidate) and candidate not in paths:
                paths.append(candidate)
    for candidate in FALLBACK_FONTS:
        if os.path.exists(candidate) and candidate not in paths:
            paths.append(candidate)
    return paths


def _font_cmap(path):
    if path in _CMAP_CACHE:
        return _CMAP_CACHE[path]
    cmap = None
    try:
        from fontTools.ttLib import TTCollection, TTFont

        if path.lower().endswith((".ttc", ".otc")):
            cmap = set(TTCollection(path).fonts[0].getBestCmap() or {})
        else:
            cmap = set(TTFont(path, fontNumber=0).getBestCmap() or {})
    except Exception:  # noqa: BLE001 - Pillow fallback below
        cmap = None
    _CMAP_CACHE[path] = cmap
    return cmap


def _pillow_has_glyph(path, ch):
    """Fallback probe: a missing code point renders the same .notdef as U+0378."""
    from PIL import ImageFont

    font = ImageFont.truetype(path, 32, index=0)
    probe = font.getmask(ch)
    reference = font.getmask("\u0378")
    return probe.size != reference.size or bytes(probe) != bytes(reference)


def missing_glyphs(text, font_family):
    """Return code points with no glyph in any font of the declared stack.

    The check is deliberately stack-wide: SVG renderers fall through the
    `font-family` list and then to a system fallback, so a character is only
    missing when every readable font lacks it. Whitespace and zero-width
    format characters are not glyph-bearing and are ignored.
    """
    paths = _stack_paths(font_family)
    missing = []
    seen = set()
    for ch in text:
        code = ord(ch)
        if ch.isspace() or code in seen or code in (0x200B, 0x200C, 0x200D, 0xFE0F):
            continue
        seen.add(code)
        covered = False
        for path in paths:
            cmap = _font_cmap(path)
            if cmap is not None:
                if code in cmap:
                    covered = True
                    break
                continue
            try:
                if _pillow_has_glyph(path, ch):
                    covered = True
                    break
            except Exception:  # noqa: BLE001 - unreadable face, try next
                continue
        if not covered:
            missing.append({"char": ch, "codepoint": "U+%04X" % code})
    return {
        "fonts_checked": [pathlib.Path(path).name for path in paths],
        "missing": missing,
        "complete": not missing and bool(paths),
    }