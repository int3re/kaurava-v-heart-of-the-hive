"""Extend existing squad-specific research to the Heart of the Hive SBPs.

Run after locale7, battle_gear12 and siege_units14. A cloned SBP still uses
the original entities and weapons, so duplicating modifiers targeting those
would double their effects. Only duplicate explicit squad-type targets.
"""
from collections import Counter
import os
from pathlib import Path

import battle_gear12 as rgd
import gfx
from sga import SGA
import siege_units14 as siege


RESEARCH = Path("attrib/research")
APPLICATION = 0x3E1E5AA6
SQUAD_TYPE = r"type_modifierapplicationtype\tp_mod_apply_to_squad_type.lua"
# Prefer the first open modifier slots, independent of serialized field order.
SLOTS = rgd.SLOTS + (
    0x9149F47D, 0x51E794A3, 0x70D97630, 0x0E808FCF, 0xF3C493B9,
    0x69C65671, 0xC7735ABF, 0x8A4E736C, 0x406D5710,
)


def _loose(folder):
    for path in (folder / RESEARCH).rglob("*.rgd"):
        yield path.relative_to(folder).as_posix().lower(), path.read_bytes()


def _dependencies():
    # Reverse RequiredMod order: the first provider of a given virtual path
    # wins. Keep W40k-only research too. All four mod dependencies use Data.
    result = {}
    game = Path(os.environ["GAME"])
    for name in ("W40k", "WXP", "DXP2", "DXP3"):
        archive = gfx.a if name == "DXP3" else SGA(game / name / (name+"Data.sga"))
        for key in archive.files:
            if key.startswith("attrib/research/") and key.endswith(".rgd"):
                result[key] = archive.read(key)
    for name in ("Tyranids_Art", "FreeUI", "objective_points_SS", "Tyranids"):
        result.update(_loose(siege.MODS / name / name / "Data"))
    return result


def _squads(data):
    targets = {}
    for original, _ in siege._sources(data):
        clone = siege._copy(data, original)
        raw = clone.read_bytes()
        assert all(raw[p:p+4] == bytes(4) for p in siege._caps(raw)), clone
        targets[original.stem] = clone.stem
    assert len(targets) == 37
    return targets


def _rows(raw):
    root = rgd._table(rgd._read(raw))
    assert root[rgd.MODIFIERS][0] == 100
    return root, rgd._table(root[rgd.MODIFIERS][1])


def _squad_rows(entries):
    for key, row in rgd._modifier_rows(entries):
        application = rgd._table(row[APPLICATION][1])
        if rgd._string(application[rgd.TYPE]) == SQUAD_TYPE:
            yield key, rgd._string(row[rgd.TARGET]).lower(), row


def _identity(name, row):
    # Compare every field apart from the name and its alignment padding.
    return name, tuple((k, v) for k, v in row.items() if k != rgd.TARGET)


def _wanted(entries, targets):
    """Return missing copies, accounting for repeated identical modifiers."""
    rows = list(_squad_rows(entries))
    import roles16
    issued = set(targets.values()) | set(roles16.SOLDIERS.values())
    available = Counter(_identity(name, row) for _, name, row in rows if name in issued)
    missing = []
    for _, name, row in rows:
        if name not in targets:
            continue
        clones = [targets[name]]
        if name in roles16.SOLDIERS:
            clones.append(roles16.SOLDIERS[name])
        for clone in clones:
            signature = _identity(clone, row)
            if available[signature]:
                available[signature] -= 1
            else:
                missing.append((clone, row))
    if any(available.values()):
        raise ValueError("Unmatched or duplicate siege research bonus")
    return missing


def _extend(raw, targets):
    root, entries = _rows(raw)
    additions = _wanted(entries, targets)
    if not additions:
        return None
    slots = [k for k in dict.fromkeys((*SLOTS, *entries))
             if k in entries and entries[k][0] == 100
             and rgd._string(rgd._table(entries[k][1])[rgd.TYPE]) == rgd.EMPTY]
    if len(slots) < len(additions):
        raise ValueError("No free slots for siege research")
    original = {}
    for slot, (name, row) in zip(slots, additions):
        original[slot] = entries[slot]
        duplicate = row.copy()
        target = name.encode("ascii") + b"\0"
        # Grow by a whole number of words, reusing existing padding first.
        width = len(row[rgd.TARGET][1])
        width += (max(0, len(target) - width) + 3) // 4 * 4
        duplicate[rgd.TARGET] = 3, target.ljust(width, b"\0")
        payload = rgd._pack(duplicate)
        assert (len(payload) - len(entries[slot][1])) % 4 == 0
        entries[slot] = 100, payload
    root[rgd.MODIFIERS] = 100, rgd._pack(entries)
    return rgd._pack(root), original


def _verify_overlay(source, patched, original_slots, targets):
    root, entries = _rows(patched)
    assert not _wanted(entries, targets)
    # Restore exactly the empty slots used during this build. This must yield
    # the complete input, including prior overrides, all prices and all targets.
    entries.update(original_slots)
    root[rgd.MODIFIERS] = 100, rgd._pack(entries)
    assert rgd._pack(root) == rgd._read(source)
    assert source[:36] == patched[:36] and source[40:44] == patched[40:44]


def build(data):
    targets = _squads(data)
    effective = _dependencies()
    effective.update(_loose(data))
    for key, raw in effective.items():
        patch = _extend(raw, targets)
        if patch is not None:
            body, slots = patch
            path = data / key
            rgd._write(path, raw, body)
            _verify_overlay(raw, path.read_bytes(), slots, targets)


def check(data):
    targets = _squads(data)
    deps = _dependencies()
    effective = {**deps, **dict(_loose(data))}
    files = modifiers = 0
    squads = set()
    for key, raw in effective.items():
        _, entries = _rows(raw)
        assert not _wanted(entries, targets), key
        hits = [n for _, n, _ in _squad_rows(entries) if n in targets]
        if hits:
            files += 1
            modifiers += len(hits)
            squads.update(hits)
        # Catch an original and its copy disappearing together. Stock supplies
        # a target-count floor, not the strength of the bonus: Mod/Data may
        # intentionally override an amount, while _wanted verifies exact parity
        # with that effective value and _verify_overlay checks the full input.
        if key in deps:
            _, stock = _rows(deps[key])
            expected = Counter(n for _, n, _ in _squad_rows(stock) if n in targets)
            assert not expected - Counter(hits), key
    print("SIEGE RESEARCH PASS -", len(effective), "effective research files,",
          files, "extended,", modifiers, "bonuses on", len(squads), "of", len(targets), "squads")
