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
