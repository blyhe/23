"""检查图例与数据标记的编码是否一致。
用法: python check_legend.py MAPPING.json FIGURE.svg

legend 指定 group ID 和条目 entries（id、label、color）。marks 指定标记的 prefix 和 color_attr。
可选顶层 mark_entries 由源表独立取得，格式为 {"bar-17": "key-A"}。
省略时只验证颜色集合，无法发现标记之间的颜色互换。只读 SVG 显式属性，不渲染；遇到 CSS、class 或可见性样式时报告无法验证。
"""
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

SHAPES = {'rect', 'circle', 'ellipse', 'path', 'line', 'polygon', 'polyline'}


def colour(value):
    value = value.strip().lower()
    if re.fullmatch(r'#[0-9a-f]{3}', value):
        return '#' + ''.join(ch * 2 for ch in value[1:])
    return value


def local(el):
    return el.tag.rsplit('}', 1)[-1]


# 可解释的静态属性。其余外观、条件绘制及资源引用均保守拒绝。
ATTRS = set('id x y x1 y1 x2 y2 cx cy r rx ry width height viewBox points d fill stroke '
            'text-anchor font-family font-weight version preserveAspectRatio'.split())
ATTRS.add('{http://www.w3.org/XML/1998/namespace}space')
TAGS = SHAPES | {'svg', 'g', 'text', 'tspan', 'title', 'desc', 'defs'}


def unsupported_attr(key, value):
    if key in ('fill', 'stroke'):
        return not re.fullmatch(r'none|#[0-9a-f]{6}', colour(value))
    if key in ('font-size', 'stroke-width'):
        return not re.fullmatch(r'\d+(?:\.\d+)?', value) or float(value) <= 0
    if key in ('opacity', 'fill-opacity', 'stroke-opacity'):
        return not re.fullmatch(r'1(?:\.0+)?|100%', value.strip())
    if key == 'visibility':
        return value.strip() != 'visible'
    if key == 'display':
        return value.strip() != 'inline'
    return key not in ATTRS and not key.startswith(('data-', 'aria-'))


def entry_paint(el):
    for node in el.iter():
        if local(node) in SHAPES:
            for attr in ('fill', 'stroke'):
                paint = colour(node.get(attr, ''))
                if paint and paint != 'none':
                    return paint
    return ''


def unique_keys(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError('重复 JSON 键：' + key)
        obj[key] = value
    return obj


def check(mapping, root):
    problems = []
    by_id = {}
    unsupported = set()
    definitions = set()
    if local(root) != 'svg':
        problems.append('无法验证非 SVG 根元素')
    for el in root.iter():
        tag = local(el)
        ident = el.get('id') or tag
        if tag not in TAGS or el.tag not in (tag, '{http://www.w3.org/2000/svg}' + tag):
            unsupported.add('无法验证元素：' + ident)
        if tag == 'defs':
            definitions.update(el.iter())
        for key, value in el.attrib.items():
            if unsupported_attr(key, value):
                unsupported.add('无法验证 %s 的属性 %s' % (ident, key))
        if tag in ('text', 'tspan', 'g', 'svg') and el.get('fill', '').strip().lower() == 'none':
            unsupported.add('无法验证文字或继承的无填充：' + ident)
        ident = el.get('id')
        if ident is not None:
            if ident in by_id:
                problems.append('重复 SVG ID：' + ident)
            by_id[ident] = el
    problems.extend(sorted(unsupported))

    legend = mapping['legend']
    group = by_id.get(legend['group'])
    members = set()
    if group is None or local(group) != 'g':
        problems.append('缺少图例分组 ' + legend['group'])
    else:
        members.update(group.iter())
        members.remove(group)
    entries = {}
    for entry in legend['entries']:
        ident = entry['id']
        if ident in entries:
            problems.append('重复图例条目 ID：' + ident)
        entries[ident] = colour(entry['color'])
        el = by_id.get(ident)
        if el not in members:
            problems.append('指定图例分组内缺少条目 ' + ident)
            continue
        shapes = [n for n in el.iter() if local(n) in SHAPES]
        if len(shapes) != 1 or shapes[0] in definitions:
            problems.append('无法验证图例色块：' + ident)
        labels = [n for n in el.iter() if local(n) == 'text' and n not in definitions]
        text = ''.join(''.join(n.itertext()) for n in labels).strip()
        if text != entry['label']:
            problems.append('图例文字不符：%s 实际为 %r' % (ident, text))
        paint = entry_paint(el)
        if not paint or paint != entries[ident]:
            problems.append('图例颜色不符：%s 实际为 %s' % (ident, paint or '无'))

    marks = {}
    for rule in mapping['marks']:
        matched = False
        for ident, el in by_id.items():
            if ident.startswith(rule['prefix']):
                matched = True
                if el in members or el is group or el in definitions:
                    problems.append('图例或定义中的元素不能作为标记：' + ident)
                    continue
                if rule['color_attr'] not in ('fill', 'stroke'):
                    problems.append('无法验证标记取色属性：' + ident)
                    continue
                if local(el) not in SHAPES:
                    problems.append('标记 %s 不是受支持的图形元素' % ident)
                    continue
                if ident in marks:
                    problems.append('标记被重复选择：' + ident)
                marks[ident] = colour(el.get(rule['color_attr'], ''))
        if not matched:
            problems.append('没有找到数据标记 ' + rule['prefix'])
    colors = set(entries.values())
    used = {}
    for ident, paint in marks.items():
        if paint not in colors:
            problems.append('标记 %s 的颜色 %s 不在图例里' % (ident, paint or '无'))
        else:
            used[paint] = used.get(paint, 0) + 1
    for ident, paint in entries.items():
        if paint not in used:
            problems.append('图例条目 %s 没有对应的数据标记' % ident)

    strict = 'mark_entries' in mapping
    if strict:
        expected = mapping['mark_entries']
        if not isinstance(expected, dict):
            problems.append('mark_entries 必须是标记 ID 到条目 ID 的对象')
        else:
            for ident in sorted(marks.keys() - expected.keys()):
                problems.append('权威映射缺少标记 ' + ident)
            for ident, entry_id in expected.items():
                if ident not in marks:
                    problems.append('权威映射含未选中的标记 ' + ident)
                elif not isinstance(entry_id, str) or entry_id not in entries:
                    problems.append('标记 %s 引用未知条目 %r' % (ident, entry_id))
                elif marks[ident] != entries[entry_id]:
                    problems.append('标记 %s 应属 %s，预期 %s，实际 %s' %
                                    (ident, entry_id, entries[entry_id], marks[ident]))
    return {'ok': not problems, 'scope': 'per_mark' if strict else 'color_set_only',
            'legend_entries': len(entries), 'marks_per_color': used, 'problems': problems}


def main():
    if len(sys.argv) != 3:
        raise SystemExit(__doc__.splitlines()[1])
    try:
        mapping = json.loads(Path(sys.argv[1]).read_text('utf-8-sig'), object_pairs_hook=unique_keys)
        # 普通 ElementTree 会丢弃根元素外的样式表处理指令。
        parser = ET.iterparse(sys.argv[2], events=('end', 'pi'))
        for event, node in parser:
            if event == 'pi':
                raise ValueError('无法验证含处理指令的 SVG')
        result = check(mapping, parser.root)
    except (ValueError, ET.ParseError) as exc:
        result = {'ok': False, 'scope': 'invalid_input', 'problems': [str(exc)]}
    print(json.dumps(result, ensure_ascii=True))
    return 0 if result['ok'] else 1


if __name__ == '__main__':
    sys.exit(main())
