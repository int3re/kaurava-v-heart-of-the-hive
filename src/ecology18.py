"""Localized hive mechanics and short-lived feedback, all in the campaign module."""
from pathlib import Path
import air15

SRC=Path(__file__).with_name("K5Ecology.scar")
PARTICLES={
    # A thin red haze on the outer edge, pale sparks on the creature, a
    # short, thicker exhalation above a working pool. No persistent emitters.
    "bloom": (3.8,2.1,5.4,"POLLEN",
              (0,0,.2,7,.6,3,1,0),
              ((0,210,29,25,0),(.18,255,107,82,190),(.61,240,54,46,141),(1,145,34,32,0)),
              (0,.09,.38,.26,1,.05),
              ((0,0,0,0),(.42,.85,1.3,.19),(1,1.92,2.18,.43))),
    "mend": (1.55,.65,.72,"EMBER",
              (0,0,.22,14,.62,8,1,0),
              ((0,198,70,42,0),(.23,255,224,145,212),(.67,255,93,65,123),(1,213,50,21,0)),
              (0,.08,.23,.21,.76,.14,1,.03),
              ((0,0,0,0),(.52,.07,.85,-.09),(1,-.28,1.61,.12))),
    "digest": (2.65,1.35,2.35,"VAPOUR",
               (0,0,.21,6,.71,2,1,0),
               ((0,90,7,9,0),(.29,194,41,37,120),(.65,163,53,30,68),(1,147,63,40,0)),
               (0,.46,.56,1.72,1,2.19),
               ((0,0,.25,0),(.46,.22,1.65,.42),(1,.59,3.8,.51)))}

def definition(name):
    return air15.spray_effect(*PARTICLES[name],mist=name=="digest",loop=False)

def build(data):
    for name in PARTICLES:
        (data/"art/events/k5"/(name+".events")).write_bytes(air15.payload(name))
        (data/"art/fx/k5"/(name+".lua")).write_bytes(definition(name))

def strings(lang):
    if lang=="Russian":
        return {
            18425014:"- Даёт синапс и миазмы. В обычных боях соло-кампании заражённая земля лечит раненых после 4 с без урона.",
            18425016:"- Лимит выводков +5. Стройте в пределах 30 м друг от друга, чтобы усилить лечение.",
            18425024:"- Приносит реквизицию. В соло-кампании поставьте рядом ещё 2 здания. Зрелый бассейн даёт по 1 за убитого врага (до 8 за 8 с на весь рой).",
            18425037:"- Даёт синапс и миазмы. В соло-кампании вокруг трубы можно восстановить здоровье. Лечение не суммируется."}
    assert lang=="English"
    return {
        18425014:"- Provides Synapse and Toxic Miasma. In ordinary solo campaign battles, infested ground heals wounded creatures after 4s without damage.",
        18425016:"- Brood Cap +5. Build within 30 m of other structures to strengthen healing.",
        18425024:"- Speeds up Requisition income. With two nearby structures, a mature pool grants 1 per kill in solo campaign battles (max 8 per 8s across all pools).",
        18425037:"- Provides Synapse and Toxic Miasma. In solo campaign battles, nearby creatures recover health. Healing zones do not stack."}
