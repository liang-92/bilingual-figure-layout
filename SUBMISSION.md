# SUBMISSION

版本：v1.1.2（包内 `CHANGELOG.md` 同版本）。在 v1.1.1 的通过路径上补 naive 基线与
长标签 Unicode 回归，不改已通过的位图路径。

## 好任务

改字任务的验收有两层：字符级对得上，图形级没被动过。题面还要求语言版本严格匹配、双语排版清楚可读。
难点在于"自验自身"很容易发生：检查脚本读自己刚写出的 SVG，等于验证中间产物，渲染期丢字、字体缺字、
上下标塌陷都发现不了。本题把"独立回读"作为硬要求。

## 好作品

交付 `figure-label-bilingual`，四层证据：

1. **字符层**：`label_check.py` 以 case 为真源重算期望值，逐字符比对（含 `^{}`/`_{}` runs、单位大小写、
   空格），并做结构五项（形状摘要、形状数、箭头数、画布、语言版本）。
2. **语言层**：`languages/label:<id>` 与 `languages/case` 要求语言集合**严格等于**案例要求；
   en-only 案例出现中文行即失败，双语冒充 en-only 会列出 `extra: ["zh"]`。
3. **渲染层**：`raster_check.py` 按 `resvg → rsvg-convert → resvg-py → cairosvg` 探测后端，不依赖
   Edge 或本机字体；按语言块裁剪，与 Pillow + FreeType 参考画布比墨迹存在、宽度比、面积比；
   含上标时比较上标区段与相邻正常区段的顶部。另用 FreeType charmap 逐 code point 查缺字。
4. **交付层**：位图输入交付完整时写 `status=ok`（粗检写 `status_detail` 与 `confidence=coarse`）；只有缺件才写 `partial`，硬失败写 `fail`。
   结构维由掩膜外最大通道差与分块 SSIM 判定；语言与排版维给目标文本/目标框粗检，标 `coarse_pass` 或 `coarse_fail`，不写精确 `pass`。
5. **中间证据层**：`label_audit.json` 记录原文字、目标文字、依据字段/翻译键、动作和逐字符核对；
   `layout_report.json` 记录实测宽高、字号、行数、行距比、overlap、overflow 与
   `fit -> wrap -> shrink -> overflow` 四级轨迹。SVG 的 x/y/font-size 由排版函数返回的 primitive
   直接写入，写完再读回逐项比对；不一致即失败。

公开数据集 manifest 显示 G04-R01～R04 的 `case.json` 的 `input_files[].path` 都是 `original.png`，
`output_contract` 要求 `figure.png` 与 `labels_check.json`。这是 **manifest 推断**，不是下载到四张
`original.png` 后目视确认；真实形态以平台 `/input` 挂载为准。`run_case.py` 可直接接这种
organizer-local 结构：没有模型编辑图时写 `status=partial` 占住契约，提供 `--figure` 后核对
输入/输出 sha256；交付完整且无硬失败写 `status=ok`，粗检写 `confidence=coarse`；硬失败写 `fail`；缺件写 `partial`。

## RUBRIC 覆盖矩阵（五维逐行）

| RUBRIC 维度 | 本包判断 | 可核验证据 | 边界 |
| --- | --- | --- | --- |
| 文字准确 | 部分达成 | `label_audit.json` 逐条给原文字/目标文字/依据/动作/逐字符 diff；`labels_check.json` 给 `exact_text` | 位图输入没有 OCR，字符维只能 NCC 粗检并标 `coarse`，不写精确 pass |
| 语言版本 | 部分达成 | `label_audit.language_profile` 按“汉字 + ≥2 字母拉丁词”判定；`languages/*` 严格集合 | 位图文字层不是真实回读，语言维同为粗检 |
| 排版可读 | 契约级达成 | `layout_report.json` 的框、字号、行数、行距比、overlap、overflow、四级轨迹；SVG 坐标回读 | 真实平台 `original.png` 未下载到，版式只在合成向量/位图上实测 |
| 结构保留 | 契约级达成 | `shape_digest`、形状数、箭头数、画布；位图掩膜外 max_diff/SSIM | 位图结构是像素粗检，不是矢量拓扑证明 |
| 交付合规 | 完全达成 | `contract_guard.py` pass；`compliance_check.py` 八项检查；根路径 `GITHUB_URL.txt` | 只对包内文件与当前 case 契约负责 |

**数字对账**：自测报告写到包外（默认系统临时目录下的
`figure-label-bilingual_selftest/test_report.json`，命令输出会打印实际路径）。`reconciliation` 段每次
按包内实际全部文件重算文件数与字节数，测量对象不排除任何文件；包内不再包含会自我改写的测试报告。

对账口径（包内全部文件）：49 文件 / 342,478 字节。

运行数、案例数、确定性、文件数、字节任一项不一致，`match=false` 且自测退出码非 0；不再区分
`package_match` 与 `match`。


## 好效果

| 项目 | 命令 | 结果 |
| --- | --- | --- |
| 自测 4 案例 × 3 轮 | `python selftest/run_selftest.py` | 12 次运行全过，`deterministic=true`，三个负例与重复 `label_id` 探针按预期报错 |
| SVG 文本与坐标回读 | 包外自测报告的 `evidence_contract` | 4/4 案例通过：`<text>` 保留、`<tspan>` 上下标、x/y/font-size 与 layout primitive 全等、四级轨迹齐全 |
| 两份中间证据 | `label_audit.json` / `layout_report.json` | schema 1.0 + UTC；逐字符 `exact_output_target` 与 overlap/overflow 均为实测 |
| 四级降级 | 包外自测报告的 `degrade_probe` | fit（bilingual）、wrap（long_label）、shrink（9.33px/3 行）各有实测；overflow 记录 `requires_human=true`、`result.status=fail`、`layout_overflow_requires_human` |
| 位图契约 | 包外自测报告的 `bitmap_contract` | 1/1 通过：`label_audit.json`、`layout_report.json`、`figure.png`、`labels_check.json` 均写出，契约 pass |
| 栅格回读 | `python raster_check.py ...` | Linux 实测 en 21/21、bilingual 42/42、long 20/20、mono 16/16 |
| 栅格反例 | `python selftest/run_raster_negative.py` | 删一个上标 `data-script="sup"` tspan、或给同一 tspan 加 `display="none"`，均失败于 `raster/L3/{zh,en}/superscript_raised`；baseline 42/42 pass |
| 缺字反例 | 临时案例加 U+0378 | `glyphs` fail，列出 `{"char":"\\u0378","codepoint":"U+0378"}`，`text_accuracy=fail` |
| 语言反例 | `python selftest/run_language_tests.py` | en-only pass；双语冒充 en-only fail（`languages/label:L1..L4` + `languages/case`） |
| naive 对照 | `python baseline_compare.py --case selftest/cases/long_label.json --workdir <包外>/work --report <包外>/gain_report.json` | skill 五项 1.0/1.0/1.0/1.0/1.0；naive 文字 0.0、数字符号 0.25、排版 0.75、结构 0.8333、语言 1.0；语言项差值为 0 的原因写在 `no_difference_reason` |
| 位图状态 | `run_case.py --case ... --figure ...` | 顶层 `status=ok`（交付完整），`status_detail` 说明文字/语言粗检；`structure_preserved=coarse_pass`，正常合成 max_diff=0、SSIM=1.0 |
| 模板匹配正例 | `MAPs→MMPs 修饰`，36px | 整串 NCC 1.0；逐字 M/A/P/s/→/M/M/P/s/修/饰 全部 1.0 |
| 模板匹配反例 | 输出 `XXXX 0000` | 整串 NCC -0.0404；全部目标字符进 `missing_chars`，`text_accuracy=coarse_fail` |
| 缺上标反例 | 目标 `1×10^{6} 个细胞/mL`，输出缺 `6` | `6` 格 NCC 0.273，整串 0.1697，`text_accuracy=coarse_fail` |
| 投影/描边掩膜 | 72px，2px 描边 + 14px 投影 | 8px 外扩 max_diff=26；`0.20×72≈14px` 外扩 max_diff=1，structure=coarse_pass |
| 包合规 | `python compliance_check.py --package .` | 49 文件 / 342,478 字节，八项全过；无 png/pyc/__pycache__ |
| 提交入口文件 | `Get-Content GITHUB_URL.txt` | 根路径；第一行仓库 URL，第二行 `SKILL.md` |
| 平台契约 | 真实 G04-R01 结构 + 合成 `original.png` | `figure.png` + `labels_check.json` 均写出，`contract=pass`；交付完整写 `status=ok`，四维给粗检并写 `confidence=coarse` |
| 四维达成度 | 对外判断表 | 文字准确、语言版本两维“部分达成”；排版、结构两维“契约级达成”；证据位置见本表各行与包外自测报告；边界见同表各行（位图文字无 OCR，版式只在合成/位图实测） |
| 缺字反例（平台契约） | `labels_plan` 加 U+0378 | 顶层 `status=fail`，`status_detail` 写“文字粗检未过”，`text_accuracy=coarse_fail`，`checks_failed=["L1/zh:U+0378"]` |

本轮在 v1.1.1 基础上补了三件事：naive 基线扩到五项并写明零差值原因、长标签 Unicode 案例进入
4×3 自测、`baseline_compare.py` 的报告路径改为包外并用可复算命令重新生成。此前真实修掉的 12 个缺陷
（`defect_log.md` D19–D30）保留；含一个 P0：`scripts.parse()` 返回 `sup`，栅格检查却按 `super` 判断，上标检查曾是死代码。

未覆盖项：栅格检查不是 OCR，单字差异在长句里可能落在容差内；模板匹配只在合成图上校准，真实 `original.png` 未公开下载到，不能证明真实抗锯齿/投影文本的 NCC 分布。




