"""Campaign-only adaptations earned by holding enemy capitals.

Ownership comes from the current save. No extra profile, persistent modifier
handle, or independent win condition. Generate isolated, late-sorting research
blueprints from the player's own data, never change an existing technology.
"""
from pathlib import Path
import re
import struct
from typing import NamedTuple

BASE = 18148000
PREFIX = "zz_k5_adapt_"


class Trait(NamedTuple):
    territory: str
    race: str
    blueprint: str
    modifier: str
    amount: float
    targets: tuple[str, ...]
    ru: tuple[str, str, str]
    en: tuple[str, str, str]


TRAITS = (
    Trait("Dussala_Precinct", "guard", "hatch", "cost_time", .94, ("termagant", "hormagaunt"),
          ("Непрерывный выводок", "Термаганты и гормоганты выводятся на 6 % быстрее.",
           "У Дуссалы люди меняли шеренги быстрее, чем рой успевал их смять. Теперь в глубине улья созревает вторая кладка, пока первая ещё вылупляется."),
          ("Continuous brood", "Termagants and Hormagaunts take 6% less time to spawn.",
           "At Dussala, each fallen line of soldiers gave way to another. Deep inside the hive, a second clutch now ripens before the first has hatched.")),
    Trait("Solitude", "space_marine", "plate", "health_maximum", 1.04, ("warrior", "warrior_hvy", "warrior_hvy_bs"),
          ("Слоистый хитин", "Воины получают на 4 % больше здоровья.",
           "В ущельях остались целые пластины силовой брони. На спинах следующего поколения воинов твёрдые щитки легли внахлёст."),
          ("Layered chitin", "Warriors gain 4% maximum health.",
           "Intact plates of power armour littered the ravines. On the next generation of Warriors the hard scales grew in overlapping rows.")),
    Trait("Rokclaw_Mountains", "ork", "knit", "health_regeneration", .5, ("carnifex", "carnifex_khazi", "carnifex_skiller", "carnifex_uber"),
          ("Узлы заживления", "Карнифексы восстанавливают ещё 0,5 ОЗ в секунду.",
           "На склонах орки поднимались после ран, смертельных для людей. Под хитином карнифексов появились плотные узлы сращивающей ткани."),
          ("Healing nodes", "Carnifexes regenerate an extra 0.5 HP per second.",
           "On the slopes, Orks rose again from wounds that would kill a human. Knots of binding tissue formed beneath the plates of the Carnifexes.")),
    Trait("Nan_Yanoi", "tau", "survey", "sight_radius", 3, ("biovores", "zoanthropes"),
          ("Дальний глаз", "Обзор биоворов и зоантропов увеличен на 3 м.",
           "Наблюдатели тау отмечали цель раньше, чем рой видел стрелков. Теперь глаза огневых биоформ различают движение за дальней кромкой дыма."),
          ("Long sight", "Biovores and Zoanthropes gain 3 m of sight.",
           "T'au spotters marked the swarm before it could see the guns. The eyes of its ranged beasts now resolve movement through distant smoke.")),
    Trait("Upper_Wastes", "eldar", "stride", "speed_maximum", 1.04, ("ravener", "hormagaunt"),
          ("Упругие связки", "Гормоганты и пожиратели недр движутся на 4 % быстрее.",
           "На гребне в пыли остались лишь лёгкие следы эльдар. К следующей охоте у передовых выводков удлинились сухожилия."),
          ("Elastic tendons", "Hormagaunts and Raveners move 4% faster.",
           "Only faint Aeldari tracks marked the dust along the ridge. By the next hunt the vanguard had grown longer tendons.")),
    Trait("Lacunae", "dark_eldar", "scent", "keen_sight_radius", 2, ("lictor", "broodlord", "broodlord_leader"),
          ("След яда", "Ликторы и патриархи обнаруживают скрытые цели на 2 м дальше.",
           "Капля яда на шипе выдала засаду раньше выстрела. Теперь щупальца охотников улавливают даже старый след токсина."),
          ("Venom trace", "Lictors and Broodlords detect hidden targets 2 m farther away.",
           "A drop of venom betrayed the ambush before the first shot. Hunting tendrils now pick up even an old trace of toxin.")),
    Trait("Coastal_Imossa", "necron", "scatter", "speed_maximum", 1.04, ("genestealer", "genestealer_max"),
          ("Рывок под огнём", "Генокрады движутся на 4 % быстрее.",
           "За зелёной вспышкой от первой стаи остался пепел. Следующая пересекла полосу огня короткими бросками. Из мёртвого металла рой не получил ни капли пищи."),
          ("Gauss evasion", "Genestealers move 4% faster.",
           "The first pack vanished in a green flash. The next crossed the firing lane in short bounds. The dead metal yielded no sustenance.")),
    Trait("Peninsula_of_Iseult", "chaos_marine", "echo", "sight_radius", 2, ("hive_guard", "warrior", "warrior_hvy", "warrior_hvy_bs"),
          ("Синаптическое эхо", "Обзор стражей улья и воинов увеличен на 2 м.",
           "В завывании бури пропадали одиночные сигналы. Воины научились передавать зрительные образы по двум цепям сразу."),
          ("Synaptic echo", "Hive Guard and Warriors gain 2 m of sight.",
           "Single signals vanished in the howling storm. Warriors began sending visual impressions along two chains at once.")),
    Trait("Sama_Desert", "sisters", "heat", "health_regeneration", .25, ("gargoyle", "termagant"),
          ("Ожоговая плёнка", "Гаргульи и термаганты восстанавливают ещё 0,25 ОЗ в секунду.",
           "За огненной стеной уцелели лишь особи с влажной кожей. Тонкая плёнка на телах нового выводка затягивает ожоги."),
          ("Heat membrane", "Gargoyles and Termagants regenerate an extra 0.25 HP per second.",
           "Only beasts with moist skin survived the wall of flame. A thin film on the new brood seals its burns.")),
)

# Each template supplies the exact application type and usage mode present
# in DE. Re-use only entity modifiers, and never an active ability or weapon.
TEMPLATES = {
    "cost_time": ("gaunt_won", "multiplication"),
    "health_maximum": ("carnifex_ext_carapace_research", "multiplication"),
    "health_regeneration": ("carnifex_regeneration_research", "addition"),
    "speed_maximum": ("gaunt_upgrade_research_1", "multiplication"),
    "sight_radius": ("building_miasmax2_research", "addition"),
    "keen_sight_radius": ("building_miasmax2_research", "addition"),
}


def strings(lang):
    if lang not in ("Russian", "English"):
        raise ValueError(lang)
    result = {}
    for i, t in enumerate(TRAITS):
        name, effect, history = t.ru if lang == "Russian" else t.en
        note = ("Пока рой удерживает эту крепость" if lang == "Russian" else "While the swarm holds this stronghold")
        lines = (name, effect, history, f"{history}  {note} — «{name}». {effect}")
        result.update({BASE + i * 4 + j: v for j, v in enumerate(lines)})
    result.update(dict(enumerate((
        ("Мост, это «Скорая». Прошли ворота. Раненых к мачте, машину возвращаю на рубеж.",
         "Мост вызывает «Скорую»… Вижу дым на дороге. Колонна погибла. Снимаю пост встречи.",
         "Ворота закрыты. Медики остались за стеной. Батарея, нас больше никто не прикроет.")
        if lang == "Russian" else
        ("Bridge, this is Mercy. We made it through. Take the wounded to the mast. The vehicle goes back to the line.",
         "Bridge to Mercy… Smoke on the road. The convoy is lost. Stand down the reception detail.",
         "Gate is sealed. The medics are trapped on the far side. Battery, we are on our own.")
    ), 18145337)))
    return result


def _campaign_root(data):
    import battle_gear12 as g
    import brood186 as b
    raw = g._research(data, b.CARAPACE).read_bytes()
    root = g._table(g._read(raw))
    source = g._table(root[g.MODIFIERS][1])
    empty = next(row for row in source.values() if row[0] == 100 and g._string(g._table(row[1])[g.TYPE]) == g.EMPTY)
    for slot, _ in g._modifier_rows(source):
        source[slot] = empty
    root.update(b._defaults())
    return raw, root, source


def _prototype(data, trait):
    import battle_gear12 as g
    name, mode = TEMPLATES[trait.modifier]
    src = data / "attrib/research" / ("tyranids_" + name + ".rgd")
    table = g._table(g._read(src.read_bytes()))
    for _, row in g._modifier_rows(g._table(table[g.MODIFIERS][1])):
        if (g._name(row) == trait.modifier + "_modifier" and
                b"tp_mod_apply_to_entity_type.lua" in row[0x3E1E5AA6][1] and
                ("tp_mod_usage_" + mode + ".lua").encode() in row[0x5FB72C11][1]):
            return row
    raise ValueError("No compatible template for " + trait.blueprint)


def _effect(data, i, trait):
    import battle_gear12 as g
    import brood186 as b
    raw, root, slots = _campaign_root(data)
    row = _prototype(data, trait)
    for k, unit in zip(g.SLOTS[:len(trait.targets)], trait.targets, strict=True):
        target = "tyranids_" + unit
        rel = Path("attrib/ebps/races/tyranids/troops") / (target + ".rgd")
        if not (data / rel).is_file() and not (g.DEP / rel).is_file():
            raise ValueError("Missing troop " + target)
        obj = dict(row)
        name = target.encode("ascii") + b"\0"
        # Preserve following field alignment even if the RGD string starts
        # on a non-four-byte boundary.
        obj[g.TARGET] = 3, name + bytes((len(row[g.TARGET][1]) - len(name)) % 4)
        obj[g.VALUE] = 0, struct.pack("<f", trait.amount)
        slots[k] = (100, g._pack(obj))
        if len(slots[k][1]) % 4:
            raise ValueError("Misaligned adaptation modifier")
    root[g.MODIFIERS] = (100, g._pack(slots))
    ui = root[b.UI][1]
    for j, old in enumerate((18145020, 18145060, 18145050)):
        before = ("$" + str(old)).encode("utf-16le")
        if ui.count(before) != 1:
            raise ValueError("Unrecognised wargear UI")
        ui = ui.replace(before, ("$" + str(BASE + i*4 + j)).encode("utf-16le"))
    root[b.UI] = 100, ui
    return raw, g._pack(root)


def script(keys):
    """The same order is validated separately against the built campaign."""
    atlas = ",".join('{%d,"%s"}' % (keys.index(t.territory), PREFIX + t.blueprint) for t in TRAITS)
    src = Path(__file__).with_name("K5Adapt19.scar").read_text("ascii")
    if src.count("@K5_CAPITALS@") != 1:
        raise ValueError("Bad capital placeholder")
    return src.replace("@K5_CAPITALS@", atlas)


def stock_order():
    import gfx
    map_text = gfx.a.read("scenarios/sp/kaurava.map").decode("latin1")
    return re.findall(r'"([^"]+)"', re.search(r'(?s)Territories\s*=\s*\{(.*?)--\[\[', map_text)[1])


def build(data, keys):
    import battle_gear12 as g
    if list(keys)[:31] != stock_order() or len(keys) != 36:
        raise ValueError("Review order of the Soulstorm territories")
    for i, trait in enumerate(TRAITS):
        path = data / "scenarios/sp" / (trait.territory.lower() + ".ter")
        raw = path.read_bytes()
        if (b'Stronghold = true' not in raw or
                ('OwnerPrimary = "' + trait.race + '_race"').encode() not in raw):
            raise ValueError("Unexpected capital " + trait.territory)
        # Keep each game's original historical entries, including their IDs.
        note = ('"$%d",' % (BASE + i*4 + 3)).encode()
        begin, = re.finditer(rb'(?m)^History\s*=\s*\{', raw)
        if note not in raw:
            raw = raw[:begin.end()] + b"\r\n" + note + raw[begin.end():]
            path.write_bytes(raw)
        out = data / "attrib/research" / (PREFIX + trait.blueprint + ".rgd")
        template, body = _effect(data, i, trait)
        g._write(out, template, body)
