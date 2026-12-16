import hashlib
import json
import re
from copy import deepcopy

from lxml import etree, html

from odoo import _
from odoo.exceptions import ValidationError


NATIVE_TYPE = re.compile(r'native_[a-f0-9]{24}')
DESIGN_KINDS = ('product_card', 'product_list', 'carousel')


def source_family(path):
    return '/shop' if path in ('/shop', '/shop/offers', '/shop/category') else path


def page_root(tree):
    roots = tree.xpath('//*[@id="wrap"]') or tree.xpath('//*[@id="wrapwrap"]/main')
    return roots[0] if roots else None


def section_elements(element):
    if not isinstance(element.tag, str) or element.tag in ('script', 'style'):
        return []
    if element.tag in ('form', 'article') or element.get('id') in ('products_grid_before', 'products_grid'):
        return [element]
    children = [child for child in element if isinstance(child.tag, str) and child.tag not in ('script', 'style') and (child.text_content().strip() or child.xpath('.//img | .//form'))]
    classes = (element.get('class') or '').split()
    transparent = element.tag in ('main',) or any(token in ('container', 'container-fluid', 'row') or token.endswith(('-page', '-shell', '-grid', '-layout')) for token in classes)
    if transparent and children:
        return [part for child in children for part in section_elements(child)]
    return [element] if element.text_content().strip() or element.xpath('.//img | .//form | .//*[@data-ab-history-rail]') else []


def native_parts(root, path):
    parts = []
    family = source_family(path)
    for child in list(root):
        if not isinstance(child.tag, str) or child.tag in ('script', 'style'):
            continue
        if child.get('id') == 'o_wsale_container':
            elements = child.xpath('.//*[@id="products_grid_before" or @id="products_grid"]')
        else:
            elements = section_elements(child)
        for element in elements:
            identity = root.getroottree().getpath(element)[len(root.getroottree().getpath(root)):]
            anchor = element.get('id') or next((token for token in (element.get('class') or '').split() if token.startswith('ab-')), None)
            if anchor is None:
                anchor = identity
            key = 'native_' + hashlib.sha256(f'{family}:{anchor}'.encode()).hexdigest()[:24]
            if any(part['type'] == key for part in parts):
                key = 'native_' + hashlib.sha256(f'{family}:{anchor}:{identity}'.encode()).hexdigest()[:24]
            regions = []
            parent = element.getparent()
            while parent is not None and parent is not root:
                relative = root.getroottree().getpath(parent)[len(root.getroottree().getpath(root)):]
                regions.append('group_' + hashlib.sha256(f'{family}:{relative}'.encode()).hexdigest()[:24])
                parent = parent.getparent()
            regions.reverse()
            components = []
            if element.get('id') == 'products_grid' or element.xpath('.//*[contains(concat(" ",normalize-space(@class)," ")," ab-storefront-product-card ")]'):
                components.extend(('product_card', 'product_list'))
            if element.xpath('.//*[contains(concat(" ",normalize-space(@class)," ")," carousel ")]') or 'data-ab-history-rail' in element.attrib:
                components.append('carousel')
            if 'data-ab-history-rail' in element.attrib and 'product_card' not in components:
                components.append('product_card')
            headings = element.xpath('.//h1 | .//h2 | .//h3')
            label = next((heading.text_content().strip() for heading in headings if heading.text_content().strip()), '')[:160]
            if element.get('id') == 'products_grid_before':
                label = _('Product filters')
            elif element.get('id') == 'products_grid':
                label = _('Product list')
            elif not label:
                label = _('Page section %(number)s', number=len(parts) + 1)
            parts.append({'type': key, 'label': label, 'source': family, 'group': 'group_' + hashlib.sha256(f'{family}:{root.getroottree().getpath(child)[len(root.getroottree().getpath(root)):]}'.encode()).hexdigest()[:24],
                          'column': 'filters' if element.get('id') == 'products_grid_before' else 'products' if element.get('id') == 'products_grid' else 'full',
                          'regions': regions, 'components': components, 'element': element, 'container': child})
    return parts


def validate_native_block(block):
    if set(block) - {'layer_name', 'id', 'type', 'active', 'content', 'style', 'source', 'design', 'label', 'components', 'group', 'rich_text'}:
        raise ValidationError(_('This storefront section is invalid.'))
    if not isinstance(block.get('source'), str) or not block['source'].startswith('/') or len(block['source']) > 256:
        raise ValidationError(_('This storefront section is invalid.'))
    if 'group' in block and (not isinstance(block['group'], str) or not re.fullmatch(r'group_[a-f0-9]{24}', block['group'])):
        raise ValidationError(_('This storefront section is invalid.'))
    if 'label' in block and (not isinstance(block['label'], str) or len(block['label']) > 160):
        raise ValidationError(_('This storefront section is invalid.'))
    components = block.get('components', [])
    if not isinstance(components, list) or len(components) > 3 or any(kind not in DESIGN_KINDS for kind in components):
        raise ValidationError(_('This component design is not supported.'))
    content = block.get('content', {})
    if not isinstance(content, dict) or len(content) > 200 or any(
        not isinstance(key, str) or not re.fullmatch(r'text_(?:card_)?[a-f0-9]{64}', key) or not isinstance(value, str) or len(value) > 4000
        for key, value in content.items()
    ):
        raise ValidationError(_('This storefront section is invalid.'))
    if type(block.get('active', True)) is not bool:
        raise ValidationError(_('This storefront section is invalid.'))


def preview_catalog(tree, root, parts, document_id):
    fields = {node.get('data-ae-field'): node for node in root.xpath('.//*[@data-ae-field]')}
    entries = []
    for part in parts:
        element = part['element']
        entry = {key: value for key, value in part.items() if key not in ('element', 'container')}
        entry['fields'] = [{'key': key, 'label': node.text or '', 'kind': 'text'} for key, node in fields.items() if node is element or element in node.iterancestors()]
        ancestors = []
        parent = element.getparent()
        while parent is not None and parent is not root:
            ancestors.append({'tag': parent.tag, 'attributes': dict(parent.attrib)})
            parent = parent.getparent()
        entry['ancestors'] = list(reversed(ancestors))
        entry['html'] = html.tostring(element, encoding='unicode', with_tail=False)
        entries.append(entry)
    metadata = html.Element('script', id='ae-native-catalog', type='application/json')
    metadata.text = json.dumps({'document_id': document_id, 'parts': entries, 'root_tag': root.tag, 'root_attributes': dict(root.attrib)}, ensure_ascii=True).replace('<', '\\u003c')
    tree.find('head').append(metadata)


def order_native_groups(blocks, parts):
    regions = {part['type']: part['regions'] for part in parts}
    def arrange(items, depth):
        result = []
        emitted = set()
        def group(block):
            chain = regions.get(block['type'], [])
            return chain[depth] if len(chain) > depth else None
        for block in items:
            key = group(block)
            if key is None:
                result.append(block)
            elif key not in emitted:
                result.extend(arrange([item for item in items if group(item) == key], depth + 1))
                emitted.add(key)
        return result
    return arrange(blocks, 0)


def assemble_native(root, parts, blocks, render_block, apply_block):
    blocks = order_native_groups(blocks, parts)
    by_type = {part['type']: part for part in parts}
    parents = {part['type']: part['element'].getparent() for part in parts}
    slots = {}
    containers = {id(part['container']): part['container'] for part in parts}
    repeated = {}
    for part in parts:
        if sum(block['type'] == part['type'] and block.get('active', True) for block in blocks) < 2:
            continue
        container = deepcopy(part['container'])
        nodes = dict(zip(part['container'].iter(), container.iter()))
        element = nodes[part['element']]
        for other in parts:
            if other['type'] != part['type'] and other['element'] in nodes:
                sibling = nodes[other['element']]
                if sibling is not element and sibling not in element.iterancestors() and sibling.getparent() is not None:
                    sibling.getparent().remove(sibling)
        path = []
        while element is not container:
            parent = element.getparent()
            path.append(parent.index(element))
            element = parent
        repeated[part['type']] = (container, tuple(reversed(path)))
    for part in parts:
        if part['element'] is not part['container']:
            slot = html.Element('ae-native-slot')
            slots[part['type']] = slot
            parents[part['type']].replace(part['element'], slot)
    auxiliary = [child for child in root if id(child) not in containers]
    for child in list(root):
        root.remove(child)
    root.text = None
    emitted = set()
    used_types = set()
    for block in blocks:
        if not block.get('active', True):
            continue
        if NATIVE_TYPE.fullmatch(block['type']):
            part = by_type.get(block['type'])
            if not part:
                continue
            if block['type'] in used_types:
                source, path = repeated[block['type']]
                container = deepcopy(source)
                element = container
                for index in path:
                    element = element[index]
                apply_block(element, block, {**part, 'container': container, 'element': element})
                root.append(container)
                continue
            used_types.add(block['type'])
            element = part['element']
            apply_block(element, block, part)
            container = part['container']
            if element is not container:
                parents[part['type']].replace(slots[part['type']], element)
            if id(container) not in emitted:
                root.append(container)
                emitted.add(id(container))
        else:
            for fragment in html.fragments_fromstring(str(render_block(block))):
                if isinstance(fragment, etree._Element):
                    root.append(fragment)
    root.extend(auxiliary)
    for slot in slots.values():
        if slot.getparent() is not None:
            slot.getparent().remove(slot)
    ranks = {block['type']: index for index, block in enumerate(blocks)}
    element_ranks = {id(part['element']): ranks.get(part['type'], len(blocks)) for part in parts}
    def rank(element):
        return min((element_ranks[id(node)] for node in element.iter() if id(node) in element_ranks), default=len(blocks))
    for container in containers.values():
        for parent in reversed(list(container.iter())):
            positions = [index for index, child in enumerate(parent) if rank(child) < len(blocks)]
            children = [parent[index] for index in positions]
            for child in children:
                parent.remove(child)
            for index, child in zip(positions, sorted(children, key=rank)):
                parent.insert(index, child)
    active_filters = any(block.get('active', True) and by_type.get(block['type'], {}).get('column') == 'filters' for block in blocks)
    if any(part['column'] == 'filters' for part in parts) and not active_filters:
        for element in root.xpath('.//*[@id="o_wsale_offcanvas"] | .//*[@data-bs-target="#o_wsale_offcanvas"]'):
            element.getparent().remove(element)
