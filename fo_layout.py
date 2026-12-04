"""Build native XSL-FO tables from explicit, document-independent bindings."""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET

FO = "http://www.w3.org/1999/XSL/Format"
XSL = "http://www.w3.org/1999/XSL/Transform"
XLINK = "http://www.w3.org/1999/xlink"


def add(parent, tag, namespace=FO, **attrs):
    return ET.SubElement(parent, f"{{{namespace}}}{tag}", attrs)


def length(value):
    if type(value) in (int, float):
        if not 0 <= value < float('inf'):
            raise ValueError('Layout lengths must be finite and nonnegative.')
        return f'{value:g}pt'
    if not isinstance(value, str) or not value.strip():
        raise ValueError('Layout lengths must be numbers in points or nonempty FO lengths.')
    return value


def name(value):
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_.-]*', value):
        raise ValueError(f'Invalid layout name: {value!r}.')
    return value


def attributes(value):
    if not isinstance(value, dict) or not all(
            isinstance(k, str) and re.fullmatch(r'[A-Za-z_][A-Za-z0-9_.-]*', k)
            and isinstance(v, str) and v for k, v in value.items()):
        raise ValueError('Layout attributes must map FO property names to nonempty strings.')
    return value


def layout_pages(config, page_count):
    if not isinstance(config, dict) or config.keys() - {'pages', 'styles', 'attributes'}:
        raise ValueError('layout accepts pages, styles and attributes.')
    pages = config.get('pages', [])
    if not isinstance(pages, list):
        raise ValueError('layout.pages must be an array.')
    result = {}
    for page in pages:
        if not isinstance(page, dict) or page.keys() - {'page', 'margin', 'content'}:
            raise ValueError('A layout page accepts page, margin and content.')
        index = page.get('page')
        if type(index) is not int or not 1 <= index <= page_count or index in result:
            raise ValueError('Layout pages must have unique source page numbers.')
        length(page.get('margin', 0))
        if not isinstance(page.get('content'), list) or not page['content']:
            raise ValueError('Each layout page needs a nonempty content array.')
        result[index] = page
    return result


def field_names(pages):
    result = set()

    def visit(value):
        if isinstance(value, dict):
            if 'field' in value:
                result.add(name(value['field']))
            for child in value.values():
                visit(child)
        elif isinstance(value, list):
            for child in value:
                visit(child)

    visit(list(pages.values()))
    return result


def append_layout(stylesheet, config, pages, fields, resolve_source, svg_nodes):
    """Append shared styles, field templates and native page templates."""
    styles = config.get('styles', {})
    if not isinstance(styles, dict):
        raise ValueError('layout.styles must be an object.')
    for key, settings in styles.items():
        group = add(stylesheet, 'attribute-set', XSL, name=name(key))
        for prop, setting in attributes(settings).items():
            add(group, 'attribute', XSL, name=prop).text = setting
    attributes(config.get('attributes', {}))
    for key in sorted(field_names(pages)):
        if key not in fields or fields[key] is None:
            raise ValueError(f'Unknown layout field: {key}. Add a named binding to fields.')
        template = add(stylesheet, 'template', XSL, name='field-' + key)
        template.append(fields[key])
    used_sources = set()

    def options(node, spec, base=None):
        settings = dict(base or {})
        if 'style' in spec:
            style = name(spec['style'])
            if style not in styles:
                raise ValueError(f'Unknown layout style: {style}.')
            for prop in styles[style]:
                settings.pop(prop, None)
            node.set(f'{{{XSL}}}use-attribute-sets', style)
        node.attrib.update(settings)
        node.attrib.update(attributes(spec.get('attributes', {})))

    def rows(parent, values):
        if not isinstance(values, list) or not values:
            raise ValueError('A table section needs a nonempty row array.')
        for row in values:
            if not isinstance(row, dict) or row.keys() - {'cells', 'attributes', 'style', 'repeat'}:
                raise ValueError('A table row accepts cells, attributes, style and repeat.')
            row_parent = parent
            if 'repeat' in row:
                if not isinstance(row['repeat'], str) or not row['repeat'].strip():
                    raise ValueError('A row repeat must be a nonempty XPath node-set expression.')
                row_parent = add(parent, 'for-each', XSL, select=row['repeat'])
            output = add(row_parent, 'table-row')
            options(output, row)
            if not isinstance(row.get('cells'), list) or not row['cells']:
                raise ValueError('Each table row needs cells.')
            for cell in row['cells']:
                if not isinstance(cell, dict) or cell.keys() - {'content', 'attributes', 'style'}:
                    raise ValueError('A table cell accepts content, attributes and style.')
                target = add(output, 'table-cell')
                options(target, cell)
                content(target, cell.get('content'))

    def content(parent, values):
        if not isinstance(values, list) or not values:
            raise ValueError('Layout content must be a nonempty array.')
        for spec in values:
            if not isinstance(spec, dict):
                raise ValueError('Layout content entries must be objects.')
            kinds = spec.keys() & {'table', 'text', 'source', 'field', 'image'}
            if len(kinds) != 1 or spec.keys() - (kinds | {'attributes', 'style'}):
                raise ValueError('Use exactly one table, text, source, field or image per content entry.')
            kind = next(iter(kinds))
            if kind == 'table':
                table = spec['table']
                if not isinstance(table, dict) or table.keys() - {'columns', 'rows', 'header'}:
                    raise ValueError('A table accepts columns, rows and optional header.')
                if not isinstance(table.get('columns'), list) or not table['columns']:
                    raise ValueError('A table needs column widths.')
                target = add(parent, 'table', **{'table-layout': 'fixed', 'width': '100%',
                                                'border-collapse': 'collapse'})
                options(target, spec)
                for column in table['columns']:
                    add(target, 'table-column', **{'column-width': length(column)})
                if 'header' in table:
                    rows(add(target, 'table-header'), table['header'])
                rows(add(target, 'table-body'), table.get('rows'))
            elif kind == 'field':
                if set(spec) != {'field'}:
                    raise ValueError('Style fields through their binding or enclosing cell/block.')
                add(parent, 'call-template', XSL, name='field-' + name(spec['field']))
            elif kind == 'image':
                identifier = spec['image']
                if not isinstance(identifier, str) or identifier not in svg_nodes:
                    raise ValueError(f'Unknown source image: {identifier!r}.')
                original = svg_nodes[identifier]
                href = original.get(f'{{{XLINK}}}href', '')
                if not original.tag.endswith('}image') or not href.startswith('data:image/'):
                    raise ValueError('Layout images must select an embedded source image ID.')
                target = add(add(parent, 'block'), 'external-graphic', src="url('" + href + "')")
                options(target, spec)
                used_sources.add(identifier)
            else:
                base = {}
                text = spec.get('text')
                if kind == 'source':
                    item = resolve_source(spec['source'])
                    if 'binding' in item:
                        raise ValueError(f"Source {item['id']} is already replaced by {item['binding']}.")
                    source_style = item['style']
                    size = float(source_style.get('font-size', 10))
                    base = {key: source_style[key] for key in ('font-family', 'font-weight', 'font-style')
                            if key in source_style}
                    base.update({'font-size': length(size), 'line-height': length(size * 1.2),
                                 'color': source_style.get('fill', '#000000')})
                    text = item['text']
                    used_sources.add(item['id'])
                if not isinstance(text, str):
                    raise ValueError('Layout text must be a string.')
                target = add(parent, 'block')
                options(target, spec, base)
                add(target, 'text', XSL).text = text

    for index, page in pages.items():
        template = add(stylesheet, 'template', XSL, name=f'page-{index}')
        content(template, page['content'])
    return used_sources
