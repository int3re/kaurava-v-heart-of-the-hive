"""Read-only budget and pressure report for a staged Kaurava campaign.

Use python -B src/budgets19.py <assembled Mod/Data> [--logs <archived logs>].
Only a full report needs the local DXP3Data.sga. Nothing is written.
"""
import argparse
from collections import Counter
from hashlib import sha256
import json
from math import floor, isfinite, prod
from pathlib import Path
import re
from statistics import median
import struct

STOCK={
    "guard": ("guard_squad_guardsmen","guard_squad_kasrkin","guard_squad_baneblade"),
    "space_marines": ("space_marine_squad_tactical","space_marine_squad_dreadnought","space_marine_squad_land_raider"),
    "necrons": ("necron_basic_warrior_squad","necron_immortal_squad","necron_heavy_destroyer_squad"),
    "chaos": ("chaos_marine_squad","chaos_squad_khorne_berserker","chaos_squad_predator"),
    "orks": ("ork_squad_slugga","ork_squad_tankbusta","ork_squad_squiggoth"),
    "eldar": ("eldar_guardian_squad","eldar_squad_fire_dragon","eldar_squad_avatar"),
    "dark_eldar": ("dark_eldar_squad_warrior","dark_eldar_squad_wych","dark_eldar_squad_dais_of_destruction"),
    "tau": ("tau_fire_warrior_squad","tau_broadside_battlesuit_squad","tau_greater_knarloc_squad"),
    "sisters": ("sisters_squad_battle_sister","sisters_squad_celestian","sisters_squad_living_saint"),
}

SWARM = (
    ("spinegaunt", "termagant", "hormagaunt", "genestealer", "gargoyle"),
    ("warrior", "ravener", "lictor", "biovores", "zoanthropes"),
    ("carnifex_khazi", "carnifex_skiller", "carnifex", "carnifex_uber", "trygon"),
)
NEW = ("zz_k5_tervigon_squad", "zz_k5_hierophant_squad")
STAGES = ("opening", "specialists", "heavy")
DIFFICULTY = ("easy", "normal", "hard")
CURRENCIES = {"req": 0xE330DA1C, "power": 0x150FB7E0, "population": 0xA7269BCD,
              "faith": 0x95C6E512, "souls": 0xE67C5779}
LIMITS = ("req", "power", "population", "faith", "souls", "infantry", "support", "seconds")


def scaled(base, entity, levels):
    if len(levels) != 3:
        raise ValueError("Missing difficulty")
    return {name: round(base * level.get("", 1.) * level.get(entity, 1.), 3)
            for name, level in zip(DIFFICULTY, levels)}


def window(row, **budget):
    """Constant funds, one idle factory. No income or losses during the window."""
    if set(budget) - set(LIMITS) or "seconds" not in budget:
        raise ValueError("Specify a queue duration and known resources")
    if any(not isfinite(value) or value < 0 for value in budget.values()):
        raise ValueError("Negative or invalid budget")
    if row["seconds"] <= 0:
        raise ValueError("No measurable queue")
    bounds = {key: floor((budget.get(key, 0) + 1e-6) / row[key])
              for key in LIMITS if row[key] > 0}
    if row["max_squads"]:
        bounds["squad_limit"] = row["max_squads"]
    count = min(bounds.values())
    return {"squads": count, "bodies": row["bodies"]*count,
            "limited_by": [k for k, v in bounds.items() if v == count],
            "hp": {k: round(v*count, 3) for k, v in row["hp"].items()}}


def brood(mother, term, count):
    """Earliest ideal brood checkpoints, under the two-token mission rule."""
    if count not in (0, 1, 2) or term["bodies"] != 6 or term["infantry"] != 2:
        raise ValueError("Unexpected brood contract")
    return {"seconds_lower_bound": mother["seconds"]+75*count,
            "req": mother["req"], "avoided_req": term["req"]*count,
            "support": mother["support"], "infantry": term["infantry"]*count,
            "bodies": mother["bodies"] + term["bodies"]*count,
            "hp": {k: round(mother["hp"][k] + count*term["hp"][k], 3) for k in DIFFICULTY}}


def _table(raw):
    import battle_gear12 as g
    return g._table(g._read(raw))


def _sub(table, *keys):
    import battle_gear12 as g
    for key in keys:
        tag, raw = table[key]
        if tag != 100:
            raise ValueError(f"Expected nested RGD table {key:08X}")
        table = g._table(raw)
    return table


def _num(table, *keys):
    tag, raw = _sub(table, *keys[:-1])[keys[-1]]
    if tag != 0:
        raise ValueError(f"Expected RGD float {keys[-1]:08X}")
    number = struct.unpack_from("<f", raw)[0]
    if not isfinite(number) or number < 0:
        raise ValueError("Invalid unit budget number")
    return round(number, 5)


def _price(time, bodies=1):
    costs = _sub(time, 0xE7056DB7)
    result = {k: round(_num(costs, field)*bodies, 4) for k, field in CURRENCIES.items()}
    result["seconds"] = round(_num(time, 0x0338164A)*bodies, 4)
    return result


def _cost(entity, bodies):
    return _price(_sub(entity, 0xE3506FDF, 0x8A6E8012), bodies)


def _limit(squad):
    import battle_gear12 as g
    section = 0x0D7E048C
    if section not in squad:
        return None
    caps = []
    for tag, raw in _sub(squad, section, 0xE925FAF8).values():
        if tag != 100:
            continue
        row = g._table(raw)
        kind = g._name(row)
        if kind == "required_squad_cap":
            caps.append(_num(row, 0x6D9C62C4))
        elif kind == "required_cumulative_squad_cap":
            caps.append(_num(row, 0x63BBC72D))
    return int(min(caps)) if caps else None


def _unit(read, faction, name, stage, levels):
    import battle_gear12 as g
    squad = read(f"sbps/races/{faction}/{name}")
    load = _sub(squad, 0xE5E5A333)
    path = g._string(_sub(load, 0x885F1978)[0x5ABB4D2B]).replace("\\", "/").lower()
    if not re.fullmatch(r"ebps/races/[a-z_]+/(?:troops|vehicles)/[a-z0-9_]+\.lua", path):
        raise ValueError(f"Unknown entity link for {name}")
    source = path[:-4]
    entity = read(source)
    bp = source.split("/")[-1]
    n = _num(load, 0xD20D05D5)
    if n < 1 or n > _num(load, 0x951DDDCA) or n != int(n):
        raise ValueError(f"Dynamic starting squad {name}")
    n = int(n)
    # None of these squads credits extra resources at birth.
    birth = _sub(load, 0x1BCD1698)
    if any(_num(birth, key) for key, (kind, _) in birth.items() if kind == 0):
        raise ValueError(f"Unexpected birth resources for {name}")
    hp = n * _num(entity, 0x90255BA9, 0xF0A351FD)
    return {"faction": faction, "stage": stage, "entity": bp, "bodies": n,
            "max_bodies": int(_num(load, 0x951DDDCA)), "max_squads": _limit(squad),
            "speed": _num(entity, 0x4B94C56B, 0xFF8E60C4),
            "armor": g._name(_sub(entity, 0x105C0436, 0x8955BEB5)),
            "infantry": _num(squad, 0x0F0E2BE3, 0x4FA5F61A),
            "support": _num(squad, 0x0F0E2BE3, 0x0688D643),
            "base_hp": hp, "hp": scaled(hp, bp, levels), **_cost(entity, n)}


def _hives(read):
    import battle_gear12 as g
    caps = _sub(read("racebps/tyranids_race"), 0xFAF148C6)
    result = {"support_base": _num(caps, 0xF690392C), "support_max": _num(caps, 0x6F9395DE),
              "infantry_base": _num(caps, 0x8F7C9899), "infantry_max": _num(caps, 0x6D9C62C4)}
    for name in ("hq", "gaunt_hive", "warrior_hive", "xeno_hive", "carnifex_hive", "relic_hive"):
        structure = read("ebps/races/tyranids/structures/tyranids_"+name)
        row = _cost(structure, 1)
        row.update(infantry=0, support=0)
        stack = [structure]
        while stack:
            table = stack.pop()
            for tag, raw in table.values():
                if tag == 100:
                    stack.append(g._table(raw))
            if g.TYPE not in table:
                continue
            field = {"squad_cap_player_modifier": "infantry",
                     "support_cap_player_modifier": "support"}.get(g._name(table))
            if field:
                if (g._name(_sub(table, 0x5FB72C11)) != "tp_mod_usage_addition"
                        or g._name(_sub(table, 0x3E1E5AA6)) != "tp_mod_apply_to_player"
                        or _num(table, 0x1F031B44) != 1):
                    raise ValueError(f"Non-additive cap in {name}")
                row[field] += _num(table, g.VALUE)
        result[name] = row
    for name in ("adv_magma_vent", "digest_pool"):
        structure = read("ebps/races/tyranids/structures/tyranids_"+name)
        result[name] = {"req_per_second": _num(structure, 0xF96A6F31, 0x70EC8A9C)}
    tower = read("ebps/races/tyranids/structures/tyranids_capillary_tower")
    effect, = [v for _, v in g._modifier_rows(_sub(tower, 0xC0AC117D, g.MODIFIERS))
               if g._name(v) == "income_requisition_player_modifier"]
    if g._name(_sub(effect, 0x5FB72C11)) != "tp_mod_usage_multiplication":
        raise ValueError("Unexpected tower income")
    result["capillary_tower"] = {"req_factor": _num(effect, g.VALUE)}
    return result


def _damage(gun):
    """Direct fire against a stationary target. No splash, accuracy buffs or cover."""
    import battle_gear12 as g
    import titanunit19 as t
    damage = t._sub(gun, "area_effect", "weapon_damage", "armour_damage")
    low, high = (_num(damage, t.FIELD[k]) for k in ("min_damage", "max_damage"))
    acc, cycle = (_num(gun, t.FIELD[k]) for k in ("accuracy", "reload_time"))
    if not cycle or acc > 1:
        raise ValueError("Invalid weapon cycle")
    values = {}
    for tag, raw in t._sub(damage, "armour_piercing_types").values():
        if tag != 100:
            continue
        row = g._table(raw)
        armor = g._name(t._sub(row, "armour_type"))
        if armor in ("tp_vehicle_high", "tp_building_high", "tp_monster_high",
                     "tp_commander", "tp_infantry_med"):
            ap = _num(row, t.FIELD["armour_piercing_value"])/100
            values[armor] = (low+high)*.5*acc*ap/cycle
    return values


def _guns(read):
    import battle_gear12 as g
    import titanunit19 as t
    entity = read("ebps/races/tyranids/troops/"+t.ENTITY)
    totals = Counter()
    for slot, expected in (("hardpoint_01", t.LEFT), ("hardpoint_02", t.RIGHT)):
        point = t._sub(entity, "combat_ext", "hardpoints", slot, "weapon_table", "weapon_01")
        name = g._string(point[t.FIELD["weapon"]]).replace("\\", "/").lower()
        if name != "weapon/"+expected+".lua":
            raise ValueError("Unknown gun")
        totals.update(_damage(read(name[:-4])))
    return {k: round(v, 2) for k, v in totals.items()}


def _infantry(read, name, row):
    import battle_gear12 as g
    import titanunit19 as t
    race = row["faction"]
    entity = read(f"ebps/races/{race}/troops/"+row["entity"])
    squad = read(f"sbps/races/{race}/"+name)
    reinf = _sub(squad, 0x7B636725)
    upgrade = _price(_sub(reinf, 0xE7056DB7))
    count = row["max_bodies"]
    diff = count-row["bodies"]
    point = t._sub(entity, "combat_ext", "hardpoints", "hardpoint_01", "weapon_table")
    gun = g._string(t._sub(point, "weapon_01")[t.FIELD["weapon"]]).lower().replace("\\", "/")
    if not re.fullmatch(r"weapon/[a-z_0-9]+\.lua", gun):
        raise ValueError("Unexpected armament")
    weapon = read(gun[:-4])
    dps = _damage(weapon)["tp_infantry_med"]
    race_bp = read(f"racebps/{race}_race")
    hq = read(f"ebps/races/{race}/structures/{race}_hq")
    return {"armor_value": _num(entity, 0x90255BA9, 0x6273B874),
            "armor_floor": _num(entity, 0x90255BA9, 0x844F3E07),
            "regen": _num(entity, 0x90255BA9, 0x36C43493),
            "reinforce": upgrade, "combat_time_factor": _num(reinf, 0x2DCB5D46),
            "full_req": row["req"] + diff*upgrade["req"],
            "full_seconds": row["seconds"] + diff*upgrade["seconds"],
            "full_base_hp": row["base_hp"]/row["bodies"]*count,
            "weapon": gun, "range": _num(weapon, t.FIELD["max_range"]),
            "dps_per_body": round(dps, 4), "dps_initial": round(dps*row["bodies"], 3),
            "dps_full": round(dps*count, 3), "max_upgrades": _num(reinf, 0x2AB4D94B),
            "starting_req": _num(race_bp, 0xC5EE77CF, CURRENCIES["req"]),
            "cap_req": _num(race_bp, 0x8B5B5240, CURRENCIES["req"]),
            "hq_req_per_second": _num(hq, 0xF96A6F31, 0x70EC8A9C)}


def _research(read, name):
    import battle_gear12 as g
    root = read("research/"+name)
    effects = {}
    for _, row in g._modifier_rows(_sub(root, g.MODIFIERS)):
        target = g._string(row[g.TARGET])
        key = (target, g._name(row))
        if key in effects:
            raise ValueError(f"Duplicate modifier in {name}")
        effects[key] = (g._name(_sub(row, 0x5FB72C11)), _num(row, g.VALUE),
                        bool(row[0x66186030][1][0]))
    return root, effects


def _opponents(read):
    """Selected infantry only, after paid standard upgrades, without leaders."""
    import battle_gear12 as g
    result = {}
    for building, unit, weapon, technologies in (
            ("guard_tactica", "guard_infantry_guardsmen", "guard_lasgun_guardsmen",
             ("guard_guardsman_morale", "guard_guardsman_morale_2",
              "guard_upgrade_guardsmen_health", "guard_upgrade_guardsmen_range")),
            ("eldar_soul_shrine", "eldar_guardian", "eldar_shuriken_catapult_guardian",
             ("eldar_research_infantryhealth_1", "eldar_research_infantryhealth_2",
              "eldar_research_infantryaccuracy_1", "eldar_research_infantryaccuracy_2"))):
        race = building.split("_")[0]
        factory = read(f"ebps/races/{race}/structures/{building}")
        menu = _sub(factory, 0x18E0BF57, 0x0375502D)
        refs = {g._string(entry) for entry in menu.values() if entry[0] == 3}
        records = {}
        for name in technologies:
            if "research\\"+name+".lua" not in refs:
                raise ValueError("Technology missing from stock building")
            root, effects = _research(read, name)
            row = _price(_sub(root, 0x8A6E8012))
            for (target, effect), (usage, amount, exclusive) in effects.items():
                if target not in (unit, weapon):
                    continue
                if effect not in ("health_maximum_modifier", "max_range_weapon_modifier",
                                  "min_damage_weapon_modifier", "max_damage_weapon_modifier"):
                    continue
                if exclusive:
                    raise ValueError("Exclusive stock research")
                row[effect] = (usage, amount)
            records[name] = row
        result[race] = records
    return result


def _upgrades(read, row, full):
    import battle_gear12 as g
    upgrades = {}
    tech = "tyranids_gaunt_upgrade_research_"
    entity = "tyranids_termagant"
    menu = _sub(read("ebps/races/tyranids/structures/tyranids_gaunt_hive"), 0x18E0BF57, 0x0375502D)
    refs = {g._string(entry) for entry in menu.values() if entry[0] == 3}
    for name in [tech+str(i) for i in range(1, 4)] + [
            "tyranids_gaunt_won", "tyranids_hormagaunt_adrenal_glands_research",
            "zz_k5_adapt_hatch", "zz_k5_adapt_heat"]:
        root, effects = _research(read, name)
        if not name.startswith("zz_") and "research\\"+name+".lua" not in refs:
            raise ValueError("Unavailable Gaunt Hive upgrade")
        price = _price(_sub(root, 0x8A6E8012))
        for label, target, modifier, operation, exclusive in (
                ("hp", entity, "health_maximum", "addition", False),
                ("extra", "tyranids_squad_termagant", "max_troopers_squad", "addition", True),
                ("low", "tyranids_fleshborer_gaunt", "min_damage_weapon", "multiplication", False),
                ("high", "tyranids_fleshborer_gaunt", "max_damage_weapon", "multiplication", False),
                ("speed", entity, "speed_maximum", "multiplication", False),
                ("time", entity, "cost_time", "multiplication", False),
                ("cost", entity, "cost_requisition", "multiplication", False),
                ("regen", entity, "health_regeneration", "addition", False)):
            key = (target, modifier+"_modifier")
            if key not in effects:
                continue
            usage, value, flag = effects[key]
            if usage != "tp_mod_usage_"+operation or flag != exclusive:
                raise ValueError(f"Unexpected modifier mode in {name} for {label}")
            price[label] = value
        upgrades[name] = price
    # Exclusive size bonuses cannot be added like the three independent HP upgrades.
    # Only the paid three-step chain is combined here, no automatic campaign rewards.
    levels = [upgrades[tech+str(i)] for i in range(1, 4)]
    if any(v["low"] != v["high"] for v in levels):
        raise ValueError("Asymmetric weapon upgrade")
    size = int(row["max_bodies"]+max(v["extra"] for v in levels))
    hp = row["base_hp"]/row["bodies"] + sum(v["hp"] for v in levels)
    gun = read("weapon/tyranids_devourer_gaunt")
    devourer = _price(_sub(gun, 0xE7056DB7))
    devourer.update(dps_per_body=round(_damage(gun)["tp_infantry_med"], 4),
                    range=_num(gun, 0xBC7BF425))
    return {"research": upgrades, "devourer": devourer, "tier3": {
        "bodies": size, "base_hp": hp*size, "speed": round(row["speed"]*prod(v["speed"] for v in levels), 3),
        "req": row["req"]+(size-row["bodies"])*full["reinforce"]["req"],
        "dps_nominal": round(full["dps_per_body"]*size*prod(v["low"] for v in levels), 2),
        "research_cost": {k: sum(v[k] for v in levels) for k in ("req", "power", "faith", "seconds")}}}


def _health_sources(data, read):
    """Collect all typed HP research touching the new bodies, gaunts or commander."""
    import battle_gear12 as g
    import mother19
    import siege19
    affected = {"tyranids_hive_tyrant_hg_dxp3", "tyranids_termagant",
                "zz_k5_hierophant", "zz_k5_tervigon"}
    result = {}
    for file in sorted((data/"attrib/research").glob("*.rgd")):
        root = read("research/"+file.stem)
        if g.MODIFIERS not in root:
            continue
        for _, row in g._modifier_rows(_sub(root, g.MODIFIERS)):
            if g._name(row) != "health_maximum_modifier":
                continue
            target = g._string(row[g.TARGET])
            if not target:
                raise ValueError("Untyped health bonus in "+file.stem)
            if target in affected:
                result.setdefault(target, []).append((file.stem, _num(row, g.VALUE)))
    # A second Tyrant carapace blueprint exists for skirmish. Both the UI
    # requirement and the research requirement have to exclude human campaign play.
    armor = read("research/tyranids_zz_skirmish_plating_research")
    gates = []
    for kind, raw in _sub(armor, 0xE925FAF8).values():
        if kind != 100:
            continue
        row = g._table(raw)
        if g._name(row) == "required_human_player_metamap_game":
            gates.append((bool(row[0x97956297][1][0]), bool(row[0x93D89AF4][1][0])))
    if sorted(gates) != [(False, False), (True, False)]:
        raise ValueError("Skirmish HP upgrade available in campaign")
    for name in (*mother19.TECH, *siege19.TECH):
        root = read("research/"+name)
        if list(g._modifier_rows(_sub(root, g.MODIFIERS))):
            raise ValueError("Unexpected modifier in campaign bookkeeping "+name)
    return result


def analyze(data):
    import balance185 as b
    import difficulty188 as d
    import gfx
    root = Path(data)
    levels = [d.read_health(d.levels((root/name).read_bytes())) for name in (b.TUNING, d.ENEMY)]
    player, enemy = levels
    if any(v != 1 for row in enemy for v in row.values()):
        raise ValueError("Enemy health handicap detected")
    # read_health validates every active record on both sides, rejecting any
    # non-health operations, including damage, accuracy and rate-of-fire changes.
    def local(bp):
        return _table((root/"attrib"/(bp+".rgd")).read_bytes())

    def archive(bp):
        rel = f"attrib/{bp}.rgd"
        if (root/rel).exists():
            raise ValueError(f"Staged file overrides stock comparison {bp}")
        return _table(gfx.a.read(rel))

    units = {name: _unit(archive, faction, name, stage, enemy)
             for faction, roster in STOCK.items() for stage, name in zip(STAGES, roster)}
    for stage, names in zip(STAGES, SWARM):
        for short in names:
            name = "tyranids_squad_"+short
            units[name] = _unit(local, "tyranids", name, stage, player)
    for name in NEW:
        units[name] = _unit(local, "tyranids", name, "heavy", player)
    commander = "tyranids_squad_hive_tyrant_hg_dxp3"
    units[commander] = _unit(local, "tyranids", commander, "commander", player)

    pools = {"opening_96": dict(seconds=96, req=480, infantry=8, population=16),
             "specialists_120": dict(seconds=120, req=720, infantry=12, support=6, population=24, power=320),
             "heavy_120": dict(seconds=120, req=950, infantry=8, support=6, power=400)}
    windows = {key: {k: window(row, **pool) for k, row in units.items()
                     if row["stage"] == key.rsplit("_", 1)[0]} for key, pool in pools.items()}
    mother, titan = (units[name] for name in NEW)
    broods = [brood(mother, units["tyranids_squad_termagant"], i) for i in range(3)]
    both = {"req": mother["req"]+titan["req"], "support": mother["support"]+titan["support"],
            "infantry": broods[2]["infantry"],
            "hp": {k: titan["hp"][k]+broods[2]["hp"][k] for k in DIFFICULTY}}
    term = "tyranids_squad_termagant"
    infantry = {key: _infantry(local if key == term else archive, key, units[key])
                for key in (term, STOCK["guard"][0], STOCK["eldar"][0])}
    return {"units": units, "hives": _hives(local), "broods": broods, "combined": both,
            "infantry": infantry, "termagants": _upgrades(local, units[term], infantry[term]),
            "health_research": _health_sources(root, local), "opponent_research": _opponents(archive),
            "pools": pools, "windows": windows, "gun_pair_nominal": _guns(local),
            "difficulty_damage": {"human": 1, "ai": 1},
            "global_hp": {"human": [x.get("", 1.) for x in player],
                          "ai": [x.get("", 1.) for x in enemy]}}


def logs(root):
    """Allow-listed numeric summaries only, one observation per log for timers."""
    counts = Counter()
    health = Counter()
    times = {"gate": [], "evac": []}
    seen = set()
    for path in Path(root).rglob("scar.log"):
        if path.is_symlink() or not path.is_file():
            continue
        with path.open("rb") as stream:
            raw = stream.read(2097153)
        fingerprint = sha256(raw).digest()
        if len(raw) > 2097152 or not raw or fingerprint in seen:
            continue
        seen.add(fingerprint)
        codec = "utf-16" if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8"
        text = raw.decode(codec, errors="ignore")
        for marker in ("K5Port active", "K5Port fallback", "K5Delta active", "K5Masts active",
                       "K5Mother19 brood", "K5Siege19"):
            counts[marker] += int(marker in text)
        counts["scripted"] += int(bool(re.search(r"K5(?:FortQA|Push15|RouteQA|LAB)", text)))
        values = re.findall(r"\bK5Gear commander hp_max ([0-9]{1,6})\b", text)
        counts["commander"] += int(bool(values))
        health.update(map(int, values))
        for label, pattern in (("gate", r"K5Port reached gate \w+ (\d{1,5})\b"),
                               ("evac", r"K5Evac through at (\d{1,5})\b")):
            matches = re.findall(pattern, text)
            if matches:
                times[label].append(min(map(int, matches)))
    return {"unique_logs": len(seen), "markers": dict(counts), "hp_samples": dict(health),
            "timers": {k: {"n": len(v), "median": median(v) if v else None} for k, v in times.items()}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("--logs", type=Path)
    args = parser.parse_args()
    report = analyze(args.data)
    if args.logs:
        report["archives"] = logs(args.logs)
    print(json.dumps(report, indent=2, sort_keys=True))
