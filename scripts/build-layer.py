#!/usr/bin/env python3
"""Run inside the chroot. Stage only a fresh package matching the selected recipe."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import tomllib

cache = Path(os.environ['XDG_CACHE_HOME'])
bin_dir = cache / 'gozpak/bin'


def identity(package):
    return (package['name'], int(package.get('epoch', 0)), str(package['version']),
            str(package['release']))


def snapshot():
    result = {}
    for path in bin_dir.glob('*.gpkg'):
        if path.is_file() and not path.is_symlink():
            st = path.stat()
            result[path] = (st.st_ino, st.st_ctime_ns, st.st_mtime_ns, st.st_size)
    return result


def build(name):
    if not name or name.startswith(('-', '.')) or '/' in name:
        raise ValueError('expected a package name')
    before = snapshot()
    subprocess.run(['gozpak', 'repo-build', name], check=True)
    recipe_dir = next((Path(base) / name for base in os.environ['GOZPAK_PATH'].split(':')
                       if (Path(base) / name).is_dir()), None)
    if recipe_dir is None:
        raise ValueError('missing recipe')
    recipe = tomllib.loads((recipe_dir / 'recipe.toml').read_text())
    fresh = [path for path, stamp in snapshot().items() if before.get(path) != stamp]
    if len(fresh) != 1:
        raise ValueError(f'expected one new or updated archive, got {len(fresh)}')
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(['tar', '--zstd', '-xf', fresh[0], '-C', tmp], check=True)
        manifest = Path(tmp) / 'manifest.toml'
        if manifest.is_symlink() or not manifest.is_file():
            raise ValueError('missing regular manifest')
        document = tomllib.loads(manifest.read_text())
        actual = identity(document['package'])
        if actual[0] != name or actual != identity(recipe['package']):
            raise ValueError(f'unexpected package {actual}')
        _, epoch, version, release = actual
        prefix = f'{epoch}:' if epoch else ''
        if fresh[0].name != f'{name}-{prefix}{version}-{release}.gpkg':
            raise ValueError('archive filename disagrees with manifest')
        root = Path(tmp) / 'rootfs'
        if recipe.get('meta', {}).get('type') == 'meta':
            if document['manifest']['files'] != [] or root.is_symlink() or (
                    root.exists() and (not root.is_dir() or any(root.iterdir()))):
                raise ValueError('unexpected payload in metadata-only package')
            return
        if root.is_symlink() or not root.is_dir():
            raise ValueError('missing rootfs')
        if not any(
                p.is_symlink() or p.is_file() for p in root.rglob('*')):
            raise ValueError('empty payload')
        # The first GLib pass shares files with the final one. Keep it out of
        # the directory consumed by index-build and publish.sh.
        if name == 'glib2-bootstrap':
            staging = cache / 'gozpak/bootstrap'
            staging.mkdir(exist_ok=True)
            fresh[0].replace(staging / fresh[0].name)
        subprocess.run(['cp', '-a', '--', f'{root}/.', cache / 'installed'], check=True)


for pkg in sys.argv[1:]:
    try:
        build(pkg)
    except subprocess.CalledProcessError as exc:
        print(f'chroot-build: {pkg}: {exc}', file=sys.stderr)
        sys.exit(exc.returncode if exc.returncode > 0 else 128 - exc.returncode)
    except (OSError, KeyError, ValueError) as exc:
        sys.exit(f'chroot-build: {pkg}: {exc}')
