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

    def test_exact_field_beats_unrelated_path(self):
        import struct, zlib
        def block(field, kind, value):
            return struct.pack('<4I',1,field,kind,0)+value

        def chunk(name, key=0x92B8C01E):
            table = block(0x794AAAA1,100,block(key,3,name))
            return (b'Relic Chunky\r\n\x1a\0'+bytes(8)+b'DATAAEGD'+
                    struct.pack('<5I',1,len(table)+8,0,zlib.crc32(table),len(table))+table)

        raw = chunk(b'Races\\Necrons\\Structures\\Necron_Monolith\0')
        expected = 'art/ebps/races/necrons/structures/necron_monolith.whm'
        self.assertEqual(inventory.blueprint(raw),(expected,None))
        self.assertIsNone(inventory.blueprint(chunk(b'Races/Necrons/Troops/Necron_Monolith\0',123)))
        self.assertIsNone(inventory.blueprint(chunk(b'Races/Necrons/Troops/../x\0')))
        for blob in (raw[:-1],raw[:31],raw[:-1]+b'x',chunk(b'not-terminated')):
            with self.assertRaises(ValueError):
                inventory.blueprint(blob)

    def test_same_filename_in_two_folders(self):
        troop='art/ebps/races/necrons/troops/necron_monolith.whm'
        building=troop.replace('/troops/','/structures/')
        data = sample('necrons')
        data['models'][troop] = [('DXP2','High',11)]
        data['models'][building] = [('DXP2','DE',22)]
        data['links'] = {k:[('DXP3Data','monolith.rgd')] for k in data['models'] if k!=troop}
        data['titles'] = {building:'Монолит некронов'}
        with tempfile.TemporaryDirectory() as d, patch.object(gui.c.api,'discover',return_value=None), \
                patch.object(ui,'inspect',return_value=data), \
                patch.object(gui.c,'check',side_effect=AssertionError('network')):
            profile = Path(d)
            window=gui.Dashboard(QSettings(str(profile/'test.ini'),QSettings.Format.IniFormat),profile,True)
            window.model_tab.click()
            view=window.models
            self.assertEqual([len(p) for p in view.paths],[2,1,1])
            view.groups[1].click()
            self.assertEqual(building,view.selected())
            self.assertEqual('Монолит некронов',view.list.currentItem().text())
            self.assertIn('monolith.rgd',view.list.currentItem().toolTip())
            view.groups[2].click()
            self.assertEqual(troop,view.selected())
            self.assertNotIn('monolith.rgd',view.list.currentItem().toolTip())
            view.groups[0].click()
            self.assertTrue(view.selected().endswith('/necron_lord.whm'))
            window.close()

    def test_language_fallback(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            game = root/'Engine/Locale/Russian/Engine.ucs'
            patch_file = root/'Mod/Locale/Russian/K5.ucs'
            self.assertEqual({},inventory.names(root,root,{'100'}))
            for path in (game,patch_file):
                path.parent.mkdir(parents=True)
            game.write_text('100\tОбъект\n101\tЗдание\n102\tПрочее\n','utf-16')
            patch_file.write_text('100\tБоевой отряд\n101\t<invalid>\n','utf-16')
            self.assertEqual({'100':'Боевой отряд','101':'Здание'},
                             inventory.names(root,root,{'100','101'}))

    def test_missing_game(self):
        with self.assertRaises(ValueError):
            ui.inspect(None,Path.cwd(),'necrons')


if __name__ == '__main__':
    unittest.main()
