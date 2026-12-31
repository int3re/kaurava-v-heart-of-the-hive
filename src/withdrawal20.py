"""Cross-battle survivors use the ordinary province victory callback."""
from pathlib import Path


def script():
    return "\n".join(Path(__file__).with_name(n).read_text("ascii")
                     for n in ("K5Withdrawal20.scar","K5Command21.scar"))


def strings(lang):
    reports = {
        "Russian": (
            "Уцелевшие защитники соседней провинции присоединились к гарнизону.",
            "До гарнизона добрались выжившие из Бассейна биомассы.",
            "Отряд со Споровых полей вышел к своим.",
            "Выжившие из Мёртвого города усилили гарнизон.",
            "Уцелевшие защитники Заражённых пустошей вернулись в строй.",
            "Гарнизон отходит к своему посту. Перехватите отступающих до падения штаба.",
            "Колонна снабжения вышла к передовому посту. Перехватите транспорт.",
            "Снабжение доставлено. Гарнизон может направить смену.",
            "Колонна не дошла до поста. Отправка смены задержана на 96 секунд.",
        ),
        "English": (
            "Survivors from a neighbouring province have joined the garrison.",
            "Survivors from the Biomass Basin have reached the garrison.",
            "A squad from the Spore Fields has rejoined the defenders.",
            "Survivors of the Dead City have reinforced the garrison.",
            "The remaining defenders of the Infested Wastes have returned to duty.",
            "The defenders are withdrawing to a post. Intercept them before the HQ falls.",
            "A supply convoy is moving to a forward post. Intercept the carrier.",
            "Supplies delivered. The garrison can now send a relief detail.",
            "The convoy failed to reach the post. Relief is delayed for 96 seconds.",
        ),
    }
    return dict(enumerate(reports[lang], 18149000))
