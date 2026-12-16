---
name: figure-label-bilingual
description: 按给定的正确文字或中英对照表修正科研图标签，完成单语或双语排版，逐字符校验错字、上下标、单位与有效位，并在不改动任何非目标图形与箭头关系的前提下重建文本层。适用于图内文字改错、中文替换、中英双语对照排版与换行避让。
---

# figure-label-bilingual

改字要同时过两关：字符级对得上，图形级没被动过。`label_check.json` 逐字符比对（含上下标 runs、单位大小写、空格），`invariants.json` 用形状摘要证明非目标元素没换。

## 适用与不适用

适用：给定正确文字表的错字/漏符号/单位大小写/上下标丢失；英文标签改中文；按给定中英对照表做双语两行排版。

不适用：没有正确文字表、需自行翻译或撰写科学表述；增删节点、改箭头关系、重排结构；多图系列统一（用 figure-series-style）。

## 输入

必需 `/input/case.json` 与 `/input/task.md`。

- `language_version`：`zh` / `en` / `bilingual`。
- `labels[]`：`label_id`、`panel_id`、`box:[x,y,w,h]`、`original`、`target_zh`、`target_en`、`defect_type`。
- `base_figure.shapes[]` 与 `protect_rects[]`：非目标图形原样保留，文本不得压保护区域。
- `typography`：字体族、字号阶梯 pt、行高比、最大行数、最小字号、双语顺序。
- `output_contract`：字段或 path 描述符。

上下标用 `^{...}` / `_{...}` 标注，例如 `10^{6} cells/mL`、`F_{1}`。

平台 G04-R01～R04 是 `organizer-local-v1` 位图结构：`input_files[].path` 为 `original.png`，`output_contract` 要求 `figure.png` 与 `labels_check.json`，没有 `labels[]`、`language_version`、`canvas`。这是 manifest 推断，未下载原图目视确认。执行时先 `run_case.py` 复制原图保契约（`status=partial`），再用运行时图像编辑工具改目标区域，改图放 `/app/work/figure.png` 后用 `--figure` 封存；字节相同仍写 `partial` 并记 `provided_figure_is_byte_identical_to_input`。细节见 README/SUBMISSION。

## 步骤

1. 读 case 与 task。`bilingual` 缺任一 `target_*`、box 非正、`label_id` 重复，一律 `spec_error`，不猜、不机翻。
2. 建差异表：`python render_labels.py --case case.json --out /app/output`，先写 `label_diff.json`（原值、目标、位置、语言、差异类型、必须保留的限定语与数字）。
3. 解排版：`layout_params.json` 记字号（pt/px）、换行点、行距、双语顺序与块间距、避让方向、文本外接框。双语按较长一侧定字号，另一侧同字号垂直居中。`layout_report.json` 从同一份解算结果记实测宽高、字号、行数、行距比、overlap、overflow 与 `fit -> wrap -> shrink -> overflow` 四级轨迹。
4. 重建文本层：base 原样复制，文本层为 `<text>` + `<tspan y=... data-script="sup|sub">`，输出 SVG/PNG。SVG 的 x/y/font-size/行距直接取自排版函数返回的 primitive；写完读回 SVG 与 `layout_report.text_primitives` 逐项比对，坐标或字号不等即失败。上标用显式 `y`，不用 `baseline-shift`。位图输入擦除旧文字区后合成新文字，记 limit，不出 SVG。
5. 逐字符校验：`python label_check.py --case case.json --out /app/output`，输出 `label_check.json`：精确文本、上下标 runs、数字、受保护限定语、实际字体字号、框内/压图形/压其他标签，以及 `languages/label:<id>` 与 `languages/case` 的精确语言集（`en` 案例出现中文行即失败）。`label_audit.json` 另记每条标签原文字、目标文字、依据 case 字段或 `translation_table` 键、动作、逐字符结果，带 `schema_version` 与 UTC 时间。
6. 缺字：FreeType charmap 逐 code point 查字体栈；中文、日文假名、希腊字母、上下标数字、特殊符号任一码位无字形，`glyphs` 失败并列出字符与 `U+XXXX`。
7. 结构：同一报告比对 `shape_digest`、`shape_count`、`arrow_count`、画布、语言版本。
8. 独立栅格回读：`python raster_check.py --case case.json --out /app/output`，后端按 `resvg -> rsvg-convert -> resvg-py -> cairosvg` 探测，不调 Edge、不依赖本机字体；按语言块裁剪，与 Pillow 参考画布比墨迹、宽度、面积、上标抬升。
9. 写 `result.json` 并跑 `contract_guard.py`。顶层只用 `ok`/`partial`/`fail`：交付完整 `ok`、缺件 `partial`、硬失败 `fail`；位图四维写 `coarse_pass/coarse_fail`，细节写 `status_detail` 与 `confidence`。

位图 `labels_check.json` 的 `text_match`：同一字体栈渲染目标串，与输出目标框做 NCC（整串 ≥0.85，逐字格 ≥0.55，上标单独建格）。非目标区用 `max(8, 0.20*font_size_px)` 外扩掩膜后逐像素比对；这是粗检，不冒充 OCR。

## 输出

- `label_diff.json`、`layout_params.json`、`label_check.json`、`invariants.json`。
- `label_audit.json`、`layout_report.json`：两份中间证据，均带 `schema_version` 与 UTC 时间。
- `figures/<case_id>.svg` + `.png`；位图输入只有 PNG。
- 平台契约另写 `figure.png` 与 `labels_check.json`。
- `result.json`：`case_id`、`labels`、五维 `dimensions`、`limits`、`failures`。

## 失败与降级

- 缺译文/对照：`spec_error`，绝不自行翻译；缺项标“待确认”。
- 长标签：严格 `fit -> wrap -> shrink -> overflow`。先单行原字号，再换行，再按阶梯降字号，最后才允许第三行；仍超限写 `label_overflow:<label_id>`、`requires_human=true` 交人工。任何一级不得删字、删单位、删 `(n=30)`、`±SD` 等限定语。
- 语言判定：只按“存在汉字且存在不少于两个字母的拉丁词”判双语；`mL`、`SD`、`pH` 等单位/缩写不算英文词，不用汉字占比阈值。该判据用于判断整段是否双语；已声明 `zh`/`en` 行里的 `CD8`、`MMP9` 等科学标记只记 `profile_match=false`，不据此把正确行判错，逐字符结果与 `label_check` 的严格语言集仍是最终依据。
- 双语长度差异：两侧同字号，按较长一侧定档，另一侧垂直居中（`layout_params.block_tops` 可核）。
- 图形被整体重画：base 是复制不是重绘；`shape_digest` 不等即失败并停止交付。
- 字体不支持中文：按 `font_family_zh` 回退链逐级降级，报告实际字体；无中文字体写 `cjk_font_missing`，仍按声明回退链输出。
- 位图输入：矩形擦除旧文字是近似，写 `bitmap_base_vector_export_unavailable` 与 `bitmap_text_erasure_is_rect_patch`，不声称无损；结构用掩膜外最大通道差（3/255）与 8×8 分块 SSIM（0.995）；语言用目标文本 script 粗检，排版用目标框墨迹与行带数粗检。
- 位图没有 `labels[]`：先写 `status=partial`；人工改完用 `--figure` 封存，交付完整且无硬失败写 `ok`，粗检写 `confidence=coarse`，不冒充完成。

## 自查

1. `python selftest/run_selftest.py`：4 案例 × 3 轮 + 3 个负例（缺译文、零宽框、中文位放英文），并逐案核对 `label_audit.json`、`layout_report.json`、SVG 坐标回读与四级轨迹，必须 `deterministic=true`、`status=pass`。
2. `python baseline_compare.py --case ...`：naive 对照（逐词直译丢限定语 + 固定 10pt 不换行），文字、数字符号、排版、结构、语言五项指标各有差值或写明无差原因；报告默认写到包外，不再生成包内 `reports/gain_report.json`。
3. `python compliance_check.py --package .`：文件数、体积、二进制、符号链接、凭证、frontmatter 八项全过。
4. 人工只看 PNG 预览有没有肉眼可见压字；其余以 `label_check.json` 的 expected/actual 为准。