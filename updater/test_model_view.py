"""Headless tests of the model list. No Steam client or local game required."""
import os
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication
import dashboard as gui
import model_view as ui
import audit_models182 as inventory


def sample(race):
    root='art/ebps/races/'+race+'/troops/'
    return dict(race=race, missing=[], models={
        root+'necron_lord.whm': [('DXP3','High',1719507),('DXP2','DE',9747046)],
        root+'necron_basic_warrior.whm': [('DXP2','DE',5087897)],
    })


class TestView(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(['K5'])

    def test_summaries(self):
        for tier,word in [('DE','Definitive'),('High','нет'),('loose','мода'),('data','нет')]:
            self.assertIn(word,ui.summary([('X',tier,8)])[0])
        self.assertIn('High',ui.summary([('X','High',15),('Y','DE',100)])[0])
        self.assertEqual('1,72 МБ',ui.size(1719507))

    def test_untrusted_paths(self):
        for component in ('..','/root','..\\abs','A:/x','..\\x','../x','A//B'):
            with self.assertRaises(ValueError):
                inventory.local(Path.cwd(), component)
        with self.assertRaises(ValueError):
            inventory.audit(Path.cwd(),Path.cwd(),'../../x')

    def test_inventory(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d)
            game,mods=base/'game',base/'mods'
            mod=mods/'KauravaNative'
            sub=mod/'Mod/Data/art/ebps/races/necrons/troops'
            sub.mkdir(parents=True)
            (sub/'sample.whm').write_bytes(b'local sample')
            (mod/'KauravaNative.module').write_text(
                '[global]\nModFolder = Mod\nDataFolder.1 = Data\nRequiredMod.1 = DXP3\n')
            game.mkdir()
            (game/'DXP3.module').write_text('ModFolder = DXP3\nArchiveFile.1 = Missing\n')
            view=inventory.audit(game,mods,'necrons')
            self.assertEqual(['Missing.sga'],view['missing'])
            self.assertEqual([('KauravaNative/Data','loose',12)],next(iter(view['models'].values())))
            self.assertEqual(b'local sample',(sub/'sample.whm').read_bytes())

    def test_navigation(self):
        with tempfile.TemporaryDirectory() as d, patch.object(gui.c.api,'discover',return_value=None), \
                patch.object(ui,'inspect',side_effect=lambda g,p,r:sample(r)), \
                patch.object(gui.c,'check',side_effect=AssertionError('network')), \
                patch.object(gui.QDesktopServices,'openUrl',side_effect=AssertionError('external launch')):
            profile = Path(d)
            window=gui.Dashboard(QSettings(str(profile/'test.ini'),QSettings.Format.IniFormat),profile,True)
            window.model_tab.click()
            self.assertTrue(window.inspecting)
            self.assertTrue(window.primary.isHidden())
            self.assertTrue(window.models.selected().endswith('/necron_lord.whm'))
            window.models.list.setCurrentRow(0)
            self.assertTrue(window.models.selected().endswith('/necron_basic_warrior.whm'))
            for i,(race,_) in enumerate(ui.RACES):
                window.models.races.setCurrentIndex(i)
                self.assertEqual(race,window.models.source['race'])
                self.assertFalse(window.grab().isNull())
            window.compare.click()
            self.assertTrue(window.models.isHidden())
            self.assertTrue(window.comparing)
            window.gear.click()
            self.assertTrue(window.details)
            window.model_tab.click()
            self.assertFalse(window.details)
            window.model_tab.click()
            self.assertFalse(window.primary.isHidden())
            self.assertFalse(window.inspecting)
            self.assertFalse((profile/'Mods').exists())
            window.close()

    def test_missing_game(self):
        with self.assertRaises(ValueError):
            ui.inspect(None,Path.cwd(),'necrons')


if __name__ == '__main__':
    unittest.main()
