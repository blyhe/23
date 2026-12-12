---
name: weekly-skill
description: 从实际论文、数据或原始图稿制作和局部编辑生物机制与通路图，追踪证据、区室和图例，并交付可编辑 SVG 与真实出版预览。
---

# 从原始材料到可复核通路图

版本 1.6。关系语义借用 SBGN Activity Flow 的可辨原则，实体类型、状态和线型词汇参考 PathVisio 的 GPML，边的文字标注参考 mEPN 的做法。本工具不是完整 SBGN 或 GPML 实现，也不输出 SBGN-ML。只表达材料已有的机制，不设计实验，不补造数据。

## 0. 先看输入，再定路线

读 `/input/case.json`、任务书和附件，保留 `case_id` 与 `output_contract` 的全部字段和类型。工作文件写 `/app/work`，成品写 `/app/output`，先存一份可用结果再改进。任务指定图号（如 figure03）时，从随案论文定位该图，核对正文、面板、图注、条件和修订版本，并实际查看原页；图号或文件名不能证明机制。

按材料选一条路线：

- **A 原图局部修改**：任务给了原图，要求只改其中一处。
- **B 新画机制或通路图**：从论文正文、图注或文字描述重建。
- **C 数据图**：有数据表，要按数值出图。

原图是 PDF 或位图时，先转成可编辑底稿再改，见 A2。

## A. 原图局部修改

1. 先定允许修改的元素和区域，保留原稿、画布、ID、坐标系和其余部分。
2. 原图是 PDF 时：`python figure_to_svg.py 原图.pdf --page N [--clip x0,y0,x1,y1] --dpi 150 --out original.svg --report convert.json`（页码从 1 起，裁切用 PDF 点）。文字保留为 `<text>`，每个文字和路径有稳定 ID（`text-001`、`path-001`）。`convert.json` 给出每个文字的像素包围框，以及底稿与原页的差异比例；差异来自字体替换，记录即可，不算失败。原图是位图时，底图放独立组，新增内容放可编辑组，并说明原元素不可拆。
3. 编辑前保存并冻结 `plan.json`。按任务授权、原框及周围可用空间确定 `regions`，避开受保护元素。`allowed_ids` 只列获准修改的 ID，`resolution` 用 `convert.json` 的 `resolution_px`，`units` 为 `px`。
4. 按冻结计划编辑。改文字时把该 `tspan` 的 `x` 改成原来的第一个值，让渲染器自然排版。改后可用 `python figure_to_svg.py --measure edited.svg --dpi 150` 诊断越界，越界时调整稿件，不得据此扩大授权区。
5. `python check_edit.py original.svg edited.svg plan.json`，要求 `ok` 为 true、区外像素为 0，并打开两份预览对照。

## B. 新画机制或通路图

1. 建实体表和关系表。实体记稳定 ID、原文名、种属、类型、区室、来源位置。命名按材料原样：基因符号与蛋白名称的斜体和大小写沿用来源，带物种前缀的写法保留前缀；材料用旧名或同义名时，图面保留材料里的名称，另一名称记入证据表，不自行改名；同名基因与蛋白分开建 ID；复合物画成带标题的容器或单独节点并列出成员，家族成员分别建节点；权威 ID 只在材料给出时记录，不联网查询。边记起点、终点、关系、条件、证据定位和证据等级，区分直接观察、作者模型和证据不足。
2. 按材料用词定画法，并在图面写明关系，不只靠箭头形状区分：

   | 材料用词 | 画法 |
   |---|---|
   | 促进、激活、增强 | 指向目标的开口箭头，标“促进” |
   | 明确抑制、阻断 | 目标端 T 形终点，按材料标注 |
   | 下调、降低 | 标明下降的指标和条件，例如“表达量下降”。仅观察到下降时不画抑制边 |
   | 磷酸化、泛素化等修饰 | 有向边，边上写材料给出的修饰类型 |
   | 结合、相互作用、复合物形成 | 按证据分别标“结合”“相互作用”或“复合物形成”。只有明确的结合证据才标“结合” |
   | 募集、招募 | 有向边，标“募集”，方向按材料 |
   | 转运、进入、输出 | 同一实体在两个区室各画一次，实心箭头连接并标“转运”；同图另有流向时改用空心箭头 |
   | 降解 | 有向边，标“降解”，产物端写材料给出的产物 |
   | 相关、共表达 | 无头线，标“相关”，不画成调控 |

   材料只支持共现时不画成调控。推测或证据不足的关系用区别于实证关系的画法（灰色、显式短线段组成的虚线），并在图例单列。跨膜实体落在膜边界上，膜用双线边界并标注，保持来源的膜内外拓扑；区室用带标题的容器。
3. 逐条回查最终图中每条科学关系：打开所引的文件、页或面板，核对两端、方向、关系类型和适用条件；同页可一次看完并记录多条。核验结果与证据等级分开记，已核实引文的关系仍可能只是作者推测。找不到原件的列入缺失表；同条件下来源结论相反时两处都列，主图不画成已确定的单向作用。
4. 只含流向、促进、抑制、关联的简图用标准库工具：`python diagram.py compile spec.json figure.svg`，再 `python diagram.py check spec.json figure.svg`。需要在印刷件显示关系原文时用 `python diagram.py publish spec.json publication.svg`，并用 `python diagram.py check-publish spec.json publication.svg` 核对。复杂修饰、多重归属、定位和证据差异直接写命名分组 SVG，保留 `<text>` 和稳定 ID，不要压成四种关系。
5. 图例与数据编码用同一张映射表生成：颜色、线宽、节点大小、形状各编码什么，缺失值怎么画，证据等级怎么区分；每个图例项记录它编码的数据列或类别。`references/palette.md` 给出可复用的分类配色和规则。图例项与图面逐项一致。

## C. 数据图

1. 按列名读实际数据，不估读有表可查的数值；记录单位、归一化方式、缺失值和刻度域。
2. 数据点与图例由同一映射生成。图例放进 `id="legend"` 的分组，条目用 `legend-类别` 作 ID，数据标记用 `bar-`、`point-` 等前缀；从源表的稳定标记 ID 和类别独立生成顶层 `mark_entries`（标记 ID → 图例条目 ID），不得从 SVG 颜色反推。报告 `scope=per_mark` 表示按此映射逐项核色。省略该字段则为 `scope=color_set_only`，两柱换色仍可能通过。写好 `mapping.json` 后运行 `python check_legend.py mapping.json 图.svg`。线性圆点图用 `python check_points.py --example-mapping` 取参数样式，再 `python check_points.py 原表.csv 图.svg mapping.json`。
3. 不加材料没有的统计量或显著性标记。

## 导出与交付

1. 从同一版源稿导出真实 PNG 和 PDF。优先 Inkscape：`inkscape figure.svg --export-area-page --export-dpi=300 --export-filename=figure.png` 和 `inkscape figure.svg --export-area-page --export-filename=figure.pdf`。没有时用 PyMuPDF 把 SVG 经 `convert_to_pdf()` 转成 PDF，再从 PDF 按 DPI 渲染 PNG。参数服从题面。
2. `python inspect_figure.py figure.svg --png figure.png --pdf figure.pdf --dpi 300 --report checks.json`；题面给出字号或线宽下限时写 `profile.json` 并加 `--profile profile.json`。再运行 `python check_overlap.py figure.svg --pdf figure.pdf --min-font-pt 6 --render-dpi 144` 检查文字重叠、越界、不可见文字和过小。然后打开预览看小字、中文、图例、箭头端、区室、遮挡和裁切。缩略图一致不能证明小字和机制正确。
3. `/app/output/result.json` 按随案 `output_contract` 写，保留 `case_id` 和全部字段类型，路径在输出目录下可读。来源与修改记录写明输入版本、修改前后图元和检查结果，并记录核验过的关系条数、返工轮次和重导次数；人工确认只在确有人员复核时写。
4. 保留可编辑 SVG、重绘脚本、相对路径数据、证据清单和导出检查报告。

## 工具与依赖

工具都在本 Skill 目录（平台 `/skills/weekly-skill`）。Python 3.10+；`diagram.py`、`check_points.py`、`check_legend.py` 只需标准库；`figure_to_svg.py`、`check_edit.py`、`check_overlap.py`、`inspect_figure.py` 需要 PyMuPDF 和 Pillow，`check_edit.py` 另需 lxml。运行时先核对 `environment/resources.yaml` 和可用模块；自行配置时用 `python -m pip install PyMuPDF Pillow lxml`。缺依赖时记录替代检查和缺口，不把未检查项写成通过。

## 预算与失败处理

平台预算有限。先交付最小可用集（源稿、PNG、PDF、`result.json`、证据清单），再补检查和搬移复验。材料缺失、证据矛盾、导出失败分别报告，并保留已成功的部分。字体缺失时记录替代字体并确认文字仍可提取；图面元素过多时拆成带跨面板引用的子图；输入数据与图示矛盾时两处都列，不擅自取舍。完整方法、字段、限制和自查见 `references/method.md`，最小调用示例见 `references/minimal-example.md`，配色见 `references/palette.md`。
