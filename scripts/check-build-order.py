#!/usr/bin/env python3
"""Check the combined batch against the chroot's base-first lookup."""
from ipaddress import ip_address
from pathlib import Path
from urllib.parse import urlsplit
import re
import tomllib

root = Path(__file__).resolve().parents[1]
recipes = {}
shadowed = []
order = []
errors = []
for tree in ('base', 'extra'):
    for path in sorted((root / tree).glob('*/recipe.toml')):
        name = path.parent.name
        if name in recipes:
            shadowed.append(name)
        else:
            recipes[name] = tomllib.loads(path.read_text())
            if not isinstance(recipes[name].get('package'), dict):
                raise SystemExit(f'{path.relative_to(root)}: missing [package] table')

for tree in ('base', 'extra'):
    for name in (root / 'order' / f'{tree}.txt').read_text().splitlines():
        name = name.strip()
        if not name or name.startswith('#'):
            continue
        if name not in recipes:
            errors.append(f'{tree}: unknown recipe {name}')
        if name in order:
            errors.append(f'{tree}: duplicate batch entry {name}')
        order.append(name)

seen = set()
for name in order:
    recipe = recipes.get(name, {})
    source = recipe.get('source', {})
    urls = [item['url'] for item in source.get('urls', [])]
    if 'git' in source:
        urls.append(source['git'])
    for url in urls:
        host = (urlsplit(url).hostname or '').rstrip('.')
        try:
            local = ip_address(host).is_loopback
        except ValueError:
            local = host == 'localhost' or host.endswith('.localhost')
        if local:
            errors.append(f'{name}: loopback source {host}')
    for spec in recipe.get('package', {}).get('build_depends', []):
        dep = re.split('[<>=]', spec, maxsplit=1)[0].strip()
        if dep not in seen:
            errors.append(f'{name} needs {dep} earlier in the batch')
    seen.add(name)
print(f'{len(seen)} scheduled names, {len(recipes.keys() - seen)} unscheduled')
print('Base takes precedence over extra:', ', '.join(shadowed))
if errors:
    raise SystemExit('\n'.join(errors))
