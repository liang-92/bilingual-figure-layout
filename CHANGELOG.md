# CHANGELOG

## v1.1.5
重做冻结补记：从只读 v1.1.4 冻结包重新复制工作目录复现；位图 `language_rows` 的 zh 判断同步使用完整 CJK 范围与普通拉丁词约束（纯符号/数字/科学缩写不强制 CJK，普通英文词仍判错），补齐独立 3 次回归、错误语言负例与三失败边界 `contract_guard.py` 实跑证据。


- 返修最终复核 P1（纯符号 zh 标签误报）：`label_check.py` 先判断目标串是否含普通拉丁词/可归属文字；
  纯符号、数字、科学缩写（如 `MAPs→MMPs`、`37 °C`、`1×10^{6}`）在 zh 行不强制 CJK，并允许与 layout
  一致的共享 en/符号字体栈；普通英文词（如 `Tumour cell (in vivo)`）仍要求 CJK 并保持错误语言负例失败。
- 返修最终复核 P1（位图 text_match 误判）：`bitmap_check.py` 的参考渲染与逐字符模板复刻 `png_writer`
  的 run 级字体选择（含 CJK 的 run 用 Noto CJK，其余用 DejaVu），模板字符绑定所属 run 字体并按
  layout 的 block_tops/line_height 裁行带；修复后四个位图探针 `text_match` 全部 pass，框外像素变化为 0。
- 返修最终复核 P1（失败边界契约）：`run_case.py` 的失败出口按 `case.json output_contract` 回填
  `labels=[]` 及全部必填字段、合法枚举、`failure_code`/`failure_details`，三个失败边界 strict contract 通过；
  主路径 SVG 矢量文字、layout_report、label_audit、四级降级与状态枚举不变。
- 自测、合规与三次重复回归通过；旧 v1.1.4 冻结件未改动。位图上标 `10^6` 的精确 OCR 复核仍属外部
  UNVERIFIED 项，模板 NCC 通过不等于官方 OCR 确认。

## v1.1.4

- 真实字宽与测量后端：`lib/textmetrics.py` 按声明的 zh/en 字体族栈走 FreeType 测宽（缺字体回退 table），
  布局求解不再依赖固定 table 宽度；`run_case.py` 两分支结果 `environment.metrics_backends` 记录 zh/en 后端。
- 版式求解：`lib/layout_solver.py` 把上/下标 run 与前一 normal token 绑定为不可拆原子，闭合标点与
  `°/%/µ/μ` 粘附前行；`wrap_runs/solve_label` 使用真实字宽并输出 `inner_width`、`measured_widths`、
  `metrics_backend`。`label_check.py` 新增 `measured_width_fits` 与 `layout/overflow_free`。
- 科学符号与文本：`lib/scripts.py` `plain()` 只去脚本标记不删字面 `}`；受保护模式补齐 `µ/μ`、`±` 科学计数、
  单位与常用限定语。`label_check.language_script` 对 zh 要求含 CJK、对 en 禁止 CJK，修正 en 无脚本检查缺口。
- 位图 organizer-local：`run_case.py` `--plan` 与无 `--figure` 时自动按 plan 清框用 Pillow 合成文字层
  （`render_path=labels_plan_pillow`），逐语言做字形、语言、排版与模板 NCC；`bitmap_check.py` 双语拆成
  每语言一行、多行按 block_top/line_height 分带、参考画布基线与上标偏移对齐、逐字小格支持 1-2px 抗锯齿平移。
  `labels_check.json` / `label_audit.json` / `layout_report.json` 输出每标签 targets/checks 与 coarse 状态，
  `result.json` 增加 `labels_summary`、`render_path` 与 output_contract 顶层字段；`contract_guard.py` 校验顶层字段。
  `run_case.py` 结果 fail 或任一分维 coarse_fail 时 CLI 返回 1；不再把未改原图或无 plan 当完成。
- 结构摘要：`lib/shapes.py` 非目标 text 默认字体与 `base_figure` 输出统一为 `Arial, sans-serif`，修复含
  base text 时 `shape_digest` 恒不等的缺口。
- 新增 `selftest/run_high_risk.py`：五类高风险正反例共 92 项断言，全部 fixture 运行时生成，不新增包内二进制。
- 旧 `figure-label-bilingual_v1.1.3.zip` 与 G01 v0.8.5 冻结件均未改动。

## v1.1.3

- 仅文档与证据索引补充：`SUBMISSION.md` 增加 v1.1.3 证据索引表与 A/B 复验口径，`README.md` 与
  `CHANGELOG.md` 同步版本说明。
- 不触碰任何脚本、配置、示例、用例：主路径、SVG 矢量文字、`layout_report.json`、`label_audit.json`、
  `fit -> wrap -> shrink -> overflow` 四级降级逻辑、输出内容与状态枚举均与 v1.1.2 相同。
- A/B 复跑 4 案例 × 3 轮：`figures/*.svg`、`figures/*.png` 逐字节一致；`label_audit.json`、
  `layout_report.json` 除 `generated_at_utc` 外逐字段一致；`label_check.json`、`result.json` 一致。

## v1.1.2

- naive 基线补齐到五项指标：`text_accuracy`、`text_number_symbol_accuracy`（文字 + 数字 +
  上下标 + 受保护限定语）、`layout_readability`、`structure_preserved`、`language_compliance`；
  零差值项写 `no_difference_reason`，不用“没有差异”冒充优势。
- `baseline_compare.py` 的报告改写到包外（默认系统临时目录），不再生成 `reports/gain_report.json`；
  用长标签双语案例 `long_label.json` 复算，naive 臂为逐词直译 + 固定 10 pt + 单行不换行；
  skill 1.0/1.0/1.0/1.0/1.0，naive 0.0/0.25/0.75/0.8333/1.0。
- 新增 `selftest/cases/long_label_unicode.json`：`TNF-α`、`μg/mL`、`37 °C`、`MAPs→MMPs`；
  自测扩为 4 案例 × 3 轮，逐轮记 SVG SHA-256，`deterministic=true`。
- 重复 `label_id` 探针保留：CLI `rc=2`，消息含 `L1: duplicate label_id`；不进入渲染。
- 刷新包外自测报告与对账数字；`v1.1.1` 的 90 分路径和位图分支不改。

## v1.1.1

- 对账口径改为“包内全部文件减去 `selftest/reports/test_report.json` 自身”；`measured.files` 仍统计
  全包文件数，`measured.bytes` 不再把正在写入的测试报告算进去，同一目录连跑两次字节稳定。
- `match` 改为全部 `checks` 的合取；`runs/cases/deterministic/files/bytes` 任一项 false，
  `match=false` 且自测退出码非 0。
- `four_stage_trace` 改为逐 label 断言的严格序列 `fit -> wrap -> shrink -> overflow`，并要求
  `selected` 恰好一段为 true；报告输出真实序列，顺序颠倒必须 fail。
- `SUBMISSION.md` 更正首提版本为 v1.0.2，并删除预测分数与旧版绝对化表述。

## v1.1.0

- 新增 `lib/evidence.py`：从同一份排版解算结果和写出的 SVG 生成 `label_audit.json` 与
  `layout_report.json`，均带 `schema_version=1.0` 和 UTC 时间。
- `label_audit.json` 逐条记录原文字、目标文字、依据 `case.json:labels[i].target_<lang>` 或
  `translation_table[key]`、动作、逐字符 diff、输出文字回读与语言脚本判定。
- `layout_report.json` 记录实测宽高、字号、行数、行距比、overlap、overflow、四级
  `fit -> wrap -> shrink -> overflow` 轨迹、选中策略与 `requires_human`。
- `layout_solver.py` 增加单行 fit 探针与策略轨迹；`svg_probe.py` 回读 text 的 x/y/anchor。
- `run_case.py` 增加 SVG 坐标回读硬检查：每个 `<text>` 的 x/y/font-size 必须等于排版 primitives；
  `delivery_compliance` 要求两份中间证据存在；位图分支也写两份报告，字符核对明确标
  `not_checked`，不冒充 OCR。
- 自测增加证据契约、位图契约和四级降级实测：fit/wrap/shrink/overflow 四条路径均有记录，
  overflow 写 `requires_human=true` 与 `layout_overflow_requires_human`，不删限定语。

## v1.0.1

补题面硬要求 `GITHUB_URL.txt`：第一行仓库 URL，第二行 `SKILL.md`，与 `SUBMISSION.md` 同放提交目录根路径。当时按现形态提交。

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
