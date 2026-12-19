# LIMITS

诚实列出本包做不到或没验证的事。凡是能落到具体检查项的，都在 `result.json.limits` 与 `status` 里暴露，不用"已在 LIMITS 说明"抵扣检查结论。

## 1. 位图输入只有粗检，交付完整时状态是 `ok`，置信度是 `coarse`

位图底图只能矩形擦除旧文字（`bitmap_text_erasure_is_rect_patch`），且不产出 SVG（内嵌位图要 base64，提交规则禁止）。此时 `run_case.py` 写：

- `result.json.status = "ok"`（交付完整、无硬失败），粗检写 `status_detail` 与 `dimensions[].confidence`
- `input_kind = "raster"`
- 文字、语言、排版、结构四维给 `coarse_pass/coarse_fail`；有 `labels_plan.json` 时双语标签按 `zh`/`en` 两行分别做字形与模板 NCC、语言脚本与排版行带检查；没有 plan 时语言/字形只记录 `not_checked`/`partial` 原因
- 结构维由掩膜外最大通道差（阈值 3/255）与 8×8 分块 SSIM（阈值 0.995）判定；单像素改动能被最大差抓到
- 掩膜外扩按 `max(8, 0.20*font_size_px)` 计算；72px 标签、2px 描边加 14px 投影的样例在 8px 时
  残留 `max_abs_diff=26`，14px 时 `max_abs_diff=1`，因此没有沿用固定 8px
- 文字准确维模板匹配：整串 NCC ≥0.85、逐字 NCC ≥0.55，上标单独建格；多行按 block_top/line_height 分带；
  合成正例整串/逐字均约 1.0，`XXXX 0000` 反例整串 -0.0404、全部字符进 `missing_chars`；缺上标 `6` 的反例
  `6` 格 NCC 0.273 并失败；擦除整框的反例 `text_match` fail、`result.status=fail`
- `raster_probe` 用 Pillow 独立打开产物并记录 size / mode / alpha

也就是说位图路径的结论是**粗检通过**，不是精确通过。复验入口：包外运行 `selftest/run_high_risk.py` 的 case5，或 `selftest/run_highfidelity_bitmap.py` 的 `positive/runs/run_1/output/labels_check.json`（后者是非官方合成图，`official=false`）。

公开数据集的 `case.json` 清单显示 G04-R01～R04 的 `input_files[].path` 都是 `original.png`
（1.1–2.2 MB），`output_contract` 只要求 `figure.png` 与 `labels_check.json`。这是 **manifest 推断**，
不是拿到四张 `original.png` 后目视确认；报告和 `SKILL.md` 不得写成“已确认全位图”。`run_case.py` 对 organizer-local-v1
结构直接走契约模式：没有 `labels_plan.json`/模型编辑图时原样复制并写 `status=partial`，细节写 `status_detail`，不冒充通过；
有 `labels_plan.json` 且无 `--figure` 时按 plan 清框并用 Pillow 合成文字层（`render_path=labels_plan_pillow`，记
`bitmap_text_erasure_is_rect_patch`、`bitmap_text_rendered_with_pillow`、`bitmap_text_rendered_from_labels_plan`），
再跑逐语言字形/语言/排版/NCC 与掩膜外结构粗检，全通过写 `status=ok`，否则 `fail`；提供 `--figure` 时核对输入/输出 sha256；
plan 缺少必需语言、目标缺失或像素核对失败都写 `fail`，缺件才写 `partial`。

## 2. 栅格回读是"同一字符串在多个渲染器下的比对"，不是 OCR

`raster_check.py` 用可探测后端（`resvg → rsvg-convert → resvg-py → cairosvg`）把最终 SVG 栅格化，按语言块裁剪，比较四件事：墨迹存在、渲染宽度 / 参考宽度、墨迹面积比、上标是否真的抬升（上标区段顶部相对相邻正常区段至少高 12% 字号）。它能发现渲染期丢字、错字导致的宽度突变、上下标塌到基线；不能逐字识别内容，也不能保证 100% 召回单个字的差异——一个字丢在长句里时，宽度与面积的变化可能落在容差内，此时靠 `superscript_raised` 或 SVG 级 `scripts` 检查兜底。删掉整个 `<text>` 节点会被 `ink_present`/`bbox` 抓到；删掉一个上标 `tspan` 会被 `superscript_raised` 抓到（`components()` 坐标已改为裁剪相对，候选连通域限定在上标 x 窗口内）。

## 3. 参考渲染器与字体回退

参考画布用 Pillow + 字体栈（Linux 的 Noto CJK / DejaVu，Windows 的微软雅黑 / Arial）绘制同一字符串。换机器、换字体后基线宽度会变，需要重跑 `selftest/run_raster_negative.py` 确认容差仍成立。SVG 本身仍只写字体族名与回退链，不嵌字体。缺字检查走 FreeType charmap，字体文件全部不可读时才退化为 Pillow 的 `.notdef` 掩膜比对。

## 4. 语言检查判的是"语言集合严格相等"，不是翻译质量

`languages/label:<id>` 与 `languages/case` 期望集合来自 `spec.required_languages(case["language_version"])`，实际集合由 SVG 的 `data-lang` 汇总。`language_version="en"` 的案例里出现中文行就判失败（实测：双语输出冒充 en-only，失败名单 `languages/label:L1..L4` + `languages/case`，detail 为 `extra: ["zh"]`）。但它不判断译得对不对，也不判断用词是否地道。

## 5. 长标签的极端情况

全部字号档位都放不下时，取最小档 + 允许第三行，并写 `label_at_min_size:<id>` 与 `layout_overflow_requires_human`。此时文本可能仍超出框体，`layout/overflow_free` 与 `<label_id>` 框内检查会判失败并如实反映；负例实测结果 `fail`、`layout_readability=fail`。

## 6. 双语顺序固定

默认中文在上、英文在下（`typography.bilingual_order`），两侧同字号。英文在左、中文在右的版式需要扩展 `layout_solver`，当前不支持。

## 7. 字宽：真实度量为准，估算逐字符累加

有字体文件时 `lib/textmetrics.py` 走 `freetype:<file>`，`text_width_safety` 固定为 1.0；找不到字体时退回
`CHAR_WORST` 逐字符累加，不再乘 1.15 这类全局系数。与题 A 共用同一份实现与同一份
`font_metrics_report.json`；real/table 比值只作回归检查，不是安全系数。

## 8. naive 基线含一项"无区分度"的指标

`gain_report.json` 的 naive 臂是受控模拟（逐词直译 + 固定 10pt + 单行），与 skill 臂同为本机确定性脚本管线，无真实 Agent 臂：报告写 `evaluation_mode=non_agent_scripted_baseline`、`agent_arms_executed=false`、`usage_gain_is_agent_gain=false`，差值不得当作真实 Agent 或平台增益。默认报告写到包外；本机 v1.1.7 复算的冻结快照在包根 `gain_report.json`（案例 `g04-mock-long-label`：skill 五项全 1.0，naive 文字 0.0、数字符号 0.25、排版容量 0.5、结构 0.8333、语言 1.0），逐字节复现命令见 `USAGE.md`。`language_compliance` 在两臂都是 1.0，且这是**正确结果**：naive 臂只写案例要求的语言，并没有违反语言版本；旧指标（只判断"有没有中文/英文"）语义太弱才是矛盾来源，现已改为精确语言集比较，见包内冻结样例 `selftest/reports/language_report.json`（脚本默认报告写包外临时目录）。`gain_report.json` 对零差值项写 `no_difference_reason`，不用“有差值”包装合规门禁。

## 9. 成绩口径

包内所有数字来自本机实跑（12 次自测、26 项栅格检查、2 个栅格反例、语言正反例、naive 五项指标、位图样例、六节高风险回归 138 项断言），不含也未声称玻尔平台评分。历史内部等权分只用于纵向比较，不把内部口径当平台分。

## 10. v1.1.5 外部验收边界

- 真实位图 `original.png`、真实图像模型与 Agent 视觉读图生成 `labels_plan` 仍未在真实案例上执行，
  属外部 UNVERIFIED 项；包内合成位图与受控模板 NCC 只能证明检查器与管线逻辑。
- 位图上标 `10^6` 的精确字形/上标识别仍建议人工或官方 OCR 复核；模板 NCC 通过不得写成已获得官方 OCR 确认。
- 纯符号 zh 标签（如 `MAPs→MMPs`）免 CJK 仅适用于非普通拉丁词的符号/数字/科学记号；普通英文词
  仍按语言错误失败，不改变 `languages/case` 对语言集合的精确要求。

## 11. v1.1.6/v1.1.7 外部验收边界

- **官方原图（UNVERIFIED）**：截至 v1.1.7，本轮未取得平台 G04-R01～R04 的官方 `original.png`，也未在官方原图上执行位图链路；所有涉及官方图的结论一律标 **UNVERIFIED**，不得写成“官方真实位图已通过”，`official=true` 的位图正例与独立几何核对都不存在。
- **非官方高保真合成探针（`official=false`）**：`selftest/run_highfidelity_bitmap.py`（v1.1.7 起随包可复跑）确定性构造 1600×1200 RGB、1,178,201 字节的非官方合成 `original.png`（渐变+逐像素噪声、2× 超采样抗锯齿细胞/面板/箭头、6 个烧入旧文字框），在包外目录跑 3 轮正例 + 字体回退栈变体 + 3 个负例（各 3 轮）并做独立 numpy 掩膜/SSIM/墨迹行带重算；summary 与 `log_index` 写明 `official=false`，不与官方原图证据交叉引用。
- 合成图上位图正例的 6 个框均为均匀浅底、旧文字为规整印刷体；真实扫描图的底色不均、压缩噪声、旋转/倾斜文字会让矩形擦除留下可见色块，属于 `bitmap_text_erasure_is_rect_patch` 限制本身。
- `text_match` 是模板 NCC（整串 ≥0.85、逐字格 ≥0.55），L2 zh 在合成图上 NCC 0.9716；通过不等于 OCR 识别正确，位图上标 `10^6` 的精确识别仍建议人工或官方 OCR 复核。
- 字体回退只验证“声明栈首位缺失 → 回退到栈内下一可用字体并记录实际文件名”，本机可用的中文字体是 NotoSansCJK-Regular.ttc；Windows(msyh/PingFang) 上的回退路径未在本机实测。
- `font_family` 断言比对的仍是声明栈（写进 SVG 的 `font-family`），实际度量字体记录在 `environment.metrics_backends`，两者不可混写成“渲染字体=首个声明字体”。
- 探针脚本依赖 Pillow、numpy 与 Noto CJK/DejaVu 字体（自动探测路径）；缺任一依赖时以退出码 3 明确报缺，不生成伪造 summary。
