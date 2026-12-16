"""Read a saved EasyEDA Pro PCB document into the clearance snapshot schema."""

import argparse
import json
from collections import Counter
from pathlib import Path


def pcb_snapshot(path):
    document = None
    pcb_id = None
    records = {}
    with path.open(encoding='utf-8-sig') as source:
        for line in source:
            raw_header, separator, raw_body = line.strip().partition('||')
            if not separator:
                continue
            header = json.loads(raw_header)
            kind = header.get('type')
            if kind == 'DOCHEAD':
                document = json.loads(raw_body.removesuffix('|'))
                if document.get('docType') == 'PCB':
                    pcb_id = document['uuid']
                continue
            if not document or document.get('docType') != 'PCB' or 'id' not in header:
                continue
            key = (kind, header['id'])
            previous = records.get(key)
            ticket = header.get('ticket', 0)
            if previous is None or ticket >= previous[0]:
                body = raw_body.removesuffix('|')
                records[key] = (ticket, json.loads(body) if body else None)
    if pcb_id is None:
        raise ValueError(f'No PCB document header in {path}')

    attributes = {}
    for (kind, _), (_, body) in records.items():
        if kind == 'ATTR' and isinstance(body, dict) and body.get('key') in ('Designator', 'Supplier Part'):
            attributes.setdefault(body.get('parentId'), {})[body['key']] = body.get('value')
    components = []
    counts = Counter()
    for (kind, primitive), (_, body) in records.items():
        if not isinstance(body, dict):
            continue
        counts[kind] += 1
        if kind == 'COMPONENT':
            attr = attributes.get(primitive, {})
            name = body.get('attrs', {}).get('DeviceName', '') if isinstance(body.get('attrs'), dict) else ''
            if isinstance(name, str) and name.startswith('{'):
                name = json.loads(name).get('name', '')
            components.append({
                'pcbId': pcb_id, 'primitiveId': primitive, 'designator': attr.get('Designator'),
                'supplierId': attr.get('Supplier Part'), 'name': name,
                'xMil': body.get('x'), 'yMil': body.get('y'), 'rotationDeg': body.get('angle'),
                'layer': body.get('layerId'),
            })
    return {'ok': True, 'value': {'pcbId': pcb_id, 'components': components,
                                  'recordCounts': dict(sorted(counts.items())), 'pcbFile': path.name}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pcb', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    options = parser.parse_args()
    payload = pcb_snapshot(options.pcb)
    options.output.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(json.dumps(payload['value']['recordCounts'], ensure_ascii=False))


if __name__ == '__main__':
    main()
