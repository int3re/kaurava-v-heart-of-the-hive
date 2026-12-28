"""Gameplay tips for the two Hive Spire branches and the Trygon.

Keep the dependency's original numeric references, UI line count and names.
The squad's ownership check is distinct from the Warren's tech gate.
"""

TIPS = {
    18425013: (
        "Здесь доступны адаптации генокрадов, Синаптический маяк и Совершенная связь.",
        "Research Genestealer adaptations, the Synaptic Resonance Beacon and Perfect Link here.",
    ),
    18425073: (
        "Открывает улучшения гаунтов и Синаптический маяк в Шпиле улья.",
        "Unlocks Gaunt research and the Synaptic Resonance Beacon at the Hive Spire.",
    ),
    18425083: (
        "Открывает улучшения воинов, ликторов и Тирана Улья, а также Синаптический маяк в Шпиле улья.",
        "Unlocks Warrior, Lictor and Hive Tyrant research and the Synaptic Resonance Beacon at the Hive Spire.",
    ),
    18425094: (
        "Даёт 5 мест поддержки. Открывает Совершенную связь в Шпиле улья с маяком.",
        "Adds 5 Support Cap. Unlocks Perfect Link at a Hive Spire with the beacon.",
    ),
    18425113: (
        "Открывает улучшения карнифексов и Совершенную связь в Шпиле улья с маяком.",
        "Unlocks Carnifex research and Perfect Link at a Hive Spire with the beacon.",
    ),
    18425413: (
        "Для установки маяка постройте Гнездо гаунтов или Шпиль воинов.",
        "Build either a Gauntii Brood Hive or a Tyranicus Brood Spire to install the beacon.",
    ),
    18425414: (
        "Затем вырастите Камеру карнифексов или Матку ксенотипов для следующего улучшения.",
        "Next, grow either a Carnifex Chamber or a Xenotype Brood Womb for the next upgrade.",
    ),
    18425423: (
        "Улучшите Шпиль улья с маяком. Нужна Камера карнифексов или Матка ксенотипов.",
        "Upgrade the Hive Spire that has the beacon. Requires a Carnifex Chamber or a Xenotype Brood Womb.",
    ),
    18425424: (
        "Открывает новые исследования. Выберите Флот-улей на орбите, чтобы высадить Логово тригона.",
        "Unlocks new research. Select the Orbital Hive Fleet to deploy a Trygon Warren.",
    ),
    18425392: (
        "Для высадки откройте Совершенную связь в Шпиле улья.",
        "Research Perfect Link at the Hive Spire to deploy this structure.",
    ),
    18425393: (
        "Для найма Тригона удерживайте хотя бы один реликт.",
        "Hold at least one relic to recruit the Trygon here.",
    ),
    18426173: (
        "Нанимается в Логове тригона. В армии может быть только один Тригон.",
        "Recruited at the Trygon Warren. Only one Trygon can be fielded at a time.",
    ),
    18426176: (
        "Для найма нужен один захваченный реликт и 4 свободных места поддержки.",
        "Requires control of one relic and 4 free Support Cap to recruit.",
    ),
}


def strings(lang):
    index = {"Russian": 0, "English": 1}[lang]
    return {key: "- " + values[index] for key, values in TIPS.items()}


def update(localized, lang):
    for key, text in strings(lang).items():
        if key not in localized:
            raise ValueError(f"{lang} has no game string {key}")
        localized[key] = text
