"""Exercise scheduled source checks using a miniature repository."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


class BatchSources(unittest.TestCase):
    def check(self, source, scheduled=True, package=True, base=None):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for folder in ('order', 'scripts', 'extra/demo', 'base'):
                (root / folder).mkdir(parents=True)
            script = shutil.copy(Path(__file__).with_name('check-build-order.py'), root / 'scripts')
            (root / 'order/base.txt').write_text('')
            (root / 'order/extra.txt').write_text('demo\n' if scheduled else '')
            header = '[package]\nname="demo"\n'
            (root / 'extra/demo/recipe.toml').write_text((header if package else '') + '[source]\n' + source)
            if base is not None:
                (root / 'base/demo').mkdir()
                (root / 'base/demo/recipe.toml').write_text(header + '[source]\n' + base)
            return subprocess.run([sys.executable, script], capture_output=True, text=True)

    def test_missing_package(self):
        result = self.check('urls=[]', package=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('missing [package]', result.stderr)

    def test_base_first(self):
        local = 'git="https://localhost/demo"'
        public = 'git="https://example.org/demo"'
        self.assertEqual(self.check(local, base=public).returncode, 0)
        self.assertIn('demo: loopback source', self.check(public, base=local).stderr)

    def test_multiple_urls(self):
        result = self.check('urls=[{url="https://example.org/demo"},{url="http://localhost/data"}]')
        self.assertIn('demo: loopback source', result.stderr)

    def test_local_archives(self):
        for host in ('127.0.0.1:8932', '127.0.0.2', 'LOCALHOST.', '[::1]'):
            with self.subTest(host=host):
                result = self.check('urls=[{url="http://' + host + '/demo.tar.gz"}]')
                self.assertNotEqual(result.returncode, 0)
                self.assertIn('demo: loopback source', result.stderr)

    def test_local_git(self):
        self.assertIn('demo: loopback source', self.check('git="https://localhost/demo"').stderr)

    def test_public_archive(self):
        self.assertEqual(self.check('urls=[{url="https://example.org/localhost"}]').returncode, 0)

    def test_unscheduled(self):
        self.assertEqual(self.check('git="http://localhost/demo"', False).returncode, 0)


if __name__ == '__main__':
    unittest.main()
