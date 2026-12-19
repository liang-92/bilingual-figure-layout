# USAGE

仅依赖 Python 3.9+ 标准库；PNG 预览额外尝试 Pillow，缺失则自动降级。

## render_labels.py

```
python render_labels.py --case CASE --out OUT [--no-png] [--base-image BASE.png]
```

| 参数 | 说明 |
| --- | --- |
| `--case` | case.json；`language_version` 缺译文、box 非正、label_id 重复时退出码 2 |
| `--out` | 写 `label_diff.json`、`layout_params.json`、`invariants.json`、`typography.json`、`manifest.json`、`figures/` |
| `--no-png` | 只出 SVG |
| `--base-image` | 位图底图模式：矩形清区后合成文字，只出 PNG，写两条 limits |

返回：`{status, case_id, language_version, labels, targets, overlaps, limits}`。

## label_check.py

```
python label_check.py --case CASE --out OUT [--report PATH]
```

期望文字以 **case 文件为唯一真源**重新计算，输出目录里的 `label_diff.json` 只作为一致性证据
（`artefacts/label_diff_matches_case`），避免"自己生成的表验证自己"。返回 `{status, summary, report}`；
退出码 0 通过、1 失败、2 缺产物。

## run_case.py

```
python run_case.py --case CASE --out OUT [--no-png] [--base-image BASE.png] [--figure FIGURE.png] [--plan labels_plan.json]
```

五维 `dimensions`：`text_accuracy` / `language_version` / `layout_readability` / `structure_preserved` /
`delivery_compliance`。写完 `result.json` 立刻跑契约校验；退出码 0 全过（`ok`）、1 结果或任一分维为 `fail`/`coarse_fail`、5 契约不合法。
organizer-local 位图案例有 `labels_plan.json` 且没有 `--figure` 时自动按 plan 清框合成文字层（`render_path=labels_plan_pillow`）；
`--figure` 用于封存外部编辑图；`--plan` 可显式指定 plan 路径。

## contract_guard.py

```
python contract_guard.py --case CASE --result RESULT [--json]
python contract_guard.py --emit-contract
```

契约优先取 `case.json.output_contract.required_fields`，缺失时用包内默认五键契约（`case_id`、`labels`、
`dimensions`、`limits` + 五个维度子键）。支持嵌套对象与列表元素类型。对 organizer-local 的 path 描述符
（如 `figure`、`labels_check`），同时检查 `result.<key>` 顶层字段等于描述符值、`result.artefacts.<key>` 存在且输出文件存在。

## compliance_check.py

```
python compliance_check.py --package . [--report reports/compliance_report.json]
```

文件数 ≤50、单文件 ≤500KB、总计 ≤2MB、无二进制/base64、无符号链接、无凭证，另查 `SKILL.md`
frontmatter 仅 name + description 且 ≤8KB。

## baseline_compare.py

```
python baseline_compare.py --case A.json [B.json ...] --workdir tmp/baseline [--report PATH]
```

naive 臂：逐词直译（丢括号内限定语与单位）、固定 10pt、单行不换行。排版指标用"按必需文字计算的
容量"衡量，避免 naive 靠缩短文字伪装成放得下。

## selftest/run_selftest.py

```
python selftest/run_selftest.py [--runs 3] [--report <包外路径>]
```

每案例跑 `--runs` 次，比对 SVG 哈希；负例必须按预期失败（`SpecError` 或 `language_script` 检查失败）。
默认报告写到系统临时目录下的 `figure-label-bilingual_selftest/test_report.json`，不写包内。


## 新增用法（v1.2）

### 栅格回读

```bash
python raster_check.py --case selftest/cases/bilingual.json --out /app/output
```

不需要 Edge/Chrome。后端按 `resvg → rsvg-convert → resvg-py → cairosvg` 探测，全部不可用时写
`renderer_unavailable`，不伪造通过。输出 `raster_check.json`，逐标签逐语言给出 `ink_present`、
`bbox_width_ratio`、`ink_area_ratio`，含上标时另有 `superscript_raised`。

### 语言集反例

```bash
python selftest/run_language_tests.py
```

en-only 案例应 pass；把双语输出改写成 `data-language-version="en"` 应 fail，失败名单为
`languages/label:L1..L4` + `languages/case`。

### 栅格反例

```bash
python selftest/run_raster_negative.py
```

两个反例都必须失败：删除上标 `tspan`、给上标 `tspan` 加 `display="none"`（字符仍在文件里，仅浏览器不画）。

### 位图输入

```bash
python run_case.py --case case.json --out /app/output --base-image base.png
python run_case.py --case case.json --out /app/output --plan labels_plan.json
python run_case.py --case case.json --out /app/output --figure figure.png --plan labels_plan.json
```

`result.json` 的 `status` 只用 `ok`/`partial`/`fail`：交付完整且无硬失败为 `ok`，粗检写 `confidence=coarse`；缺件或无 plan 的原图复制为 `partial`；硬失败为 `fail`。细节在 `status_detail`。

### 五类高风险回归

```bash
python selftest/run_high_risk.py --work <包外目录> --report <包外报告.json>
```

覆盖科学符号/上下标/单位逐字符、长标签换行与字号防溢出、zh/en/bilingual 严格输出、非目标图形与箭头保真、
位图一次跑通与 result.json 契约字段五类正反例；所有 fixture 运行时生成，不落包内二进制。

## 位图输入细则（自 SKILL.md 迁入，v1.1.6）

平台 G04-R01～R04 为 organizer-local 位图结构（manifest 推断）：`input_files[]` 指 `original.png`，
`output_contract` 要 `figure.png` 与 `labels_check.json`，没有 `labels[]`/`language_version`/`canvas`。
`labels_plan.json` 可放在 case 同目录、`inputs/` 或 `/app/work/labels_plan.json`，也可用 `--plan` 指定；
`run_case.py` 发现 plan 即按框清背景（填 `background`）、用 Pillow 合成文字层并逐语言核对，`result.json`
写 `input_kind=raster`、`render_path=labels_plan_pillow`、`changed_from_input` 与 `figure_sha256`/`input_sha256`，
并追加 limits `bitmap_text_erasure_is_rect_patch`、`bitmap_text_rendered_with_pillow`、
`bitmap_text_rendered_from_labels_plan`。无 plan 只复制原图写 `partial`；缺必需语言或核对失败写 `fail`。

`labels_check.json.text_match`：同一字体栈渲染目标串，按案例要求语言逐语言核对（双语分语言行，多行按
`block_top/line_height` 分带），NCC 整串 ≥0.85、逐字格 ≥0.55，上标单独建格。每个匹配行记录实际 `font`
与 `font_fallback`（主字体缺该码位时 Pillow 实际回退到的字体文件名）。`environment.metrics_backends`
记录 `zh`/`en` 各自解析到的度量后端（`freetype:<file>` 或 `table:*`）及声明字体栈。

非目标区用 `max(8, 0.20*font_size_px)` 外扩掩膜后逐像素比对：`max_abs_diff` 阈值 3/255，8×8 分块
`ssim` 阈值 0.995；统计写入 `labels_check.json.non_target`（含 `outside_pixels`、`outside_changed_pixels`、
`ssim_blocks`、`mask_coverage`、`thresholds`）。粗检不冒充 OCR：`text_match` 是模板 NCC，不能证明
模型读懂了原图。

语言脚本规则：`zh` 行须含汉字；但目标为纯符号/数字/科学缩写（无汉字、无普通英文词，如
`10^{6}/mL, 37 °C ± 0.2, pH 7.4`）时按 `symbolic_or_numeric_target` 允许，不强制汉字；若 `zh` 行
出现普通英文词（如 `Tumour cell`、`cells`），`language_script` 判 fail 并记规则
`ordinary_latin_words_require_cjk`。`en` 行不得含汉字。

## 字体回退与极小字号

- 字体回退：`font_family_zh` / `font_family_en` 按声明顺序逐个在本机查找字体文件（见
  `lib/textmetrics.py` 的候选表），第一个可用即绑定；整条栈都不可用时回退到系统兜底字体，最终落到
  字宽表。实际绑定结果记录在 `result.environment.metrics_backends.<lang>.backend/path`，声明栈原样
  写入 `font_family` 与 SVG `font-family`。回退只改变量宽来源，不改声明栈本身。
- 极小字号：字号严格取 `font_size_ladder_pt`（默认 12/10/9/8/7），不会低于 `min_font_size_pt`。
  阶梯最低档仍放不下时记 `limits` 的 `label_at_min_size:<id>`，`layout_report.summary.n_overflow > 0`，
  顶层追加 `layout_overflow_requires_human`，`label_check` 的 `inside_box` 与 `layout/overflow_free`
  失败，进程退出码 1，绝不截字或降级偷跑。
- 位图擦除：矩形区域填 `background` 后重绘文字层，只改框内像素；框外像素由 `bitmap_check._non_target`
  独立比对。plan 中 `background` 必须与该框原底色一致，否则框内矩形补丁会产生可见色块。

## 第七类回归门（v1.1.6，`selftest/run_high_risk.py` 的 `case6_regressions`）

1. `font_fallback`：声明栈首位为不存在的字体，实际度量回退到栈内可用字体（`freetype:NotoSansCJK-Regular.ttc`），
   声明栈原样保留在 SVG 与 `metrics_backends.zh.font_family`。
2. `tiny_font_overflow`：极小框在最小字号仍溢出，`label_at_min_size`、`layout_overflow_requires_human`、
   退出码 1。
3. `ten_power_six`：`1×10^{6}` 的 `6` 必须是 `<tspan data-script="sup">`，不得出现字面 `^{`。
4. `pm_sd`：`mean ± SD`、`n = 3`、`5.2 ± 0.3` 等限定语逐字保留。
5. `unit_mixing`：单位混合（`mg/mL`、`µM`、`°C`、`h`）大小写与微符号逐字保留，`ml`/`uM`/`C` 必须改正。
6. `pure_symbol_zh`：纯符号 zh 目标允许（`symbolic_or_numeric_target`），输出 `ok`。
7. `prose_english_zh_negative`：zh 行写普通英文（`Tumour cell 37 °C`）必须 `fail`，`language_script`
   失败并记 `ordinary_latin_words_require_cjk`，退出码 1。
