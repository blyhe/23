"""检查图例与数据标记的编码是否一致。
用法: python check_legend.py MAPPING.json FIGURE.svg

MAPPING.json 形如：
{"legend": {"group": "legend", "entries": [{"id": "legend-treated", "label": "处理组", "color": "#1f77b4"}]},
 "marks": [{"prefix": "bar-", "color_attr": "fill"}]}

legend.group 是图例分组的 id；每个条目给出图例条目的 id、应显示的文字和颜色，条目可以是色块本身，也可以是包含色块和文字的分组。
marks 列出数据标记的 id 前缀和取色属性，标记应是带该属性的图形元素。检查：图例条目存在、文字和颜色相符；
每个数据标记的颜色都在图例里；每个图例颜色至少被一个标记使用。
只读 SVG 属性，不渲染；颜色按十六进制小写比较。
"""
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

NS = 'http://www.w3.org/2000/svg'


def colour(value):
    value = value.strip().lower()
    if re.fullmatch(r'#[0-9a-f]{3}', value):
        return '#' + ''.join(ch * 2 for ch in value[1:])
    return value


SHAPES = {'rect', 'circle', 'ellipse', 'path', 'line', 'polygon', 'polyline'}


def local(el):
    return el.tag.rsplit('}', 1)[-1]


def entry_paint(el):
    """图例条目可以是色块本身，也可以是包含色块和文字的分组。"""
    for node in el.iter():
        if local(node) in SHAPES:
            return node.get('fill') or node.get('stroke')
    return None


def main():
    if len(sys.argv) != 3:
        raise SystemExit(__doc__.splitlines()[1])
    mapping = json.loads(Path(sys.argv[1]).read_text('utf-8-sig'))
    root = ET.parse(sys.argv[2]).getroot()
    by_id = {el.get('id'): el for el in root.iter() if el.get('id')}
    problems = []
    legend = mapping['legend']
    if legend['group'] not in by_id:
        problems.append('缺少图例分组 ' + legend['group'])
    entries = {}
    for entry in legend['entries']:
        el = by_id.get(entry['id'])
        if el is None:
            problems.append('缺少图例条目 ' + entry['id'])
            continue
        text = ''.join(el.itertext()).strip()
        if text != entry['label']:
            problems.append('图例文字不符：%s 实际为 %r' % (entry['id'], text))
        paint = colour(entry_paint(el) or '')
        if paint != colour(entry['color']):
            problems.append('图例颜色不符：%s 实际为 %s' % (entry['id'], paint or '无'))
        entries[colour(entry['color'])] = entry['id']
    used = {}
    for rule in mapping['marks']:
        marks = [el for el in root.iter() if (el.get('id') or '').startswith(rule['prefix'])]
        if not marks:
            problems.append('没有找到数据标记 ' + rule['prefix'])
        for el in marks:
            paint = colour(el.get(rule['color_attr']) or '')
            if paint not in entries:
                problems.append('标记 %s 的颜色 %s 不在图例里' % (el.get('id'), paint or '无'))
            else:
                used[paint] = used.get(paint, 0) + 1
    for paint, entry_id in entries.items():
        if not used.get(paint):
            problems.append('图例条目 %s 没有对应的数据标记' % entry_id)
    result = {'ok': not problems, 'legend_entries': len(entries), 'marks_per_color': used, 'problems': problems}
    print(json.dumps(result, ensure_ascii=True))
    return 0 if result['ok'] else 1


if __name__ == '__main__':
    sys.exit(main())
