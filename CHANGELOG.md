# CHANGELOG

## v1.0.1

补题面硬要求 `GITHUB_URL.txt`：第一行仓库 URL，第二行 `SKILL.md`，与 `SUBMISSION.md` 同放提交目录根路径。对外结论改为按现形态提交：文字准确、语言版本两维部分达成，排版、结构两维契约级达成，预期 75 到 80；不交是 0。

## 1.0.0

首个可交付版本。

新增：

- `lib/scripts.py`：`^{}` / `_{}` 标记解析、runs 规范化、逐字符 diff、受保护限定语与数字抽取。
- `lib/spec.py`：case 校验（语言版本、box、label_id）、`label_diff.json`、`invariants.json`、
  `typography.json` 冻结；形状摘要以 case 为唯一真源。
- `lib/shapes.py`：形状规范化与 SHA-256 摘要，消除 case 与 SVG 的键名差异。
- `lib/layout_solver.py`：字号阶梯试算、token 级断行（数字与单位不拆）、双语同字号堆叠、
  垂直居中、文本外接框与保护区域/其他标签的重叠检测、最小档兜底与 limits。
- `lib/base_figure.py`、`lib/svg_writer.py`、`lib/png_writer.py`：base 图形原样复制 + 文本层重建，
  上下标用 `<tspan baseline-shift>`；PNG 预览用真实字体宽度推进。
- `lib/svg_probe.py`：回读文字 runs、字体、字号与规范化形状摘要。
- `label_check.py`：精确文本、scripts、numbers、protected_tokens、font_family、font_size_ladder、
  language_script、布局三项、结构五项、`artefacts/label_diff_matches_case`。
- `run_case.py`、`contract_guard.py`、`compliance_check.py`、`baseline_compare.py`、
  `selftest/run_selftest.py`。
- 文档包：README / USAGE / LIMITS / SUBMISSION / innovation / defect_log、references 三篇、examples 两组。

修复（详细证据见 `defect_log.md`）：

- D1 `<tspan>` 被计为图形，形状数 12 vs 9。
- D2 case 与 SVG 键名不同（`w` vs `width`），摘要永远不等。
- D3 检查脚本读输出目录的 `label_diff.json`，naive 基线"自己验证自己"。
- D4 base 文字 `fill="none"` 让 PNG 预览崩溃。
- D5 探针漏读 base 文字的 `data-panel-id`。
- D6 CJK 断行把 `37` 与 `°C` 拆到两行。
- D7 预览里上标与前一个字重叠。
- D8 自测负例的期望字符串写错（测试问题，非校验逻辑问题）。

复测（全部本机实跑）：

- selftest：3 案例 × 3 轮 = 9 次，`deterministic=true`，`status=pass`；3 个负例按预期失败。
- label_check：双语 8 目标、单语 3 目标、长标签 4 目标全部 `exact_text` 通过，`char_diff` 为空。
- baseline：skill 1.0/1.0/1.0/1.0；naive 0.1944/0.8333/0.8333/1.0。
- compliance：40 个文件、约 152 KB，六项全过。


## v1.2（第二轮评审修复）

- 新增 `raster_check.py`：Edge headless 栅格化 + Pillow 参考画布比对 + 上标抬升检查。
- `label_check.py` 新增精确语言集检查（`languages/*`），`baseline_compare.rates()` 改用新指标。
- `run_case.py` 新增位图分支：交付完整写 `status=ok`，粗检写 `status_detail` 与 `dimensions[].confidence=coarse`；缺件 `partial`，硬失败 `fail`；仍写 `raster_probe`。
- 新增 `selftest/run_language_tests.py`、`run_raster_negative.py`、`cases/en_only.json`。
- 修复真实缺陷：`scripts.parse()` 返回 `sup`，栅格检查却按 `super` 判断，上标检查曾是死代码（D12）。
- `lib/textmetrics.py` 与题 A 同步为双后端：字体可读走 FreeType 真实 advance（系数 1.0），不可读按字符集最坏宽度逐字符累加；不使用全局 1.15。
