import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

import compat19 as t


class Profiles(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        mods, self.module, self.backup = t.paths(self.root)
        self.module.parent.mkdir(parents=True)
        (mods/'objective_points_SS').mkdir()
        self.old = (t.d.BASE/'config'/t.MODULE).read_bytes().replace(b'\r\n',b'\n').replace(b'\n',b'\r\n')
        self.module.write_bytes(self.old)
        self.saves = self.root/'saves'
        self.saves.write_bytes(b'preserve')
        self.tree = patch.object(t.d, 'tree_hash', side_effect=self.digest).start()
        self.addCleanup(patch.stopall)

    def digest(self, folder):
        if folder.name == 'objective_points_SS':
            return t.c.api.OLDER_POINTS
        return t.c.api.OLDER_TYRANIDS if self.module.read_bytes()==self.old else t.d.expected()['Tyranids']

    def change(self, action='normalize', guard=lambda: None):
        t.change(self.root, action, lambda *a: None, guard)

    def tearDown(self):
        self.assertEqual(self.saves.read_bytes(),b'preserve')

    def test_roundtrip(self):
        self.change()
        self.assertEqual(t.sha(self.module.read_bytes()),t.NEW)
        self.assertEqual(self.backup.read_bytes(),self.old)
        self.change('undo')
        self.assertEqual(self.module.read_bytes(),self.old)

    def test_guard_during_switch(self):
        calls = []
        def guard():
            calls.append(1)
            if len(calls)==3:
                raise RuntimeError("game started")
        with self.assertRaises(RuntimeError):
            self.change(guard=guard)
        self.assertEqual(self.module.read_bytes(),self.old)

    def test_no_custom_profile(self):
        self.module.write_bytes(self.old+b'custom')
        with self.assertRaises(ValueError):
            self.change()
        self.assertFalse(self.backup.exists())

    def test_damaged_backup(self):
        self.change()
        self.backup.write_bytes(b'changed')
        with self.assertRaises(ValueError):
            self.change('undo')
        self.assertEqual(t.sha(self.module.read_bytes()),t.NEW)

    def test_missing_points(self):
        self.tree.side_effect = [t.c.api.OLDER_TYRANIDS,'wrong']
        with self.assertRaises(ValueError):
            self.change()
        self.assertEqual(self.module.read_bytes(),self.old)

    def test_post_check_rollback(self):
        self.tree.side_effect = [t.c.api.OLDER_TYRANIDS,t.c.api.OLDER_POINTS,'wrong']
        with self.assertRaisesRegex(ValueError,'восстановлен'):
            self.change()
        self.assertEqual(self.module.read_bytes(),self.old)


if __name__ == '__main__':
    unittest.main()
