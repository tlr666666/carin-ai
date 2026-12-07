import tempfile
import unittest
from pathlib import Path

from cairn import store


class StoreTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)

    def tearDown(self):
        self.temporary.cleanup()

    def test_inside_blocks_escape(self):
        with self.assertRaises(ValueError):
            store.inside(self.root, '../outside.txt')

    def test_write_then_read_roundtrip(self):
        store.writeText(self.root, 'a/b.txt', '你好\n世界\n')
        self.assertEqual(store.readText(self.root, 'a/b.txt'), '你好\n世界\n')

    def test_read_missing_returns_none(self):
        self.assertIsNone(store.readText(self.root, 'missing.txt'))

    def test_json_roundtrip_and_fallback(self):
        self.assertIsNone(store.readJson(self.root, 'missing.json'))
        store.writeJson(self.root, 'x.json', {'b': 1, 'a': 2})
        self.assertEqual(store.readJson(self.root, 'x.json'), {'a': 2, 'b': 1})

    def test_digest_changes_with_content(self):
        store.writeText(self.root, 'f.txt', 'one')
        first = store.fileDigest(self.root, 'f.txt')
        store.writeText(self.root, 'f.txt', 'two')
        self.assertIsNotNone(first)
        self.assertNotEqual(first, store.fileDigest(self.root, 'f.txt'))

    def test_digest_missing_returns_none(self):
        self.assertIsNone(store.fileDigest(self.root, 'nope.txt'))


if __name__ == '__main__':
    unittest.main()
