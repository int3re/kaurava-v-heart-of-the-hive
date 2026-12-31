"""Cross-battle survivors use the ordinary province victory callback."""
from pathlib import Path


def script():
    return Path(__file__).with_name('K5Withdrawal20.scar').read_text('ascii')


def strings(lang):
    reports = {
        "Russian": (
            "Уцелевшие защитники соседней провинции присоединились к гарнизону.",
            "До гарнизона добрались выжившие из Бассейна биомассы.",
            "Отряд со Споровых полей вышел к своим.",
            "Выжившие из Мёртвого города усилили гарнизон.",
            "Уцелевшие защитники Заражённых пустошей вернулись в строй.",
        ),
        "English": (
            "Survivors from a neighbouring province have joined the garrison.",
            "Survivors from the Biomass Basin have reached the garrison.",
            "A squad from the Spore Fields has rejoined the defenders.",
            "Survivors of the Dead City have reinforced the garrison.",
            "The remaining defenders of the Infested Wastes have returned to duty.",
        ),
    }
    return dict(enumerate(reports[lang], 18149000))
