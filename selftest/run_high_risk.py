#!/usr/bin/env python3
"""High-risk regression suite for figure-label-bilingual.

Five independently runnable scenarios are generated in a temporary directory
(no binary fixtures are stored in the package):

1. spelling + scientific symbols + superscript/subscript + units, per char;
2. long-label wrapping / font-size fallback with no overflow, plus narrow-box
   negative;
3. zh-only / en-only / bilingual strict output, plus wrong-language negative;
4. non-target shape and arrow fidelity, plus a tampered-SVG negative;
5. organizer-local bitmap one-shot generation, result.json contract fields,
   reproducibility, plus erased-pixels and incomplete-plan negatives.

Usage:
    python -B selftest/run_high_risk.py [--work DIR] [--report FILE]
"""

import argparse
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
PY = sys.executable or "python"


def write_json(path, payload):
    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def read_json(path):
    return json.loads(pathlib.Path(path).read_text(encoding="utf-8"))


def run_cli(argv, cwd=None):
    command = [PY, "-B"] + [str(item) for item in argv]
    proc = subprocess.run(
        command,
        cwd=str(cwd or ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return {
        "argv": command,
        "command": subprocess.list2cmdline(command),
        "rc": proc.returncode,
        "stdout": proc.stdout,
        "stderr": proc.stderr,
    }


def parse_cli_json(run):
    try:
        return json.loads(run["stdout"])
    except Exception:
        return {}


def iter_checks(obj):
    if isinstance(obj, dict):
        if "name" in obj and "status" in obj:
            yield obj
        for value in obj.values():
            yield from iter_checks(value)
    elif isinstance(obj, list):
        for item in obj:
            yield from iter_checks(item)


def find_checks(label_check, predicate):
    return [check for check in iter_checks(label_check) if predicate(check)]


def status_of(checks, predicate):
    selected = [check.get("status") for check in checks if predicate(check)]
    if not selected:
        return "missing"
    if all(status == "pass" for status in selected):
        return "pass"
    return "fail" if any(str(status).startswith("fail") for status in selected) else "mixed"


def make_assertion(name, passed, detail=None):
    return {"name": name, "status": "pass" if passed else "fail", "detail": detail}


def base_shapes():
    return [
        {
            "kind": "rect",
            "x": 30,
            "y": 30,
            "w": 620,
            "h": 360,
            "rx": 6,
            "fill": "#FAFCFE",
            "stroke": "#C7D5E2",
            "stroke_width": 1,
            "panel_id": "a",
            "role": "panel",
        },
        {
            "kind": "rect",
            "x": 70,
            "y": 80,
            "w": 160,
            "h": 60,
            "rx": 4,
            "fill": "#EAF1F7",
            "stroke": "#1F5C8B",
            "stroke_width": 1.5,
            "panel_id": "a",
            "role": "node",
        },
        {
            "kind": "polyline",
            "points": [[230, 110], [300, 110]],
            "stroke": "#1F5C8B",
            "stroke_width": 1.5,
            "panel_id": "a",
            "role": "arrow",
            "arrow": True,
        },
    ]


def vector_case(case_id, language_version, labels, shapes=None, canvas=None, protect=None):
    return {
        "case_id": case_id,
        "task": "label_fix",
        "language_version": language_version,
        "canvas": canvas or {"width_px": 720, "height_px": 440},
        "background": "#FFFFFF",
        "base_figure": {
            "shapes": shapes or base_shapes(),
            "protect_rects": protect or [],
        },
        "labels": labels,
        "output_contract": {
            "required_fields": {
                "case_id": "string",
                "labels": "list",
                "dimensions": "object",
                "limits": "list",
            }
        },
    }


def run_vector(work_root, name, payload):
    folder = work_root / name
    folder.mkdir(parents=True, exist_ok=True)
    case_path = folder / "case.json"
    out_dir = folder / "out"
    write_json(case_path, payload)
    run = run_cli(["run_case.py", "--case", case_path, "--out", out_dir])
    result_path = out_dir / "result.json"
    result = read_json(result_path) if result_path.is_file() else {}
    label_check = read_json(out_dir / "label_check.json") if (out_dir / "label_check.json").is_file() else {}
    label_diff = read_json(out_dir / "label_diff.json") if (out_dir / "label_diff.json").is_file() else {}
    svg_path = out_dir / "figures" / (payload["case_id"] + ".svg")
    return {
        "folder": folder,
        "case_path": case_path,
        "out_dir": out_dir,
        "run": run,
        "result": result,
        "label_check": label_check,
        "label_diff": label_diff,
        "svg_path": svg_path,
        "svg": svg_path.read_text(encoding="utf-8") if svg_path.is_file() else "",
    }


def case1_scientific(work_root):
    case_id = "g04-hr-scientific"
    payload = vector_case(
        case_id,
        "en",
        [
            {
                "label_id": "L1",
                "panel_id": "a",
                "box": [60, 180, 600, 110],
                "original": "Tumor cell 37 C, 1x10^6 cells/mL, pH 7.4 ± 0.2, 5 um",
                "target_en": "Tumour cell 37 °C, 1×10^{6} cells/mL, pH 7.4 ± 0.2, 5 µm",
                "target_zh": "肿瘤细胞 37 °C，1×10^{6} 个/mL，pH 7.4 ± 0.2，5 µm",
                "defect_type": "spelling_symbols_units",
            }
        ],
    )
    ctx = run_vector(work_root, "case1_scientific", payload)
    rc = ctx["run"]["rc"]
    result = ctx["result"]
    label_check = ctx["label_check"]
    checks = list(iter_checks(label_check))
    assertions = [
        make_assertion("command_rc_0", rc == 0, ctx["run"]["command"]),
        make_assertion("contract_pass", parse_cli_json(ctx["run"]).get("contract") == "pass"),
        make_assertion("result_status_ok", result.get("status") == "ok", result.get("status_detail")),
        make_assertion("label_check_pass", label_check.get("status") == "pass"),
        make_assertion(
            "text_checks_all_pass",
            status_of(checks, lambda c: c.get("name") in ("exact_text", "scripts", "numbers", "protected_tokens", "glyphs")) == "pass",
        ),
        make_assertion(
            "measured_width_fits_pass",
            bool(find_checks(label_check, lambda c: c.get("name") == "measured_width_fits"))
            and status_of(checks, lambda c: c.get("name") == "measured_width_fits") == "pass",
        ),
        make_assertion(
            "overflow_free_pass",
            bool(find_checks(label_check, lambda c: c.get("name") == "layout/overflow_free"))
            and status_of(checks, lambda c: c.get("name") == "layout/overflow_free") == "pass",
        ),
    ]
    diff_entry = None
    for label in ctx["label_diff"].get("labels") or []:
        if label.get("label_id") == "L1":
            diff_entry = (label.get("languages") or {}).get("en")
    diff_blob = json.dumps(diff_entry, ensure_ascii=False)
    assertions.append(
        make_assertion(
            "char_diff_has_degree_times_micro_superscript",
            bool((diff_entry or {}).get("changes"))
            and all(char in diff_blob for char in ("°", "×", "µ", "6")),
            (diff_entry or {}).get("changes"),
        )
    )
    svg = ctx["svg"]
    assertions.extend(
        [
            make_assertion("svg_has_superscript_tspan", '<tspan data-script="sup"' in svg),
            make_assertion("svg_no_markup_literal", "^{" not in svg and "}" not in svg),
            make_assertion(
                "svg_has_fixed_symbols",
                all(char in svg for char in ("°C", "×", "µ", "±")),
            ),
            make_assertion(
                "svg_target_roundtrip_text",
                "Tumour cell 37 °C, 1×10" in svg and "6</tspan>" in svg and "5 µm" in svg,
            ),
        ]
    )
    env = result.get("environment") or {}
    metrics = env.get("metrics_backends") or {}
    backend_zh = (metrics.get("zh") or {}).get("backend", "")
    backend_en = (metrics.get("en") or {}).get("backend", "")
    assertions.append(
        make_assertion(
            "metrics_backends_freetype_both_languages",
            backend_zh.startswith("freetype") and backend_en.startswith("freetype"),
            {"zh": backend_zh, "en": backend_en},
        )
    )
    return {
        "case_id": case_id,
        "input": payload,
        "command": ctx["run"]["command"],
        "rc": rc,
        "stdout": ctx["run"]["stdout"],
        "stderr": ctx["run"]["stderr"],
        "output": {
            "status": result.get("status"),
            "dimensions": {k: v.get("status") for k, v in (result.get("dimensions") or {}).items()},
            "metrics_backends": metrics,
            "char_diff_changes": (diff_entry or {}).get("changes"),
            "svg_excerpt": svg[:1200],
        },
        "assertions": assertions,
    }


def case2_long_label(work_root):
    long_text = "肿瘤细胞在37 °C培养48小时后加入1×10^{6}个/mL抑制剂并观察存活率"
    payload = vector_case(
        "g04-hr-wrap",
        "zh",
        [
            {
                "label_id": "L1",
                "panel_id": "a",
                "box": [40, 70, 240, 160],
                "original": "肿瘤细胞培养后加入抑制剂",
                "target_zh": long_text,
                "target_en": "Long English fallback that must not be rendered",
                "defect_type": "long_label",
            }
        ],
        canvas={"width_px": 600, "height_px": 360},
    )
    ctx = run_vector(work_root, "case2_long_wrap", payload)
    result = ctx["result"]
    label_check = ctx["label_check"]
    layout_params = read_json(ctx["out_dir"] / "layout_params.json") if (ctx["out_dir"] / "layout_params.json").is_file() else {}
    layout_report = read_json(ctx["out_dir"] / "layout_report.json") if (ctx["out_dir"] / "layout_report.json").is_file() else {}
    label_layout = (layout_params.get("labels") or [{}])[0]
    line_counts = label_layout.get("line_count") or {}
    checks = list(iter_checks(label_check))
    assertions = [
        make_assertion("wrap_command_rc_0", ctx["run"]["rc"] == 0, ctx["run"]["command"]),
        make_assertion("wrap_result_status_ok", result.get("status") == "ok", result.get("status_detail")),
        make_assertion("wrap_label_check_pass", label_check.get("status") == "pass"),
        make_assertion(
            "wrap_strategy_used",
            label_layout.get("strategy") in ("wrap", "shrink"),
            label_layout.get("strategy"),
        ),
        make_assertion(
            "wrap_multi_line",
            sum(int(value) for value in line_counts.values()) >= 2,
            line_counts,
        ),
        make_assertion(
            "wrap_overflow_zero",
            (layout_report.get("summary") or {}).get("n_overflow") == 0,
            (layout_report.get("summary") or {}).get("n_overflow"),
        ),
        make_assertion(
            "wrap_measured_width_fits",
            bool(find_checks(label_check, lambda c: c.get("name") == "measured_width_fits"))
            and status_of(checks, lambda c: c.get("name") == "measured_width_fits") == "pass",
        ),
        make_assertion(
            "wrap_overflow_free_pass",
            bool(find_checks(label_check, lambda c: c.get("name") == "layout/overflow_free"))
            and status_of(checks, lambda c: c.get("name") == "layout/overflow_free") == "pass",
        ),
    ]
    primary = {
        "case_id": payload["case_id"],
        "input": payload,
        "command": ctx["run"]["command"],
        "rc": ctx["run"]["rc"],
        "stdout": ctx["run"]["stdout"],
        "stderr": ctx["run"]["stderr"],
        "output": {
            "status": result.get("status"),
            "strategy": label_layout.get("strategy"),
            "line_count": line_counts,
            "layout_summary": layout_report.get("summary"),
            "dimensions": {k: v.get("status") for k, v in (result.get("dimensions") or {}).items()},
        },
        "assertions": assertions,
    }

    narrow_payload = vector_case(
        "g04-hr-overflow",
        "zh",
        [
            {
                "label_id": "L1",
                "panel_id": "a",
                "box": [40, 70, 90, 80],
                "original": "肿瘤细胞培养后加入抑制剂",
                "target_zh": "肿瘤细胞在37 °C培养48小时后加入1×10^{6}个/mL抑制剂并观察存活率",
                "defect_type": "narrow_box_negative",
            }
        ],
        canvas={"width_px": 400, "height_px": 300},
    )
    narrow = run_vector(work_root, "case2_long_overflow", narrow_payload)
    narrow_checks = list(iter_checks(narrow["label_check"]))
    overflow_checks = find_checks(
        narrow["label_check"],
        lambda c: "overflow" in str(c.get("name", "")) or "inside_box" in str(c.get("name", "")),
    )
    narrow_assertions = [
        make_assertion("overflow_command_rc_1", narrow["run"]["rc"] == 1, narrow["run"]["command"]),
        make_assertion("overflow_result_fail", narrow["result"].get("status") == "fail", narrow["result"].get("status")),
        make_assertion(
            "overflow_check_failed",
            any(str(check.get("status")).startswith("fail") for check in overflow_checks),
            overflow_checks,
        ),
        make_assertion(
            "overflow_limit_recorded",
            any(
                "overflow" in str(item) or str(item).startswith("label_at_min_size:")
                for item in narrow["result"].get("limits") or []
            ),
            narrow["result"].get("limits"),
        ),
    ]
    negative = {
        "case_id": narrow_payload["case_id"],
        "input": narrow_payload,
        "command": narrow["run"]["command"],
        "rc": narrow["run"]["rc"],
        "stdout": narrow["run"]["stdout"],
        "stderr": narrow["run"]["stderr"],
        "output": {
            "status": narrow["result"].get("status"),
            "dimensions": {k: v.get("status") for k, v in (narrow["result"].get("dimensions") or {}).items()},
            "limits": narrow["result"].get("limits"),
            "overflow_checks": overflow_checks,
        },
        "assertions": narrow_assertions,
    }
    return {"case_id": "high-risk-long-label-wrap", "positive": primary, "negative": negative}


def case3_language_versions(work_root):
    labels = [
        {
            "label_id": "L1",
            "panel_id": "a",
            "box": [60, 180, 600, 100],
            "original": "Tumor cell 37 C",
            "target_zh": "肿瘤细胞 37 °C",
            "target_en": "Tumour cell 37 °C",
            "defect_type": "language_version_strict",
        }
    ]
    expected = {"zh": ["zh"], "en": ["en"], "bilingual": ["zh", "en"]}
    results = []
    for version in ("zh", "en", "bilingual"):
        payload = vector_case("g04-hr-lang-" + version, version, labels)
        ctx = run_vector(work_root, "case3_lang_" + version, payload)
        svg = ctx["svg"]
        import re

        langs = sorted(set(re.findall(r'data-lang="([^"]+)"', svg)))
        result = ctx["result"]
        label_langs = sorted(
            set(
                lang
                for item in (result.get("labels") or [])
                for lang in (item.get("languages") or {})
            )
        )
        figures_dir = ctx["out_dir"] / "figures"
        figure_files = sorted(item.name for item in figures_dir.iterdir()) if figures_dir.is_dir() else []
        assertions = [
            make_assertion("command_rc_0", ctx["run"]["rc"] == 0, ctx["run"]["command"]),
            make_assertion("result_status_ok", result.get("status") == "ok", result.get("status_detail")),
            make_assertion("label_check_pass", ctx["label_check"].get("status") == "pass"),
            make_assertion("svg_root_version", ('data-language-version="%s"' % version) in svg, version),
            make_assertion("svg_data_lang_exact", langs == sorted(expected[version]), langs),
            make_assertion("result_languages_exact", label_langs == sorted(expected[version]), label_langs),
            make_assertion("only_one_case_figure_pair", figure_files == [payload["case_id"] + ".png", payload["case_id"] + ".svg"], figure_files),
        ]
        if version == "zh":
            assertions.append(make_assertion("zh_output_has_no_english_target", "Tumour cell" not in svg and "肿瘤细胞 37 °C" in svg))
        elif version == "en":
            assertions.append(make_assertion("en_output_has_no_chinese_target", "肿瘤细胞" not in svg and "Tumour cell 37 °C" in svg))
        else:
            assertions.append(make_assertion("bilingual_has_both_targets", "肿瘤细胞 37 °C" in svg and "Tumour cell 37 °C" in svg))
        results.append(
            {
                "version": version,
                "case_id": payload["case_id"],
                "input": payload,
                "command": ctx["run"]["command"],
                "rc": ctx["run"]["rc"],
                "stdout": ctx["run"]["stdout"],
                "stderr": ctx["run"]["stderr"],
                "output": {
                    "status": result.get("status"),
                    "svg_langs": langs,
                    "result_language_keys": label_langs,
                    "figures": figure_files,
                },
                "assertions": assertions,
            }
        )
    wrong_payload = vector_case(
        "g04-hr-lang-wrong",
        "zh",
        [
            {
                "label_id": "L1",
                "panel_id": "a",
                "box": [60, 180, 600, 100],
                "original": "Tumor cell (in vivo)",
                "target_zh": "Tumour cell (in vivo)",
                "target_en": "Tumour cell (in vivo)",
                "defect_type": "wrong_language_negative",
            }
        ],
    )
    wrong = run_vector(work_root, "case3_lang_wrong", wrong_payload)
    wrong_checks = list(iter_checks(wrong["label_check"]))
    wrong_assertions = [
        make_assertion("wrong_language_rc_1", wrong["run"]["rc"] == 1, wrong["run"]["command"]),
        make_assertion("wrong_language_result_fail", wrong["result"].get("status") == "fail"),
        make_assertion(
            "wrong_language_script_check_failed",
            any(
                check.get("name") == "language_script" and str(check.get("status")).startswith("fail")
                for check in wrong_checks
            ),
            [check for check in wrong_checks if check.get("name") == "language_script"],
        ),
    ]
    return {
        "case_id": "high-risk-language-versions",
        "positive": results,
        "negative": {
            "case_id": wrong_payload["case_id"],
            "input": wrong_payload,
            "command": wrong["run"]["command"],
            "rc": wrong["run"]["rc"],
            "stdout": wrong["run"]["stdout"],
            "stderr": wrong["run"]["stderr"],
            "output": {
                "status": wrong["result"].get("status"),
                "language_check": [c for c in wrong_checks if c.get("name") == "language_script"],
            },
            "assertions": wrong_assertions,
        },
    }


def case4_structure(work_root):
    shapes = [
        {
            "kind": "rect",
            "x": 30,
            "y": 30,
            "w": 620,
            "h": 360,
            "rx": 6,
            "fill": "#FAFCFE",
            "stroke": "#C7D5E2",
            "stroke_width": 1,
            "panel_id": "a",
            "role": "panel",
        },
        {
            "kind": "circle",
            "cx": 160,
            "cy": 180,
            "r": 50,
            "fill": "#EAF1F7",
            "stroke": "#1F5C8B",
            "stroke_width": 1.5,
            "panel_id": "a",
            "role": "node",
        },
        {
            "kind": "rect",
            "x": 260,
            "y": 140,
            "w": 160,
            "h": 80,
            "rx": 4,
            "fill": "#EAF1F7",
            "stroke": "#1F5C8B",
            "stroke_width": 1.5,
            "panel_id": "a",
            "role": "node",
        },
        {
            "kind": "line",
            "x1": 210,
            "y1": 180,
            "x2": 260,
            "y2": 180,
            "stroke": "#1F5C8B",
            "stroke_width": 1.5,
            "panel_id": "a",
            "role": "connector",
        },
        {
            "kind": "polyline",
            "points": [[420, 180], [500, 180]],
            "stroke": "#1F5C8B",
            "stroke_width": 1.5,
            "panel_id": "a",
            "role": "arrow",
            "arrow": True,
        },
        {
            "kind": "polygon",
            "points": [[500, 170], [520, 180], [500, 190]],
            "fill": "#1F5C8B",
            "stroke": "#1F5C8B",
            "stroke_width": 1,
            "panel_id": "a",
            "role": "arrowhead",
            "arrow": True,
        },
        {
            "kind": "text",
            "x": 300,
            "y": 100,
            "size": 14,
            "content": "Scale bar = 10 µm",
            "fill": "#334155",
            "panel_id": "a",
            "role": "non_target_text",
        },
    ]
    protect = [
        [105, 125, 110, 110],
        [255, 135, 170, 90],
        [420, 150, 110, 60],
        [290, 80, 220, 30],
    ]
    payload = vector_case(
        "g04-hr-structure",
        "en",
        [
            {
                "label_id": "L1",
                "panel_id": "a",
                "box": [260, 270, 300, 80],
                "original": "Treatment 1x10^6 cells",
                "target_en": "Treatment 1×10^{6} cells",
                "defect_type": "structure_fidelity",
            }
        ],
        shapes=shapes,
        canvas={"width_px": 720, "height_px": 440},
        protect=protect,
    )
    ctx = run_vector(work_root, "case4_structure", payload)
    result = ctx["result"]
    label_check = ctx["label_check"]
    invariants = read_json(ctx["out_dir"] / "invariants.json") if (ctx["out_dir"] / "invariants.json").is_file() else {}
    structure_checks = find_checks(label_check, lambda c: str(c.get("name", "")).startswith("structure/"))
    digest_check = next((c for c in structure_checks if c.get("name") == "structure/shape_digest"), {})
    svg = ctx["svg"]
    assertions = [
        make_assertion("command_rc_0", ctx["run"]["rc"] == 0, ctx["run"]["command"]),
        make_assertion("result_status_ok", result.get("status") == "ok", result.get("status_detail")),
        make_assertion("invariants_shape_count", invariants.get("shape_count") == len(shapes), invariants.get("shape_count")),
        make_assertion("invariants_arrow_count", invariants.get("arrow_count") == 2, invariants.get("arrow_count")),
        make_assertion("invariants_protect_rects", invariants.get("protect_rects") == protect),
        make_assertion("structure_checks_all_pass", structure_checks and all(c.get("status") == "pass" for c in structure_checks)),
        make_assertion("shape_digest_match", digest_check.get("actual") == invariants.get("shape_digest") and digest_check.get("status") == "pass"),
        make_assertion("svg_keeps_circle_geometry", 'cx="160" cy="180" r="50"' in svg and 'fill="#EAF1F7"' in svg),
        make_assertion("svg_keeps_arrow_relation", 'data-arrow="1"' in svg and 'points="420,180 500,180"' in svg and 'points="500,170 520,180 500,190"' in svg),
        make_assertion("svg_keeps_non_target_text", "Scale bar = 10 µm" in svg),
    ]
    tampered_out = ctx["out_dir"].parent / "tampered_out"
    shutil.copytree(ctx["out_dir"], tampered_out)
    manifest_path = tampered_out / "manifest.json"
    manifest = read_json(manifest_path)
    old_root = str(ctx["out_dir"].resolve())
    new_root = str(tampered_out.resolve())

    def retarget(value):
        if isinstance(value, str):
            return value.replace(old_root, new_root)
        if isinstance(value, dict):
            return {key: retarget(item) for key, item in value.items()}
        if isinstance(value, list):
            return [retarget(item) for item in value]
        return value

    manifest = retarget(manifest)
    write_json(manifest_path, manifest)
    tampered_svg = tampered_out / "figures" / "g04-hr-structure.svg"
    original_svg = tampered_svg.read_text(encoding="utf-8")
    tampered_svg.write_text(original_svg.replace('fill="#EAF1F7"', 'fill="#FF0000"', 1), encoding="utf-8")
    report_path = ctx["out_dir"].parent / "tampered_label_check.json"
    tamper_run = run_cli([
        "label_check.py",
        "--case", ctx["case_path"],
        "--out", tampered_out,
        "--report", report_path,
    ])
    tamper_report = read_json(report_path) if report_path.is_file() else {}
    tamper_checks = list(iter_checks(tamper_report))
    tamper_assertions = [
        make_assertion("tampered_rc_1", tamper_run["rc"] == 1, tamper_run["command"]),
        make_assertion("tampered_report_fail", tamper_report.get("status") == "fail"),
        make_assertion(
            "tampered_shape_digest_failed",
            any(
                c.get("name") == "structure/shape_digest" and str(c.get("status")).startswith("fail")
                for c in tamper_checks
            ),
            [c for c in tamper_checks if c.get("name") == "structure/shape_digest"],
        ),
    ]
    return {
        "case_id": "high-risk-structure-fidelity",
        "positive": {
            "case_id": payload["case_id"],
            "input": payload,
            "command": ctx["run"]["command"],
            "rc": ctx["run"]["rc"],
            "stdout": ctx["run"]["stdout"],
            "stderr": ctx["run"]["stderr"],
            "output": {
                "status": result.get("status"),
                "invariants": {
                    "shape_count": invariants.get("shape_count"),
                    "arrow_count": invariants.get("arrow_count"),
                    "shape_digest": invariants.get("shape_digest"),
                    "protect_rects": invariants.get("protect_rects"),
                },
                "structure_checks": structure_checks,
                "svg_excerpt": svg[:1200],
            },
            "assertions": assertions,
        },
        "negative": {
            "command": tamper_run["command"],
            "rc": tamper_run["rc"],
            "stdout": tamper_run["stdout"],
            "stderr": tamper_run["stderr"],
            "output": {"status": tamper_report.get("status"), "summary": tamper_report.get("summary"), "checks": [c for c in tamper_checks if c.get("name") == "structure/shape_digest"]},
            "assertions": tamper_assertions,
        },
    }


def case5_bitmap(work_root):
    from PIL import Image, ImageDraw

    folder = work_root / "case5_bitmap"
    folder.mkdir(parents=True, exist_ok=True)
    original = folder / "original.png"
    image = Image.new("RGB", (560, 300), "white")
    ImageDraw.Draw(image).text((24, 40), "Tumor cell 37 C / 1x10^6 cells", fill="black")
    image.save(original)
    case = {
        "case_id": "g04-hr-bitmap",
        "input_files": [{"path": "original.png"}],
        "output_contract": {
            "figure": {"type": "path", "required": True, "value": "figure.png"},
            "labels_check": {"type": "path", "required": True, "value": "labels_check.json"},
        },
    }
    plan = {
        "language_version": "bilingual",
        "labels": [
            {
                "label_id": "L1",
                "box": [20, 20, 480, 190],
                "original": "Tumor cell 37 C / 1x10^6 cells",
                "target_zh": "肿瘤细胞 37 °C / 1×10^{6} 个/mL",
                "target_en": "Tumour cell 37 °C / 1×10^{6} cells/mL",
            }
        ],
    }
    case_path = folder / "case.json"
    plan_path = folder / "labels_plan.json"
    write_json(case_path, case)
    write_json(plan_path, plan)
    out1 = folder / "out1"
    out2 = folder / "out2"
    run1 = run_cli(["run_case.py", "--case", case_path, "--out", out1])
    run2 = run_cli(["run_case.py", "--case", case_path, "--out", out2])
    result1 = read_json(out1 / "result.json") if (out1 / "result.json").is_file() else {}
    result2 = read_json(out2 / "result.json") if (out2 / "result.json").is_file() else {}
    lc = read_json(out1 / "labels_check.json") if (out1 / "labels_check.json").is_file() else {}
    audit = read_json(out1 / "label_audit.json") if (out1 / "label_audit.json").is_file() else {}
    layout = read_json(out1 / "layout_report.json") if (out1 / "layout_report.json").is_file() else {}
    required_files = ["figure.png", "labels_check.json", "label_audit.json", "layout_report.json", "result.json"]
    present_files = {name: (out1 / name).is_file() for name in required_files}
    figure_sha_1 = result1.get("figure_sha256")
    figure_sha_2 = result2.get("figure_sha256")
    labels = lc.get("labels") or []
    l1 = labels[0] if labels else {}
    assertions = [
        make_assertion("one_shot_run1_rc_0", run1["rc"] == 0, run1["command"]),
        make_assertion("one_shot_run2_rc_0", run2["rc"] == 0, run2["command"]),
        make_assertion("contract_pass_both", parse_cli_json(run1).get("contract") == "pass" and parse_cli_json(run2).get("contract") == "pass"),
        make_assertion("result_status_ok", result1.get("status") == "ok", result1.get("status_detail")),
        make_assertion("render_path_labels_plan_pillow", result1.get("render_path") == "labels_plan_pillow"),
        make_assertion("top_level_contract_fields", result1.get("figure") == "figure.png" and result1.get("labels_check") == "labels_check.json"),
        make_assertion("all_required_files_written", all(present_files.values()), present_files),
        make_assertion("figure_reproducible", bool(figure_sha_1) and figure_sha_1 == figure_sha_2, {"run1": figure_sha_1, "run2": figure_sha_2}),
        make_assertion("result_reproducible_core", result1.get("status") == result2.get("status") and result1.get("labels_summary") == result2.get("labels_summary")),
        make_assertion("labels_plan_language_version", lc.get("language_version") == "bilingual" and lc.get("required_languages") == ["zh", "en"]),
        make_assertion("labels_targets_both_languages", set((l1.get("targets") or {}).keys()) == {"zh", "en"} and (l1.get("checks") or {}).get("text_match") == "pass"),
        make_assertion("text_match_two_languages_pass", (lc.get("text_match") or {}).get("status") == "pass" and ((lc.get("text_match") or {}).get("summary") or {}).get("total") == 2 and ((lc.get("text_match") or {}).get("summary") or {}).get("passed") == 2),
        make_assertion("glyphs_all_pass", bool(lc.get("glyphs")) and all(row.get("status") == "pass" for row in lc.get("glyphs") or [])),
        make_assertion("language_rows_all_pass", len(lc.get("language") or []) == 2 and all(row.get("status") == "pass" for row in lc.get("language") or [])),
        make_assertion("layout_row_pass", len(lc.get("layout") or []) == 1 and (lc.get("layout") or [{}])[0].get("status") == "pass"),
        make_assertion("label_audit_coarse_pass", audit.get("status") == "coarse_pass" and (audit.get("summary") or {}).get("n_pass") == 1),
        make_assertion("layout_report_pass", layout.get("status") == "pass" and (layout.get("summary") or {}).get("n_overflow") == 0),
        make_assertion("result_labels_summary_matches", (result1.get("labels_summary") or [{}])[0].get("checks") == l1.get("checks")),
    ]
    positive = {
        "case_id": case["case_id"],
        "input": {"case": case, "labels_plan": plan},
        "command": run1["command"],
        "second_command": run2["command"],
        "rc": run1["rc"],
        "stdout": run1["stdout"],
        "stderr": run1["stderr"],
        "output": {
            "status": result1.get("status"),
            "render_path": result1.get("render_path"),
            "figure_sha256": figure_sha_1,
            "top_level_fields": {"figure": result1.get("figure"), "labels_check": result1.get("labels_check")},
            "labels_check_summary": {
                "status": lc.get("status"),
                "text_match": (lc.get("text_match") or {}).get("summary"),
                "glyphs": len(lc.get("glyphs") or []),
                "language": len(lc.get("language") or []),
                "layout": lc.get("layout"),
            },
            "label_audit_status": audit.get("status"),
            "layout_report_status": layout.get("status"),
            "dimensions": {k: v.get("status") for k, v in (result1.get("dimensions") or {}).items()},
        },
        "assertions": assertions,
    }

    erased = folder / "erased.png"
    with Image.open(out1 / "figure.png") as rendered:
        erased_image = rendered.convert("RGB")
    ImageDraw.Draw(erased_image).rectangle([20, 20, 500, 210], fill="white")
    erased_image.save(erased)
    out_erased = folder / "out_erased"
    erased_run = run_cli([
        "run_case.py", "--case", case_path, "--plan", plan_path,
        "--figure", erased, "--out", out_erased,
    ])
    erased_result = read_json(out_erased / "result.json") if (out_erased / "result.json").is_file() else {}
    erased_lc = read_json(out_erased / "labels_check.json") if (out_erased / "labels_check.json").is_file() else {}
    erased_assertions = [
        make_assertion("erased_rc_1", erased_run["rc"] == 1, erased_run["command"]),
        make_assertion("erased_result_fail", erased_result.get("status") == "fail", erased_result.get("status")),
        make_assertion("erased_render_path_provided_figure", erased_result.get("render_path") == "provided_figure"),
        make_assertion("erased_text_match_failed", (erased_lc.get("text_match") or {}).get("status") == "fail", (erased_lc.get("text_match") or {}).get("summary")),
    ]
    erased_record = {
        "command": erased_run["command"],
        "rc": erased_run["rc"],
        "stdout": erased_run["stdout"],
        "stderr": erased_run["stderr"],
        "output": {
            "status": erased_result.get("status"),
            "render_path": erased_result.get("render_path"),
            "failures": erased_result.get("failures"),
            "text_match_summary": (erased_lc.get("text_match") or {}).get("summary"),
        },
        "assertions": erased_assertions,
    }

    plan_missing = folder / "labels_plan_missing_en.json"
    plan_missing_payload = {
        "language_version": "bilingual",
        "labels": [
            {
                "label_id": "L1",
                "box": [20, 20, 480, 190],
                "original": "Tumor cell 37 C / 1x10^6 cells",
                "target_zh": "肿瘤细胞 37 °C / 1×10^{6} 个/mL",
            }
        ],
    }
    write_json(plan_missing, plan_missing_payload)
    out_missing = folder / "out_missing"
    missing_run = run_cli([
        "run_case.py", "--case", case_path, "--plan", plan_missing, "--out", out_missing,
    ])
    missing_result = read_json(out_missing / "result.json") if (out_missing / "result.json").is_file() else {}
    missing_lc = read_json(out_missing / "labels_check.json") if (out_missing / "labels_check.json").is_file() else {}
    missing_assertions = [
        make_assertion("incomplete_plan_not_ok", missing_result.get("status") != "ok", missing_result.get("status")),
        make_assertion("incomplete_plan_result_fail", missing_result.get("status") == "fail", missing_result.get("status")),
        make_assertion(
            "incomplete_plan_original_copy_recorded",
            missing_result.get("render_path") == "original_copy"
            and "original_copied_without_text_edit" in (missing_result.get("limits") or []),
            {"render_path": missing_result.get("render_path"), "limits": missing_result.get("limits")},
        ),
        make_assertion(
            "incomplete_plan_language_missing",
            any(row.get("reason") == "target_missing_for_required_language" for row in missing_lc.get("language") or []),
            missing_lc.get("language"),
        ),
        make_assertion(
            "incomplete_plan_no_fake_figure_change",
            missing_result.get("figure_sha256") == missing_result.get("input_sha256")
            and missing_result.get("changed_from_input") is False,
        ),
    ]
    missing_record = {
        "input": plan_missing_payload,
        "command": missing_run["command"],
        "rc": missing_run["rc"],
        "stdout": missing_run["stdout"],
        "stderr": missing_run["stderr"],
        "output": {
            "status": missing_result.get("status"),
            "render_path": missing_result.get("render_path"),
            "failures": missing_result.get("failures"),
            "limits": missing_result.get("limits"),
            "language": missing_lc.get("language"),
        },
        "assertions": missing_assertions,
    }
    return {
        "case_id": "high-risk-bitmap-one-shot",
        "positive": positive,
        "negative_erased": erased_record,
        "negative_incomplete_plan": missing_record,
    }


def _reg_section(case_id, payload, ctx, assertions, extra=None):
    result = ctx["result"]
    section = {
        "case_id": case_id,
        "input": payload,
        "command": ctx["run"]["command"],
        "rc": ctx["run"]["rc"],
        "stdout": ctx["run"]["stdout"][-4000:],
        "stderr": ctx["run"]["stderr"][-4000:],
        "output": {
            "status": result.get("status"),
            "status_detail": result.get("status_detail"),
            "limits": result.get("limits"),
            "metrics_backends": (result.get("environment") or {}).get("metrics_backends"),
            "dimensions": {k: v.get("status") for k, v in (result.get("dimensions") or {}).items()},
        },
        "assertions": assertions,
    }
    if extra:
        section["output"].update(extra)
    return section


def case6_regressions(work_root):
    """Seventh gate: one positive/negative pair per previously untested rule.

    1. font_fallback: first declared families are missing -> metrics and renderer
       fall back to the next family of the stack, the declared stack stays intact;
    2. tiny_font_overflow: a box too small even at the smallest ladder size fails
       with label_at_min_size and layout_overflow_requires_human, exit code 1;
    3. ten_power_six: 1x10^6 -> superscript tspan carrying the 6, never "^{";
    4. pm_sd: "5.2 ± 0.3", "mean ± SD", "n = 3" survive verbatim;
    5. unit_mixing: mg/mL, µM, °C, h case and micro sign are restored verbatim;
    6. pure_symbol_zh: a zh target made only of symbols/numeric/scientific
       abbreviations is allowed (symbolic_or_numeric_target);
    7. prose_english_zh_negative: a zh target written as ordinary English fails
       language_script with ordinary_latin_words_require_cjk and exit code 1.
    """
    sections = {}

    # 1. font fallback -------------------------------------------------------
    fallback_payload = vector_case(
        "g04-reg-font-fallback",
        "en",
        [{
            "label_id": "L1",
            "panel_id": "a",
            "box": [60, 180, 600, 110],
            "original": "Tumor cell 37 C",
            "target_en": "Tumour cell 37 °C",
            "defect_type": "font_fallback",
        }],
    )
    fallback_payload["typography"] = {
        "font_family_en": ["Missing Figure Grotesk", "Noto Sans CJK SC", "sans-serif"],
        "font_family_zh": ["Missing Han Sans", "Noto Sans CJK SC", "sans-serif"],
    }
    ctx = run_vector(work_root, "case6_font_fallback", fallback_payload)
    result, label_check, svg = ctx["result"], ctx["label_check"], ctx["svg"]
    metrics = (result.get("environment") or {}).get("metrics_backends") or {}
    en_stack = metrics.get("en") or {}
    zh_stack = metrics.get("zh") or {}
    checks = list(iter_checks(label_check))
    fallback_assertions = [
        make_assertion("fallback_command_rc_0", ctx["run"]["rc"] == 0, ctx["run"]["command"]),
        make_assertion("fallback_result_status_ok", result.get("status") == "ok", result.get("status_detail")),
        make_assertion("fallback_label_check_pass", label_check.get("status") == "pass"),
        make_assertion(
            "fallback_en_backend_freetype_fallback_font",
            str(en_stack.get("backend", "")).startswith("freetype:") and str(en_stack.get("path", "")).endswith("NotoSansCJK-Regular.ttc"),
            en_stack,
        ),
        make_assertion(
            "fallback_zh_backend_freetype_fallback_font",
            str(zh_stack.get("backend", "")).startswith("freetype:") and str(zh_stack.get("path", "")).endswith("NotoSansCJK-Regular.ttc"),
            zh_stack,
        ),
        make_assertion(
            "fallback_declared_stack_recorded_verbatim",
            en_stack.get("font_family") == fallback_payload["typography"]["font_family_en"]
            and zh_stack.get("font_family") == fallback_payload["typography"]["font_family_zh"],
            {"en": en_stack.get("font_family"), "zh": zh_stack.get("font_family")},
        ),
        make_assertion(
            "fallback_svg_keeps_declared_stack",
            "Missing Figure Grotesk" in svg and "Noto Sans CJK SC" in svg and "&apos;Missing Figure Grotesk&apos;" in svg,
        ),
        make_assertion(
            "fallback_font_family_check_pass",
            status_of(checks, lambda c: c.get("name") == "font_family") == "pass",
        ),
        make_assertion(
            "fallback_glyphs_pass",
            status_of(checks, lambda c: c.get("name") == "glyphs") == "pass",
        ),
    ]
    sections["font_fallback"] = _reg_section(
        "g04-reg-font-fallback", fallback_payload, ctx, fallback_assertions,
        {"metrics_backends": metrics},
    )

    # 2. tiny box overflow ---------------------------------------------------
    tiny_payload = vector_case(
        "g04-reg-tiny-overflow",
        "zh",
        [{
            "label_id": "L1",
            "panel_id": "a",
            "box": [60, 180, 30, 12],
            "original": "旧标签",
            "target_zh": "肿瘤细胞 37 °C",
            "defect_type": "tiny_box_overflow",
        }],
    )
    ctx = run_vector(work_root, "case6_tiny_overflow", tiny_payload)
    result, label_check = ctx["result"], ctx["label_check"]
    limits = result.get("limits") or []
    layout_checks = find_checks(label_check, lambda c: "inside_box" in str(c.get("name", "")) or c.get("name") == "layout/overflow_free")
    layout_report = read_json(ctx["out_dir"] / "layout_report.json") if (ctx["out_dir"] / "layout_report.json").is_file() else {}
    tiny_assertions = [
        make_assertion("tiny_overflow_rc_1", ctx["run"]["rc"] == 1, ctx["run"]["rc"]),
        make_assertion("tiny_overflow_result_fail", result.get("status") == "fail", result.get("status")),
        make_assertion(
            "tiny_overflow_min_size_limit",
            any(str(item).startswith("label_at_min_size:") for item in limits) and "layout_overflow_requires_human" in limits,
            limits,
        ),
        make_assertion(
            "tiny_overflow_layout_report_overflow",
            (layout_report.get("summary") or {}).get("n_overflow", 0) >= 1
            and (layout_report.get("summary") or {}).get("n_requires_human", 0) >= 1,
            layout_report.get("summary"),
        ),
        make_assertion(
            "tiny_overflow_checks_failed",
            bool(layout_checks) and all(str(c.get("status")).startswith("fail") for c in layout_checks),
            layout_checks,
        ),
        make_assertion("tiny_overflow_label_check_fail", label_check.get("status") == "fail", label_check.get("status")),
    ]
    sections["tiny_font_overflow"] = _reg_section(
        "g04-reg-tiny-overflow", tiny_payload, ctx, tiny_assertions,
        {"layout_summary": layout_report.get("summary"), "layout_checks": layout_checks},
    )

    # 3. 10^6 superscript ----------------------------------------------------
    pow_payload = vector_case(
        "g04-reg-ten-power-six",
        "en",
        [{
            "label_id": "L1",
            "panel_id": "a",
            "box": [60, 180, 600, 110],
            "original": "Cell count 1x106 cells/mL",
            "target_en": "Cell count 1×10^{6} cells/mL",
            "defect_type": "superscript",
        }],
    )
    ctx = run_vector(work_root, "case6_ten_power_six", pow_payload)
    result, label_check, svg = ctx["result"], ctx["label_check"], ctx["svg"]
    checks = list(iter_checks(label_check))
    pow_assertions = [
        make_assertion("ten_power_rc_0", ctx["run"]["rc"] == 0, ctx["run"]["command"]),
        make_assertion("ten_power_result_status_ok", result.get("status") == "ok", result.get("status_detail")),
        make_assertion("ten_power_label_check_pass", label_check.get("status") == "pass"),
        make_assertion("ten_power_svg_sup_tspan", '<tspan data-script="sup"' in svg and ">6</tspan>" in svg),
        make_assertion("ten_power_no_markup_literal", "^{" not in svg and "}" not in svg),
        make_assertion(
            "ten_power_fixed_symbols_in_svg",
            "×" in svg and "10" in svg and "cells/mL" in svg,
        ),
        make_assertion(
            "ten_power_text_checks_pass",
            status_of(checks, lambda c: c.get("name") in ("exact_text", "scripts", "numbers", "protected_tokens", "glyphs")) == "pass",
        ),
    ]
    sections["ten_power_six"] = _reg_section("g04-reg-ten-power-six", pow_payload, ctx, pow_assertions)

    # 4. ± SD ---------------------------------------------------------------
    sd_payload = vector_case(
        "g04-reg-pm-sd",
        "en",
        [{
            "label_id": "L1",
            "panel_id": "a",
            "box": [60, 180, 600, 110],
            "original": "Viability 5.2 +- 0.3 (mean +- SD, n = 3)",
            "target_en": "Viability 5.2 ± 0.3 (mean ± SD, n = 3)",
            "defect_type": "qualifier_symbol",
        }],
    )
    ctx = run_vector(work_root, "case6_pm_sd", sd_payload)
    result, label_check, svg = ctx["result"], ctx["label_check"], ctx["svg"]
    checks = list(iter_checks(label_check))
    protected_checks = find_checks(label_check, lambda c: c.get("name") == "protected_tokens")
    protected_expected = sorted({token for c in protected_checks for token in (c.get("expected") or [])})
    sd_assertions = [
        make_assertion("pm_sd_rc_0", ctx["run"]["rc"] == 0, ctx["run"]["command"]),
        make_assertion("pm_sd_result_status_ok", result.get("status") == "ok", result.get("status_detail")),
        make_assertion("pm_sd_label_check_pass", label_check.get("status") == "pass"),
        make_assertion(
            "pm_sd_protected_tokens",
            all(token in protected_expected for token in ("5.2 ± 0.3", "mean ± SD", "n = 3")),
            protected_expected,
        ),
        make_assertion(
            "pm_sd_svg_keeps_qualifiers",
            all(token in svg for token in ("5.2 ± 0.3", "mean ± SD", "n = 3")),
        ),
        make_assertion(
            "pm_sd_text_checks_pass",
            status_of(checks, lambda c: c.get("name") in ("exact_text", "scripts", "numbers", "protected_tokens", "glyphs")) == "pass",
        ),
    ]
    sections["pm_sd"] = _reg_section("g04-reg-pm-sd", sd_payload, ctx, sd_assertions,
                                     {"protected_expected": protected_expected})

    # 5. unit mixing ---------------------------------------------------------
    unit_payload = vector_case(
        "g04-reg-unit-mixing",
        "en",
        [{
            "label_id": "L1",
            "panel_id": "a",
            "box": [60, 180, 600, 110],
            "original": "Dose 5 mg/ml, 10 uM, 37 C, 24 hr, 2 mM",
            "target_en": "Dose 5 mg/mL, 10 µM, 37 °C, 24 h, 2 mM",
            "defect_type": "unit_case_micro_sign",
        }],
    )
    ctx = run_vector(work_root, "case6_unit_mixing", unit_payload)
    result, label_check, svg = ctx["result"], ctx["label_check"], ctx["svg"]
    checks = list(iter_checks(label_check))
    protected_checks = find_checks(label_check, lambda c: c.get("name") == "protected_tokens")
    protected_expected = sorted({token for c in protected_checks for token in (c.get("expected") or [])})
    unit_assertions = [
        make_assertion("unit_mix_rc_0", ctx["run"]["rc"] == 0, ctx["run"]["command"]),
        make_assertion("unit_mix_result_status_ok", result.get("status") == "ok", result.get("status_detail")),
        make_assertion("unit_mix_label_check_pass", label_check.get("status") == "pass"),
        make_assertion(
            "unit_mix_protected_tokens",
            all(token in protected_expected for token in ("5 mg", "10 µM", "37 °C", "24 h", "2 mM")),
            protected_expected,
        ),
        make_assertion(
            "unit_mix_svg_units_restored",
            all(token in svg for token in ("5 mg/mL", "10 µM", "37 °C", "24 h", "2 mM")),
        ),
        make_assertion(
            "unit_mix_wrong_units_absent",
            all(token not in svg for token in ("mg/ml", "uM", "37 C", "24 hr")),
        ),
        make_assertion(
            "unit_mix_text_checks_pass",
            status_of(checks, lambda c: c.get("name") in ("exact_text", "scripts", "numbers", "protected_tokens", "glyphs")) == "pass",
        ),
    ]
    sections["unit_mixing"] = _reg_section("g04-reg-unit-mixing", unit_payload, ctx, unit_assertions,
                                           {"protected_expected": protected_expected})

    # 6. pure symbol zh (allowed) -------------------------------------------
    symbol_payload = vector_case(
        "g04-reg-pure-symbol-zh",
        "zh",
        [{
            "label_id": "L1",
            "panel_id": "a",
            "box": [60, 180, 600, 110],
            "original": "old 10 6/mL 37 C +- 0.2 pH 7.4",
            "target_zh": "10^{6}/mL, 37 °C ± 0.2, pH 7.4",
            "defect_type": "symbolic_target",
        }],
    )
    ctx = run_vector(work_root, "case6_pure_symbol_zh", symbol_payload)
    result, label_check, svg = ctx["result"], ctx["label_check"], ctx["svg"]
    checks = list(iter_checks(label_check))
    script_checks = find_checks(label_check, lambda c: c.get("name") == "language_script")
    font_checks = find_checks(label_check, lambda c: c.get("name") == "font_family")
    script_rule = None
    for check in script_checks:
        actual = check.get("actual")
        if isinstance(actual, dict):
            script_rule = actual.get("rule")
    font_rule = None
    for check in font_checks:
        detail = check.get("detail")
        if isinstance(detail, dict):
            font_rule = detail.get("rule")
    symbol_assertions = [
        make_assertion("pure_symbol_zh_rc_0", ctx["run"]["rc"] == 0, ctx["run"]["command"]),
        make_assertion("pure_symbol_zh_result_ok", result.get("status") == "ok", result.get("status_detail")),
        make_assertion("pure_symbol_zh_label_check_pass", label_check.get("status") == "pass"),
        make_assertion(
            "pure_symbol_zh_language_script_rule",
            status_of(checks, lambda c: c.get("name") == "language_script") == "pass"
            and script_rule in ("symbolic_or_numeric_target", "symbolic_target_cjk_optional"),
            {"rule": script_rule, "checks": script_checks},
        ),
        make_assertion(
            "pure_symbol_zh_font_rule",
            font_rule == "symbolic_target_allows_shared_symbol_font_stack",
            {"rule": font_rule},
        ),
        make_assertion(
            "pure_symbol_zh_language_set_exact",
            status_of(checks, lambda c: c.get("name") in ("languages/label:L1", "languages/case")) == "pass",
        ),
    ]
    sections["pure_symbol_zh"] = _reg_section("g04-reg-pure-symbol-zh", symbol_payload, ctx, symbol_assertions,
                                              {"language_script_rule": script_rule, "font_rule": font_rule})

    # 7. prose English zh (negative) ----------------------------------------
    prose_payload = vector_case(
        "g04-reg-prose-english-zh",
        "zh",
        [{
            "label_id": "L1",
            "panel_id": "a",
            "box": [60, 180, 600, 110],
            "original": "Tumor cell 37 C",
            "target_zh": "Tumour cell 37 °C",
            "defect_type": "wrong_language",
        }],
    )
    ctx = run_vector(work_root, "case6_prose_english_zh", prose_payload)
    result, label_check = ctx["result"], ctx["label_check"]
    checks = list(iter_checks(label_check))
    script_checks = find_checks(label_check, lambda c: c.get("name") == "language_script")
    prose_rule = None
    for check in script_checks:
        actual = check.get("actual")
        if isinstance(actual, dict):
            prose_rule = actual.get("rule")
    prose_assertions = [
        make_assertion("prose_zh_rc_1", ctx["run"]["rc"] == 1, ctx["run"]["rc"]),
        make_assertion("prose_zh_result_fail", result.get("status") == "fail", result.get("status")),
        make_assertion("prose_zh_label_check_fail", label_check.get("status") == "fail", label_check.get("status")),
        make_assertion(
            "prose_zh_language_script_fails",
            status_of(checks, lambda c: c.get("name") == "language_script") == "fail"
            and prose_rule == "ordinary_latin_words_require_cjk",
            {"rule": prose_rule, "checks": script_checks},
        ),
        make_assertion(
            "prose_zh_failure_in_result",
            "language" in [str(item).split(":")[0] for item in (result.get("failures") or [])]
            or status_of(checks, lambda c: c.get("name") == "language_script") == "fail",
            result.get("failures"),
        ),
    ]
    sections["prose_english_zh_negative"] = _reg_section("g04-reg-prose-english-zh", prose_payload, ctx, prose_assertions,
                                                         {"language_script_rule": prose_rule})

    passed_all = all(
        assertion["status"] == "pass"
        for section in sections.values()
        for assertion in section["assertions"]
    )
    return {
        "case_id": "g04-reg-gate",
        "command": "in-process run_case.py x 7 fixtures",
        "rc": 0 if passed_all else 1,
        "stdout": "",
        "stderr": "",
        "groups": sections,
        "output": {name: section["output"] for name, section in sections.items()},
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description="Run G04 high-risk regression cases")
    parser.add_argument("--work", default=None, help="directory for generated inputs and outputs (kept on disk)")
    parser.add_argument("--report", default=None, help="write JSON report to this path")
    args = parser.parse_args(argv)

    if args.work:
        work_root = pathlib.Path(args.work).resolve()
        if work_root.exists():
            shutil.rmtree(work_root)
        work_root.mkdir(parents=True, exist_ok=True)
    else:
        work_root = pathlib.Path(tempfile.mkdtemp(prefix="g04_high_risk_"))
    sections = []
    failures = []
    for name, func in (
        ("case1_scientific", case1_scientific),
        ("case2_long_label", case2_long_label),
        ("case3_language_versions", case3_language_versions),
        ("case4_structure", case4_structure),
        ("case5_bitmap", case5_bitmap),
        ("case6_regressions", case6_regressions),
    ):
        try:
            section = func(work_root)
        except Exception as exc:  # noqa: BLE001 - report, never hide
            section = {"case_id": name, "error": "%s: %s" % (type(exc).__name__, exc), "assertions": [make_assertion("execution", False)]}
        sections.append({"name": name, **section})
        stack = []
        if isinstance(section, dict):
            stack.append(section)
            while stack:
                item = stack.pop()
                if isinstance(item, dict):
                    if "assertions" in item:
                        for assertion in item["assertions"]:
                            if assertion.get("status") != "pass":
                                failures.append({"section": name, "assertion": assertion})
                    stack.extend(item.values())
                elif isinstance(item, list):
                    stack.extend(item)
    passed = not failures
    report = {
        "suite": "G04 high-risk five-class + regression gate (v1.1.6)",
        "package": "figure-label-bilingual",
        "work_root": str(work_root),
        "summary": {
            "sections": len(sections),
            "assertions": sum(
                len([a for a in item.get("assertions", []) if isinstance(a, dict)])
                for item in []
            ),
            "status": "pass" if passed else "fail",
            "failures": failures,
        },
        "sections": sections,
    }
    # Count assertions recursively for the report summary.
    count = 0

    def count_assertions(value):
        nonlocal count
        if isinstance(value, dict):
            if isinstance(value.get("assertions"), list):
                count += len(value["assertions"])
            for child in value.values():
                count_assertions(child)
        elif isinstance(value, list):
            for child in value:
                count_assertions(child)

    count_assertions(sections)
    report["summary"]["assertions"] = count
    if args.report:
        report_path = pathlib.Path(args.report)
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                "suite": report["suite"],
                "work_root": report["work_root"],
                "summary": report["summary"],
                "sections": [
                    {"name": section.get("name"), "case_id": section.get("case_id"), "error": section.get("error")}
                    for section in sections
                ],
                "report": str(args.report) if args.report else None,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    if not args.work:
        shutil.rmtree(work_root, ignore_errors=True)
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())