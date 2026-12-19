# 缺陷记录

级别：P0 结构/交付不可用，P1 维度失分，P2 可读性/维护性。P0 与 P1 必须清零才可交付。

> 说明：表中 `runtime_out/...` 等路径均为历史外部运行记录（未随包），不充当当前包内验收依据；涉及 G04-R01～R04 官方 `original.png` 的历史描述一律按外部未验证看待（v1.1.7 起官方原图结论统一标 UNVERIFIED，包内位图实测仅指非官方合成探针 `official=false`）。

| ID | 级别 | 现象 | 证据 | 修复 | 复测 |
| --- | --- | --- | --- | --- | --- |
| D1 | P0 | 结构检查把 `<tspan>` 当成图形：`shape_count` 12 vs 9，`shape_digest` 不等，双语案例必然判失败 | `runtime_out/bilingual/label_check.json` 首次运行 `structure/shape_count exp=9 act=12` | 探针跳过 `tspan/title/desc/metadata` 与根 `<svg>` 节点 | 重跑：`shape_count` 一致；`arrow_count=2` 保持 |
| D2 | P0 | 形状摘要两侧键名不同（case 用 `w/h`，SVG 用 `width/height`，且带 `data-` 前缀），规范化前摘要永远不等 | `mono_zh` 首次 `shape_digest` 不等，逐字段 diff 显示仅 `index`、随后是 `w` vs `width` | 新增 `lib/shapes.py`：统一键名校验/取整/排序后取 SHA-256，`spec` 与 `svg_probe` 共用 | 三个正例 `structure/shape_digest` 全等 |
| D3 | P1 | 检查脚本读输出目录里的 `label_diff.json` 作为期望值，导致 naive 基线"自己验证自己"，两臂文字准确率都 1.0 | `baseline_compare` 首次输出 `skill.text_accuracy=1.0, naive.text_accuracy=1.0, gain=0.0` | 期望值一律由 `case` 重算；输出目录里的表降级为一致性证据，新增 `artefacts/label_diff_matches_case` 检查 | 重跑：naive 0.1944、skill 1.0；naive 结构保真 0.8333 由该检查产生 |
| D4 | P0 | base 图形里的面板文字（`a)`）`fill` 缺省为 `none`，PNG 预览抛 `ValueError: unknown color specifier: 'none'`，整个案例渲染中断 | `mono_zh` 首次运行 traceback（`PIL/ImageColor.py`） | 文本基元默认墨色 `#111827`（写 SVG 与 PNG 一致），`shapes.canonical` 对 text 的 `NONE` 同样归一为墨色 | 重跑 `mono_zh` pass；`shape_digest` 两侧一致 |
| D5 | P2 | 探针读取 base 文字时漏掉 `data-panel-id`，导致 `mono_zh` 的 `shape_digest` 不等（`panel_id: a vs null`） | 逐字段 diff 输出 `panel_id case=a svg=None` | 探针 base 文字分支补 `data-panel-id` 与 `fill` | 重跑 pass |
| D6 | P1 | CJK 断行把数字与单位拆开：`37` 留在上一行、`°C` 落到下一行，真实排版里属明显错误 | `runtime_out/long_label` 修复前 PNG：中文行尾为"pH 7.4, 37"、下一行起首 `°C` | `_token_stream()` 增加粘合规则：`°`/`%`/右括号/中文收尾标点并入前一 token | 重跑：`37 °C` 同行；`exact_text` 不受影响（换行不改变字符序列） |
| D7 | P2 | PNG 预览里上标与前面的字形重叠（`1×10⁶` 显示成 `1×¹0⁶`），因为预览用估算宽度推进光标 | `runtime_out/bilingual` 修复前 PNG 右下面板 | 预览改用 `draw.textlength()` 的真实字体宽度推进，估算仅作兜底 | 重跑预览：`1×10⁶ 个细胞/mL` 正常 |
| D8 | P2 | 负例期望字符串写错：fixture 缺的是 `target_en`，测试里却断言报错含 `requires target_zh`，导致自测误报失败 | `selftest` 首次 `negative_missing_translation.json: status=fail`，`raised` 实际为 `requires target_en` | 修正测试期望（校验逻辑本身正确，不改） | 自测三负例全 pass |

## 复测汇总

- `selftest/run_selftest.py`：3 案例 × 3 轮 = 9 次，`deterministic=true`，`status=pass`；负例 3/3 按预期
  （`requires target_en`、`must be positive`、`language_script` 失败）。
- `label_check.py`：双语 8 个目标、单语中文 3 个、长标签 4 个，`exact_text/scripts/numbers/
  protected_tokens/font_family/font_size_ladder` 全过；结构五项全等；布局无重叠、全部在框内。
- `baseline_compare.py`：skill 1.0/1.0/1.0/1.0；naive 0.1944/0.8333/0.8333/1.0。
- `compliance_check.py`：六项全过，见 `reports/compliance_report.json`。
## 第二轮评审后的修复（D9–D14）

评审指出"题 B 仍在自验自身""语言维度逻辑矛盾""栅格反例没闭环"。以下条目全部有可复跑证据。

| ID | 级别 | 现象 | 证据 | 修复 | 复测 |
| --- | --- | --- | --- | --- | --- |
| D9 | P1 | 探针读自己写出的 SVG `text` 节点，等于验证中间产物：渲染期丢字、字体缺字、上下标塌陷都发现不了 | 旧 `label_check.py` 只有 SVG 级 `exact_text`，无独立栅格通道 | 新增 `raster_check.py`：Edge headless 栅格化最终 SVG，按语言块裁剪（`block_tops` + 行高），与 Pillow 参考画布比墨迹存在、宽度比、面积比、上标抬升 | 双语案例 26 项全 pass（`runtime_out/b_bilingual/raster_check.json`） |
| D10 | P1 | 语言维度逻辑矛盾：`negative_wrong_language` 三例全过，naive 臂 `language_compliance` 却是 1.0。旧指标由 `font_family`+`language_script`（"有没有中文"）算出，en-only 案例喂双语也能过 | `baseline_compare.py` 旧 `rates()` | 结论：naive 臂**并未违反语言版本**（只写要求语言），1.0 成立，矛盾源于旧指标语义。`label_check.py` 新增 `languages/label:<id>` 与 `languages/case`，期望来自 `spec.required_languages()`，实际由 SVG `data-lang` 汇总；`baseline_compare.rates()` 改用新指标 | `selftest/run_language_tests.py`：en-only 输出 pass；双语冒充 en-only（改写 `data-language-version="en"`）fail，失败名单 `languages/label:L1..L4` + `languages/case`，detail `extra: ["zh"]`。报告 `selftest/reports/language_report.json` |
| D11 | P1 | 栅格反例长期不闭环：删掉上标 `tspan` 后检查仍 pass。原因有三：宽度容差 0.85–1.18、面积容差 0.70–1.45、`superscript_lift` 阈值 0.85（正常字形顶距基线已约 0.99×size，无区分力） | `selftest/reports/raster_negative_report.json` 旧版 `summary.status=fail` | 换成按上标区段定位的 `superscript_raised`：用参考画布的 run 位置映射到栅格，比较上标区段顶部与相邻正常区段顶部，要求抬升 ≥ 12% 字号；参考画布按真实 advance 宽生成避免裁切 | `drop_superscript_tspan` 与 `hide_superscript_render_only`（`display="none"`，字符仍在文件里、仅浏览器不画）都失败于 `raster/L3/{zh,en}/superscript_raised`；baseline pass，报告 `status=pass` |
| D12 | P0 | 真实缺陷：`scripts.parse()` 返回的 script 值是 `sup`/`sub`，`raster_check.py` 却按 `"super"` 判断，导致上标检查从未执行（检查数固定 24，上标分支死代码） | 检查总数在补 `superscript_raised` 后仍为 24；单测 `scripts.parse("x^{10}")` 返回 `{'script': 'sup'}` | 改为 `in ("sup", "super")`，参考渲染偏移同步修正 | 检查数 24 → 26，L3 两条 `superscript_raised` pass（rise_ratio 0.188） |
| D13 | P1 | 位图输入没有 `status`，`label_check` 直接退出（`no SVG artefact to check`），等于位图场景无法产出 result.json | `run_case.py --base-image` 首次运行 `SystemExit 1` | `run_case.py` 增位图分支：`status=raster_no_structure_check`、`input_kind=raster`、四维 `not_checked`、`limits` 追加同名项、`raster_probe` 用 Pillow 独立打开 | `runtime_out/b_bitmap/result.json`：`status=raster_no_structure_check`、`raster_probe={size:[1120,640], mode:RGB, has_alpha:false, readable:true}` |

### 栅格检查的口径

`raster_check.py` 不是 OCR：它验证"同一字符串在两个独立渲染器下的几何是否一致"，能抓渲染期丢字、错字导致的宽度突变、上下标塌陷；单字差异在长句里可能落在容差内，此时由 SVG 级 `scripts` 检查兜底。这一点写在 `LIMITS.md` 第 2 节。

## 第四轮修复（D14–D17）

| ID | 级别 | 现象 | 证据 | 修复 | 复测 |
| --- | --- | --- | --- | --- | --- |
| D14 | P0 | 平台真实 `case.json` 是 organizer-local-v1：`input_files[]` 有 `original.png`，`output_contract` 直接要求 `figure.png` 与 `labels_check.json`，没有 `labels[]` / `language_version`。旧 `run_case.py` 会 `spec_error`，一个案例都跑不起来 | 公开数据集 G04-R01～R04 的 `case.json` | `run_case.py` 新增 organizer-local 分支：原样复制 `original.png` 成 `figure.png`，写 `labels_check.json` 与 `result.json`，状态 `needs_text_edit`，不冒充通过 | `runtime_out/g04_platform_contract/out`：`contract=pass`，`figure.png`、`labels_check.json` 均存在 |
| D15 | P0 | `contract_guard` 只认 `required_fields`/`fields`，不认 `{figure:{type:path,value:figure.png}}` 这种 path 描述符，真实契约会被当成默认契约 | 真实 `case.json.output_contract` | 识别 path 描述符，逐项检查 `result.artefacts` 与输出根文件是否存在 | 上述真实结构 `contract=pass` |
| D16 | P1 | 位图结果只写 `figures/<case>.png`，没有平台要求的 `figure.png` 与 `labels_check.json` | 真实契约要求 | 位图分支复制到输出根 `figure.png`，从 `layout` 与 `bitmap_check` 生成 `labels_check.json`；`artefacts` 用相对路径 | `runtime_out/b_bitmap6`：两文件存在，`delivery_compliance=pass` |
| D17 | P1 | 模型编辑图只要传给 `--figure` 就被当成完成，哪怕与输入字节相同 | `edited.png` 首测与输入同哈希仍写 `model_figure_sealed` | 同时记录输入/输出 sha256 与 `changed_from_input`；相同则仍写 `needs_text_edit` 并记 `provided_figure_is_byte_identical_to_input`；有 labels_plan 时跑掩膜外像素比对，失败写 `model_figure_sealed_with_structure_fail` | 同图重测：`status=needs_text_edit`；掩膜外单像素改洋红：`structure_preserved=coarse_fail`，`max_abs_diff=255` |

| D18 | P0 | 上标栅格反例实际未闭环：`superscript_raised` 把 `components()` 的裁剪坐标当成画布绝对坐标，`baseline` 未减 `crop[1]`，抬升量被算成 236px，任何小连通域都能通过；删除 `data-script="sup"` 的 tspan 后检查仍 pass | `selftest/reports/raster_negative_report.json` 修复前 `removed` 非空但 `status=pass`、`superscript_top=0` | `baseline_crop = baseline - crop[1]`；候选连通域限制在参考 run 映射出的上标 x 窗口内；高度 ≤0.70em、宽 ≤1.20em、顶部高于基线 0.30em；抬升阈值 0.25em | `drop_superscript_tspan` 与 `hide_superscript_render_only`（`display="none"`）均失败于 `raster/L3/{zh,en}/superscript_raised`；baseline 42 项全 pass；`run_raster_negative.py` 退出码 0、`summary.status=pass` |

## 第五轮修复（D19–D26）

| ID | 级别 | 现象 | 证据 | 修复 | 复测 |
| --- | --- | --- | --- | --- | --- |
| D19 | P1 | 把“四例全位图”写成已确认；实际只拿到公开 `case.json` 清单 | `input_files[].path=/input/original.png`，`public-manifest.json` 只登记 case.json，无图片本体 | 全部文档改为 **manifest 推断**，不写已确认；真实形态以 `/input` 为准 | 报告与 SKILL 检索无“已确认全位图” |
| D20 | P1 | 掩膜固定外扩 8px，带 2px 描边 + 14px 投影的标签边界残留 | 72px 标签：8px 时 `max_abs_diff=26`；14px 时 1 | 外扩改 `max(8, 0.20*font_size_px)`，72px 得 14px | `g04_shadow_mask/out2`：`mask_padding_px=14`，structure=coarse_pass |
| D21 | P1 | 位图文字准确只能验“自己画的意图”，没有独立回读 | 旧 `text_accuracy` 只读目标文本表 | `bitmap_check.text_match()`：整串 NCC≥0.85、逐字 NCC≥0.55、上标单独格；纯 Pillow/FreeType | 正例整串/逐字 1.0；`XXXX 0000` 整串 -0.0404；缺上标 `6` 格 0.273 |
| D22 | P2 | 位图 result.json 的 alpha 依据写成“平台未要求透明”，属于推断 | 旧 `image_probe` | 改为跟随输入 `original.png` 的 alpha：源 RGBA 出 RGBA，源 RGB 出 RGB；`alpha_basis` 记录 source/output mode | `out_env`：source_mode=RGB、output_mode=RGB、alpha=false |
| D23 | P2 | SKILL.md 8,259 字节，超过 8KB，合规七项挂 frontmatter | `compliance_check.py` | 压缩到 8,183 字节；文件仍 47 | 七项全过，47 文件 / 287,277 字节 |
| D24 | P1 | 顶层 `status` 自造 `model_figure_sealed` / `model_figure_sealed_with_text_fail` / `raster_coarse_check` 等值，平台枚举不确定时可能违约 | 旧 `run_case.py` 各分支 | 顶层只用 `ok`/`partial`/`fail`；语义钉在交付完整性，粗检拆到 `status_detail` 与 `dimensions[].confidence` | `out_env`：`status=ok`（交付完整）、`status_detail` 人话；缺字样例 `status=fail`、`failures=["glyphs","text_match"]` |
| D25 | P1（口径） | 用自建 70 分低于 75 作为不提交理由，推理链不成立 | 平台四维题没有公开 100 分拆解 | 对外判断改四维达成度表：文字/语言两维部分达成，排版/结构两维契约级达成；按现形态提交，证据见 SUBMISSION | 报告附四行表；不再写预测分数 |
| D26 | P1 | 顶层 `status=partial` 同时表示“交付不完整”和“交付完整但检查粗”，横向看会被读成“这包没做完” | G01 manifest 的 partial 与 G04 主证据的 partial 语义不同 | 语义钉死为交付完整性：G04 主证据改 `status=ok`，粗检写 `status_detail` 与 `dimensions[].confidence=coarse`；G01 manifest 仍 `partial` | `out_env`：`status=ok`、四维 `confidence`；缺字样例仍 `fail` |
| D28 | P0 | 47 文件包缺题面硬要求的 `GITHUB_URL.txt`；challenge-f2630d48 第 33、63 行要求该文件，缺它直接损失“交付与配置合规” | 包根目录 47 文件清单无 `GITHUB_URL.txt` | 根目录新增两行：`https://github.com/liang-92/bilingual-figure-layout`、`SKILL.md`；版本升 v1.0.1 | 48 文件；`GITHUB_URL.txt` 60 字节、两行；合规扫描通过 |

## 自评（第五轮口径）

**内部口径，仅供纵向比较，不是玻尔平台分。** 四个平台维度各 25 分是自造等权；平台没有给本题维度
权重。调研来源也修正为 **manifest 推断**：公开 `case.json` 的 `input_files[].path` 都是
`/input/original.png`，`public-manifest.json` 只登记 `case.json`，没有图片本体；不能写成“已确认全位图”。

| 维度 | 内部得分 | 依据 | 对标 85 的缓冲 |
| --- | --- | --- | --- |
| 文字准确 | 18 / 25 | 矢量路径 15 个语言目标逐字符一致；位图新增模板匹配（整串 NCC 0.85、逐字 NCC 0.55、上标单独建格）+ 缺字检测。合成正例 1.0、错误文本 -0.0404、缺上标 0.273；真实 `original.png` 未拿到 | 17 |
| 语言版本 | 19 / 25 | 矢量路径精确语言集；位图用目标 script + 模板 NCC + glyph charmap；不是 OCR，不能证明未登记文字 | 17 |
| 排版清楚易读 | 17 / 25 | 位图目标框墨迹、行带数、框内判定；缺字检测顺带排除豆腐块；真实字体/真实案例未复核 | 15 |
| 非目标图形与关系不变 | 22 / 25 | 掩膜外最大通道差 3/255 + 8×8 分块 SSIM 0.995；外扩 `max(8, 0.20*font_size_px)`；72px 描边+投影样例 8px 残留 26、14px 降到 1 | 21 |
| **合计** | **76 / 100** | 三项补强后，文字/语言/结构均可判到像素层；排版仍是粗检 | **70** |

保守值 70 的算法：文字 18→17（真实图 NCC 分布未知，扣 1）；语言 19→17（无 OCR，扣 2）；
排版 17→15（无真实字体复核，扣 2）；结构 22→21（模型大范围重绘风险，扣 1）。70 是四项之和，
不是从 76 随手乘系数。内部 76 只用于前后版本比较；不能拿 80 或 76 当平台线。G04 目标改为稳过 75、接近 80，不追 85。

### 案例形态假设表（内部口径）

| 假设 | 内部得分 | 对标 85 的保守 | 会掉的维度 |
| --- | --- | --- | --- |
| 4 例全矢量 | 89 | 84 | 文字与结构可接近满档；排版扣字体差异，语言扣译法 |
| 2 例矢量 + 2 例位图 | 83 | 77 | 两个位图例的文字/语言各掉 3–4，排版掉 2；结构仍可判 |
| 4 例全位图 | 76 | 70 | 文字/语言/结构可判到像素层，排版仍粗检；模型重绘风险留 1 |

这张表说明：80 不是稳定值，案例形态一变就会落到 77 或 70；平台未给案例形态前，不能把 80 当首提依据。

### 四维达成度表（对外判断）

| 维度 | 当前判定 | 一句依据 | 变成“完全达成”还差什么 |
| --- | --- | --- | --- |
| 文字准确 | 部分达成 | 模板 NCC + 缺字检测只覆盖已知目标串，不是 OCR；反例能抓错字/缺上标，但不能证明任意文字都对 | 真实图像上的独立 OCR 或逐字符回读，不依赖“知道自己画了什么” |
| 语言版本 | 部分达成 | 目标 script + 同一目标串的模板匹配，不能证明未登记语言或译法正确 | 逐语言 OCR/译法核验，或按语言分别建参考串 |
| 排版清楚易读 | 契约级达成 | 目标框内、墨迹>0、行带数≤期望+1；当前契约要求的可判项都有 | 真实字体/行高的平台语义复核；这是精度余量，不是结构性缺口 |
| 非目标图形与关系不变 | 契约级达成 | 掩膜外逐像素最大差、8×8 SSIM、动态外扩 `max(8,0.20*font_size_px)` 都已覆盖 | 真实模型大范围重绘的分布校准；当前掩膜已覆盖已知标签区域 |

对外按现形态提交，不是“等补到 85 再交”：上表里**文字准确、语言版本两维部分达成**，排版、结构两维契约级达成；证据位置见 `SUBMISSION.md` 与包外自测报告。

未闭合项（逐条列出）：

1. 真实位图案例的 `original.png` 没有公开下载到；只拿到 `case.json` 的输入清单、哈希与输出契约。全位图是 **manifest 推断**，不是文件目视确认。
2. 图像模型未在真实案例上执行；顶层 `ok` 只表示交付完整且无硬失败，`status_detail` 与 `confidence=coarse` 已写明未改文字/粗检，不冒充精确完成。
3. 模板匹配阈值 0.85/0.55 只在合成微软雅黑图上校准；真实抗锯齿、投影、描边文本的 NCC 分布未知。
4. 非目标区域阈值 3/255 与 SSIM 0.995 是自定，平台未公开阈值；位图排版仍是粗检，不是 OCR。
5. 公开提交里 G04 有大量 100.0，但那是 Harbor 自动分，不能当本题人工质量分。
6. SKILL.md 控制在 8,183 字节（<8KB），包 48 文件（含 `GITHUB_URL.txt`）；再加文档就会顶到 50 上限，后续只许合并。

## 第六轮修复（D26–D30）

| ID | 级别 | 现象 | 证据 | 修复 | 复测 |
| --- | --- | --- | --- | --- | --- |
| D26 | P1 | 排版决策只在 `layout_params.json` 里，没记录实测宽高、overlap/overflow 和四级尝试轨迹，评审无法复核 | 旧输出只有 `layout_params.json` | 新增 `lib/evidence.py`：`layout_report.json` 记录实测框、字号、行数、行距比、overlap、overflow、坐标对账与 `fit -> wrap -> shrink -> overflow` 轨迹 | 双语 4 labels / 4 fit / 4 坐标全等；长标签 W1 行距 17.07 vs 17.06，W2 wrap |
| D27 | P1 | SVG 坐标、字号可能与排版函数返回值不一致（判定一套、渲染另一套） | 旧 `render_labels` 没有坐标回读 | SVG `<text>` 的 x/y/font-size 直接取 primitive；`run_case.py` 写完读回，与 `layout_report.text_primitives` 逐项比对，不等即 fail | 3/3 证据契约案例通过；`coordinates_mismatch=0`，`line_spacing_mismatch=0` |
| D28 | P1 | 语言脚本判据把中文行里的 `CD8` 当英文词，长标签 W1 的 zh 行被误判 fail | `label_audit` 首次 `W1/zh: fail`，`detected_profile=bilingual`，输出文字却与目标完全相等 | `_entry_status` 改为：先要求 `exact_output_target`；`bilingual` 条目要求双语 profile；声明 zh/en 行允许科学拉丁标记，只记 `profile_match=false` | 长标签 4/4 pass，`n_profile_mismatch=1`（W1/zh），不再误判 |
| D29 | P2 | 溢出条目 strategy 仍是 `shrink`，`n_overflow=0`，与 `overflow=true` 矛盾 | 窄框探针首次：`overflow=true`、`strategy=shrink`、`n_overflow=0` | `_strategy_trace` 接收 `overflow_override`，overflow 优先；`n_overflow` 按 entry.overflow 计数 | 窄框探针：`strategy=overflow`、`n_overflow=1`、`requires_human=true`、`limits` 含 `layout_overflow_requires_human` |
| D30 | P2 | `SKILL.md` 加到 9,356 字节，超过 8KB，合规 frontmatter 失败 | `compliance_check.py` `skill_md_too_large:9356` | 压缩到 7,694 字节，把细节留在 README/SUBMISSION；frontmatter 仍只有 name + description | 合规八项全过；文件仍 49 |

## 第九轮修复（D31–D37，v1.1.4）

| ID | 级别 | 现象 | 证据 | 修复 | 复测 |
| --- | --- | --- | --- | --- | --- |
| D31 | P1 | 版式求解未接真实字体测宽，table 估算偏窄导致长英文/中文行存在真实溢出风险 | 旧 `layout_solver` 未调用 `textmetrics.configure`；基线 `environment.metrics_backend=table:builtin`，实测 L1 en table 217.12 vs msyh 241.66、L3 zh table 345.92 vs 392.16 | `lib/textmetrics.py` 增按字体栈 `describe_stack/measure_width`；`layout_solver.py` 按 zh/en 栈真实测宽并输出 `inner_width/measured_widths/metrics_backend`；`result.environment.metrics_backends` 记录两语言后端 | 高风险 case1 `metrics_backends.zh/en=freetype:*`；正向、长标签、双语自测全通过 |
| D32 | P1 | 位图模板匹配只取单个 target，双语只查一侧且多行换行按整框比较必错 | 旧 `bitmap_check.text_match` 只取 `target or target_zh or target_en`，不读 layout 行带 | 改为 `language_version` 过滤后逐语言一行；按 `wrap/block_tops/line_height_px` 分带；参考画布基线/上标偏移对齐 png_writer，1–2px 抗锯齿平移用 padded NCC，逐字小格搜索 x/y | 双语位图自动合成 `text_match 2/2 pass`；擦除整框负例 fail；高风险 case5 18 项断言全过 |
| D33 | P1 | organizer-local 位图有 plan 也不自动改图；result 缺契约顶层字段 | 旧分支无 `--figure` 只复制原图 `partial`；result 只有 `artefacts` 无 `figure`/`labels_check` 顶层键 | `run_platform_contract` 读 plan 自动按框清背景 + Pillow 画文字层（`render_path=labels_plan_pillow`，记三条限制）；`result` 写契约顶层字段和 `labels_summary/render_path`；`contract_guard` 校验顶层字段 | 高风险 case5 双语一次跑通 `status=ok`、contract pass、两次 figure SHA 相同；缺 EN plan 负例 fail 且保留原图哈希 |
| D34 | P1 | `base_figure` 含非目标 text 时 `shape_digest` 永远不等 | 旧 `shapes.canonical` 默认 font `""`，`base_figure` 输出 `Arial, sans-serif`，高风险 case4 首次 `structure/shape_digest fail` | `lib/shapes.py` text 默认字体与 base_figure 统一为 `Arial, sans-serif` | 高风险 case4 结构检查全过；篡改 SVG 填充后 `label_check` rc=1 且 shape_digest fail |
| D35 | P2 | `scripts.plain()` 用正则去 `}` 会误删字面 `}`；受保护模式缺 `µ/μ`、`±` 科学计数等 | 代码审计与高风险 case1 设计 | `plain()` 改为按 parse run 拼回文本；扩展 `PROTECTED_PATTERNS` 覆盖 `[µμ]`、`±`、`×10...`、pH/°C/%/时间/单位等 | 高风险 case1 char changes 含 `°/×/µ/6`，SVG 无 `^{` 字面，`protected_tokens/scripts` pass |
| D36 | P2 | `language_script` 对 en 未禁止 CJK，en 案例输出中文该不通过场景可能漏检 | 旧检查只要求 zh 有 CJK，en 无约束；负例改动前依赖语言集合 | 明确 zh 必须有 CJK、en 不能有 CJK；保留 `negative_wrong_language` 负例回归 | 自测三个负例全过；高风险错误语言负例 `language_script` fail、rc=1 |
| D37 | P2 | CLI 结果已 `fail`/`coarse_fail` 时仍返回 rc=0 | 擦除位图负例首跑 `result.status=fail` 但 `run_case.py` rc=0 | `main()` 契约 pass 后，`result.status=fail` 或任一分维 `fail/coarse_fail` 返回 1 | 高风险 overflow、错误语言、擦除位图、缺语言 plan 负例 rc 均符合预期 |

新增 `selftest/run_high_risk.py` 为包内第 50 个文本文件；全部 fixture（含 PNG）运行时在包外工作目录生成，不写入包内。

## 第十轮最终复核返修（D38–D41，v1.1.5）

| ID | 级别 | 现象 | 证据 | 修复 | 复测 |
| --- | --- | --- | --- | --- | --- |
| D38 | P1 | `f2630-p4-long` 的 U3 `MAPs→MMPs` 无 CJK，rendered 与 expected 一致，却因 zh 必含 CJK 与固定字体栈误报 `language_script/font_family` | 最终复核报告 G04 节；旧 p4 `failures` 含两项，`status_matches_independent` 矛盾 | `label_check.py` 区分普通拉丁词与符号/数字/科学缩写；符号/数字不强制 CJK，字体栈与实际 layout 一致或共享符号栈；普通英文词仍要求 CJK | p4 重跑 `status=ok`、四维 pass、failures=[]；错误语言负例仍 fail；高风险 92 项断言全过 |
| D39 | P1 | 位图 `labels_check/text_match` 误判：A 双语及 B 两探针出现 2/4 或 NCC 极低，独立像素核对却显示框外变化 0、行带数正确 | 最终复核位图探针（NCC 0.0902/0.4089）；根因是参考渲染按字符用 fallback 字体，渲染器按 run 含 CJK 选 Noto | `bitmap_check.py` 新增 `_needs_cjk`/`_run_font_path`，参考画布与逐字符模板复刻 png_writer 的 run 字体；模板绑定 run 字体并按 block_tops/line_height 裁行带；`run_case.py` 传入 `render_fonts` | 四个位图探针三次重跑 `text_match` 全 pass、`outside_changed_pixels=0`、OCR 核心 token 核对通过；位图 10^6 精确 OCR 留人工复核 |
| D40 | P1 | 失败边界 `f263_h2_missing_1b5d`、`f2630-b1-missing-target`、`f2630-b2-duplicate-id` 缺 output_contract 必填 `labels`，契约不通过 | 最终复核缺陷并集关键错误 4；旧结果缺字段 | `run_case.py` 增 `_failure_code_for`/`_schema_default`，`run_failed` 按 output_contract 动态填 `labels=[]` 及全部必填字段、合法枚举、`failure_code`/`failure_details` 与契约回显 | 三个边界三次重跑 strict contract 均 ok；`failures` 含 `input_validation` + 明确 code |
| D41 | P2 | 修复 D38 初版把任意无 CJK 的 zh 目标都视为符号，导致普通英文目标误放行，旧负例失败；同时单图/审计状态显示细节需与契约一致 | 本机首次 selftest/high_risk：`wrong_language` 未 fail，`negative_wrong_language` 未拦 | 增加普通拉丁词判定（如 Tumour/cell/in vivo），仅符号/数字/科学缩写豁免；保留语言集合精确匹配与负例 | `selftest/run_selftest.py` 三负例 pass；`run_high_risk.py` 92/92 pass；语言/栅格负例 pass |

## 第十一轮返修（D42–D44，v1.1.6）

| ID | 级别 | 现象 | 证据 | 修复 | 复测 |
| --- | --- | --- | --- | --- | --- |
| D42 | P2 | `SKILL.md` 7996 字节超过 7500 字节上限 | `wc -c SKILL.md` = 7996 | 位图 `text_match`/掩膜阈值、平台位图细则、字体回退与极小字号、第七类回归门迁到 `USAGE.md`，SKILL 留要点与引用；文件数保持 50 | `wc -c SKILL.md` = 7211；`compliance_check.py` frontmatter 合法 |
| D43 | P1 | 字体回退、极小字号溢出、10^6、±SD、单位混合、纯符号 zh、普通英文 zh 负例未纳入包内高风险回归门，仅零散存在于 case1/case2 | `run_high_risk.py` 只有五类 section；grep 仅见零星断言 | 新增 `case6_regressions` 七组 46 项断言（运行时生成 fixture），注册进 `main()` | 6 节 138 项断言全过；原五类 92 项逐项不变 |
| D44 | P1 | 位图证据只有 6.8–11.2 KB 的合成小图，无高仿真大图、无独立于 `bitmap_check` 的像素几何复核 | 评测共享案例位图探针 `original.png` 6843–11227 B | 包外 runner 构造非官方高仿真 1600×1200、1.18 MB 原图（渐变+噪声、2× 超采样抗锯齿图形、6 个旧文字框），3 次正例 + 字体回退变体 + 3 个负例，独立 numpy 重算掩膜外最大通道差/SSIM/框内墨迹与行带 | 正例 `ok`、`max_abs_diff=0`、`ssim=1.0`、`outside_changed=0`，独立结果与 `labels_check.json` 逐项相等；负例 3 类各 3 次 `fail`（rc=1） |

## 第十二轮返修（D45–D49，v1.1.7）

| ID | 级别 | 现象 | 证据 | 修复 | 复测 |
| --- | --- | --- | --- | --- | --- |
| D45 | P1 | 包根 50 文件没有 `gain_report.json`，naive 对照报告只写系统临时目录，报告角度未声明 non-agent | 根目录清单无 gain_report；`baseline_compare.py` 默认 `DEFAULT_REPORT` 在临时目录 | 包根随附冻结 `gain_report.json`（`--report gain_report.json` 逐字节复现）；报告新增 `evaluation_mode`/`agent_arms_executed`/`usage_gain_is_agent_gain`/`honesty_note`；`examples/example_commands.md` 并入 `USAGE.md`、移除 `raster_negative_report.json` 腾出文件槽位 | 重生成两次 SHA-256 相同（`773a69ed…`）；compliance 50 文件通过；`run_selftest.py` 对账 `match=true` |
| D46 | P1 | 高保真合成探针 runner、输入图哈希与原始运行日志在包外，评测方无法复核 | v1.1.6 文档引用的 `run_highfidelity_bitmap_f263.py` 与 `highfidelity_bitmap/` 均不在包内 | 探针脚本收入包内 `selftest/run_highfidelity_bitmap.py`（默认全部输出写包外，summary 附 `log_index`）；文档改引包内脚本与复跑命令 | 包内脚本 `--repeats 3` 从新解压包复跑：`positive`/`font_fallback` 各 3/3 `ok`，3 负例各 3/3 `fail`，独立核对全真 |
| D47 | P1 | 官方 G04-R01～R04 `original.png` 未取得，文档若干处仍可能被读成“真实位图通过” | 旧表“平台契约：真实 G04-R01 结构 + 合成 original.png”等表述 | 官方原图证据表与合成探针证据表分列；所有官方图结论显式标 UNVERIFIED / 非官方合成探针 `official=false`；`SKILL.md`/`README.md`/`SUBMISSION.md`/`LIMITS.md`/`USAGE.md` 同步 | grep 检查：官方相关结论均带 UNVERIFIED 或 `official=false`；无“官方真实位图通过”断言 |
| D48 | P2 | `README.md`/`LIMITS.md` 仍以 `runtime_out/...` 作当前证据；`defect_log.md` 多处历史外部路径未声明 | grep `runtime_out` 命中 README/LIMITS 与 defect_log 多处 | 正文当前证据引用改为包内可复跑入口或包外默认路径；defect_log 表头加历史说明 | 非 defect_log 文档无 `runtime_out`；defect_log 命中均在表头声明下 |
| D49 | P2 | 语言/栅格负例脚本默认把报告写进包内 `selftest/reports/`，运行会改动包内文件；`compliance_check.py` SKILL 上限仍 8 KB | 两脚本 `--report` 默认值指向包内；`MAX_SKILL_BYTES = 8*1024` | 两脚本默认 `--report` 改到包外临时目录；`compliance_check.py` SKILL 上限改 7500 字节，`USAGE.md` 同步 | 默认运行后包内文件数不变；compliance 通过且 `SKILL.md` ≤7500 |
