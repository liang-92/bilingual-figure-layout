"""Script (super/subscript) aware label text.

Labels in scientific figures carry two kinds of characters that a naive
find-and-replace loses: superscripts (10^{6}, cm^{2}) and subscripts (F_{1}).
The case files therefore carry an explicit markup, `^{...}` and `_{...}`, and the
pipeline keeps those runs separate all the way to the SVG `<tspan>` and back, so
a lost superscript is a visible diff instead of a silent cosmetic change.
"""

import difflib
import re

MARK = re.compile(r"([\^_])\{([^{}]*)\}")


def parse(text):
    """`"10^{6} cells"` -> [{"text": "10", "script": "normal"}, ...]"""
    runs = []
    cursor = 0
    for match in MARK.finditer(text):
        if match.start() > cursor:
            runs.append({"text": text[cursor:match.start()], "script": "normal"})
        script = "sup" if match.group(1) == "^" else "sub"
        runs.append({"text": match.group(2), "script": script})
        cursor = match.end()
    if cursor < len(text):
        runs.append({"text": text[cursor:], "script": "normal"})
    return runs or [{"text": "", "script": "normal"}]


def marked(runs):
    """Canonical form used for comparison: scripts re-emitted as markup."""
    out = []
    for run in runs:
        if run["script"] == "sup":
            out.append("^{%s}" % run["text"])
        elif run["script"] == "sub":
            out.append("_{%s}" % run["text"])
        else:
            out.append(run["text"])
    return "".join(out)


def plain(text):
    """Markup removed, used for width measurement and for wrapping.

    Only the markup braces are removed; a literal brace that is part of the
    target string stays in the plain text instead of disappearing silently.
    """
    return "".join(run["text"] for run in parse(text))


def char_diff(expected, actual):
    """Per-character diff over the canonical forms, indices into the strings."""
    changes = []
    matcher = difflib.SequenceMatcher(a=expected, b=actual, autojunk=False)
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue
        changes.append(
            {
                "op": tag,
                "expected_index": [i1, i2],
                "actual_index": [j1, j2],
                "expected": expected[i1:i2],
                "actual": actual[j1:j2],
            }
        )
    return changes


NUMERIC = re.compile(r"\d+(?:\.\d+)?")
PROTECTED_PATTERNS = (
    re.compile(r"\bpH\s?\d+(?:\.\d+)?"),
    re.compile(r"\d+(?:\.\d+)?\s?°C"),
    re.compile(r"\d+(?:\.\d+)?\s?%"),
    re.compile(r"\d+\s?×\s?10(?:\^\{?[+-]?\d+\}?)?\d*"),
    re.compile(r"\d+(?:\.\d+)?\s?±\s?\d+(?:\.\d+)?"),
    re.compile(r"\d+(?:\.\d+)?\s?(?:h|min|s|d)\b"),
    re.compile(r"\d+(?:\.\d+)?\s?(?:mM|[µμ]M|nM|mg|[µμ]g|ng|mL|[µμ]L|mm|[µμ]m|nm|kDa|Da)\b"),
    re.compile(r"n\s?=\s?\d+"),
    re.compile(r"mean\s?±\s?(?:SD|SEM)"),
    re.compile(r"\b(?:in vivo|in vitro|ex vivo)\b"),
)


def protected_tokens(text):
    """Scientific qualifiers that must survive a label rewrite."""
    found = []
    plain_text = plain(text)
    for pattern in PROTECTED_PATTERNS:
        for match in pattern.finditer(plain_text):
            found.append(match.group(0).strip())
    return sorted(set(found))


def significant_numbers(text):
    return NUMERIC.findall(plain(text))


def classify_change(expected, actual):
    """Name the kind of textual defect a diff opcode represents."""
    if expected.strip() == "" and actual.strip() != "":
        return "insert"
    if actual.strip() == "" and expected.strip() != "":
        return "delete"
    lowered_expected = expected.lower()
    lowered_actual = actual.lower()
    if lowered_expected == lowered_actual:
        return "case_change"
    if expected.replace(" ", "") == actual.replace(" ", ""):
        return "whitespace"
    if expected.isdigit() and actual.isdigit():
        return "digit_change"
    return "substitute"