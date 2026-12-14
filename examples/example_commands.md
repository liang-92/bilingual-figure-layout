# 示例（示意，非平台实测成绩）

以下命令与返回结构在本机真实执行过，用于说明调用方式与产物。

## 1. 双语案例一次跑完

```
python run_case.py --case examples/example_bilingual_case.json --out /app/output
```

```json
{
  "case_id": "example-bilingual-2panel",
  "contract": "pass",
  "dimensions": {
    "text_accuracy": "pass",
    "language_version": "pass",
    "layout_readability": "pass",
    "structure_preserved": "pass",
    "delivery_compliance": "pass"
  },
  "limits": []
}
```

产物：`figures/example-bilingual-2panel.svg`（可编辑）、`.png`（预览）、`label_diff.json`、
`layout_params.json`、`label_check.json`、`invariants.json`、`typography.json`、`manifest.json`、`result.json`。

## 2. 只解排版、不渲染

```
python render_labels.py --case examples/example_bilingual_case.json --out /app/out
```

```json
{"status": "ok", "case_id": "example-bilingual-2panel", "language_version": "bilingual",
 "labels": 4, "targets": 8, "overlaps": 0, "limits": []}
```

`layout_params.json` 里每个标签都能看到：`font_size_pt`/`font_size_px`、`line_count`、
`wrap`（每行文本）、`block_tops`（中英两块的纵坐标）、`text_bbox`、`size_attempts`（为什么降到该档）。

## 3. 单语中文案例

```
python run_case.py --case examples/example_mono_zh_case.json --out /app/output
```

五维全 pass，`labels[].languages` 只有 `zh` 一个键，说明语言版本被严格按案例执行。

## 4. 逐字符核对

```
python label_check.py --case examples/example_bilingual_case.json --out /app/output
```

```json
{"status": "pass", "summary": {"labels": 4, "label_targets": 8, "labels_failed": [],
 "structure_failed": [], "layout_failed": [], "status": "pass"}}
```

`label_check.json` 里每个 `label_id` 的每种语言都有 `checks`：`exact_text`、`scripts`、`numbers`、
`protected_tokens`、`font_family`、`font_size_ladder`、`language_script`，以及 `char_diff` 空数组。

## 5. 位图底图模式

```
python render_labels.py --case examples/example_bilingual_case.json --out /app/out --base-image base.png
```

只产出 PNG，`manifest.limits` 会写 `bitmap_base_vector_export_unavailable`；旧文字用矩形色块清除，
不声称无损。

## 6. 说明

以上为包内示例数据，平台评分以提交后的反馈为准。