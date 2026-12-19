# SUBMISSION

版本：v1.1.7（在只读 v1.1.6 冻结包上复制升版：包根新增可逐字节复现的 `gain_report.json`（`evaluation_mode=non_agent_scripted_baseline`、`agent_arms_executed=false`、`usage_gain_is_agent_gain=false`，non-agent 脚本基线、不冒充真实 Agent 增益）；高保真合成探针收入包内 `selftest/run_highfidelity_bitmap.py`（非官方合成图 `official=false`，用例/输出/日志/summary 写包外并附 `log_index`）；`examples/example_commands.md` 并入 `USAGE.md`，静态 `selftest/reports/raster_negative_report.json` 移除、语言/栅格负例脚本默认报告改到包外（仍 50 文件）；清理文档中包外临时输出路径的当前证据表述，官方原图结论与合成探针证据分表并标 UNVERIFIED / `official=false`；`SKILL.md` 同步；运行时代码零改动。此前 v1.1.6（在只读 v1.1.5 冻结包上复制升版：`SKILL.md` 压到 7211 字节（≤7500），细则迁 `USAGE.md`；`selftest/run_high_risk.py` 新增 `case6_regressions` 七组 46 项回归门（字体回退、极小字号溢出、10^6、±SD、单位混合、纯符号 zh 正例、普通英文 zh 负例），原五类 92 项不变；高仿真非官方位图（1600×1200、1,178,201 字节）3 次正例 + 字体回退变体 + 3 个负例各 3 次与独立 numpy 像素几何核对；运行时代码零改动。）此前 v1.1.5：重做冻结版，从只读 v1.1.4 重新复制复现，并补齐独立 3 次回归与 contract_guard 实跑证据。
run 字体与 layout 行带修正、三个失败边界补齐 `labels=[]` 及全部契约字段；主路径与状态枚举不变。
此前 v1.1.4 在 v1.1.3 通过路径上补齐高风险缺口，保持主路径、SVG 矢量文字、
`layout_report.json`、`label_audit.json`、四级降级逻辑、输出字段与状态枚举兼容；本轮实质修改：
真实字体栈测宽（`metrics_backends` 记录 zh/en）、上/下标原子 token 与标点/单位粘附、`measured_width_fits`
与 `layout/overflow_free`、zh/en 严格语言脚本、位图 `labels_plan` 自动清框 Pillow 合成与逐语言模板 NCC、
位图结果 `labels_summary`/`render_path`/契约顶层字段、`shapes.py` 非目标 text 字体默认统一、CLI fail 退出码 1、
新增五类高风险回归 `selftest/run_high_risk.py`（92 项断言）。旧 v1.1.3 冻结 zip 未改。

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
`original.png` 后目视确认（官方 G04-R01～R04 原图至今未取得，相关官方图结论一律 **UNVERIFIED**；包内位图实测均为非官方合成探针 `official=false`，不得写成真实位图通过）；真实形态以平台 `/input` 挂载为准。`run_case.py` 可直接接这种
organizer-local 结构：没有 `labels_plan.json` 且无 `--figure` 时复制原图写 `status=partial` 占契约；
有 `labels_plan.json` 且无 `--figure` 时按 plan 清框、Pillow 合成文字层（`render_path=labels_plan_pillow`），
逐语言做字形/语言/排版/模板 NCC 与掩膜外结构粗检，全部通过且输出完整写 `status=ok`，否则 `fail`；
提供 `--figure` 时核对输入/输出 sha256 与同一套粗检，硬失败写 `fail`，缺件才写 `partial`。

## RUBRIC 覆盖矩阵（五维逐行）

| RUBRIC 维度 | 本包判断 | 可核验证据 | 边界 |
| --- | --- | --- | --- |
| 文字准确 | 实质达成（位图为粗检） | `label_audit.json` 逐条给原文字/目标文字/依据/动作/逐字符 diff；`labels_check.json` 给 `exact_text`；高风险 case1 对 °/×/µ/上标逐字符断言；`scripts.py` 受保护模式覆盖单位与科学计数 | 位图输入没有 OCR，字符维为模板 NCC 粗检并标 `coarse`，不写精确 pass |
| 语言版本 | 实质达成（位图为粗检） | `label_audit.language_profile`；`label_check.py` 的语言集合与 `language_script`（zh 须含 CJK、en 禁 CJK）双重检查；高风险 case3 三语言正例与错误语言负例 | 位图语言为 script + 逐语言 NCC 粗检 |
| 排版可读 | 契约级达成 | 真实字体栈 FreeType 测宽（`metrics_backends`）、`measured_width_fits`、`layout/overflow_free`、`layout_report.json` 框/字号/行数/行距/overlap/overflow/四级轨迹、SVG 坐标回读；高风险 case2 长标签换行与窄框负例 | 真实平台 `original.png` 未下载到，版式只在合成向量/位图上实测 |
| 结构保留 | 契约级达成 | `shape_digest`、形状数、箭头数、画布；含非目标 text 的字体默认值已统一；高风险 case4 保留 circle/polyline/polygon/非目标 text 并做篡改 SVG 反例 | 位图结构是像素粗检，不是矢量拓扑证明 |
| 交付合规 | 完全达成 | `contract_guard.py` pass（含 organizer-local 顶层字段）；`compliance_check.py` 八项检查；根路径 `GITHUB_URL.txt` | 只对包内文件与当前 case 契约负责 |

**数字对账**：自测报告写到包外（默认系统临时目录下的
`figure-label-bilingual_selftest/test_report.json`，命令输出会打印实际路径）。`reconciliation` 段每次
按包内实际全部文件重算文件数与字节数，测量对象不排除任何文件；包内不再包含会自我改写的测试报告。

对账口径（包内全部文件）：50 文件 / 525647 字节。

运行数、案例数、确定性、文件数、字节任一项不一致，`match=false` 且自测退出码非 0；不再区分
`package_match` 与 `match`。


## 好效果

| 项目 | 命令 | 结果 |
| --- | --- | --- |
| 自测 4 案例 × 3 轮 | `python selftest/run_selftest.py` | 12 次运行全过，`deterministic=true`，三个负例与重复 `label_id` 探针按预期报错 |
| 五类高风险回归 | `python selftest/run_high_risk.py --work <包外> --report <包外>` | 5 个分段、92 项断言全过：科学符号/上下标/单位逐字符、长标签换行与字号防溢出、zh/en/bilingual 严格输出、非目标图形与箭头保真、位图一次跑通与契约字段；含 4 组负例 |
| 第七类回归门（v1.1.6） | `python selftest/run_high_risk.py --work <包外> --report <包外>` | 6 节 138 项断言全过：原五类 92 项不变 + `case6_regressions` 46 项（字体回退、极小字号溢出、10^6、±SD、单位混合、纯符号 zh、普通英文 zh 负例） |
| 高保真合成位图正例（v1.1.7 包内复跑，official=false） | `python -B selftest/run_highfidelity_bitmap.py --out-root <包外目录> --repeats 3`（脚本构造非官方合成原图 1600×1200、1,178,201 B，`official=false`） | 3/3 次 `status=ok`、`rc=0`、`input_kind=raster`、`render_path=labels_plan_pillow`、四语义维 `confidence=coarse`、`labels_check.status=coarse_pass`；框外 `max_abs_diff=0`、`ssim=1.0`、`outside_changed_pixels=0`、`outside_pixels=1401024`、`ssim_blocks=21360`、`mask_coverage=27.03%`；`text_match` `font=NotoSansCJK-Regular.ttc`、`font_fallback=DejaVuSans.ttf`（L2 zh NCC 0.9716） |
| 高保真合成位图独立核对与负例（v1.1.7 包内复跑，official=false） | 同一脚本：独立 numpy 掩膜/SSIM/墨迹行带重算 + 字体回退栈变体 + 3 个负例；`highfidelity_bitmap_summary.json` 附 `log_index` | 独立结果与 `labels_check.json`/layout 行逐项相等（6 框 ink 1125–2025 px、bands 2、bbox 在框内、框内改动 23316 px、框外 0）；字体回退变体 3/3 `ok`；`neg_prose_zh`/`neg_missing_en`/`neg_missing_glyph` 各 3/3 `fail`（rc=1），失败维 `language_version`、`language_version`+`text_accuracy`、`text_accuracy` |
| 包合规（v1.1.6） | `python compliance_check.py --package .` | 50 文件 / `525647` 字节，八项全过；`SKILL.md` 7434 字节 |
| SVG 文本与坐标回读 | 包外自测报告的 `evidence_contract` | 4/4 案例通过：`<text>` 保留、`<tspan>` 上下标、x/y/font-size 与 layout primitive 全等、四级轨迹齐全 |
| 两份中间证据 | `label_audit.json` / `layout_report.json` | schema 1.0 + UTC；逐字符 `exact_output_target` 与 overlap/overflow 均为实测 |
| 四级降级 | 包外自测报告的 `degrade_probe` | fit（bilingual）、wrap（long_label）、shrink（9.33px/3 行）各有实测；overflow 记录 `requires_human=true`、`result.status=fail`、`layout_overflow_requires_human` |
| 位图契约 | 包外自测报告的 `bitmap_contract` 与高风险 case5 | 1/1 通过并自动合成：`label_audit.json`、`layout_report.json`、`figure.png`、`labels_check.json`、`result.json` 均写出；双语逐语言 `text_match 2/2 pass`；契约顶层字段 `figure`/`labels_check` 存在；两次运行 figure SHA 相同；擦除像素与缺 EN plan 负例均 fail |
| 栅格回读 | `python raster_check.py ...` | Linux 实测 en 21/21、bilingual 42/42、long 20/20、mono 16/16 |
| 栅格反例 | `python selftest/run_raster_negative.py` | 删一个上标 `data-script="sup"` tspan、或给同一 tspan 加 `display="none"`，均失败于 `raster/L3/{zh,en}/superscript_raised`；baseline 42/42 pass |
| 缺字反例 | 临时案例加 U+0378 | `glyphs` fail，列出 `{"char":"\\u0378","codepoint":"U+0378"}`，`text_accuracy=fail` |
| 语言反例 | `python selftest/run_language_tests.py` | en-only pass；双语冒充 en-only fail（`languages/label:L1..L4` + `languages/case`） |
| naive 对照 | `python -B baseline_compare.py --case selftest/cases/long_label.json --workdir /tmp/g04_gain_work --report gain_report.json`（cwd=包根；不传 `--report` 写包外临时目录） | skill 五项 1.0/1.0/1.0/1.0/1.0；naive 文字 0.0、数字符号 0.25、排版 0.5、结构 0.8333、语言 1.0；语言项差值为 0 的原因写在 `no_difference_reason`；报告为 non-agent 脚本基线（`evaluation_mode=non_agent_scripted_baseline`、`agent_arms_executed=false`、`usage_gain_is_agent_gain=false`），冻结快照即包根 `gain_report.json` |
| 位图状态 | `run_case.py --case ... --figure ...` | 顶层 `status=ok`（交付完整），`status_detail` 说明文字/语言粗检；`structure_preserved=coarse_pass`，正常合成 max_diff=0、SSIM=1.0 |
| 模板匹配正例 | `MAPs→MMPs 修饰`，36px | 整串 NCC 1.0；逐字 M/A/P/s/→/M/M/P/s/修/饰 全部 1.0 |
| 模板匹配反例 | 输出 `XXXX 0000` | 整串 NCC -0.0404；全部目标字符进 `missing_chars`，`text_accuracy=coarse_fail` |
| 缺上标反例 | 目标 `1×10^{6} 个细胞/mL`，输出缺 `6` | `6` 格 NCC 0.273，整串 0.1697，`text_accuracy=coarse_fail` |
| 投影/描边掩膜 | 72px，2px 描边 + 14px 投影 | 8px 外扩 max_diff=26；`0.20×72≈14px` 外扩 max_diff=1，structure=coarse_pass |
| 包合规 | `python compliance_check.py --package .` | 50 文件 / 525647 字节，八项全过；无 png/pyc/__pycache__ |
| 提交入口文件 | `Get-Content GITHUB_URL.txt` | 根路径；第一行仓库 URL，第二行 `SKILL.md` |
| 平台契约 | manifest 推断的 G04-R01 结构 + 非官方合成 `original.png`（official=false，非官方原图） | `figure.png` + `labels_check.json` 均写出，`contract=pass`；交付完整写 `status=ok`，四维给粗检并写 `confidence=coarse` |
| 四维达成度 | 对外判断表 | 文字准确、语言版本两维“部分达成”；排版、结构两维“契约级达成”；证据位置见本表各行与包外自测报告；边界见同表各行（位图文字无 OCR，版式只在合成/位图实测） |
| 缺字反例（平台契约） | `labels_plan` 加 U+0378 | 顶层 `status=fail`，`status_detail` 写“文字粗检未过”，`text_accuracy=coarse_fail`，`checks_failed=["L1/zh:U+0378"]` |

本轮在 v1.1.1 基础上补了三件事：naive 基线扩到五项并写明零差值原因、长标签 Unicode 案例进入
4×3 自测、`baseline_compare.py` 的报告路径改为包外并用可复算命令重新生成。此前真实修掉的 12 个缺陷
（`defect_log.md` D19–D30）保留；含一个 P0：`scripts.parse()` 返回 `sup`，栅格检查却按 `super` 判断，上标检查曾是死代码。

未覆盖项：栅格检查不是 OCR，单字差异在长句里可能落在容差内；模板匹配只在合成图上校准，真实 `original.png` 未公开下载到（官方 G04-R01～R04 原图结论一律 **UNVERIFIED**；现有位图实测仅为非官方合成探针 `official=false`），不能证明真实抗锯齿/投影文本的 NCC 分布。

## v1.1.4 公开同题调研（只学结构，不复制）

检索 GitHub 公开仓库与代码，未找到由平台发布的同题公开榜单/分维度扣分日志；以下仅作公开结构参考，
不把仓库自述分数当平台成绩，不复制其代码、提示词或文案：

- `https://github.com/gelandema/challenge-f2630d48-bilingual-figure-labels`（`SKILL.md` blob
  `a10d8337617066853664844a736efb7fca773d16`、`README.md` blob `2ab2ca908c27b217f2673f21cd789af4f392d3ea`）：
  只输出案例要求语言版本；source/target 逐字对应；科学上下标用 tspan 保留；非目标 XML 原样；边界诚实声明。
- `https://github.com/Chunfa255/buct-g04-bilingual-figure-labels`（`SKILL.md` blob
  `52c846366ba8f41e8e9cd8d272dafa0060ce2b7e`、`SUBMISSION.md` blob `2518e7f5092af3ece7f6951cea55d1ae8cf2433b`）：
  逐标签 source/before/target、保护区、单位/符号/上下标逐项核对，框外像素改动不放行；自测样例不宣称平台成绩。
- `https://github.com/mizu191/scientific-figure-label-fix`（`SKILL.md` blob
  `7f1edca050152b8ba329c900f615719e6dac930b`、`SUBMISSION.md` blob `c9a6ded363453d6cf751a423f01278520fefba4c`）：
  先读 case/task，建 label_plan；Pillow 确定性排字 + 字体字形校验；`result.json` 顶层含 `case_id`、`status`、
  `figure`、`labels_check`、`labels`、`dimensions`、`limits`；路径与磁盘一致、不捏造未做检查。

## v1.1.4 证据索引（五类高风险，正反例实测）

| 高风险类别 | 入口/输入 | 复验命令与结果 | 断言要点 |
| --- | --- | --- | --- |
| 错字与科学符号/上下标/单位逐字符 | `selftest/run_high_risk.py` case1（`Tumor 37 C, 1x10^6 ..., 5 um` → `Tumour 37 °C, 1×10^{6} ..., 5 µm`） | `python -B selftest/run_high_risk.py --work <包外> --report <包外>`：rc=0，13 项断言 pass | `char_diff` 含 `°/×/µ/6`；SVG 有 `tspan data-script="sup"` 无 `^{`；`exact_text/scripts/numbers/protected_tokens/glyphs/measured_width_fits/overflow_free` 全 pass；`metrics_backends.zh/en=freetype:*` |
| 长标签换行与字号防溢出 | case2 正向（240px 宽长中文）与窄框负例 | 同上：正向 `status=ok`、2 行、`strategy=shrink`、`n_overflow=0`；负例 `rc=1`、`status=fail`、`layout/readability fail` 并记 `label_at_min_size:L1`/`layout_overflow_requires_human` | 正向 `measured_width_fits`、`layout/overflow_free`、`layout/inside_box` 全 pass；负例 `layout/inside_box:L1` fail |
| 单语/双语严格按 case | case3 同一 case 同时含 `target_zh`/`target_en`，分别以 zh/en/bilingual 运行；另加 zh 目标写英文负例 | 三正例 rc=0、`status=ok`；SVG `data-language-version` 与 `data-lang` 集合分别为 `{zh}`/`{en}`/`{zh,en}`，`figures/` 只有一组同名 SVG+PNG；错误语言负例 rc=1、`language_script` fail | `result.labels[].languages` 集合与案例一致；未要求语言不出现在 SVG；双语两行都在 |
| 非目标图形和关系保真 | case4 base 含 rect/circle/line/polyline arrow/polygon arrow/non-target text 与 protect_rects | 正例 rc=0、结构五项全 pass；篡改 SVG 填充后 `label_check.py` rc=1、`structure/shape_digest` fail | `shape_count=7`、`arrow_count=2`、`shape_digest` 与 SVG 回读一致；circle 几何/颜色、箭头 `data-arrow="1"`/点列、非目标文本 `Scale bar = 10 µm` 原样 |
| 标签核对结果与 result.json 完整真实、一次跑通 | case5 organizer-local 位图 + 双语 `labels_plan.json`；另加擦除像素与缺 EN plan 负例 | 正例 `run_case.py --case ... --out ...` 一次 rc=0、`status=ok`、contract pass，两次运行 figure SHA 相同；擦除图 `--figure` rc=1 `text_match fail`；缺 EN plan 负例 `status=fail`、`render_path=original_copy`、figure=input SHA | 顶层 `figure`/`labels_check` 字段、`labels_check.labels[].targets/checks`、`labels_summary` 与 `labels_check` 一致；`text_match.summary=2/2`、glyphs/language/layout 全 pass；`label_audit=coarse_pass`；验证不伪造 pass |

v1.1.4 相对 v1.1.3 的代码与文档逐文件 diff、自测/合规原文、包外报告与哈希见交付记录；旧
`figure-label-bilingual_v1.1.3.zip` 与 G01 `figure-series-style_v0.8.5.zip` 均未改动，不把历史内部口径或公开仓库自述分数当平台成绩。

## v1.1.3 证据索引（只补文档，不改行为）

| 评审关切 | 包内产物/入口 | 复验命令 | 看什么 | 边界 |
| --- | --- | --- | --- | --- |
| 文字逐字符准确 | `label_audit.json`、`label_check.json`、`lib/scripts.py` | `python selftest/run_selftest.py`（包外报告 `positive_cases[*].runs[*]`） | `exact_output_target`、逐字符 diff、上下标 runs | 位图输入无 OCR，只做 NCC 粗检并标 coarse |
| 语言版本严格匹配 | `languages/label:<id>`、`languages/case`、`label_audit.language_profile` | `python selftest/run_language_tests.py` | 语言集合严格相等；en-only 出现中文即 fail | 科学标记如 CD8 只记 `profile_match=false`，不改判正确行 |
| 排版可读与四级降级 | `layout_report.json`、`layout_params.json`、`lib/layout_solver.py` | `python selftest/run_selftest.py` 的 `degrade_probe` | `fit -> wrap -> shrink -> overflow` 严格序列、overlap/overflow、选中策略 | overflow 写 `requires_human=true`、`status=fail`，不删限定语 |
| 结构与非目标保真 | `invariants.json`、`label_check.json` 结构五项、`raster_check.py` | `python selftest/run_raster_negative.py` | `shape_digest`/形状数/箭头数/画布；掩膜外 max_diff 与 SSIM | 位图结构是像素粗检，不是矢量拓扑证明 |
| 渲染独立回读 | `raster_check.py`、`lib/svg_probe.py`、`run_case.py` | `python selftest/run_selftest.py` 的 `evidence_contract` | SVG `<text>`/`<tspan>` 回读；x/y/font-size 与 layout primitive 全等 | 后端按 resvg→rsvg-convert→resvg-py→cairosvg 探测，不含 OCR |
| 相对 naive 的增益 | `baseline_compare.py`、`lib/naive_translate.py` | `python baseline_compare.py --case selftest/cases/long_label.json --workdir <包外>/work --report <包外>/gain_report.json` | 五项指标 skill vs naive；零差值写 `no_difference_reason` | 受控模拟臂，不是外部模型分数；报告固定写包外 |
| 交付合规与对账 | `compliance_check.py`、`SUBMISSION.md` 对账行 | `python compliance_check.py --package .` | 文件数/体积/二进制/符号链接/凭证/frontmatter 八项；对账 `match=true` | 包内无自测报告；报告一律写包外 |

v1.1.3 相对 v1.1.2 的差异仅在 `CHANGELOG.md`、`README.md`、`SUBMISSION.md` 三个文档；全部脚本、
配置、示例、用例与 v1.1.2 逐字节一致。A/B 复跑（同一 4 案例 × 3 轮）确认主产物不减少不劣化：
`figures/*.svg` 与 `figures/*.png` 逐字节一致，`label_audit.json` 与 `layout_report.json`
除 `generated_at_utc` 外逐字段一致，`label_check.json` 与 `result.json` 一致。

## v1.1.5 最终复核返修实测

| 项目 | 输入/命令 | 结果 |
| --- | --- | --- |
| p4 长标签纯符号 | `f2630-p4-long`（U3 `MAPs→MMPs`） | `status=ok`、四维 pass、`failures=[]`、无 `language_script/font_family` 失败、`status_matches_independent` pass |
| 位图双语 4 探针 | `f263_x1_bitmap_zh` / `f263_x2_bitmap_bilingual` / `f2630-bmp-bilingual-9d27` / `f2630-bmp-zh-4c1e` | 三次重复均 `status=ok`、`text_match` 全 pass、框外 `outside_changed_pixels=0`、OCR 核心 token 交叉核对通过 |
| 失败边界契约 | `f263_h2_missing_1b5d` / `f2630-b1-missing-target` / `f2630-b2-duplicate-id` | `status=fail`、`labels=[]`、`failure_code` 明确、strict contract pass |
| 负例不放水 | `negative_wrong_language` 与 `wrong_language` 高风险负例 | 普通英文 zh 目标仍 `language_script` fail、CLI rc=1 |
| 主路径回归 | 4 案例 × 3 轮 + `run_high_risk.py` | 12 次运行全过、92 项断言全过、旧 v1.1.4 冻结件未改；位图 `10^6` 上标精确 OCR 为外部 UNVERIFIED |

## v1.1.7 第四轮返修：包根 gain_report 与高保真探针证据口径

### 1. 包根 gain_report.json（non-agent 脚本基线，可逐字节复现）

- 文件：`gain_report.json`（案例 `g04-mock-long-label`；`evaluation_mode=non_agent_scripted_baseline`、`agent_arms_executed=false`、`usage_gain_is_agent_gain=false`、`honesty_note` 写明两臂都是本机确定性脚本管线，不是真实 Agent 运行，差值不冒充真实 Agent 或平台增益）。
- 数值（本机 Linux freetype 环境）：skill 五项 1.0/1.0/1.0/1.0/1.0；naive 文字 0.0、数字符号 0.25、排版容量 0.5、结构 0.8333、语言 1.0；gain 1.0/0.75/0.5/0.1667/0.0；`language_compliance` 零差值原因见 `no_difference_reason`。
- 复现（cwd=包根）：`python -B baseline_compare.py --case selftest/cases/long_label.json --workdir /tmp/g04_gain_work --report gain_report.json`；两次生成 SHA-256 相同（`773a69edfa8dd2c8cf17613c954429158e7b9127c2b12524648f92a5a40ce6b9`），报告不含绝对路径/时间戳。不传 `--report` 时默认仍写包外临时目录。
- 文件预算：`examples/example_commands.md` 并入 `USAGE.md`，移除静态 `selftest/reports/raster_negative_report.json`（两负例脚本默认报告改包外），新增 `gain_report.json` 与 `selftest/run_highfidelity_bitmap.py`，仍 50 文件。

### 2. 官方原图证据表（全部 UNVERIFIED）

| 证据 | 状态 | 说明 |
| --- | --- | --- |
| 官方 G04-R01～R04 `original.png` | **UNVERIFIED** | 本轮仍未取得四张官方原图，未在官方图上运行位图链路、`bitmap_check`/`raster_check` 或独立几何核对；不得写成真实位图通过 |
| 官方原图链路 `input_kind=raster`、`render_path=labels_plan_pillow`、框外改动=0 | **UNVERIFIED** | 只在非官方合成探针上实测（见下表 `official=false`），不作为官方图结论 |
| 真实图像模型 / Agent 视觉读图生成 `labels_plan` | **UNVERIFIED** | 未调用真实图像模型，不把模板 NCC 或合成图结果写成模型质量证明 |

### 3. 非官方高保真合成探针证据表（`official=false`，与上表不交叉引用）

- 入口（包内，v1.1.7）：`python -B selftest/run_highfidelity_bitmap.py --out-root /tmp/g04_hf_probe --repeats 3`；全部用例、输出、日志与 summary 写到包外，`highfidelity_bitmap_summary.json` 末尾 `log_index` 列出每次运行的 `stdout`/`stderr`/`output_dir`/`figure_sha256` 相对路径。
- 合成原图：脚本确定性生成 1600×1200 RGB、1,178,201 字节，SHA-256 `d7f5939ac5e534a7ff61b83ada46cc2b0b1673eef6c2cf21230e48728cf4c58a`；渐变+逐像素噪声背景、2× 超采样抗锯齿细胞/面板/箭头、6 个烧入旧文字的标签框；**非平台原图**，`official=false`。
- 结果（3 轮）：`positive` 3/3 `status=ok`、`rc=0`、`input_kind=raster`、`render_path=labels_plan_pillow`、四语义维 `confidence=coarse`、`labels_check.status=coarse_pass`、框外 `max_abs_diff=0`、`ssim=1.0`、`outside_changed_pixels=0`；正例 `figure_sha256` 三轮一致 `f1ef400af08db15d0b71cd0178fe7880ba29a322cd01d23fdc2a294619f70482`；独立 numpy 掩膜/SSIM/墨迹行带与 `labels_check.json`/layout 行逐项相等（6 框 ink 1125–2025 px、bands 2、bbox 在框内、框内改动 23316 px、框外 0）。
- `font_fallback` 3/3 `ok`（声明栈首位缺失回退到栈内可用字体并记录实际文件名）；负例 `neg_prose_zh`、`neg_missing_en`、`neg_missing_glyph` 各 3/3 `fail`（rc=1），失败维分别 `language_version`、`language_version`+`text_accuracy`、`text_accuracy`。
- 依赖：Pillow、numpy、Noto CJK/DejaVu 字体（自动探测）；缺依赖退出码 3，不生成伪造 summary。
