#!/usr/bin/env python3
"""Check dependency names, not versions or availability on a binary mirror."""
from pathlib import Path
import re
import tomllib

root = Path(__file__).resolve().parents[1]
packages = {}
providers = set()

def name(spec):
    return re.split('[<>=]', spec, maxsplit=1)[0].strip()

for tree in ('base', 'extra'):
    for path in sorted((root / tree).glob('*/recipe.toml')):
        package = tomllib.loads(path.read_text())['package']
        packages[path.relative_to(root)] = package
        providers.add(package['name'])
        providers.update(map(name, package.get('provides', [])))

failures = []
for path, package in packages.items():
    for key in ('depends', 'build_depends'):
        for spec in package.get(key, []):
            if name(spec) not in providers:
                failures.append(f'{path}: unresolved {key}: {spec}')
print(f'{len(packages)} recipes, {len(failures)} unresolved dependency names')
if failures:
    raise SystemExit('\n'.join(failures))
