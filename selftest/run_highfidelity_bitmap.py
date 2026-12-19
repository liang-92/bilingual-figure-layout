#!/usr/bin/env python3
"""In-package, reproducible high-fidelity bitmap probe for f263 (v1.1.7).

This script builds a *non-official* synthetic original.png (>= 1.1 MiB) that
mimics a noisy scanned figure: 1600x1200 RGB, gradient + per-pixel grain,
2x supersampled anti-aliased cells/panels/arrows, and six label boxes with old
text burned in.  It is NOT the organizer's original.png and every summary says
`official=false`.

Variants (default 3 repeats each):
  positive          - bilingual plan, default typography
  font_fallback     - declared stacks start with fonts that do not exist here
  neg_prose_zh      - a zh target written as ordinary English
  neg_missing_en    - bilingual plan missing one target_en
  neg_missing_glyph - target contains a code point no declared font covers

An independent numpy/Pillow implementation re-derives the pixel geometry:
masked outside max channel difference, outside changed pixels, 8x8 block SSIM,
per-box ink count / bands / bbox containment; its numbers are compared with the
package's labels_check.json / layout rows.

Everything (cases, outputs, logs, summary) is written outside the package; the
summary ends with a `log_index` of every run.  Requires Pillow + numpy and the
Noto CJK / DejaVu fonts (auto-detected).

Usage:
    python -B selftest/run_highfidelity_bitmap.py --out-root /tmp/g04_hf_probe [--repeats 3]

Exit codes: 0 all variants as expected, 1 a variant mismatched, 2 bad args,
3 numpy or a required font is missing.  This probe is a synthetic stand-in and
does not turn any official G04-R01..R04 original.png conclusion into verified.
"""
import argparse
import hashlib
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time

try:
    import numpy as np
except ImportError as exc:  # pragma: no cover - environment gate
    print(json.dumps({"status": "unavailable", "reason": "numpy_missing", "detail": str(exc)}))
    raise SystemExit(3)
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = pathlib.Path(__file__).resolve().parent
PACKAGE_ROOT = HERE.parent
NOTO_CANDIDATES = [
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc",
]
DEJAVU_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/TTF/DejaVuSans.ttf",
]


def _first_existing_paths(paths):
    for item in paths:
        if item and pathlib.Path(item).is_file():
            return item
    return None


def _fc_match(pattern):
    try:
        proc = subprocess.run(["fc-match", "-f", "%{file}", pattern], stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, text=True, timeout=10)
    except Exception:
        return None
    value = proc.stdout.strip()
    return value if value and pathlib.Path(value).is_file() else None


def resolve_fonts():
    noto = _first_existing_paths(NOTO_CANDIDATES)
    if not noto:
        noto = _first_existing_paths(sorted(str(p) for p in pathlib.Path("/usr/share/fonts").glob("**/NotoSansCJK*.ttc"))
                                     if pathlib.Path("/usr/share/fonts").is_dir() else [])
    if not noto:
        noto = _fc_match("Noto Sans CJK SC")
    dejavu = _first_existing_paths(DEJAVU_CANDIDATES)
    if not dejavu:
        dejavu = _fc_match("DejaVu Sans")
    return {"noto": noto, "dejavu": dejavu}
BG = "#F4F7FA"
FONT_PATHS = {"noto": None, "dejavu": None}
BOX_FILL = "#FBFCFD"
W, H = 1600, 1200

LABELS = [
    {"label_id": "L1", "box": [80, 90, 620, 120], "original": "Tumor cell 37 C",
     "target_zh": "肿瘤细胞 37 °C", "target_en": "Tumour cell 37 °C"},
    {"label_id": "L2", "box": [900, 90, 620, 120], "original": "Count 1x106 cells/ml",
     "target_zh": "计数 1×10^{6} 个/mL", "target_en": "Count 1×10^{6} cells/mL"},
    {"label_id": "L3", "box": [80, 430, 620, 120], "original": "Dose 5 mg/ml 37 C 24 hr",
     "target_zh": "剂量 5 mg/mL，37 °C，24 h", "target_en": "Dose 5 mg/mL, 37 °C, 24 h"},
    {"label_id": "L4", "box": [900, 430, 620, 120], "original": "Viability 5.2 +- 0.3",
     "target_zh": "存活率 5.2 ± 0.3（mean ± SD, n = 3）", "target_en": "Viability 5.2 ± 0.3 (mean ± SD, n = 3)"},
    {"label_id": "L5", "box": [80, 770, 620, 120], "original": "Control 0.5 mg/ml",
     "target_zh": "对照组 0.5 mg/mL", "target_en": "Control 0.5 mg/mL"},
    {"label_id": "L6", "box": [900, 770, 620, 120], "original": "Incubation 48 hr pH 7.4",
     "target_zh": "孵育 48 h，pH 7.4", "target_en": "Incubation 48 h, pH 7.4"},
]
PROTECT_RECTS = [[80, 300, 1440, 90], [80, 640, 1440, 90], [80, 980, 1440, 180]]


def sha_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sha_tree(base):
    base = pathlib.Path(base)
    out = {}
    if base.exists():
        for p in sorted(base.rglob("*")):
            if p.is_file() and not p.is_symlink():
                out[p.relative_to(base).as_posix()] = {"bytes": p.stat().st_size, "sha256": sha_file(p)}
    return out


def build_original(path):
    """1600x1200 RGB non-official synthetic figure with anti-aliased graphics."""
    rng = np.random.default_rng(20261219)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    gradient = np.stack([
        196 + 18 * np.sin(xx / 180.0) + 9 * np.cos(yy / 240.0),
        202 + 14 * np.sin((xx + yy) / 260.0),
        210 + 12 * np.cos(yy / 160.0),
    ], axis=-1)
    # per-pixel film grain: deliberately noisy so the PNG is realistically large
    grain = rng.normal(0.0, 21.0, size=(H, W, 3))
    base = np.clip(gradient + grain, 0, 255).astype(np.uint8)
    image = Image.fromarray(base, "RGB").convert("RGBA")
    # anti-aliased graphics are drawn at 2x and downsampled with LANCZOS
    scale = 2
    overlay = Image.new("RGBA", (W * scale, H * scale), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    panel_boxes = [(60 * scale, 70 * scale, 1540 * scale, 1120 * scale, "#FFFFFF"),
                   (60 * scale, 300 * scale, 1540 * scale, 390 * scale, "#EDF3F9"),
                   (60 * scale, 640 * scale, 1540 * scale, 730 * scale, "#EDF3F9"),
                   (60 * scale, 980 * scale, 1540 * scale, 1120 * scale, "#EDF3F9")]
    for x0, y0, x1, y1, fill in panel_boxes[:1]:
        draw.rounded_rectangle([x0, y0, x1, y1], radius=24 * scale, fill=fill, outline="#B9C7D6", width=2 * scale)
    for x0, y0, x1, y1, fill in panel_boxes[1:]:
        draw.rectangle([x0, y0, x1, y1], fill=fill, outline="#C7D4E1", width=scale)
    # cells: anti-aliased filled circles with nucleus + membrane
    cell_rng = np.random.default_rng(7)
    for row_band in (300, 640, 980):
        for _ in range(26):
            cx = 120 + cell_rng.uniform(0, 1360)
            cy = row_band + cell_rng.uniform(22, 118)
            radius = cell_rng.uniform(11, 25)
            fill = cell_rng.choice(["#7FB3D5", "#E8A87C", "#9AD0C2", "#C39BD3"])
            sx, sy, sr = cx * scale, cy * scale, radius * scale
            draw.ellipse([sx - sr, sy - sr, sx + sr, sy + sr], fill=fill, outline="#2C3E50", width=scale)
            draw.ellipse([sx - sr * 0.35, sy - sr * 0.35, sx + sr * 0.35, sy + sr * 0.35], fill="#34495E")
        for _ in range(5):
            ax = 200 + cell_rng.uniform(0, 1200)
            ay = row_band + cell_rng.uniform(30, 70)
            draw.line([ax * scale, ay * scale, (ax + 90) * scale, ay * scale], fill="#1F5C8B", width=2 * scale)
            draw.polygon([(ax + 90) * scale, ay * scale, (ax + 78) * scale, (ay - 7) * scale,
                          (ax + 78) * scale, (ay + 7) * scale], fill="#1F5C8B")
    overlay = overlay.resize((W, H), Image.Resampling.LANCZOS)
    image = Image.alpha_composite(image, overlay)
    # label boxes: uniform patch (so erasing to background is a solid patch) + old text
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype(FONT_PATHS["noto"], 30)
    for item in LABELS:
        x, y, w, h = item["box"]
        draw.rectangle([x, y, x + w, y + h], fill=BOX_FILL)
        draw.text((x + 14, y + 30), item["original"], fill="#2B2B2B", font=font)
    image = image.convert("RGB")
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path, format="PNG", optimize=False)
    return path


def make_case(case_dir, original_path, case_id, labels, typography=None, background=BOX_FILL):
    case_dir = pathlib.Path(case_dir)
    case_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(original_path, case_dir / "original.png")
    case = {
        "case_id": case_id,
        "task": "bitmap_label_fix",
        "input_files": [{"path": "original.png", "role": "source_figure"}],
        "output_contract": {
            "figure": {"type": "path", "required": True, "value": "figure.png"},
            "labels_check": {"type": "path", "required": True, "value": "labels_check.json"},
        },
    }
    (case_dir / "case.json").write_text(json.dumps(case, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (case_dir / "task.md").write_text(
        "非官方合成测试图（synthetic, not official）：1600x1200 RGB，含渐变+噪声背景、抗锯齿细胞图形与 6 个旧文字框。\n"
        "在 labels_plan.json 中给出每个框的 label_id / box / original / target_zh / target_en。\n",
        encoding="utf-8",
    )
    plan = {"case_id": case_id, "language_version": "bilingual", "background": background,
            "protect_rects": PROTECT_RECTS, "labels": labels}
    if typography:
        plan["typography"] = typography
    (case_dir / "labels_plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return case_dir


def independent_check(original_path, figure_path, labels_check, layout_params):
    """Recompute the masked pixel geometry with numpy, independent of bitmap_check."""
    a = np.asarray(Image.open(original_path).convert("RGB"), dtype=np.int16)
    b = np.asarray(Image.open(figure_path).convert("RGB"), dtype=np.int16)
    h, w, _ = a.shape
    layout_by_label = {e["label_id"]: e for e in layout_params.get("labels", [])}
    mask = np.zeros((h, w), dtype=bool)
    pads = {}
    for item in labels_check.get("labels", []):
        lid = item["label_id"]
        box = item["box"]
        info = layout_by_label.get(lid, {})
        size = info.get("font_size_px") or item.get("font_size_px") or box[3] * 0.45
        pad = max(8, int(round(0.20 * float(size))))
        pads[lid] = {"font_size_px": size, "pad_px": pad, "box": box}
        x0 = max(0, int(box[0]) - pad)
        y0 = max(0, int(box[1]) - pad)
        x1 = min(w, int(box[0] + box[2]) + pad)
        y1 = min(h, int(box[1] + box[3]) + pad)
        mask[y0:y1, x0:x1] = True
    delta = np.abs(a - b).max(axis=2)
    outside = ~mask
    max_abs_outside = int(delta[outside].max()) if outside.any() else 0
    changed_outside = int((delta[outside] > 0).sum())
    outside_pixels = int(outside.sum())
    # 8x8 block SSIM over blocks that do not touch the mask (same formula as the spec)
    lum_a = 0.299 * a[..., 0] + 0.587 * a[..., 1] + 0.114 * a[..., 2]
    lum_b = 0.299 * b[..., 0] + 0.587 * b[..., 1] + 0.114 * b[..., 2]
    c1 = (0.01 * 255) ** 2
    c2 = (0.03 * 255) ** 2
    block = 8
    ssim_total = 0.0
    blocks = 0
    for by in range(0, h - block + 1, block):
        for bx in range(0, w - block + 1, block):
            if mask[by:by + block, bx:bx + block].any():
                continue
            pa = lum_a[by:by + block, bx:bx + block]
            pb = lum_b[by:by + block, bx:bx + block]
            ma, mb = pa.mean(), pb.mean()
            va, vb = pa.var(), pb.var()
            cov = ((pa - ma) * (pb - mb)).mean()
            num = (2 * ma * mb + c1) * (2 * cov + c2)
            den = (ma * ma + mb * mb + c1) * (va + vb + c2)
            ssim_total += num / den if den else 1.0
            blocks += 1
    ssim = round(ssim_total / blocks, 6) if blocks else None
    # per-box ink geometry
    grey_out = np.asarray(Image.open(figure_path).convert("L"), dtype=np.int16)
    grey_in = np.asarray(Image.open(original_path).convert("L"), dtype=np.int16)
    box_rows = []
    for item in labels_check.get("labels", []):
        lid = item["label_id"]
        x, y, bw, bh = (int(round(v)) for v in item["box"])
        crop = grey_out[y:y + bh, x:x + bw]
        ink = crop < 200
        rows_active = ink.any(axis=1)
        bands = 0
        prev = False
        for flag in rows_active:
            if flag and not prev:
                bands += 1
            prev = bool(flag)
        ys, xs = np.nonzero(ink)
        bbox = None
        if len(xs):
            bbox = [int(xs.min()), int(ys.min()), int(xs.max() - xs.min() + 1), int(ys.max() - ys.min() + 1)]
        inside = bool(bbox and bbox[0] >= 0 and bbox[1] >= 0 and bbox[0] + bbox[2] <= bw and bbox[1] + bbox[3] <= bh)
        changed_in_box = int((delta[y:y + bh, x:x + bw] > 0).sum())
        box_rows.append({
            "label_id": lid, "box": [x, y, bw, bh], "ink_pixels": int(ink.sum()), "bands": bands,
            "bbox": bbox, "ink_inside_box": inside, "changed_pixels_in_box": changed_in_box,
            "old_ink_pixels": int((grey_in[y:y + bh, x:x + bw] < 200).sum()),
        })
    return {
        "canvas": [w, h],
        "pads": pads,
        "mask_coverage": round(float(mask.mean()) * 100, 3),
        "outside_pixels": outside_pixels,
        "outside_changed_pixels": changed_outside,
        "max_abs_diff_outside": max_abs_outside,
        "ssim": ssim,
        "ssim_blocks": blocks,
        "changed_inside_mask_pixels": int(((delta > 0) & mask).sum()),
        "changed_outside_mask_pixels_total": int((delta > 0).sum()) - int(((delta > 0) & mask).sum()),
        "boxes": box_rows,
    }


def run_repeat(package, case_dir, run_dir, repeat):
    run_dir = pathlib.Path(run_dir)
    if run_dir.exists():
        shutil.rmtree(run_dir)
    out_dir = run_dir / "output"
    cmd = ["python3", "-B", str(package / "run_case.py"), "--case", str(case_dir / "case.json"), "--out", str(out_dir)]
    t0 = time.time()
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=300,
                          env={**__import__("os").environ, "PYTHONDONTWRITEBYTECODE": "1"})
    seconds = round(time.time() - t0, 3)
    (run_dir / "stdout.log").write_text(proc.stdout, encoding="utf-8")
    (run_dir / "stderr.log").write_text(proc.stderr, encoding="utf-8")
    result_path = out_dir / "result.json"
    result = json.loads(result_path.read_text(encoding="utf-8")) if result_path.exists() else {}
    labels_check = json.loads((out_dir / "labels_check.json").read_text(encoding="utf-8")) if (out_dir / "labels_check.json").exists() else {}
    layout_params = json.loads((out_dir / "layout_params.json").read_text(encoding="utf-8")) if (out_dir / "layout_params.json").exists() else {}
    return {
        "repeat": repeat, "cmd": cmd, "rc": proc.returncode, "seconds": seconds,
        "stdout_sha256": sha_file(run_dir / "stdout.log"), "stderr_sha256": sha_file(run_dir / "stderr.log"),
        "result": result, "labels_check": labels_check, "layout_params": layout_params,
        "output_manifest": sha_tree(out_dir),
        "output_dir": str(out_dir),
    }


def summarize_variant(package, original_path, case_dir, out_dir, repeats=3, do_independent=True):
    runs = []
    for repeat in range(1, repeats + 1):
        run_dir = out_dir / ("run_%d" % repeat)
        r = run_repeat(package, case_dir, run_dir, repeat)
        result = r["result"]
        labels_check = r["labels_check"]
        nt = labels_check.get("non_target") or {}
        tm = labels_check.get("text_match") or {}
        glyphs = labels_check.get("glyphs") or []
        language = labels_check.get("language") or []
        layout_rows = labels_check.get("layout") or []
        dims = result.get("dimensions") or {}
        metrics = (result.get("environment") or {}).get("metrics_backends") or {}
        entry = {
            "repeat": repeat, "rc": r["rc"], "seconds": r["seconds"], "cmd": r["cmd"],
            "stdout_sha256": r["stdout_sha256"], "stderr_sha256": r["stderr_sha256"],
            "output_manifest": r["output_manifest"],
            "status": result.get("status"), "status_detail": result.get("status_detail"),
            "failures": result.get("failures"), "limits": result.get("limits"),
            "input_kind": result.get("input_kind"), "render_path": result.get("render_path"),
            "changed_from_input": result.get("changed_from_input"),
            "input_sha256": result.get("input_sha256"), "figure_sha256": result.get("figure_sha256"),
            "dimensions": {k: {"status": v.get("status"), "confidence": v.get("confidence"),
                               "checks_total": v.get("checks_total"), "checks_failed": v.get("checks_failed")}
                           for k, v in dims.items()},
            "labels_check_status": labels_check.get("status"),
            "labels_check_reason": labels_check.get("reason"),
            "non_target": {k: nt.get(k) for k in ("status", "max_abs_diff", "ssim", "ssim_blocks", "outside_pixels",
                                                   "outside_changed_pixels", "mask_padding_px", "mask_padding_rule",
                                                   "mask_coverage", "thresholds") if k in nt},
            "text_match": {
                "status": tm.get("status"),
                "method": tm.get("method"),
                "labels": [{k: row.get(k) for k in ("label_id", "language", "lines", "ncc", "font", "font_fallback",
                                                     "font_size_px", "status", "missing_chars") if k in row}
                           for row in (tm.get("labels") or [])],
            },
            "glyph_rows": [{k: row.get(k) for k in ("label_id", "language", "status", "fonts_checked", "missing", "reason")
                            if k in row} for row in glyphs],
            "language_rows": [{k: row.get(k) for k in ("label_id", "language", "status", "rule", "cjk", "latin", "target", "reason")
                               if k in row} for row in language],
            "layout_rows": [{k: row.get(k) for k in ("label_id", "status", "ink", "bands", "expected_lines", "font_size_px",
                                                       "strategy", "box_inside_canvas", "box") if k in row}
                            for row in layout_rows],
            "metrics_backends": metrics,
        }
        if do_independent and (pathlib.Path(r["output_dir"]) / "figure.png").exists():
            ind = independent_check(original_path, pathlib.Path(r["output_dir"]) / "figure.png",
                                    labels_check, r["layout_params"])
            entry["independent_pixel_check"] = ind
            entry["independent_matches_package"] = {
                "max_abs_diff": ind["max_abs_diff_outside"] == nt.get("max_abs_diff"),
                "outside_changed_pixels": ind["outside_changed_pixels"] == nt.get("outside_changed_pixels"),
                "outside_pixels": ind["outside_pixels"] == nt.get("outside_pixels"),
                "ssim": ind["ssim"] == nt.get("ssim"),
                "ssim_blocks": ind["ssim_blocks"] == nt.get("ssim_blocks"),
                "ink_and_bands": bool(all(
                    any(row["label_id"] == box["label_id"] and row.get("ink") == box["ink_pixels"]
                        and row.get("bands") == box["bands"] for row in layout_rows)
                    for box in ind["boxes"]
                )),
            }
        runs.append(entry)
    return runs


def main():
    ap = argparse.ArgumentParser(description="Non-official high-fidelity synthetic bitmap probe (official=false).")
    ap.add_argument("--package", default=str(PACKAGE_ROOT))
    ap.add_argument("--out-root", default=str(pathlib.Path(tempfile.gettempdir()) / "figure-label-bilingual_highfidelity"))
    ap.add_argument("--repeats", type=int, default=3)
    args = ap.parse_args()
    package = pathlib.Path(args.package).resolve()
    out_root = pathlib.Path(args.out_root).resolve()
    try:
        out_root.relative_to(package)
        inside = True
    except ValueError:
        inside = False
    if inside:
        print(json.dumps({"status": "error", "reason": "out_root_inside_package", "out_root": str(out_root)}))
        return 2
    fonts = resolve_fonts()
    missing = [name for name, path in fonts.items() if not path]
    if missing:
        print(json.dumps({"status": "unavailable", "reason": "required_font_missing", "missing": missing}))
        return 3
    FONT_PATHS.update(fonts)
    if out_root.exists():
        shutil.rmtree(out_root)
    out_root.mkdir(parents=True)
    original = out_root / "synthetic_original.png"
    build_original(original)
    size_bytes = original.stat().st_size
    assert size_bytes >= 1.1 * 1024 * 1024, "original.png too small: %d" % size_bytes

    summary = {
        "official": False,
        "probe_kind": "non_official_synthetic_highfidelity",
        "fonts": dict(fonts),
        "note": "Non-official synthetic replacement original.png built by this in-package script; not the organizer's original.png.",
        "original": {"path": str(original), "bytes": size_bytes, "sha256": sha_file(original),
                     "size_px": [W, H], "mode": "RGB",
                     "traits": ["gradient + per-pixel gaussian grain", "2x supersampled anti-aliased cells",
                                "panels, arrows, six burned-in old label boxes"]},
        "variants": {},
    }

    # ---- positive: default typography
    case_dir = make_case(out_root / "cases" / "positive", original, "f2630-hf-bitmap-bilingual-synthetic", LABELS)
    runs = summarize_variant(package, original, case_dir, out_root / "positive" / "runs", args.repeats)
    positives = []
    for run in runs:
        positives.append({
            "repeat": run["repeat"], "rc": run["rc"], "status": run["status"], "failures": run["failures"],
            "input_kind": run["input_kind"], "confidence": {k: v["confidence"] for k, v in run["dimensions"].items()},
            "non_target": run["non_target"], "independent": run.get("independent_pixel_check"),
            "independent_matches_package": run.get("independent_matches_package"),
        })
    summary["variants"]["positive"] = {
        "case_dir": str(case_dir), "runs": runs,
        "all_ok": all(r["rc"] == 0 and r["status"] == "ok" and r["labels_check_status"] == "coarse_pass" for r in runs),
        "repeat_deterministic_figure_sha": len({r["figure_sha256"] for r in runs}) == 1,
        "summary": positives,
    }

    # ---- font fallback stack variant
    fb_labels = [dict(item) for item in LABELS]
    fb_typo = {"font_family_zh": ["Missing Han Sans", "Noto Sans CJK SC", "Source Han Sans SC", "sans-serif"],
               "font_family_en": ["Missing Figure Grotesk", "Noto Sans CJK SC", "Helvetica", "sans-serif"]}
    case_fb = make_case(out_root / "cases" / "font_fallback", original, "f2630-hf-bitmap-font-fallback", fb_labels,
                        typography=fb_typo)
    runs_fb = summarize_variant(package, original, case_fb, out_root / "font_fallback" / "runs", args.repeats)
    summary["variants"]["font_fallback"] = {
        "case_dir": str(case_fb), "runs": runs_fb,
        "all_ok": all(r["rc"] == 0 and r["status"] == "ok" for r in runs_fb),
        "fonts_observed": sorted({row.get("font") for r in runs_fb for row in r["text_match"]["labels"] if row.get("font")}),
        "font_fallbacks_observed": sorted({row.get("font_fallback") for r in runs_fb for row in r["text_match"]["labels"]
                                            if row.get("font_fallback")}),
    }

    # ---- negatives
    neg_prose = [dict(item) for item in LABELS]
    neg_prose[0] = {**neg_prose[0], "target_zh": "Tumour cell 37 °C"}
    case_prose = make_case(out_root / "cases" / "neg_prose_zh", original, "f2630-hf-bitmap-neg-prose-zh", neg_prose)
    runs_prose = summarize_variant(package, original, case_prose, out_root / "neg_prose_zh" / "runs", args.repeats)
    summary["variants"]["neg_prose_zh"] = {
        "case_dir": str(case_prose), "runs": runs_prose,
        "all_expected_fail": all(r["rc"] != 0 and r["status"] == "fail"
                                 and r["dimensions"]["language_version"]["status"] == "coarse_fail"
                                 and any(row.get("rule") == "ordinary_latin_words_require_cjk" and row.get("status") == "fail"
                                         for row in r["language_rows"]) for r in runs_prose),
    }

    neg_missing = [dict(item) for item in LABELS]
    neg_missing[1] = {k: v for k, v in neg_missing[1].items() if k != "target_en"}
    case_missing = make_case(out_root / "cases" / "neg_missing_en", original, "f2630-hf-bitmap-neg-missing-en", neg_missing)
    runs_missing = summarize_variant(package, original, case_missing, out_root / "neg_missing_en" / "runs", args.repeats)
    summary["variants"]["neg_missing_en"] = {
        "case_dir": str(case_missing), "runs": runs_missing,
        "all_expected_fail": all(r["rc"] != 0 and r["status"] == "fail"
                                 and (r["labels_check_status"] == "coarse_fail"
                                      or "target_missing_for_required_language" in json.dumps(r["glyph_rows"] + r["language_rows"]))
                                 for r in runs_missing),
    }

    neg_glyph = [dict(item) for item in LABELS]
    neg_glyph[2] = {**neg_glyph[2], "target_zh": "剂量 5 mg/mL，🧬 37 °C"}
    case_glyph = make_case(out_root / "cases" / "neg_missing_glyph", original, "f2630-hf-bitmap-neg-missing-glyph", neg_glyph)
    runs_glyph = summarize_variant(package, original, case_glyph, out_root / "neg_missing_glyph" / "runs", args.repeats)
    summary["variants"]["neg_missing_glyph"] = {
        "case_dir": str(case_glyph), "runs": runs_glyph,
        "all_expected_fail": all(r["rc"] != 0 and r["status"] == "fail"
                                 and r["dimensions"]["text_accuracy"]["status"] == "coarse_fail"
                                 and any(row.get("status") == "fail" and row.get("missing") for row in r["glyph_rows"])
                                 for r in runs_glyph),
    }

    log_index = {"root": str(out_root), "summary": "highfidelity_bitmap_summary.json",
                 "original": "synthetic_original.png", "cases": {}, "runs": []}
    for variant_name, payload in summary["variants"].items():
        log_index["cases"][variant_name] = "cases/%s/case.json" % variant_name
        for entry in payload["runs"]:
            log_index["runs"].append({
                "variant": variant_name, "repeat": entry["repeat"], "rc": entry["rc"], "status": entry["status"],
                "stdout": "%s/runs/run_%d/stdout.log" % (variant_name, entry["repeat"]),
                "stderr": "%s/runs/run_%d/stderr.log" % (variant_name, entry["repeat"]),
                "output_dir": "%s/runs/run_%d/output" % (variant_name, entry["repeat"]),
                "figure_sha256": entry.get("figure_sha256"),
            })
    summary["log_index"] = log_index

    def _json_default(o):
        return o.item() if hasattr(o, "item") else str(o)

    (out_root / "highfidelity_bitmap_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2, default=_json_default), encoding="utf-8")
    brief = {name: {"all_ok" if "all_ok" in v else "all_expected_fail": v.get("all_ok", v.get("all_expected_fail")),
                    "statuses": [r["status"] for r in v["runs"]], "rcs": [r["rc"] for r in v["runs"]]}
             for name, v in summary["variants"].items()}
    print(json.dumps({"original": summary["original"], "variants": brief}, ensure_ascii=False, indent=2))
    ok = all(v.get("all_ok", v.get("all_expected_fail")) for v in summary["variants"].values())
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())