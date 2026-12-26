"""Kaurava V campaign promotions. Leave purchases and reward delivery to Soulstorm."""
import re
import struct
from pathlib import Path

# These are total successful captures, not current territory ownership.
# Preserve the indices of all ten entries for DATAMMPR in old campaigns.
CAPTURES = (1, 2, 4)
_BLOCK = re.compile(r'^Promotions\s*=\s*\{(.*?)^\}[ \t]*\r?$', re.M | re.S)
_COUNT = re.compile(r'(\bConqueredTerritories\s*=\s*)(\d+)\b')
_DESCRIPTIONS = (131, 132, 133, 134, 135, 136, 130, 137, 138, 139)
_OTHER = (
    {'UnitKillsLifetime': 2000},
    {'UnitKillsLifetime': 5000},
    {'ConqueredStrongholds': 3},
    {'UnitKillsMission': 200, 'KillRatioMission': 3},
    {'DefensiveMissionsWon': 1},
    {'DefensiveMissionsWon': 3},
    {'DefensiveMissionsWon': 5},
)


def configure(race):
    """Apply after native.py has assembled and localized the Tyranids race."""
    m = _BLOCK.search(race)
    if not m or 'tyranids_squad_hive_tyrant_hg_dxp3' not in race:
        raise ValueError("Expected the local Tyranid campaign race")
    rows = m[1]
    ids = tuple(int(i) - 18145000 for i in re.findall(r'Description\s*=\s*"\$(\d+)"', rows))
    values = tuple(int(i) for _, i in _COUNT.findall(rows))
    if ids != _DESCRIPTIONS or values not in ((1, 5, 15), CAPTURES):
        raise ValueError("The promotion table no longer has the expected slot order")
    targets = iter(CAPTURES)
    body = _COUNT.sub(lambda match: match[1] + str(next(targets)), rows)
    return race[:m.start(1)] + body + race[m.end(1):]


def strings(language):
    """Private UCS IDs in description order, not the order of promotion slots."""
    messages = {
        'Russian': (
            'Адаптация Тирана Улья',
            'Уничтожить 200 противников за бой при соотношении потерь не хуже трёх к одному.',
            'Захватить первую провинцию.',
            'Захватить две провинции.',
            'Захватить четыре провинции.',
            'Уничтожить 2000 противников за кампанию.',
            'Уничтожить 5000 противников за кампанию.',
            'Захватить три вражеские цитадели.',
            'Отразить первое нападение.',
            'Выиграть три оборонительных сражения.',
            'Выиграть пять оборонительных сражений.',
        ),
        'English': (
            'Hive Tyrant Adaptation',
            'Kill 200 enemies in one battle with a kill-to-loss ratio of at least 3 to 1.',
            'Conquer your first province.',
            'Conquer two provinces.',
            'Conquer four provinces.',
            'Kill 2,000 enemies in the campaign.',
            'Kill 5,000 enemies in the campaign.',
            'Capture three enemy strongholds.',
            'Win your first defensive battle.',
            'Win three defensive battles.',
            'Win five defensive battles.',
        ),
    }[language]
    result = dict(enumerate(messages, 18145129))
    result[18145390] = 'Свободно очков' if language=='Russian' else 'Unspent points'
    result[18145391] = ('Один щелчок по значку открывает описание. Двойной тратит очко.' if language=='Russian'
                       else 'Click the icon to inspect an item. Double-click to spend a point.')
    return result


def check(data):
    """Verify staged data using the same Lua reader as the campaign QA."""
    from qa_native import lua, seq
    data = Path(data)
    file = data / 'scenarios/sp/races/tyranids_race.race'
    race = lua(file)
    rows = seq(race.Promotions)
    assert len(rows) == len(seq(race.WarGear)) == 10
    expected = tuple({'ConqueredTerritories': n} for n in CAPTURES) + _OTHER
    assert tuple(dict(row.Conditions) for row in rows) == expected
    assert all(row.Name == '$18145129' for row in rows)
    assert tuple(int(row.Description[1:]) - 18145000 for row in rows) == _DESCRIPTIONS
    source = file.read_text('latin1')
    assert configure(source) == source
    for language in ('Russian', 'English'):
        ucs = data.parent / 'Locale' / language / 'K5.ucs'
        lines = ucs.read_text('utf16').splitlines()
        found = {int(k): s for k, s in (line.split('\t', 1) for line in lines if '\t' in line)}
        assert all(found[k] == s for k, s in strings(language).items())
    print('PROMOTIONS PASS - 1/2/4 captures, seven original conditions, ten ordered slots, RU and EN')


def report(path):
    """Read a DE campaign copy. Nonzero promotion states mark slots, not sums.

    The difference is an estimate, since a pending choice may still be open.
    No write path and no changes to the engine's save data.
    """
    from chunks import walk
    raw = Path(path).read_bytes()
    if not raw.startswith(b'Relic Chunky\r\n\x1a\0'):
        raise ValueError("Expected a Relic campaign save")
    blocks = {k: b for k, _, _, b, _ in walk(raw) if k.startswith('DATA')}
    player, = struct.unpack_from('<I', blocks['DATAMMPL'])
    if player != 10:
        raise ValueError("Not a Kaurava V Tyranid campaign")
    def array(key):
        data = blocks[key]
        n, = struct.unpack_from('<I', data)
        if n > 10 or len(data) != 4 * (n + 1):
            raise ValueError("Unrecognised campaign table " + key)
        return struct.unpack_from('<%dI' % n, data, 4)
    flags, gear = array('DATAMMPR'), array('DATAMMWG')
    if len(flags) != 10 or any(i not in (0, 1, 2) for i in flags):
        raise ValueError("Unrecognised promotion states")
    active = [i + 1 for i, status in enumerate(flags) if status]
    return dict(states=flags, active_slots=active, research_ids=gear,
                earned=len(active), spent=len(gear), estimated_unused=len(active)-len(gear))


if __name__ == '__main__':
    import sys
    for arg in sys.argv[1:]:
        print(Path(arg).name, report(arg))
