# 文字规则

## 1. 只改给定的文字

标签目标值只有两个来源：`case.json` 的 `target_zh` / `target_en`，或案例给出的对照表。
模型不得自行翻译科学术语。没有给就写"待确认"，把该标签排除出图，并在 `result.json.limits` 记
`label_pending_confirmation:<label_id>`。

## 2. 不许为了排版删限定语

必须保留的限定语由 `protected_tokens()` 从目标文字里抽出，覆盖：`pH 7.4`、`37 °C`、`%`、
时间单位（`h|min|s|d`）、浓度与质量单位（`mM|µM|nM|mg|µg|ng|mL|µL|mm|µm|nm|kDa|Da`）、
`n = 3`、`mean ± SD|SEM`、`in vivo|in vitro|ex vivo`。这些 token 缺失会让 `protected_tokens` 检查失败。

## 3. 上下标必须保留成结构，而不是 Unicode 字符

用 `^{...}` / `_{...}` 标注。渲染为 `<tspan baseline-shift="super|sub" font-size="72%">`，
回读时重建为同样标记再比对。这样才能区分"上标丢了"和"看起来差不多"。

## 4. 数字与有效位

数字序列（`\d+(\.\d+)?`）在目标值与渲染结果之间必须完全一致，`7.4` 不能变 `7.40`，`1×10^{6}`
不能变 `1x10^6`。注释性数字（如 `n = 3`）同样按此规则。

## 5. 单位与符号写法

- 摄氏度写 `°C`，不写 `°c`（`unit_case` 类缺陷）。
- `pH` 小写 p 大写 H，数值前有空格：`pH 7.4`。
- 乘号用 `×`，不用字母 `x`。
- 百分号紧贴数字：`95%`。
- 数值与单位之间一个空格：`37 °C`、`48 h`；但 `%` 与 `°` 例外（`95%`、`37 °C` 中 `°` 与 `C` 相连）。

## 6. 语言版本

`language_version` 决定必须提供的目标文字。`bilingual` 时同一标签两种语言共用字号，中文在上、
英文在下（可由 `typography.bilingual_order` 配置）。不允许因为提示词是中文就把英文图改成中文：
`label_check.json` 的 `language_script` 检查会在中文位出现纯英文时报错。

# 字体回退

## 1. 两条独立的回退链

| 用途 | 默认链 |
| --- | --- |
| 中文标签 | `Source Han Sans SC` → `Noto Sans CJK SC` → `Microsoft YaHei` → `PingFang SC` → `sans-serif` |
| 英文标签 | `Helvetica` → `Arial` → `Nimbus Sans` → `sans-serif` |

SVG 只写字体族名加回退链，不嵌入字体文件（嵌入会引入二进制/base64，违反提交规则）。
最终字形由渲染端决定，因此"实际用了哪个字体"这一点必须在报告里写清楚，而不是假设。

## 2. 字体选择是逐标签决定的

`_font_for()` 检测标签文本里是否有 CJK 字符：有则用中文链，否则用英文链。同一个标签的中英两行
各自独立判定，所以双语标签会出现中文行用 CJK 字体、英文行用拉丁字体的正常情况——这也是
`label_check.json` 按语言分别比对 `font_family` 的原因。

## 3. 缺字体时的处理

1. 首选字体不存在：静默降级到链上下一个，这不算失败。
2. 整条链都没有可用中文字体：`result.json.limits` 写 `cjk_font_missing`，仍然输出声明链，
   由渲染端决定替代字形。**不得**把中文替换成英文或删掉中文来"解决"字体问题。
3. PNG 预览需要真实字体文件：`png_writer.FONT_CANDIDATES` 依次尝试
   `msyh.ttc + arial.ttf`（Windows）、`NotoSansCJK + DejaVuSans`（Linux）。
   找不到时抛 `PreviewUnavailable`，只出 SVG 并写 `png_preview_unavailable:<原因>`。

## 4. 宽度估算与字体的关系

排版优先读字体文件，用 `ImageFont.getlength()` 的真实 advance width；只有字体不可读时才退回
字符类别系数表（CJK 1.0 em、大写 0.66、数字 0.55、小写 0.52、窄字符 0.32）逐字符累加，
**不再乘 1.15**。真实字体后端下 `text_width_safety=1.0`；系数表估算的 real/table 比值只作回归检查，
不是安全系数。代价是“按当前字体不溢出”不等于“换字体也不溢出”，换字体需重跑
`selftest/run_font_metrics.py`。

