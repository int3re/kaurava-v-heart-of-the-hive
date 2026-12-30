"""Independent arithmetic checks and optional integration checks on a private build."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import budgets19 as b


def fixture(**items):
    return {**dict.fromkeys(b.LIMITS, 0), "seconds": 24, "req": 120, "bodies": 6,
            "infantry": 2, "max_squads": None, "hp": dict(easy=2430, normal=2160, hard=1080),
            **items}


class BudgetTests(unittest.TestCase):
    def test_scaling(self):
        levels = [{"": 2.5, "heavy": .8}, {"": 2, "heavy": .9}, {}]
        self.assertEqual(b.scaled(10400, "heavy", levels),
                         dict(easy=20800, normal=18720, hard=10400))
        self.assertEqual(b.scaled(2400, "other", levels), dict(easy=6000, normal=4800, hard=2400))
        with self.assertRaises(ValueError):
            b.scaled(10, "bad", levels[:1])

    def test_time_and_funds(self):
        row = fixture()
        pool = dict(seconds=96, req=480, infantry=8)
        out = b.window(row, **pool)
        self.assertEqual((out["bodies"], out["hp"]["hard"]), (24, 4320))
        self.assertEqual(set(out["limited_by"]), set(pool))
        for key in pool:
            other = dict(pool)
            other[key] -= 1
            self.assertEqual(b.window(row, **other)["squads"], 3)
        self.assertEqual(b.window(fixture(seconds=26.4), seconds=79.2, req=800, infantry=18)["squads"], 3)

    def test_no_free_cross_currency(self):
        self.assertEqual(b.window(fixture(req=0), seconds=48, infantry=10)["squads"], 2)
        for key in ("population", "power", "faith", "souls", "support"):
            row = fixture(**{key: 1})
            self.assertEqual(b.window(row, seconds=100, req=800, infantry=10)["squads"], 0)
        self.assertEqual(b.window(fixture(max_squads=1), seconds=99, req=700, infantry=12)["squads"], 1)

    def test_invalid_budget(self):
        for bad in (dict(seconds=2, gp=30), {}, dict(seconds=float("nan")), dict(seconds=-1)):
            with self.assertRaises(ValueError):
                b.window(fixture(), **bad)
        with self.assertRaises(ValueError):
            b.window(fixture(seconds=0), seconds=20)

    def test_broods(self):
        female = fixture(seconds=60, req=520, bodies=1, infantry=0, support=3,
                         hp=dict(easy=6000, normal=4800, hard=2400))
        for i in (0, 1, 2):
            out = b.brood(female, fixture(), i)
            self.assertEqual((out["hp"]["hard"], out["seconds_lower_bound"]), (2400+1080*i, 60+75*i))
            self.assertEqual((out["req"], out["avoided_req"], out["infantry"]), (520, 120*i, 2*i))
        for wrong, n in ((fixture(), 3), (fixture(), -1), (fixture(bodies=7), 2), (fixture(infantry=1), 1)):
            with self.assertRaises(ValueError):
                b.brood(female, wrong, n)

    def test_log_minimization(self):
        with TemporaryDirectory() as work:
            folder = Path(work)
            self.assertEqual(b.logs(folder)["unique_logs"], 0)
            first = ("private_actor K5Port active 32\nK5Port reached gate first 123\n"
                     "K5Port reached gate second 55\nK5Gear commander hp_max 5000\n").encode()
            second = "K5Port reached gate third 75\nK5Evac through at 102\nK5LAB".encode("utf-16")
            for index, content in enumerate((first, first, second, b"", b"x"*2097153)):
                directory = folder / ("private_marker" + str(index))
                directory.mkdir()
                (directory/"scar.log").write_bytes(content)
                (directory/"other.log").write_bytes(b"K5Mother19 brood 1/2")
            report = b.logs(folder)
        self.assertEqual(report["unique_logs"], 2)
        self.assertEqual(report["hp_samples"], {5000: 1})
        self.assertEqual(report["markers"]["scripted"], 1)
        self.assertEqual(report["markers"]["K5Mother19 brood"], 0)
        self.assertEqual(report["timers"]["gate"], {"n": 2, "median": 65})
        self.assertEqual(report["timers"]["evac"], {"n": 1, "median": 102})
        self.assertNotIn("private_", json.dumps(report))


def require(good, label):
    if not good:
        raise ValueError("Budget regression: "+label)


def validate(report):
    """Check the compiled binary results, independent of generator constants."""
    require(report["global_hp"] == {"human": [2.5, 2., 1.], "ai": [1., 1., 1.]}, "global HP")
    require(report["difficulty_damage"] == {"human": 1, "ai": 1}, "non-identity damage")
    roster = report["units"]
    require(len(roster) == 45 and len({u["faction"] for u in roster.values()}) == 10, "coverage")
    require(all(v["squads"] >= 1 for w in report["windows"].values() for v in w.values()), "supply")
    mother, titan = (roster[key] for key in b.NEW)
    for row, expected in ((mother, (520, 60, 3, 3000, 2400, 2400)),
                          (titan, (950, 100, 5, 13000, 10400, 10400))):
        require((row["bodies"], row["max_bodies"], row["max_squads"], row["speed"]) == (1, 1, 1, 12),
                "heavy body limit or mobility")
        require((row["req"], row["seconds"], row["support"],
                 *(row["hp"][level] for level in b.DIFFICULTY)) == expected, "heavy costs/HP")
        require(b.window(row, req=10000, support=20, seconds=600)["squads"] == 1, "duplicate monster")
        for key in ("req", "seconds", "support"):
            pool = dict(req=10000, support=20, seconds=600)
            pool[key] = row[key] - 1
            require(b.window(row, **pool)["squads"] == 0, "free order without "+key)
    require(report["combined"] == dict(req=1470, support=8, infantry=4,
                                       hp=dict(easy=18700, normal=14960, hard=14960)), "combined broods")
    hives = report["hives"]
    require(hives["carnifex_hive"]["support"] + hives["relic_hive"]["support"] == 10
            and hives["support_max"] == 20 and hives["hq"]["infantry"] == 5, "hive supply")
    guns = report["gun_pair_nominal"]
    require(148 < guns["tp_vehicle_high"] < 150 and guns["tp_infantry_med"] < 11
            and guns["tp_commander"] < 26 and guns["tp_building_high"] < 99, "gun pressure")
    term = "tyranids_squad_termagant"
    require(report["windows"]["opening_96"][term]["squads"] == 4, "termagant opening")
    require(report["broods"][-1]["avoided_req"] == 240 and report["broods"][-1]["bodies"] == 13,
            "brood refund")
    for name, expected in ((term, (160, 40, 1800, 20, 52.5, .5)),
                           ("guard_squad_guardsmen", (240, 48, 1440, 27, 49.5, 2.)),
                           ("eldar_guardian_squad", (280, 49.8, 1890, 25, 75.524, 2.))):
        row = report["infantry"][name]
        require(roster[name]["armor"] == "tp_infantry_med" and row["armor_value"] == 100
                and row["armor_floor"] == 0 and row["combat_time_factor"] == 1, "armor comparison")
        require(tuple(row[k] for k in ("full_req", "full_seconds", "full_base_hp", "range",
                                        "dps_full", "hq_req_per_second")) == expected, "infantry costs")
    require(report["termagants"]["tier3"] == dict(bodies=16, base_hp=4560, speed=26, req=220,
            dps_nominal=127.75, research_cost=dict(req=450, power=0, faith=90, seconds=270)), "paid tech")
    require(report["health_research"] == {
        "tyranids_termagant": [(f"tyranids_gaunt_upgrade_research_{i}", 35) for i in range(1, 4)],
        "tyranids_hive_tyrant_hg_dxp3": [("tyranids_hivetyrant_carapace_research", 1.3),
                                        ("tyranids_zz_skirmish_plating_research", 1.3)]
    }, "hidden health upgrade")


def check(data):
    report = b.analyze(data)
    validate(report)
    for keys, value in ((("units", b.NEW[1], "hp", "easy"), 26000),
                        (("units", b.NEW[0], "max_squads"), None),
                        (("units", b.NEW[1], "req"), 0),
                        (("global_hp", "ai"), [.4, 1, 1]),
                        (("gun_pair_nominal", "tp_infantry_med"), 100),
                        (("health_research", "zz_k5_tervigon"), [("unexpected", 1.3)])):
        bad = deepcopy(report)
        target = bad
        for key in keys[:-1]:
            target = target[key]
        target[keys[-1]] = value
        try:
            validate(bad)
        except ValueError:
            continue
        raise AssertionError("Undetected mutation "+str(keys))
    print("BUDGETS 19 PASS | 45 squads, 10 races, 3 difficulties, 6 negative controls")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path, nargs="?")
    args = parser.parse_args()
    tests = unittest.defaultTestLoader.loadTestsFromTestCase(BudgetTests)
    if not unittest.TextTestRunner().run(tests).wasSuccessful():
        raise SystemExit(1)
    if args.data:
        check(args.data)
