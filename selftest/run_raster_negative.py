#!/usr/bin/env python3
"""Negative test for the raster read-back: delete one superscript tspan.

If the SVG-level check is the only guard, deleting a `<tspan baseline-shift="super">`
still leaves a file that "contains the characters" somewhere. The raster path must
notice: the drawn width shrinks and the raised ink disappears.

Usage:
    python selftest/run_raster_negative.py [--report <path outside package>]
Exit codes: 0 the mutation was caught, 1 it slipped through, 3 no browser
"""

import argparse
import json
import pathlib
import re
import shutil
import sys
import tempfile

PACKAGE_ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PACKAGE_ROOT))

import raster_check  # noqa: E402
import run_case  # noqa: E402

CASE = PACKAGE_ROOT / "selftest" / "cases" / "bilingual.json"


def drop_superscript(svg_path):
    text = svg_path.read_text(encoding="utf-8")
    pattern = re.compile(r'<tspan[^>]*(?:baseline-shift="super"|data-script="sup")[^>]*>[^<]*</tspan>')
    removed = pattern.findall(text)
    if not removed:
        return []
    svg_path.write_text(pattern.sub("", text), encoding="utf-8")
    return removed


def hide_superscript(svg_path):
    """Keep the characters in the file but stop the renderer drawing them."""
    text = svg_path.read_text(encoding="utf-8")
    pattern = re.compile(r'(<tspan[^>]*(?:baseline-shift="super"|data-script="sup"))')
    hidden = pattern.findall(text)
    if not hidden:
        return []
    svg_path.write_text(pattern.sub(r'\1 display="none"', text), encoding="utf-8")
    return hidden


def _mutated_copy(base, tmp, name):
    mutated = tmp / name
    shutil.copytree(base, mutated)
    manifest_path = mutated / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    artefacts = manifest.get("artefacts") or {}
    svg_path = pathlib.Path(artefacts["svg"])
    copied_svg = mutated / "figures" / svg_path.name
    if not copied_svg.exists():
        shutil.copy(svg_path, copied_svg)
    artefacts["svg"] = str(copied_svg)
    if artefacts.get("png"):
        artefacts["png"] = str(mutated / "figures" / pathlib.Path(artefacts["png"]).name)
    manifest["artefacts"] = artefacts
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return mutated, copied_svg


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", default=str(pathlib.Path(tempfile.gettempdir()) / "figure-label-bilingual_selftest" / "raster_negative_report.json"))
    args = parser.parse_args(argv)

    results = []
    with tempfile.TemporaryDirectory() as tmp:
        tmp = pathlib.Path(tmp)
        base = tmp / "base"
        run_case.run(str(CASE), str(base), want_png=False)
        baseline, _ = raster_check.check(str(CASE), base)
        results.append({"id": "baseline", "status": baseline["status"], "failed": baseline["summary"]["failed_names"]})

        mutated, copied_svg = _mutated_copy(base, tmp, "mutated")
        removed = drop_superscript(copied_svg)
        report, _ = raster_check.check(str(CASE), mutated)
        caught = [name for name in report["summary"]["failed_names"] if name.startswith("raster/")]
        results.append(
            {
                "id": "drop_superscript_tspan",
                "removed": removed,
                "status": report["status"],
                "failed": report["summary"]["failed_names"],
                "verdict": "pass" if report["status"] == "fail" and caught else "fail",
            }
        )

        hidden_dir, hidden_svg = _mutated_copy(base, tmp, "hidden")
        hidden = hide_superscript(hidden_svg)
        hidden_report, _ = raster_check.check(str(CASE), hidden_dir)
        hidden_caught = [name for name in hidden_report["summary"]["failed_names"] if name.startswith("raster/")]
        results.append(
            {
                "id": "hide_superscript_render_only",
                "hidden": hidden,
                "status": hidden_report["status"],
                "failed": hidden_report["summary"]["failed_names"],
                "verdict": "pass" if hidden_report["status"] == "fail" and hidden_caught else "fail",
            }
        )

    ok = results[0]["status"] == "pass" and all(item.get("verdict") == "pass" for item in results[1:])
    payload = {
        "case": str(CASE),
        "results": results,
        "summary": {"status": "pass" if ok else "fail"},
    }
    path = pathlib.Path(args.report)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    for item in results:
        print("%-26s %-5s %s" % (item["id"], item["status"], item.get("failed")))
    print(json.dumps(payload["summary"], ensure_ascii=False))
    print("report:", path)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())