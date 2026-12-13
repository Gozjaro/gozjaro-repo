"""Exercise the inner runner without mounts or the persistent build cache."""
from pathlib import Path
import os
import sys
import subprocess
import tempfile
import unittest

runner = Path(__file__).with_name('build-layer.py')


class LayerTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.bin = self.root / 'gozpak/bin'
        self.bin.mkdir(parents=True)
        self.layer = self.root / 'installed'
        self.layer.mkdir()
        self.recipe = self.root / 'recipes/foo'
        self.recipe.mkdir(parents=True)
        self.meta = '[package]\nname="foo"\nversion="1"\nrelease=1\n'
        (self.recipe / 'recipe.toml').write_text(self.meta)
        self.payload = self.root / 'rootfs'
        self.payload.mkdir()
        (self.payload / 'ok').touch()
        (self.root / 'manifest.toml').write_text(self.meta)
        self.builder = self.root / 'tools/gozpak'
        self.builder.parent.mkdir()

    def invoke(self, body, packages=('foo', 'foo')):
        self.builder.write_text('#!/bin/sh\nset -eu\necho "$2" >> calls\n' + body)
        self.builder.chmod(0o755)
        env = dict(os.environ, PATH=f'{self.builder.parent}:{os.environ["PATH"]}',
                   GOZPAK_PATH=str(self.recipe.parent), XDG_CACHE_HOME=str(self.root))
        return subprocess.run([sys.executable, runner, *packages], cwd=self.root,
                              env=env, capture_output=True, text=True)

    def test_glib_bootstrap_then_final(self):
        for name in ('glib2-bootstrap', 'glib2'):
            directory = self.recipe.parent / name
            directory.mkdir()
            (directory / 'recipe.toml').write_text(self.meta.replace('foo', name))
            result = self.invoke('cp recipes/"$2"/recipe.toml manifest.toml\n'
                                 'echo "$2" > rootfs/ok\n'
                                 'tar --zstd -cf gozpak/bin/"$2"-1-1.gpkg manifest.toml rootfs',
                                 (name,))
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual((self.layer / 'ok').read_text().strip(), name)
        self.assertTrue((self.bin.parent / 'bootstrap/glib2-bootstrap-1-1.gpkg').is_file())
        self.assertEqual(list(self.bin.iterdir()), [self.bin / 'glib2-1-1.gpkg'])

    def test_publish_refuses_seed(self):
        (self.bin / 'glib2-bootstrap-1-1.gpkg').touch()
        result = subprocess.run(['sh', runner.with_name('publish.sh'), self.bin, 'test',
                                 self.root / 'missing-key'], capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('build-only GLib', result.stderr)

    def test_stop(self):
        result = self.invoke('exit 17')
        self.assertEqual(result.returncode, 17, result.stderr)
        self.assertEqual((self.root / 'calls').read_text(), 'foo\n')

    def test_stale(self):
        (self.bin / 'foo-1-1.gpkg').touch()
        self.reject('true')

    def reject(self, body):
        result = self.invoke(body)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual((self.root / 'calls').read_text(), 'foo\n')
        self.assertFalse(list(self.layer.iterdir()))

    pack = 'tar --zstd -cf gozpak/bin/foo-1-1.gpkg manifest.toml rootfs'

    def test_prefix(self):
        self.reject(self.pack.replace('foo-1', 'foo-bar-1'))

    def test_wrong_manifest(self):
        (self.root / 'manifest.toml').write_text(self.meta.replace('foo', 'foo-bar'))
        self.reject(self.pack)

    def test_empty(self):
        (self.payload / 'ok').unlink()
        self.reject(self.pack)

    def test_corrupt(self):
        self.reject('echo bad > gozpak/bin/foo-1-1.gpkg')

    def test_meta(self):
        (self.recipe / 'recipe.toml').write_text(self.meta + '[meta]\ntype="meta"\n')
        (self.root / 'manifest.toml').write_text(self.meta + '[manifest]\nfiles=[]\n')
        result = self.invoke('tar --zstd -cf gozpak/bin/foo-1-1.gpkg manifest.toml')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(list(self.layer.iterdir()))

    def test_good(self):
        result = self.invoke(self.pack)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((self.layer / 'ok').exists())


if __name__ == '__main__':
    unittest.main()
