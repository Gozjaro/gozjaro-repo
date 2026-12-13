import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import mirror


class Repair(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.live, self.pool, self.backup = [root / n for n in ('live', 'pool', 'backup')]
        self.live.mkdir()
        self.pool.mkdir()
        self.rows = []
        for name in ('a.gpkg', 'b.gpkg'):
            (self.pool / name).write_bytes(b'new')
            self.rows.append(dict(url='http://lan/stable/' + name, size=3,
                                  sha256=hashlib.sha256(b'new').hexdigest()))
        (self.live / 'a.gpkg').write_bytes(b'old')
        (self.live / 'extra.gpkg').write_bytes(b'keep')
        (self.live / 'index.json.sig').write_bytes(b'sig')
        verify = patch('mirror.verify')
        self.verify = verify.start()
        self.addCleanup(verify.stop)

    def run_repair(self):
        (self.live / 'index.json').write_text(json.dumps(self.rows))
        return mirror.repair(self.live, 'http://lan/stable', self.pool, self.backup)

    def test_restore(self):
        self.assertEqual(self.run_repair(), 2)
        self.verify.assert_called_once()
        self.assertEqual((self.backup / 'a.gpkg').read_bytes(), b'old')
        self.assertEqual((self.live / 'extra.gpkg').read_bytes(), b'keep')
        self.assertEqual(self.run_repair(), 0)

    def test_corrupt_source(self):
        (self.pool / 'b.gpkg').write_bytes(b'bad')
        with self.assertRaises(ValueError):
            self.run_repair()
        self.assertEqual((self.live / 'a.gpkg').read_bytes(), b'old')

    def test_invalid_signature(self):
        self.verify.side_effect = ValueError('signature')
        with self.assertRaises(ValueError):
            self.run_repair()
        self.assertFalse(self.backup.exists())

    def test_readable(self):
        previous = mirror.os.umask(0o077)
        try:
            self.run_repair()
        finally:
            mirror.os.umask(previous)
        self.assertEqual((self.live / 'b.gpkg').stat().st_mode & 0o777, 0o644)

    def test_audit_only(self):
        (self.live / 'index.json').write_text(json.dumps(self.rows))
        with self.assertRaisesRegex(ValueError, '2 missing'):
            mirror.repair(self.live, 'http://lan/stable')
        self.assertEqual((self.live / 'a.gpkg').read_bytes(), b'old')

    def test_missing_pool_file(self):
        (self.pool / 'b.gpkg').unlink()
        with self.assertRaises(FileNotFoundError):
            self.run_repair()
        self.assertFalse(self.backup.exists())

    def test_existing_backup(self):
        self.backup.mkdir()
        with self.assertRaises(FileExistsError):
            self.run_repair()
        self.assertEqual((self.live / 'a.gpkg').read_bytes(), b'old')

    def test_symlink(self):
        (self.live / 'b.gpkg').symlink_to(self.pool / 'b.gpkg')
        with self.assertRaises(ValueError):
            self.run_repair()

    def test_interrupted(self):
        replace = Path.replace

        def interrupt(src, dest):
            if dest.name == 'b.gpkg':
                raise InterruptedError
            return replace(src, dest)

        with patch.object(Path, 'replace', interrupt), self.assertRaises(InterruptedError):
            self.run_repair()
        original = self.backup
        self.backup = original.with_name('retry')
        self.assertEqual(self.run_repair(), 1)
        self.assertEqual((original / 'a.gpkg').read_bytes(), b'old')

    def test_bad_index(self):
        for url in ('http://other/a.gpkg', 'http://lan/stable/../a.gpkg', self.rows[0]['url']):
            self.rows[1]['url'] = url
            with self.assertRaises(ValueError):
                self.run_repair()


if __name__ == '__main__':
    unittest.main()
