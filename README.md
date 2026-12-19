# figure-label-bilingual

科研图标签的"改字 + 单一/双语排版"技能包。字符级比对，结构级冻结，两边都留证。

## 它做什么

给定 `case.json`（正确文字或中英对照、标签框位置、非目标图形清单），技能先建差异表
（原值/目标值/差异类型/必须保留的限定语），再按字号阶梯求解换行与双语堆叠，然后只重建文本层，
最后从写出的 SVG 里逐字符回读比对，并证明非目标图形的形状摘要没变。

## 目录

```
figure-label-bilingual/
├── SKILL.md                     # 平台入口（frontmatter 仅 name + description）
├── README.md  USAGE.md  LIMITS.md  CHANGELOG.md  SUBMISSION.md
├── innovation.md  defect_log.md
├── run_case.py                  # 端到端：渲染 → 校验 → result.json → 契约
├── render_labels.py             # 差异表 + 排版求解 + 文本层重建
├── label_check.py               # 逐字符 + 上下标 + 限定语 + 字体 + 布局 + 结构
├── contract_guard.py            # result.json 契约校验
├── compliance_check.py          # 八项包合规扫描
├── baseline_compare.py          # naive 对照（直译 + 固定 10pt 不换行）
├── gain_report.json             # naive 对照冻结报告（non-agent 脚本基线，可逐字节重生成）
├── lib/                         # textmetrics / scripts / spec / shapes / layout_solver
│                                 # base_figure / svg_writer / png_writer / svg_probe / naive_translate
├── configs/typography_default.json
├── references/                  # 文字规则、排版规则、字体回退
├── examples/                    # 双语与单语示例（调用命令并入 USAGE.md 附录）
├── selftest/                    # 正例、负例、语言/栅格/高保真探针测试 + reports/（冻结样例）
```


## 第九轮新增（v1.1.4，高风险缺口修复）

- 版式求解与校验接入真实 FreeType 字体测宽：`lib/textmetrics.py` 按声明 `font_family_zh/en` 栈测量，
  `layout_solver.py` 按语言栈解算，`label_check.py` 新增 `measured_width_fits` 与 `layout/overflow_free`；
  `result.json.environment.metrics_backends` 记录 zh/en 实际度量后端。
- 文本 token 流修正：上/下标 run 依附前一 normal token，不在 `10` 与 `^{6}` 之间断行；闭合标点、
  `°`、`%`、`µ/μ` 不落行首；`lib/scripts.py` 的 `plain()` 不再误删字面 `}`，受保护模式覆盖 `µ/μ`、
  `±`、科学计数与 `pH/°C/n=/in vivo` 等。
- 语言严格化：`label_check.py` 对 `zh` 要求含 CJK、对 `en` 要求不含 CJK，正反例与 `run_language_tests`
  一致；`run_high_risk.py` 验证 zh-only/en-only/bilingual 只输出案例要求的语言且不额外生成版本。
- 位图 organizer-local 分支增强：`labels_plan.json` 存在且无 `--figure` 时按 plan 清框并用 Pillow 合成
  文字层（`render_path=labels_plan_pillow`），逐语言独立做字形/语言/排版与模板 NCC；bilingual 两行分块
  比对，多行标签按块顶/行高分带；`labels_check.json` 与 `result.json` 增加 `targets`、`checks`、
  `labels_summary`、`render_path` 与契约顶层字段，`contract_guard.py` 同步检查 result 顶层字段；
  `bitmap_check.py` 的参考画布基线/上标偏移与 Pillow 输出对齐。新增 `--plan` CLI。
- `lib/shapes.py` 修正非目标文本字体默认值（`Arial, sans-serif`），使含 base text 的 `shape_digest` 与
  SVG 回读一致；`run_case.py` 在结果状态为 `fail` 或任一分维 `coarse_fail` 时返回 `rc=1`。
- 新增 `selftest/run_high_risk.py`（5 类高风险、正反例 92 项断言）：科学符号/上下标/单位逐字符、
  长标签换行与字号防溢出（含窄框负例）、单/双/三语严格输出（含错误语言负例）、非目标图形与箭头保真
  （含篡改 SVG 摘要负例）、位图一次跑通与结果对账（含擦除像素与缺语言 plan 负例）。
- `v1.1.3` 的 `SUBMISSION.md` 文档索引保留在 `CHANGELOG.md`；本轮脚本逐项变更见 diff；高风险自测报告写到包外（`--report <包外路径>`），运行期不写包内；包外临时目录的旧运行记录不充当包内证据。

## 第八轮新增（v1.1.3，仅文档）

- 只补 `SUBMISSION.md` 的证据索引表（评审关切 → 包内产物 → 复验命令 → 边界）与 A/B 复验口径；
  脚本、配置、示例、用例与 v1.1.2 逐字节一致。
- 主路径、SVG 矢量文字、`layout_report.json`、`label_audit.json`、四级降级与状态枚举全部不变。

## 第七轮新增（v1.1.2）

- naive 基线从四项扩到五项：新增 `text_number_symbol_accuracy`，把逐字符、数字、上下标 runs
  与受保护限定语一起计入；零差值项写 `no_difference_reason`，不再只给一个 0。
- `baseline_compare.py` 的报告改写到包外（默认系统临时目录），用长标签双语案例复算：skill 五项全 1.0；
  naive 文字 0.0、数字符号 0.25、排版 0.75、结构 0.8333、语言 1.0；语言项无差值的原因已写明（v1.1.7 本机复算排版容量 naive 0.5，见包根 `gain_report.json`）。
- 新增长标签 Unicode 案例：`TNF-α`、`μg/mL`、`37 °C`、`MAPs→MMPs`；4 案例 × 3 轮，
  每轮记 SVG SHA-256，重复 `label_id` 仍以 `rc=2` + `L1: duplicate label_id` 拒绝。
- `v1.1.1` 的 90 分路径、位图分支和四级降级不改。


## 第六轮新增（v1.1.1）

- 两份中间证据：`label_audit.json` 记录每条标签的原文字、目标文字、依据字段/翻译键、动作和逐字符
  核对；`layout_report.json` 记录实测宽高、字号、行数、行距比、overlap、overflow 与四级降级轨迹。
- SVG 坐标回读：`render_labels.py` 直接把排版函数返回的 x/y/font-size 写进 `<text>`，写完再由
  `run_case.py` 读回 SVG 与 `layout_report.text_primitives` 逐项比对，防止“判定一套、渲染另一套”。
- 语言判据固定为“存在汉字且存在不少于两个字母的拉丁词”，`mL`、`SD`、`pH` 等单位/缩写不计入英文词；
  已声明 zh/en 行里的 `CD8` 等科学标记只记 `profile_match=false`，不据此把正确行判错。
- 四级降级有实测：fit、wrap、shrink、overflow 各一条；overflow 写 `requires_human=true`，结果状态
  `fail`，不删字、不删单位、不删限定语。
- 位图分支同样写两份报告；没有文字回读时字符核对明确标 `not_checked`，NCC 只作粗检。


## 第三轮评审后新增的能力（v1.3）

- 独立栅格回读：`raster_check.py` 的后端按 `resvg → rsvg-convert → resvg-py → cairosvg` 探测，
  不调用 Edge；Linux 容器实测 en 21/21、bilingual 42/42、long_label 20/20、mono_zh 16/16。
- 精确语言集：`languages/label:<id>` 与 `languages/case` 要求语言集合严格等于案例要求，en-only 案例
  出现中文行即失败；`baseline_compare` 的语言指标改用该检查。
- 位图非目标不变：目标文字框做掩膜，掩膜外逐像素最大通道差 ≤3/255，8×8 分块 SSIM ≥0.995；
  结构维从 `not_checked` 变成 `coarse_pass/coarse_fail`。
- 缺字检测：FreeType charmap 逐 code point 检查中文、日文假名、希腊字母、上下标数字与特殊符号，
  缺字列出字符与码位并让 `text_accuracy` 失败。
- 字宽：字体文件存在时用真实 advance，系数 1.0；不可读时才走逐字符最坏宽度表。
- 平台契约：manifest 推断 G04-R01～R04 四例均为 `original.png` 位图输入，`output_contract` 要求 `figure.png` 与
  `labels_check.json`（官方原图未取得，相关官方图结论一律 UNVERIFIED；位图实测仅来自非官方合成探针 `official=false`）。`run_case.py` 可直接接 organizer-local 结构：有 `labels_plan.json` 时按 plan 合成
  并逐语言核对；无 plan 时写 `status=partial`；提供 `--figure` 后按 sha256 判断是否真的改过，不把原图复制当成完成。

## 快速开始

```
python run_case.py --case /input/case.json --out /app/output
python label_check.py --case /input/case.json --out /app/output
python contract_guard.py --case /input/case.json --result /app/output/result.json
```

## 已验证的事实（可复现）

- 4 个案例 × 3 次运行 = 12 次，`deterministic: true`，全部 `pass`（包外自测报告，命令输出打印路径）。
- 高风险回归 `selftest/run_high_risk.py`：6 节、138 项断言全过（v1.1.6 起；工作目录与报告写到包外），含
  科学符号/上下标/单位逐字符、长标签换行与字号、单/双语严格输出、非目标结构/箭头保真、位图一次跑通与
  记录完整性；正常向量案例 `metrics_backends.zh/en` 均为 `freetype:*`。
- 位图 organizer-local：有完整 `labels_plan.json` 时自动合成 `figure.png` 并以双语两行逐语言做模板 NCC，
  全部通过写 `status=ok`；缺图/缺语言/擦除像素或被篡改 SVG 均按 fail 或 partial 如实记录，不伪造通过。
- 证据契约：4/4 案例的 `label_audit.json`、`layout_report.json` 通过 schema、UTC、SVG 文本回读、
  SVG 坐标匹配、四级轨迹与逐字符 `exact_output_target` 检查；位图分支 1/1 通过。
- 逐字符核对：双语 8 个目标、单语中文 3 个、长标签 4 个、Unicode 长标签 4 个，全部 `exact_text` 通过，且 `char_diff` 为空。
- 结构：`shape_digest`、`shape_count`、`arrow_count`、画布、语言版本五项全等。
- naive 对照（长标签案例）：文字 1.0 vs 0.0、数字符号 1.0 vs 0.25、排版容量 1.0 vs 0.5、结构保真 1.0 vs 0.8333；语言项两臂均 1.0，原因见包根 `gain_report.json` 的 `no_difference_reason`；报告为 non-agent 脚本基线（`evaluation_mode=non_agent_scripted_baseline`、`agent_arms_executed=false`、`usage_gain_is_agent_gain=false`），逐字节复现命令见 `USAGE.md`。
- 包根 `gain_report.json` 可逐字节重生成：`python -B baseline_compare.py --case selftest/cases/long_label.json --workdir /tmp/g04_gain_work --report gain_report.json`（cwd=包根）。
- 三个负例按预期被拦：缺译文、零宽框、中文位放英文；重复 `label_id` 以 `rc=2` 拒绝。

## 不做什么

不自行翻译、不改图形结构、不为排版删限定语。详见 `LIMITS.md`。
## result.json shape

```json
{
  "case_id": "<case.json case_id>",
  "skill": "figure-label-bilingual",
  "language_version": "bilingual",
  "labels": [{"label_id": "L1", "status": "pass", "languages": {"zh": {}, "en": {}}}],
  "dimensions": {
    "text_accuracy": {},
    "language_version": {},
    "layout_readability": {},
    "structure_preserved": {},
    "delivery_compliance": {}
  },
  "limits": []
}
```

## v1.1.5 返修复核

按最终复核报告修复 G04：纯符号 zh 目标不再因无 CJK 误报（普通英文词仍失败）；位图 text_match 参考模板
复刻渲染器 run 级字体选择并绑定 layout 行带；失败边界按 output_contract 补齐 `labels=[]` 等必填字段。
主路径 SVG 矢量文字、layout_report、label_audit、四级降级与状态枚举不变。

## 第十轮返修（v1.1.6）

- `SKILL.md` 压到 7211 字节（≤7500），位图/字体/回归门细则迁至 `USAGE.md`；文件数保持 50。
- `selftest/run_high_risk.py` 新增 `case6_regressions`：字体回退、极小字号溢出、10^6、±SD、单位混合、
  纯符号 zh 正例、普通英文 zh 负例，共 7 组 46 项；原五类 92 项不变（合计 138 项全过）。
- 高仿真位图（非官方合成 1600×1200、1.18 MB）3 次正例 + 字体回退变体 + 3 个负例（各 3 次）通过，
  独立 numpy 像素几何核对与 `labels_check.json` 一致（框外 max diff 0、SSIM 1.0）；v1.1.7 起该探针已收入包内 `selftest/run_highfidelity_bitmap.py`，仍为非官方合成 `official=false`，官方原图结论一律 UNVERIFIED。
- 运行时代码零改动；16 个共享案例 × 3 回归与 compliance 见外部证据目录。

## 第十一轮返修（v1.1.7）

- 包根新增可逐字节复现的 `gain_report.json`（non-agent 脚本基线：`evaluation_mode=non_agent_scripted_baseline`、`agent_arms_executed=false`、`usage_gain_is_agent_gain=false`，不冒充真实 Agent 增益）；为守住 50 文件，`examples/example_commands.md` 并入 `USAGE.md` 附录，移除静态 `selftest/reports/raster_negative_report.json`（`run_language_tests.py`/`run_raster_negative.py` 默认报告改到包外临时目录，`language_report.json` 作为冻结样例保留）。
- 高保真合成探针收入包内：`selftest/run_highfidelity_bitmap.py` 确定性生成非官方合成 `original.png`（1600×1200、1,178,201 B、`official=false`），默认 3 轮正例 + 字体回退变体 + 3 个负例并做独立 numpy 像素几何核对，全部写到包外目录，`highfidelity_bitmap_summary.json` 末尾 `log_index` 列出每次运行日志与输出相对路径。
- 证据口径：官方 G04-R01～R04 `original.png` 仍未取得，所有官方图结论一律 **UNVERIFIED**；包内位图结论只记在非官方合成探针名下（`official=false`），两类证据分表列出、不交叉引用。
- 文档清理 `runtime_out` 当前证据引用（历史条目仅在 `defect_log.md` 表头声明下保留）；`SKILL.md` 同步且仍 ≤7500 字节；运行时代码零改动。
