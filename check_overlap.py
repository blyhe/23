"""检查成图中的文字是否重叠、越界或过小。
用法: python check_overlap.py FIGURE.svg [--pdf FIGURE.pdf] [--min-font-pt 6] [--overlap-ratio 0.3]

几何位置优先从 SVG 的逐文字实际渲染取得；若提供 PDF，字号优先从最终 PDF 的文字层取得。
这样不会因为 PDF 提取器把重叠文字合并成一个 span 而漏检。旋转文字按外接矩形计算，可能偏保守，需要打开预览确认。
"""
import argparse
import copy
import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

NS = 'http://www.w3.org/2000/svg'
TEXT = '{%s}text' % NS


def local(tag):
    return tag.rsplit('}', 1)[-1]


def spans_of(page):
    spans = []
    for block in page.get_text('dict')['blocks']:
        for line in block.get('lines', []):
            for span in line['spans']:
                text = span['text'].strip()
                if text:
                    spans.append({'text': text, 'bbox': [round(v, 2) for v in span['bbox']],
                                  'size': round(span['size'], 2), 'line': [round(v, 2) for v in line['bbox']]})
    return spans


def render(pymupdf, data, dpi):
    with pymupdf.open(stream=data, filetype='svg') as doc:
        page = doc[0]
        pix = page.get_pixmap(dpi=dpi, colorspace=pymupdf.csRGB, alpha=True)
        from PIL import Image
        return Image.frombytes('RGBA', (pix.width, pix.height), pix.samples), page.rect


def keep_text(root, keep_id):
    root = copy.deepcopy(root)
    for parent in root.iter():
        for child in list(parent):
            if child.tag == TEXT and child.get('data-overlap-id') != keep_id:
                parent.remove(child)
    return ET.tostring(root, encoding='utf-8', xml_declaration=True)


def svg_spans(svg_path, dpi):
    from PIL import ImageChops
    data = Path(svg_path).read_bytes()
    root = ET.fromstring(data)
    texts = list(root.iter(TEXT))
    for index, node in enumerate(texts):
        node.set('data-overlap-id', str(index))
    blank, rect = render(__import__('pymupdf'), ET.tostring(root, encoding='utf-8', xml_declaration=True), dpi)
    spans = []
    for index, node in enumerate(texts):
        image, _ = render(__import__('pymupdf'), keep_text(root, str(index)), dpi)
        r, g, b, a = ImageChops.difference(blank, image).split()
        mask = ImageChops.lighter(ImageChops.lighter(r, g), ImageChops.lighter(b, a))
        box = mask.point(lambda value: 255 if value > 24 else 0).getbbox()
        text = ''.join(node.itertext()).strip()
        if not text:
            continue
        raw_size = node.get('font-size')
        try:
            size = float(raw_size) if raw_size else None
        except ValueError:
            size = None
        if box:
            scale = 72 / dpi
            bbox = [round(value * scale, 2) for value in box]
            line = bbox[:]
        else:
            bbox = [None] * 4
            line = bbox[:]
        spans.append({'text': text, 'bbox': bbox, 'size': size, 'line': line, 'visible': bool(box)})
    return spans, rect


def overlap_items(spans, pymupdf, threshold):
    overlaps = []
    visible = [span for span in spans if span['bbox'][0] is not None]
    for index, a in enumerate(visible):
        for b in visible[index + 1:]:
            same_line = a['line'] == b['line']
            rect_a = pymupdf.Rect(a['bbox'])
            rect_b = pymupdf.Rect(b['bbox'])
            if same_line and (rect_a.x1 <= rect_b.x0 or rect_b.x1 <= rect_a.x0):
                continue
            hit = rect_a & rect_b
            if hit.is_empty:
                continue
            base = min(rect_a.get_area(), rect_b.get_area())
            if base > 0 and hit.get_area() / base >= threshold:
                overlaps.append({'a': a['text'], 'b': b['text'], 'ratio': round(hit.get_area() / base, 3)})
    return overlaps


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('svg')
    ap.add_argument('--pdf')
    ap.add_argument('--min-font-pt', type=float, default=6.0)
    ap.add_argument('--overlap-ratio', type=float, default=0.3)
    ap.add_argument('--render-dpi', type=int, default=144)
    args = ap.parse_args()
    if args.render_dpi <= 0:
        ap.error('--render-dpi 必须为正整数')

    import pymupdf
    spans, rect = svg_spans(args.svg, args.render_dpi)
    font_spans = []
    if args.pdf:
        with pymupdf.open(args.pdf) as doc:
            font_spans = spans_of(doc[0])
    small_source = font_spans or [span for span in spans if span['size'] is not None]
    outside = [s for s in spans if s['bbox'][0] is not None and
               (s['bbox'][0] < rect.x0 - 0.5 or s['bbox'][1] < rect.y0 - 0.5
                or s['bbox'][2] > rect.x1 + 0.5 or s['bbox'][3] > rect.y1 + 0.5)]
    invisible = [s for s in spans if not s['visible']]
    small = [s for s in small_source if s['size'] < args.min_font_pt]
    overlaps = overlap_items(spans, pymupdf, args.overlap_ratio)
    result = {
        'ok': not (outside or invisible or small or overlaps),
        'source': args.pdf or args.svg,
        'geometry_source': args.svg,
        'font_source': args.pdf or args.svg,
        'page_pt': [round(v, 2) for v in (rect.x0, rect.y0, rect.x1, rect.y1)],
        'spans': len(spans), 'font_spans': len(font_spans),
        'min_font_pt_observed': min((s['size'] for s in small_source if s['size'] is not None), default=None),
        'overlaps': overlaps, 'outside': outside, 'invisible_text': invisible, 'small_text': small,
        'limits': {'min_font_pt': args.min_font_pt, 'overlap_ratio': args.overlap_ratio, 'render_dpi': args.render_dpi},
    }
    print(json.dumps(result, ensure_ascii=True))
    return 0 if result['ok'] else 1


if __name__ == '__main__':
    sys.exit(main())
