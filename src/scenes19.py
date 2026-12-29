"""Short native event sequences. All materials are made by this module."""
from pathlib import Path
import re

import air15

SRC = Path(__file__).with_name("K5Scenes19.scar")
SITES = ("K5_Hive", "K5_Pool", "K5_Spores", "K5_Ruins", "K5_Wastes")


def script(keys):
    text = SRC.read_text("ascii")
    if set(re.findall(r"@(\w+)@", text)) != set(SITES):
        raise ValueError("Check scene bindings")
    for key in SITES:
        if keys.count(key) != 1:
            raise ValueError("Expected one " + key)
        text = text.replace("@" + key + "@", str(keys.index(key)))
    return text


# Each entry uses the same embedded radial textures as the rest of K5.
# At most a few seconds of colour after the last stage. No looping handles.
FX = {
    "steam": (2.65, 1.24, 1.45, "VAPOUR",
              (0, 0, .13, 9, .51, 5, 1, 0),
              ((0, 113, 142, 167, 0), (.17, 211, 235, 248, 121),
               (.63, 177, 201, 218, 69), (1, 134, 174, 192, 0)),
              (0, .24, .38, 1.39, 1, 2.71),
              ((0, 0, .15, 0), (.47, .09, 2.84, .1), (1, 1.68, 4.86, .51))),
    "jet": (1.45, 1.35, 1.12, "VAPOUR",
            (0, 0, .18, 14, .56, 9, 1, 0),
            ((0, 118, 7, 23, 0), (.14, 228, 62, 52, 200),
             (.66, 156, 23, 31, 130), (1, 119, 11, 37, 0)),
            (0, .06, .41, .81, .74, .94, 1, 1.34),
            ((0, 0, .1, 0), (.34, .17, 3.91, .21), (.61, .21, 4.25, .48),
             (1, .34, .15, 1.2))),
    "glass": (1.32, .91, 2.77, "EMBER",
              (0, 0, .11, 25, .49, 12, 1, 0),
              ((0, 101, 174, 208, 0), (.11, 245, 255, 254, 226),
               (.55, 134, 234, 254, 159), (1, 87, 190, 218, 0)),
              (0, .05, .26, .19, .84, .12, 1, .04),
              ((0, 0, 3, 0), (.29, .41, 5.85, .3), (1, 2.01, .28, 1.49))),
    "spores": (2.87, 1.48, 2.78, "POLLEN",
               (0, 0, .2, 14, .63, 7, 1, 0),
               ((0, 247, 126, 54, 0), (.15, 255, 211, 112, 211),
                (.64, 250, 169, 57, 134), (1, 207, 97, 55, 0)),
               (0, .07, .27, .23, .79, .16, 1, .04),
               ((0, 0, .1, 0), (.35, .43, 2.15, .12), (1, 3.83, 4.12, 1.3))),
    "beacon": (1.42, 1.08, .58, "POLLEN",
               (0, 0, .08, 10, .45, 6, 1, 0),
               ((0, 249, 146, 83, 0), (.14, 253, 229, 171, 224),
                (.6, 248, 181, 79, 125), (1, 148, 58, 34, 0)),
               (0, .09, .27, .63, .81, .44, 1, .09),
               ((0, 0, .8, 0), (.2, 0, 1.06, 0), (1, .05, 1.28, -.16))),
    "smoke": (2.96, 1.31, 1.52, "VAPOUR",
              (0, 0, .13, 7, .61, 5, 1, 0),
              ((0, 37, 16, 14, 0), (.17, 73, 42, 34, 145),
               (.64, 52, 58, 72, 81), (1, 112, 124, 142, 0)),
              (0, .16, .43, 1.28, 1, 2.56),
              ((0, 0, .2, 0), (.34, .32, 1.96, .25), (1, 1.52, 5.98, 1.06))),
    "arc": (1.06, .94, 1.76, "EMBER",
            (0, 0, .15, 18, .41, 4, .58, 15, 1, 0),
            ((0, 93, 147, 252, 0), (.12, 177, 240, 255, 233),
             (.67, 83, 161, 244, 139), (1, 48, 107, 221, 0)),
            (0, .06, .21, .26, .49, .1, .57, .22, 1, .04),
            ((0, 0, .03, 0), (.3, .04, 1.71, .12), (1, .87, .21, .86))),
    "flare": (2.42, .88, .68, "EMBER",
              (0, 0, .13, 19, .58, 7, 1, 0),
              ((0, 255, 73, 42, 0), (.22, 250, 131, 79, 220),
               (.71, 240, 56, 24, 166), (1, 144, 24, 22, 0)),
              (0, .11, .26, .35, .9, .17, 1, .07),
              ((0, 0, .3, 0), (.36, .12, 5.6, .16),
               (.63, .21, 7.3, .39), (1, .97, 5.62, .86))),
}


def definition(name):
    args = FX[name]
    return air15.spray_effect(*args, mist=args[3] == "VAPOUR", fire=name == "flare", loop=False)


def build(data):
    events, fx = data / "art/events/k5", data / "art/fx/k5"
    for name in FX:
        stem = "scene19_" + name
        if not (fx / (FX[name][3].lower() + ".tga")).is_file():
            raise ValueError("Build K5 atmosphere first")
        (events / (stem + ".events")).write_bytes(air15.payload(stem))
        (fx / (stem + ".lua")).write_bytes(definition(name))


# One line on the existing radio channel, always after the mission's own calls.
LINES = (
    # Basin. Normal route, glasshouses, aid station, meteorological line.
    ("Девятая, топоры сюда! Из сливной шахты что-то держит цепь.",
     "Nine, bring the axes! Something down the spillway is holding the chain."),
    ("Вода жёлтая от спор. А мы вчера из этих труб поливали теплицы.",
     "The water is yellow with spores. Yesterday we watered the glasshouses from these pipes."),
    ("Перекройте городскую ветку! Этот водовод идёт прямо в лазарет.",
     "Shut the city main! That pipe runs straight to the infirmary."),
    ("Край молчит. Никто не предупредил о сбросе. На мосту была вся смена.",
     "Rim went silent. No one warned us about the release. The whole shift was on the bridge."),
    # Fields. Normal route, basin, city, meteorological line.
    ("Не беги к свету. Это не аварийные лампы. Они летят против ветра.",
     "Stay away from the lights. Those aren't emergency lamps. They're flying into the wind."),
    ("Из распылителей идёт красная вода. Кто открыл задвижку на дамбе?",
     "Red water in the sprinklers. Who opened the valve at the dam?"),
    ("В городском коллекторе хлопают крылья. Они добрались и до второго выхода.",
     "Wings in the city drain. They've found the other way out."),
    ("С мачт больше не дают сводок. Ветер теперь определяем по тому, кто замолчал.",
     "No more weather reports from the masts. We track the wind by which posts go quiet."),
    # City. Three actual evacuation outcomes, then two alternate sets.
    ("Санитар с последней машины просит оставить фонари. По ним идут пешие.",
     "The medic on the last transport says leave the lamps on. The stragglers can follow them."),
    ("Погасите фонари у арки. Водитель уже не увидит дорогу.",
     "Kill the lights at the arch. The driver won't be needing them."),
    ("Видите красную ракету? Там перевязочный. Остальных выносим на руках.",
     "See the red flare? That's the aid post. We carry the rest out by hand."),
    ("Врата, на крыше машины споры. Не пускайте её под навес с ранеными!",
     "Gate, there are spores on the hull. Keep it away from the casualty tent!"),
    ("Из теплиц снова несёт пыльцу. Не снимайте маски, даже у горящей машины.",
     "More dust from the glasshouses. Keep your masks on, even near the burning hull."),
    ("Нас видно по красной ракете. Под стеклом в противогазе что-то растёт.",
     "Look for our red flare. Something's growing inside my visor."),
    ("Врата, машина прошла. Заприте водосток. Из него ползёт то же, что на дамбе.",
     "Gate, the transport is through. Seal the drain. It's the same thing we saw at the dam."),
    ("От воды огонь только сильнее. Тащите песок к арке!",
     "The water only feeds the flames. Bring sand to the arch!"),
    ("Красная ракета над лазаретом. Воду из бассейна не брать, даже для раненых.",
     "Red flare over the aid post. No water from the reservoir, even for the wounded."),
    # Wastes. The original city evacuation contact is handled separately.
    ("Семнадцатый, сними наушники. Кабель обрублен. Слышишь? Он всё ещё гудит.",
     "Seventeen, take off the headset. The cable's cut. Listen. It's still humming."),
    ("По проводам идёт пыльца с полей. Она добралась до самых клемм.",
     "Spores from the fields have followed the wires right into the terminals."),
    ("Пар из кабельных колодцев. Дамба в девятистах километрах отсюда. Как это возможно?",
     "Steam in the cable pits. The dam is nine hundred kilometres away. How is that possible?"),
)


def strings(lang):
    index = ("Russian", "English").index(lang)
    return {18148100 + i: pair[index] for i, pair in enumerate(LINES)}
