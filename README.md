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
├── compliance_check.py          # 六项包合规扫描
├── baseline_compare.py          # naive 对照（直译 + 固定 10pt 不换行）
├── lib/                         # textmetrics / scripts / spec / shapes / layout_solver
│                                 # base_figure / svg_writer / png_writer / svg_probe / naive_translate
├── configs/typography_default.json
├── references/                  # 文字规则、排版规则、字体回退
├── examples/                    # 双语与单语示例 + 调用命令
├── selftest/                    # 正例、负例、语言与栅格测试 + reports/
```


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
- 平台契约：G04-R01～R04 四例均为 `original.png` 位图输入，`output_contract` 要求 `figure.png` 与
  `labels_check.json`。`run_case.py` 可直接接 organizer-local 结构，无编辑图时写 `status=partial`，
  提供 `--figure` 后按 sha256 判断是否真的改过，不把原图复制当成完成。

## 快速开始

```
python run_case.py --case /input/case.json --out /app/output
python label_check.py --case /input/case.json --out /app/output
python contract_guard.py --case /input/case.json --result /app/output/result.json
```

## 已验证的事实（可复现）

- 3 个案例 × 3 次运行 = 9 次，`deterministic: true`，全部 `pass`（`selftest/reports/test_report.json`）。
- 逐字符核对：双语 8 个目标、单语中文 3 个、长标签 4 个，全部 `exact_text` 通过，且 `char_diff` 为空。
- 结构：`shape_digest`、`shape_count`、`arrow_count`、画布、语言版本五项全等。
- naive 对照：文字准确率 1.0 vs 0.1944、排版容量 1.0 vs 0.8333、结构保真 1.0 vs 0.8333。
- 三个负例按预期被拦：缺译文、零宽框、中文位放英文。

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
