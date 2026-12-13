#!/usr/bin/env python3
"""Audit or restore the payloads of an existing signed LAN snapshot."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile


def verify(snapshot):
    with tempfile.TemporaryDirectory() as cache:
        subprocess.run([os.environ.get('GOZPAK', 'gozpak'), 'sync', str(snapshot)],
                       env=dict(os.environ, XDG_CACHE_HOME=cache), check=True)


def matches(path, row):
    if path.is_symlink() or not path.is_file() or path.stat().st_size != row['size']:
        return False
    with path.open('rb') as file:
        return hashlib.file_digest(file, 'sha256').hexdigest() == row['sha256']


def repair(live, base, pool=None, backup=None):
    live = live.resolve(strict=True)
    prefix = base.rstrip('/') + '/'
    metadata = {name: (live / name).read_bytes() for name in ('index.json', 'index.json.sig')}
    with tempfile.TemporaryDirectory() as tmp:
        for name, data in metadata.items():
            (Path(tmp) / name).write_bytes(data)
        verify(Path(tmp))
    rows = json.loads(metadata['index.json'])
    if not isinstance(rows, list) or not rows:
        raise ValueError('expected a nonempty package list')
    packages = {}
    for row in rows:
        url = row['url']
        name = url.removeprefix(prefix)
        if not url.startswith(prefix) or not re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9+._:-]*\.gpkg', name):
            raise ValueError(f'unexpected package URL: {url}')
        if name in packages:
            raise ValueError(f'duplicate package: {name}')
        packages[name] = row
    bad = [n for n, row in packages.items() if not matches(live / n, row)]
    if bad and pool is None:
        raise ValueError(f'{len(bad)} missing or incorrect packages:\n' + '\n'.join(bad))
    if bad:
        if backup is None or backup.resolve().is_relative_to(live):
            raise ValueError('choose a new backup directory outside the mirror')
        with tempfile.TemporaryDirectory(dir=live) as tmp:
            stage = Path(tmp)
            for name in bad:
                target = live / name
                if target.is_symlink() or (target.exists() and not target.is_file()):
                    raise ValueError(f'expected regular file: {target}')
                shutil.copyfile(pool / name, stage / name)
                if not matches(stage / name, packages[name]):
                    raise ValueError(f'incorrect replacement: {name}')
                (stage / name).chmod(0o644)
            backup.mkdir(mode=0o700)
            for name in bad:
                if (live / name).exists():
                    shutil.copy2(live / name, backup / name)
            if any((live / n).read_bytes() != data for n, data in metadata.items()):
                raise ValueError('snapshot changed during repair')
            for name in bad:
                (stage / name).replace(live / name)
        for name, row in packages.items():
            if not matches(live / name, row):
                raise ValueError(f'failed post-check: {name}')
    if any((live / n).read_bytes() != data for n, data in metadata.items()):
        raise ValueError('snapshot changed during verification')
    print(f'{len(packages)} packages verified, {len(bad)} restored')
    return len(bad)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('base_url')
    parser.add_argument('--pool', type=Path)
    parser.add_argument('--backup', type=Path)
    args = parser.parse_args()
    if bool(args.pool) != bool(args.backup):
        parser.error('--pool and --backup must be used together')
    try:
        repair(args.directory, args.base_url, args.pool, args.backup)
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as error:
        raise SystemExit(str(error))
