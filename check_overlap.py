"""检查成图中的文字是否重叠、越界或过小。
用法: python check_overlap.py FIGURE.svg [--pdf FIGURE.pdf] [--min-font-pt 6] [--overlap-ratio 0.3]

优先读导出的 PDF（最终渲染结果），没有时直接渲染 SVG。
同一行的相邻文字不判为重叠；两段文字的交集面积达到较小一段的 overlap-ratio 时判为重叠。
旋转文字按外接矩形计算，可能偏保守，需要打开预览确认。
"""
import argparse
import json
import sys
from pathlib import Path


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


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('svg')
    ap.add_argument('--pdf')
    ap.add_argument('--min-font-pt', type=float, default=6.0)
    ap.add_argument('--overlap-ratio', type=float, default=0.3)
    args = ap.parse_args()

    import pymupdf

    with pymupdf.open(args.pdf or args.svg) as doc:
        page = doc[0]
        rect = page.rect
        spans = spans_of(page)
    outside = [s for s in spans if s['bbox'][0] < rect.x0 - 0.5 or s['bbox'][1] < rect.y0 - 0.5
               or s['bbox'][2] > rect.x1 + 0.5 or s['bbox'][3] > rect.y1 + 0.5]
    small = [s for s in spans if s['size'] < args.min_font_pt]
    overlaps = []
    for index, a in enumerate(spans):
        for b in spans[index + 1:]:
            if a['line'] == b['line']:
                continue
            hit = pymupdf.Rect(a['bbox']) & pymupdf.Rect(b['bbox'])
            if hit.is_empty:
                continue
            base = min(pymupdf.Rect(a['bbox']).get_area(), pymupdf.Rect(b['bbox']).get_area())
            if base > 0 and hit.get_area() / base >= args.overlap_ratio:
                overlaps.append({'a': a['text'], 'b': b['text'], 'ratio': round(hit.get_area() / base, 3)})
    result = {
        'ok': not (outside or small or overlaps),
        'source': args.pdf or args.svg,
        'page_pt': [round(v, 2) for v in (rect.x0, rect.y0, rect.x1, rect.y1)],
        'spans': len(spans),
        'min_font_pt_observed': min((s['size'] for s in spans), default=None),
        'overlaps': overlaps, 'outside': outside, 'small_text': small,
        'limits': {'min_font_pt': args.min_font_pt, 'overlap_ratio': args.overlap_ratio},
    }
    print(json.dumps(result, ensure_ascii=True))
    return 0 if result['ok'] else 1


if __name__ == '__main__':
    sys.exit(main())
