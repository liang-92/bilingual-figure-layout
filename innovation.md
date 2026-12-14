# 三条创新点

## 1. 上下标是结构，不是字符：runs 一路贯穿到比对

**基础做法**：把 `10^6` 写成 `10⁶` 或直接写 `106`，靠人眼判断"看起来对"。

**我们的做法**：输入用 `^{...}` / `_{...}` 标注，`lib/scripts.py` 解析成 runs，渲染为
`<tspan baseline-shift="super|sub" font-size="72%">`，探针再按 `baseline-shift` 重建 runs 标记，
最后逐字符比对。丢一个上标就是一次 `scripts` 检查失败，而不是"看起来差不多"。
同时 `scripts.plain()` 为排版提供去标记文本，测量与显示互不污染。

**证据位置**：`lib/scripts.py:parse/marked`、`lib/svg_writer.py:_text_body`、
`lib/svg_probe.py:_text_runs`、`label_check.py` 的 `scripts` 检查；
`selftest/reports/test_report.json` 中双语案例 8 个目标的 `char_diff` 均为空数组。

## 2. 期望文字以 case 为唯一真源，"自己验证自己"被结构性排除

**基础做法**：流水线先生成 `label_diff.json`，检查脚本再读这份文件比对，于是无论译错还是漏字，
检查都通过——它只是在验证自己的输出。

**我们的做法**：`label_check.py` 一律用 `spec.build_label_diff(case)` 重新计算期望值；输出目录里的
`label_diff.json` 只作为一致性证据（`artefacts/label_diff_matches_case`），两者不一致即失败。
这条改动是在 naive 基线首次跑出"两臂全 1.0"时发现的，属真实缺陷（`defect_log.md` D3）。

**证据位置**：`label_check.py` 第 2 步（`label_diff = spec.build_label_diff(case)`）与
`artefacts/label_diff_matches_case` 检查；`reports/gain_report.json` 中 naive 臂
`text_accuracy=0.1944`、`structure_preserved=0.8333` 即由该检查产生。

## 3. 结构保真用规范化摘要，而不是"看起来没动"

**基础做法**：靠人工对比原图与改后图，或只比形状数量。

**我们的做法**：`lib/shapes.py` 把 case 里的 `w/h` 与 SVG 里的 `width/height` 归一成同一套键，
连同坐标、填充、描边、线宽、所属面板一起排序后取 SHA-256；改字前后摘要必须相等，同时校验
形状数、箭头数、画布尺寸与语言版本。文本换行会被规范化处理，因此"重画了一条更直的箭头"这种
改动会被抓到，而"文字多了一行"不会误报。

**证据位置**：`lib/shapes.py:canonical/digest`、`lib/spec.py:build_invariants`、
`lib/svg_probe.py:probe`、`label_check.py` 的 `structure/*` 五项；
三个正例 9 次运行全部 `structure_preserved: pass`。


## 第四点：不信任自己写出的中间产物

旧检查读的是自己刚写出的 SVG `text` 节点，等于验中间产物。本包把最终 SVG 交给独立渲染后端
（`resvg → rsvg-convert → resvg-py → cairosvg` 探测）栅格化，再与 Pillow + FreeType 参考画布
比对几何；不调用 Edge，不把本机浏览器当成提交环境。删除上标、隐藏上标两种反例都必须失败；
第二种尤其关键——字符还在文件里，只有渲染器知道它没被画出来。

## 第五点：语言维度从"有没有中文"改为"集合是否相等"

旧指标只判断字形里有没有中文，en-only 案例喂双语也能过，导致 naive 臂 1.0 看起来自相矛盾。
改为精确语言集之后，结论是 naive 臂本来就没有违反语言版本，矛盾来自指标语义而非数据。这条修正
同时解释了为什么负例全过与 1.0 可以同时成立。
