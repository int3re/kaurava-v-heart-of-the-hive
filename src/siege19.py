"""Campaign-only Hierophant research markers. No stat modifiers."""
from pathlib import Path

BASE=18148220
TECH=("zz_k5_titan_access","zz_k5_titan_spent")
LABELS=(
    ("Выращивание Иерофанта","Growing a Hierophant"),
    ("Логово созрело. Уничтожьте 40 врагов, пока рядом остаются две постройки.",
     "The warren has matured. Kill 40 enemies while two nearby structures remain intact."),
    ("Рой набрал половину биомассы для Иерофанта.",
     "The swarm has gathered half the biomass needed for a Hierophant."),
    ("Иерофант доступен в Логове тригона. Можно вырастить одну особь за бой.",
     "A Hierophant is available at the Trygon Warren. Only one can be grown per battle."),
    ("Связь с Логовом прервана. Для созревания Иерофанта придётся начать заново.",
     "The warren has lost its link. The Hierophant must begin its growth cycle again."),
    ("Иерофант вступил в бой. Второго вырастить не удастся.",
     "The Hierophant has joined the fight. A second cannot be grown in this battle."),
    ("Иерофант выведен","Hierophant bred"),
    ("В одиночной кампании удерживайте три вражеские крепости и защитите две постройки рядом с Логовом тригона.",
     "In solo play hold three enemy strongholds and protect two structures near the Trygon Warren."),
    ("После созревания Логова уничтожьте 40 врагов. Наймите Иерофанта в Логове тригона.",
     "Once the warren matures, kill 40 enemies. Recruit the Hierophant at the Trygon Warren.")
)


def strings(lang):
    return {BASE+i:pair[0 if lang=="Russian" else 1] for i,pair in enumerate(LABELS)}


def script():
    return Path(__file__).with_name("K5Siege19.scar").read_text("ascii")


def tune(data):
    """Add the two late-built units to the same campaign-only HP curve."""
    import balance185 as b, battle_gear12 as g, difficulty188 as d
    import titanunit19 as t
    targets = ("zz_k5_tervigon", t.ENTITY)
    for name in targets:
        if not (data/g.EBP.parent/(name+".rgd")).is_file():
            raise ValueError(f"Missing siege creature {name}")
    path = data/b.TUNING
    raw = path.read_bytes()
    root = d.levels(raw)
    template = b._template(data)
    for level in (b.EASY, b.NORMAL):
        fields = g._table(root[level][1])
        if len(list(g._modifier_rows(fields))) != 1 + len(b.CAMPAIGN):
            raise ValueError("Unexpected brood difficulty profile")
        for key, name in zip(b.SLOTS[len(b.CAMPAIGN):], targets, strict=True):
            if b._ref(fields,key) != g.EMPTY:
                raise ValueError("Occupied tuning slot")
            body = b._modifier(template,g._table(fields[key][1]),name,.5)
            if (len(body)-len(fields[key][1]))%4:
                raise ValueError("Unaligned tuning row")
            fields[key] = 100, body
        root[level] = 100, g._pack(fields)
    rows = d.read_health(root)
    if any([r.get(name,1) for r in rows] != [.5,.5,1] for name in targets):
        raise ValueError("Unexpected siege health")
    g._write(path,raw,g._pack(root))


def build(data):
    import adapt19, mother19, battle_gear12 as g
    raw,root,slots=adapt19._campaign_root(data)
    if list(g._modifier_rows(slots)):
        raise ValueError("Unexpected modifiers in siege flags")
    root[g.MODIFIERS]=100,g._pack(slots)
    table=mother19._nested(root,mother19.INFO)
    hints=mother19._nested(table,mother19.HELP)
    for i,tech in enumerate(TECH):
        intro=BASE if i==0 else BASE+6
        labels={key:("$"+str(BASE+7+j) if j<2 else "$0")
                for j,key in enumerate(mother19.LABELS) if key in hints}
        note={0xF3E31B6E:"$"+str(intro),0x931D540E:"tyranids_icons/k5_hierophant",mother19.HELP:labels}
        g._write(data/"attrib/research"/(tech+".rgd"),raw,g._pack(mother19._patch(root,{mother19.INFO:note})))
