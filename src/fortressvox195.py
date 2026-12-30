"""Short Hive Tyrant responses to stock defensive Intel, baked into each SCAR."""
from pathlib import Path
import re


BASE = 16305000
HERE = Path(__file__).parent
# Event, last retail voice/caption ID (validation only), local Tyrant sound, caption.
# Keep IDs stable even when a mission plays its encounters in the opposite order.
LINES = {
    "chaos_marines": (
        ("Intro", 5300114, "charge/charge 1",
         "Из-за стен святилища доносится рёв Тирана.", "A Tyrant roars beyond the shrine walls."),
        ("Shrine_FirstKill", 5300134, "combat/combat 2",
         "Среди обломков святилища рокочет Рой.", "The swarm growls amid the shattered shrine.")),
    "dark_eldar": (
        ("FirstRaiderAttack", 5300256, "combat/combat 1",
         "Снизу на визг рейдеров отвечает рёв.", "A roar answers the Raiders from below."),
        ("SoulCage_First_Destroyed", 5300296, "charge/charge 3",
         "У разбитой клетки Рой поднимает вой.", "The swarm howls at the broken soul cage.")),
    "eldar": (
        ("Player_Nears_CenterBase", 5300049, "charge/charge 2",
         "Скалы над базой разносят клич Тирана.", "The Tyrant’s call echoes over the Eldar base."),
        ("First_Barrier_Destroyed", 5300771, "combat/combat 3",
         "За пеленой миража слышен рык.", "A growl comes from behind the mirage.")),
    "imperial_guard": (
        ("Initial", 5300066, "charge/charge 3",
         "С передовой доносится рёв Тирана.", "A Tyrant roars on the front line."),
        ("MegaArtilleryDestroyed", 5300743, "combat/combat 1",
         "Орудие смолкло. Над батареей воет Рой.", "The gun falls silent. The swarm howls over the battery.")),
    "necron": (
        ("EnterBase1", 5300640, "combat/combat 2",
         "Из глубины гробницы эхом возвращается рык.", "A growl echoes from deep inside the tomb."),
        ("FirstCritPointTaken", 5300476, "charge/charge 1",
         "На захваченной позиции ревёт Тиран.", "The Tyrant roars at the captured position.")),
    "ork": (
        ("Intro", 5300404, "charge/charge 2",
         "Из-за баррикад Горгутцу отвечает Тиран.", "The Tyrant answers Gorgutz from beyond the barricades."),
        ("DestroyFirstGiantWaaghBanner", 5300452, "combat/combat 1",
         "Над рухнувшим знаменем раздаётся крик Роя.", "The swarm shrieks over the fallen banner.")),
    "sisters": (
        ("Intro", 5300161, "combat/combat 3",
         "Своды собора дрожат от рёва Тирана.", "The cathedral vaults shake with the Tyrant’s roar."),
        ("FirstCrusadeLaunched", 5300679, "charge/charge 3",
         "Навстречу крестовому походу несётся вой.", "A howl greets the advancing crusade.")),
    "space_marines": (
        ("Intro", 5300170, "charge/charge 1",
         "На приказ Борея Рой отвечает рёвом.", "The swarm roars in answer to Boreale’s order."),
        ("DestroyedFirstBeacon", 5300175, "combat/combat 2",
         "Маяк погас. Над обломками клекочет Рой.", "The beacon goes dark. The swarm cries over its ruins.")),
    "tau": (
        ("DefendFirstBase", 5300694, "charge/charge 3",
         "Перед строем Воинов Огня ревёт Тиран.", "The Tyrant roars at the Fire Warrior line."),
        ("Beacon_Destroyed_One", 5300705, "combat/combat 3",
         "У разбитого маяка слышен гортанный крик.", "A guttural cry rises by the ruined beacon.")),
}


def _lines():
    return enumerate(((k, *line) for k, entries in LINES.items() for line in entries), BASE)


def strings(lang):
    return {i: ru if lang == "Russian" else en for i, (_, _, _, _, ru, en) in _lines()}


def _helper():
    return (HERE / "K5FortressVox195.scar").read_text("ascii")


def _event(event):
    return re.compile(r"(?m)^([ \t]*)Util_StartIntel\(EVENTS\.IE_" + re.escape(event) +
                      r"\)[ \t]*(?:--[^\r\n]*)?(\r?\n)")


def _queue(i, clip):
    return f"if type(pcall)=='function' then pcall(K5Vox195_Queue,{i},'{clip}') end"


def patch(text, key):
    loads = list(re.finditer(r"(?m)^function OnGameRestore\(\)[ \t]*(\r?\n)", text))
    exits = list(re.finditer(r"(?m)^([ \t]*)(?:K5Hint16_Stop\(\)[ \t]*\r?\n[ \t]*)?"
                             r"Rule_RemoveAll\(\)[ \t]*\r?$", text))
    if (key not in LINES or "K5Vox195" in text or len(loads) != 1 or
            len(exits) != (3 if key in ("eldar", "dark_eldar") else 2)):
        raise ValueError(f"{key}: unexpected stronghold dialogue or exit hooks")
    load = loads[0]
    nl = load[1]
    edits = [(load.start(), _helper().replace("\n", nl) + nl),
             (load.end(), "\tK5Vox195_Stop(true)" + nl)]
    edits.extend((m.start(), m[1] + "K5Vox195_Stop()" + nl) for m in exits)
    for hint in re.finditer(r"(?m)^function K5Hint16_Present\(id,priority\)\r?\n", text):
        edits.append((hint.end(), "    K5Vox195_Interrupt()" + nl))
    for i, (name, event, _, clip, _, _) in _lines():
        if key != name:
            continue
        matches = list(_event(event).finditer(text))
        if len(matches) != 1:
            raise ValueError(f"{key}: expected one defender Intel IE_{event}")
        m = matches[0]
        edits.append((m.end(), m[1] + _queue(i, clip) + m[2]))
    for offset, extra in sorted(edits, reverse=True):
        text = text[:offset] + extra + text[offset:]
    return text


def fixtures():
    from lupa.lua51 import LuaRuntime
    vm = LuaRuntime(encoding="ascii", register_eval=False, register_builtins=False)
    vm.execute("io=nil os=nil package=nil debug=nil require=nil loadfile=nil dofile=nil python=nil")
    vm.execute(_helper())
    vm.execute((HERE / "test_fortressvox195.lua").read_text("ascii"))


def check(data):
    import gfx
    from inputs19 import mod_inputs
    fixtures()
    sounds = mod_inputs() / "Tyranids_Art/Tyranids_Art/Data/sound/speech/races/tyranids/hivetyrant"
    for lang in ("Russian", "English"):
        locale = (data.parent / "Locale" / lang / "K5.ucs").read_text("utf-16").splitlines()
        for i, caption in strings(lang).items():
            assert locale.count(f"{i}\t{caption}") == 1, (lang, i)
    for key in LINES:
        stem = "scenarios/sp/stronghold_" + key
        script = (data / (stem + ".scar")).read_bytes().decode("latin1")
        nis = gfx.a.read(stem + ".nis").decode("latin1")
        events = dict(re.findall(r"(?ms)^EVENTS\.IE_(\w+)\s*=\s*function\(\)(.*?)^end\b", nis))
        assert _helper() in script.replace("\r\n", "\n"), key
        assert script.count("pcall(K5Vox195_Queue,") == 2, key
        assert script.count("K5Vox195_Stop(true)") == 1, key
        stops = re.findall(r"K5Vox195_Stop\(\)\s+(?:K5Hint16_Stop\(\)\s+)?Rule_RemoveAll\(\)", script)
        assert len(stops) == script.count("Rule_RemoveAll()"), key
        for i, (name, event, last, clip, _, _) in _lines():
            if name != key:
                continue
            body = events[event]
            voices = re.findall(r"CTRL\.Actor_PlaySpeech\(\s*ACT\.\w+\s*,\s*(\d+)", body)
            assert voices[-1] == str(last) and body.count("CTRL.WAIT") >= len(voices), (key, event)
            match, = _event(event).finditer(script)
            assert script.startswith(match[1] + _queue(i, clip), match.end()), (key, event)
            assert (sounds / (clip + ".fda")).stat().st_size > 32, clip
    print("FORTRESS VOX PASS - 9 missions, 18 retail exchanges, RU/EN, priority and cleanup")
