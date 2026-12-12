"""把 PDF 原图转成可编辑 SVG 底稿。
用法: python figure_to_svg.py INPUT.pdf --page 1 [--clip x0,y0,x1,y1] [--dpi 150] --out ORIGINAL.svg [--report REPORT.json]
      python figure_to_svg.py --measure EDITED.svg --dpi 150

文字保留为 <text>（不是转曲），并按文档顺序给 text、path 加稳定 ID（text-001、path-001）。
报告给出每个文字 ID 的内容与像素包围框（由底稿逐个渲染文字求得），以及底稿与原页在同一分辨率下的差异像素数。
像素框基于 PyMuPDF 对 SVG 的实际渲染（左上为原点，右、下边界不含）。差异统计不能判定成因。
"""
import argparse
import json
import math
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

NS = 'http://www.w3.org/2000/svg'
TEXT = '{%s}text' % NS
PATH = '{%s}path' % NS


def render(pymupdf, svg_bytes, dpi):
    from PIL import Image
    with pymupdf.open(stream=svg_bytes, filetype='svg') as doc:
        pix = doc[0].get_pixmap(dpi=dpi, colorspace=pymupdf.csRGB, alpha=True)
    return Image.frombytes('RGBA', (pix.width, pix.height), pix.samples)


def difference_mask(left, right):
    from PIL import ImageChops
    r, g, b, a = ImageChops.difference(left, right).split()
    peak = ImageChops.lighter(ImageChops.lighter(r, g), ImageChops.lighter(b, a))
    return peak.point(lambda v: 255 if v > 24 else 0)


def assign_ids(root, tags):
    used = set()
    for el in root.iter():
        ident = el.get('id')
        if ident:
            if ident in used:
                raise SystemExit('SVG 中存在重复 ID: ' + ident)
            used.add(ident)
    for tag, name in tags:
        for index, el in enumerate(root.iter(tag), 1):
            if not el.get('id'):
                ident = '%s-%03d' % (name, index)
                while ident in used:
                    index += 1
                    ident = '%s-%03d' % (name, index)
                used.add(ident)
                el.set('id', ident)


def only_text(root, keep_id):
    """返回只保留指定文字（keep_id 为 None 时删除全部文字）的 SVG 字节。"""
    copy = ET.fromstring(ET.tostring(root, encoding='utf-8', xml_declaration=True))
    for parent in copy.iter():
        for child in list(parent):
            if child.tag == TEXT and child.get('id') != keep_id:
                parent.remove(child)
    return ET.tostring(copy, encoding='utf-8', xml_declaration=True)


def measure(pymupdf, svg_bytes, dpi):
    """量出 SVG 中每个文字元素的像素包围框。"""
    root = ET.fromstring(svg_bytes)
    assign_ids(root, [(TEXT, 'text')])
    blank = render(pymupdf, only_text(root, None), dpi)
    labels = []
    for el in root.iter(TEXT):
        ident = el.get('id')
        box = difference_mask(blank, render(pymupdf, only_text(root, ident), dpi)).getbbox()
        labels.append({'id': ident, 'text': ''.join(el.itertext()), 'bbox_px': list(box) if box else [None] * 4})
    return labels


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('pdf', nargs='?')
    ap.add_argument('--page', type=int, default=1)
    ap.add_argument('--clip')
    ap.add_argument('--dpi', type=int, default=150)
    ap.add_argument('--out')
    ap.add_argument('--report')
    ap.add_argument('--measure', help='量出已有 SVG 中每个文字的像素包围框')
    args = ap.parse_args()

    import pymupdf
    from PIL import Image

    if args.dpi <= 0:
        ap.error('--dpi 必须为正整数')
    if args.measure:
        if args.pdf or args.out or args.report or args.clip is not None or args.page != 1:
            ap.error('--measure 仅接受 SVG 和 --dpi')
        labels = measure(pymupdf, Path(args.measure).read_bytes(), args.dpi)
        print(json.dumps({'svg': args.measure, 'dpi': args.dpi, 'labels': labels}, ensure_ascii=True))
        return
    if not args.pdf or not args.out:
        raise SystemExit(__doc__.splitlines()[1])

    paths = [Path(p).resolve() for p in (args.pdf, args.out, args.report) if p]
    for i, path in enumerate(paths):
        for other in paths[:i]:
            if path == other or (path.exists() and other.exists() and path.samefile(other)):
                ap.error('输入、--out 和 --report 必须指向不同文件')

    with pymupdf.open(args.pdf) as doc:
        if not 1 <= args.page <= doc.page_count:
            raise SystemExit('页码超出范围')
        page = doc[args.page - 1]
        if args.clip is not None:
            try:
                x0, y0, x1, y1 = map(float, args.clip.split(','))
            except ValueError:
                ap.error('--clip 需要四个逗号分隔的数值')
            if not all(map(math.isfinite, (x0, y0, x1, y1))):
                ap.error('--clip 坐标必须为有限数值')
            crop = pymupdf.Rect(x0, y0, x1, y1)
            if crop.is_empty or not page.rect.contains(crop):
                raise SystemExit('裁切区域为空或超出页面')
            canvas = pymupdf.open()
            page = canvas.new_page(width=crop.width, height=crop.height)
            page.show_pdf_page(page.rect, doc, args.page - 1, clip=crop)
        svg = page.get_svg_image(text_as_path=False)
        source_png = page.get_pixmap(dpi=args.dpi, colorspace=pymupdf.csRGB, alpha=True)

    ET.register_namespace('', NS)
    root = ET.fromstring(svg)
    tags = ((TEXT, 'text'), (PATH, 'path'))
    assign_ids(root, tags)
    counts = {name: sum(1 for _ in root.iter(tag)) for tag, name in tags}
    out = Path(args.out)
    data = ET.tostring(root, encoding='utf-8', xml_declaration=True)

    labels = measure(pymupdf, data, args.dpi)
    svg_image = render(pymupdf, data, args.dpi)
    source_image = Image.frombytes('RGBA', (source_png.width, source_png.height), source_png.samples)
    if svg_image.size != source_image.size:
        raise SystemExit('底稿与原页像素尺寸不一致')
    diff = difference_mask(source_image, svg_image)
    changed = diff.histogram()[255]
    report = {
        'source': args.pdf, 'page': args.page, 'clip': args.clip, 'dpi': args.dpi,
        'resolution_px': [source_png.width, source_png.height],
        'counts': counts, 'labels': labels,
        'unmatched_labels': sum(1 for item in labels if item['bbox_px'][0] is None),
        'fidelity_vs_source': {'changed_pixels': changed, 'pixels': source_png.width * source_png.height,
                               'ratio': round(changed / (source_png.width * source_png.height), 5),
                               'diff_bbox_px': diff.getbbox()},
        'note': '按 RGBA 各通道绝对差的最大值 > 24 统计。文字框取自 PyMuPDF 渲染的 SVG，文字定位和字体渲染均可能影响结果。局部编辑以本底稿为对照基准。',
    }
    out.write_bytes(data)
    print(json.dumps(report, ensure_ascii=True))
    if args.report:
        Path(args.report).write_text(json.dumps(report, ensure_ascii=True), 'utf-8')


if __name__ == '__main__':
    sys.exit(main())
