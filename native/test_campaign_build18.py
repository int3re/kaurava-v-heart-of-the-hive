"""Synthetic data only. No installation or compiled test peer required."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import campaign_build18 as build


def put(root,name,blob=b"test"):
    p=root/name
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_bytes(blob)
    return p


def layout(base):
    game,mods,stage=base/"game",base/"mods",base/"campaign"
    for path in build.CORE:
        put(game,path)
    for name in (*build.DEPS,"objective_points_SS"):
        put(mods/name,name+".module")
        put(mods/name,"Data/units.rgd")
    put(stage,"KauravaNative.module")
    put(stage,"k5-build.txt")
    put(stage,"Mod/Data/scar/winconditions/K5Brood.scar")
    return game,mods,stage


def read(paths):
    game,mods,stage=paths
    return build.with_campaign(build.fixed(game,mods),stage)


class TestBuild(unittest.TestCase):
    def setUp(self):
        folder=TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root=Path(folder.name)
        self.paths=layout(root/"first")
        self.other=layout(root/"second")
        self.local=read(self.paths)

    def test_long_speech_file(self):
        leaf=Path('Tyranids_Art')/'Data'/('hive'*19)/('speech'*28+'.fda')
        for tree in (self.paths,self.other):
            root=tree[1]
            self.assertGreater(len(str(root/leaf)),260)
            extended=build.io_root(root)
            self.assertEqual(extended,build.io_root(extended))
            f=put(extended,leaf,b'common')
            self.addCleanup(f.unlink,missing_ok=True)
        a,b=read(self.paths),read(self.other)
        self.assertEqual(build.label(a),build.label(b))
        self.assertEqual(['Tyranids_Art'],build.differences(self.local,a))
        f.write_bytes(b'changed')
        self.assertEqual(['Tyranids_Art'],build.differences(a,read(self.other)))

    def test_move(self):
        self.assertEqual(build.label(self.local),build.label(read(self.other)))

    def test_component_changes(self):
        game,mods,stage=self.other
        for name,f in [("DE",game/"DXP3"/"DXP3Data.sga"),("DE",game/"W40k.exe"),
                       ("KauravaNative",stage/"Mod/Data/scar/winconditions/K5Brood.scar"),
                       *((name,mods/name/"Data/units.rgd") for name in build.DEPS)]:
            with self.subTest(component=name):
                f.write_bytes(b"Test")
                changed=read(self.other)
                self.assertEqual([name],build.differences(self.local,changed))
                self.assertNotEqual(build.label(self.local),build.label(changed))
                f.write_bytes(b"test")

    def test_extra_file(self):
        put(self.other[2],"Mod/Data/attrib/stray.rgd")
        self.assertEqual(["KauravaNative"],build.differences(self.local,read(self.other)))

    def test_dependency_graph(self):
        mods=self.other[1]
        put(mods,"objective_points_SS/Data/units.rgd",b"ignored")
        self.assertEqual(self.local,read(self.other))
        put(mods,"Tyranids/Tyranids.module",b"[global]\r\nRequiredMod.1 = Objective_Points_SS\r\n")
        a=read(self.other)
        self.assertEqual(["Tyranids","objective_points_SS"],build.differences(self.local,a))
        put(mods,"objective_points_SS/Data/units.rgd",b"used")
        self.assertEqual(["objective_points_SS"],build.differences(a,read(self.other)))

    def test_missing_data(self):
        with self.assertRaises(ValueError):
            build.with_campaign(self.local,self.other[0])
        with self.assertRaises(ValueError):
            build.label({"DE":"0"*64})
        with self.assertRaises(ValueError):
            build.combine([("x","0"*64),("x","1"*64)])


if __name__=="__main__":
    unittest.main()
