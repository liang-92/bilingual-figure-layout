# 排版规则

## 1. 求解顺序：先算空间，再定换行，最后降字号

1. 可用宽 = `box.w - 2 × padding_px`，可用高 = `box.h - 2 × padding_px`。
2. 从字号阶梯顶端开始试（默认 12 → 7 pt），每次试算：把文本切成 token，贪心装行，
   行数超过 `max_lines` 或任一行超出可用宽即判该档不可行。
3. 双语时两种语言共用同一档字号：取两者都能放下的最大档；单侧放下、另一侧放不下，仍然降档。
4. 全部档位都不可行时取最小档，允许第三行（`strict_max_lines=false` 时），并记
   `label_at_min_size`；如果仍超高，记 `label_overflow:<label_id>`，不假装成功。

## 2. 断行规则

- 拉丁文在空格与连字符处断；CJK 逐字可断。
- 单位符号（`°`、`%`）与右括号、中文收尾标点不得出现在行首：并入前一 token。
- 数字与其单位不拆开：`37` 与 `°C` 是同一个 token（这条是 D3 缺陷的修复结果，见 `defect_log.md`）。

## 3. 垂直排布

- 每行基线 = 块顶 + `size × 0.92`，行距 = `size × line_height_ratio`（默认 1.28）。
- 双语块间距 = `size × gap_ratio`（默认 0.35）。
- 整个文本组在 box 内垂直居中：`block_tops` 记录实际值，可逐条复核。
- 水平方向按 `anchor`：`left` 从 box 左内边距起排，`center` 以文本实际宽度居中。

## 4. 避让与重叠

- 文本外接框必须完全落在自己的 box 内（`layout/inside_box:<label_id>`）。
- 文本外接框不得与 `protect_rects` 相交（`covers_protected_shape`）。
- 不同标签的文本外接框不得相交（`label_label_overlap`）。
- 三条都是等式检查，`layout_params.overlaps` 为空数组才算通过；不做"看起来没压到"的目测判断。

## 5. 位图输入的边界

位图底图只能用矩形色块清除旧文字（`bitmap_text_erasure_is_rect_patch`），因为无法从位图里
恢复被文字遮住的笔触。因此位图路径不产出 SVG（内嵌位图需要 base64，提交规则禁止），
结构校验在此路径下不可用，报告中显式标记为未核对，而不是默认通过。