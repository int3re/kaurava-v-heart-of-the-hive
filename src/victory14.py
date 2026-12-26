"""Soulstorm's two-sided VictoryScreen references for the Kaurava V campaign.

The winning or losing player's template asks the *other* race for a noun phrase
under TextDescription_<player>. It is used in every battle, even a failed defence.
Keep stronghold epilogues out of these placeholders.
"""
import re
from pathlib import Path
from story import fates

HIVE = "tyranids_race"
BASE = 18145700
# Opponent, description of that opponent for the swarm, description of the
# swarm for the opponent. English stock templates expect a final period here.
ROSTER = (
    ("guard_race", "Гвардейцы 252-го кауравского полка", "Тираниды флота-улья «Молох»",
     "the 252nd Kauravan Regiment.", "the Tyranids of Hive Fleet Moloch."),
    ("space_marine_race", "Космодесантники ордена Кровавых Воронов", "Ксеносы флота-улья «Молох»",
     "the Blood Ravens.", "the xenos of Hive Fleet Moloch."),
    ("sisters_race", "Сёстры Битвы", "Мерзкие твари флота-улья «Молох»",
     "the Sisters of Battle.", "the abominations of Hive Fleet Moloch."),
    ("chaos_marine_race", "Космодесантники Альфа-Легиона", "Безмозглые твари роя",
     "the Alpha Legion.", "the mindless beasts of the swarm."),
    ("eldar_race", "Воины Ультвэ", "Пожиратели миров из роя «Молох»",
     "the warriors of Ulthwé.", "the world-devouring swarms of Moloch."),
    ("dark_eldar_race", "Налётчики из Комморры", "Не знающие боли твари роя",
     "the raiders of Commorragh.", "the unfeeling beasts of the swarm."),
    ("ork_race", "Орки Горгутца", "Зубастые жуки",
     "Gorgutz's Orks.", "da big bitey bugs."),
    ("tau_race", "Воины касты Огня", "Организмы флота-улья «Молох»",
     "the warriors of the Fire Caste.", "the bioforms of Hive Fleet Moloch."),
    ("necron_race", "Легионы некронов", "Биоорганизмы роя",
     "the Necron legions.", "the living swarms of Moloch."),
)
RESULTS = (
    ("TextVictoryAttacking", "Рой захватил территорию «%1TERRITORY%». %2RACEDESCRIPTION% отступают.",
     "The swarm has seized %1TERRITORY% from %2RACEDESCRIPTION%"),
    ("TextVictoryDefending", "Рой удержал территорию «%1TERRITORY%». %2RACEDESCRIPTION% отброшены.",
     "The swarm has defended %1TERRITORY% against %2RACEDESCRIPTION%"),
    ("TextDefeatAttacking", "Атака на территорию «%1TERRITORY%» сорвана. %2RACEDESCRIPTION% удержали рубеж.",
     "The swarm's assault on %1TERRITORY% has been repelled by %2RACEDESCRIPTION%"),
    ("TextDefeatDefending", "Рой потерял территорию «%1TERRITORY%». %2RACEDESCRIPTION% прорвали оборону.",
     "The swarm has lost %1TERRITORY% to %2RACEDESCRIPTION%"),
)

# Stories are keyed by the race that *owns* the stock capital. The pair of
# Hive entries is told to that same race when it captures the Ninth Cistern.
EPILOGUES = {
    "guard_race": (
        "dussala_precinct",
        "When the batteries ran out of shells, the crews called for evacuation. All they heard on the vox was the pounding of pumps.",
        "На дне Девятого водосборника сапёр трижды ударил ключом по трубе. Далеко за шлюзом ему ответили. Подразделение, которое в полку уже месяц считали погибшим, всё ещё держало нижнюю насосную.",
        "At the bottom of the Ninth Cistern a sapper tapped a pipe three times with his wrench. An answer came from beyond the sluice. A platoon listed as lost a month ago still held the lower pump house.",
    ),
    "space_marine_race": (
        "solitude",
        "The armour lay where the wall had fallen. All that the swarm could extract from the dead warriors was already rising through the capillaries to the fleet.",
        "Кровавые Вороны сожгли кладку и вскрыли обледенелый архив водосборника. На первой записи три удара раздавались за миг до пуска насосов. Запись была сделана за сутки до первого донесения о спорах.",
        "The Blood Ravens burned the clutch and broke open the frozen cistern archive. On the first recording three knocks came just before the pumps started. It predated the first spore sighting by a full day.",
    ),
    "sisters_race": (
        "sama_desert",
        "The braziers went cold. The warm ash at the foot of the cathedral stirred as slender shoots pushed their way through it.",
        "Сёстры спускались вдоль труб, выжигая кладку за кладкой. Возле последнего шлюза они нашли имена рабочих, нацарапанные на металле. Всю долгую ночь на Каураве V из рупоров диспетчерской звучала заупокойная молитва.",
        "The Sisters followed the pipes down, burning clutch after clutch. At the final sluice they found workers' names scratched into the metal. All through Kaurava V's long night the shift horns carried a prayer for the dead.",
    ),
    "chaos_marine_race": (
        "peninsula_of_iseult",
        "The last altar fell silent. Caustic fluid ran down the grooves in the stone. A new capillary tower was already growing beneath it.",
        "Когда гнездо умолкло, в эфир вернулись голоса гвардейцев. Воины Альфа-Легиона выждали до смены караула. Три удара прошли по трубам, и уцелевшие посты сами открыли им шлюзы.",
        "As the nest fell silent, Guardsmen's voices returned to the vox. The Alpha Legion waited for the change of watch. Three knocks echoed through the pipes and the surviving outposts opened their own gates to the Legion.",
    ),
    "eldar_race": (
        "upper_wastes",
        "The gate went dark. The last flickering shapes vanished. The swarm flowed around the dead stone towards the warmth beyond the hills.",
        "В миг гибели гнезда провидица снова различила за шумом роя голоса камней душ. По одному эльдары вынесли их из чёрной воды. Последний воин покинул чашу за мгновение до обрушения сводов.",
        "As the nest died, the Farseer could hear the spirit stones again. One by one the Eldar lifted them from the black water. The last warrior left the cistern a heartbeat before the vault collapsed.",
    ),
    "dark_eldar_race": (
        "lacunae",
        "The last chains snapped on the empty docks. A flight of Gargoyles tore through the sails of a vessel that had failed to clear the harbour.",
        "Когда синаптическая связь оборвалась, уцелевшие твари бросились друг на друга. С верхних галерей посыпались сети. К утру на аренах Комморры уже принимали ставки на первых пойманных гормогантов.",
        "When the synaptic link broke, the surviving beasts turned on one another. Nets dropped from the galleries. By dawn the arenas of Commorragh were taking bets on the first captured Hormagaunts.",
    ),
    "ork_race": (
        "rokclaw_mountains",
        "Gunfire echoed through the ravines long after the last banner fell. The Rippers started with the soil where the green spores were ripening.",
        "Мек вытащил из гнезда самую толстую жилу и натянул её на горловину цистерны. Первый удар сбил с ног двух гротов. За вторым и третьим к водосборнику уже бежала вся орда Горгутца.",
        "A Mek stretched the thickest membrane he could find over the mouth of a tank. The first beat knocked two Grots off their feet. By the third, Gorgutz's entire mob was racing towards the cistern.",
    ),
    "tau_race": (
        "nan_yanoi",
        "The drones kept broadcasting target coordinates as the command post sank underground. The lips of a digestion pool closed over the site.",
        "После гибели гнезда разведывательные дроны пошли вдоль остывающих труб. Там, где ещё держалось тепло, обнаружились последние кладки. Каста Земли перекрыла каждую ветку и впустила в неё морозный воздух.",
        "After the nest fell, recon drones traced the cooling pipes. The last warm spots betrayed the remaining clutches. The Earth Caste isolated each branch and flooded it with freezing air.",
    ),
    "necron_race": (
        "coastal_imossa",
        "The metal bodies vanished before the Rippers could reach them. The swarm left the empty halls and climbed towards the light.",
        "Зелёный огонь скользнул по стенкам водосборника. Слой за слоем исчезали слизь, хитин, металл. Под основанием цистерны проступил чёрный камень. На нём одна за другой зажглись гробничные печати.",
        "Green fire swept the cistern walls. Slime, chitin and metal vanished layer by layer. Black stone emerged beneath the cistern floor. One by one the seals of the tomb lit up.",
    ),
}
_MARKED = re.compile(r"(?ms)^-- K5 epilogues begin\n.*?^-- K5 epilogues end\n")
_NUGGETS = re.compile(r"(?ms)^[ \t]*Nuggets\s*=\s*\{(.*?)^\}")


def strings(lang):
    offset = {"Russian": 0, "English": 2}[lang]
    nouns = [row[1 + offset] for row in ROSTER] + [row[2 + offset] for row in ROSTER]
    result = dict(enumerate(nouns + [row[1 + offset // 2] for row in RESULTS], BASE))
    for i, (name, story) in enumerate(fates.items()):
        _, english, ru, en = EPILOGUES[name]
        result[18145150 + i] = story if lang == "Russian" else english
        result[18145730 + i] = ru if lang == "Russian" else en
    return result


def _edit(text, race, refs):
    section = re.search(r"^VictoryScreen\s*=\s*\{(.*?)^\}", text, re.S | re.M)
    if not section:
        raise ValueError(f"No VictoryScreen for {race}")
    body = section[1]
    key = "TextDescription_" + HIVE
    if race != HIVE and key not in body:
        body += '\t%s = "$%d",\n' % (key, refs[key])
    for field, uid in refs.items():
        pattern = rf'(?m)^([ \t]*{field}[ \t]*=[ \t]*)"\$\d+"'
        body, count = re.subn(pattern, r'\g<1>"$%d"' % uid, body)
        if count != 1:
            raise ValueError(f"Expected exactly one {field} for {race}")
    names = re.findall(r"(?m)^[ \t]*TextDescription_(\w+)\s*=", body)
    if len(names) != 9 or set(names) != ({row[0] for row in ROSTER} | {HIVE}) - {race}:
        raise ValueError(f"Incomplete opponent roster for {race}")
    return text[:section.start(1)] + body + text[section.end(1):]


def _nuggets(text, entries, enabled):
    """Append text-only records. Preserve existing race-specific voice cues."""
    clean = _MARKED.sub("", text)
    if not enabled:
        return clean
    found = _NUGGETS.search(clean)
    existing = set(re.findall(r'\bRace\s*=\s*"([^"]+)"', found[1])) if found else set()
    if existing.intersection(entries):
        raise ValueError("A bespoke campaign epilogue is already present")
    addition = "".join(
        '\t{ Race = "%s", Title = "", Text = { "$%d" }, Speech = {} },\n' % (name, uid)
        for name, uid in entries.items()
    )
    if not found:
        addition = "Nuggets = {\n" + addition + "}\n"
    block = "-- K5 epilogues begin\n" + addition + "-- K5 epilogues end\n"
    pos = found.end(1) if found else 0
    return clean[:pos] + block + clean[pos:]


def install(sp, get, write, *, nuggets=True):
    """Run after all .ter and .race writes. Disable epilogues with nuggets=False."""
    races = Path(sp) / "races"
    hive = races / (HIVE + ".race")
    hive_refs = {}
    output = {}
    for i, (name, *_) in enumerate(ROSTER):
        path = races / (name + ".race")
        raw = path.read_text("latin1") if path.exists() else get("races/" + path.name)
        output[path] = _edit(raw, name, {"TextDescription_" + HIVE: BASE + i})
        hive_refs["TextDescription_" + name] = BASE + len(ROSTER) + i
    for i, row in enumerate(RESULTS):
        hive_refs[row[0]] = BASE + len(ROSTER) * 2 + i
    output[hive] = _edit(hive.read_text("latin1"), HIVE, hive_refs)
    if set(fates) != set(EPILOGUES) or set(fates) != {row[0] for row in ROSTER}:
        raise ValueError("Unexpected stronghold roster")
    hive_entries = {}
    for i, name in enumerate(fates):
        path = races.parent / (EPILOGUES[name][0] + ".ter")
        if not nuggets and not path.exists():
            continue
        text = path.read_text("latin1") if path.exists() else get(path.name)
        if not re.search(rf'(?m)^OwnerPrimary\s*=\s*"{name}"', text) or not _NUGGETS.search(text):
            raise ValueError(f"Unexpected stronghold in {path}")
        output[path] = _nuggets(text, {HIVE: 18145150 + i}, nuggets)
        hive_entries[name] = 18145730 + i
    path = races.parent / "k5_hive.ter"
    output[path] = _nuggets(path.read_text("latin1"), hive_entries, nuggets)
    for path, text in output.items():
        write(path, text)


def check(data):
    """Regression check for the packaged files. Compatible with either epilogue setting."""
    from qa_native import lua, seq
    data = Path(data)
    sp = data / "scenarios/sp"
    for locale in ("Russian", "English"):
        doc = (data.parent / "Locale" / locale / "K5.ucs").read_text("utf16")
        installed = dict(line.split("\t", 1) for line in doc.splitlines() if "\t" in line)
        for uid, value in strings(locale).items():
            assert installed.get(str(uid)) == value, (locale, uid)
    files = sp / "races"
    hive = lua(files / (HIVE + ".race")).VictoryScreen
    for i, (name, *_) in enumerate(ROSTER):
        rival = lua(files / (name + ".race")).VictoryScreen
        assert rival["TextDescription_" + HIVE] == "$%d" % (BASE + i)
        assert hive["TextDescription_" + name] == "$%d" % (BASE + len(ROSTER) + i)
    for i, (key, *_) in enumerate(RESULTS):
        assert hive[key] == "$%d" % (BASE + 2 * len(ROSTER) + i)
    home = sp / "k5_hive.ter"
    enabled = bool(_MARKED.search(home.read_text("latin1")))
    if enabled:
        final = {item.Race: item for item in seq(lua(home).Nuggets)}
        assert set(final) == set(fates)
    for i, name in enumerate(fates):
        other = sp / (EPILOGUES[name][0] + ".ter")
        if not enabled:
            assert not other.exists() or not _MARKED.search(other.read_text("latin1"))
            continue
        table = seq(lua(other).Nuggets)
        assert len(table) == len({row.Race for row in table}) == len(ROSTER)
        entry, = (row for row in table if row.Race == HIVE)
        assert seq(entry.Text) == ["$%d" % (18145150 + i)]
        assert seq(final[name].Text) == ["$%d" % (18145730 + i)]
    print("SIEGE PASS - RU/EN, 18 race descriptions, 4 results, epilogues", 18 if enabled else 0)
