"""Pin the only accepted upgrade source without shipping its game data.

The aggregate covers every relative filename, size and SHA-256 from the
verified 0.16.0 rc1 build index. verify_reference is for release QA only.
"""
import json
from hashlib import sha256
from pathlib import Path

import deps16

INDEX_SHA = "dce91a3ce0600b7c9b0b9c569c42ac3edaf87f4747b68d27ac3dd5b3781d516b"
TREE_SHA = "33ba969e779f7c356a01b973b0214795fc392ef2b62f1cfa106ca7694732391e"
VERSION = "0.16.0 preview"
DEPS = {
    "Tyranids": "111dc11009160753e3f61789b6f93323b505958e77eb8062b3c3f606526a61f8",
    "Tyranids_Art": "01698ea8787f724a4f53253ff9199f213b879eeea7df9ffb361a0d38909a518f",
    "FreeUI": "88416e29f784b120a164c0d58110a6f87661dbf6e37e8bf294f4c429f328b0ea",
}


def fingerprint(rows):
    serialized = json.dumps(sorted(rows), separators=(",", ":"), ensure_ascii=True)
    return sha256(serialized.encode("ascii")).hexdigest()


def verify_reference(path):
    raw = Path(path).read_bytes()
    if sha256(raw).hexdigest() != INDEX_SHA:
        raise ValueError("Unexpected 0.16.0 rc1 index")
    meta = json.loads(raw)
    actual = fingerprint((r["file"].lower(), r["size"], r["sha"]) for r in meta["files"])
    if meta["name"] != "KauravaNative" or meta["version"] != VERSION or actual != TREE_SHA:
        raise ValueError("Unexpected 0.16.0 rc1 contents")
    return len(meta["files"])


def verify(folder, report):
    if not folder.is_dir() or deps16._linked(folder) or folder.resolve() != folder:
        raise ValueError("Для обновления нужна обычная папка KauravaNative.")
    report("Сверка установленной кампании с выпуском 0.16.0")
    entries = []
    directories = set()
    required = set()
    for path in folder.rglob("*"):
        if deps16._linked(path):
            raise ValueError("Обновление остановлено. В кампании обнаружена ссылка.")
        rel = path.relative_to(folder)
        if path.is_dir():
            directories.add(rel.as_posix().lower())
            continue
        if not path.is_file() or path.stat().st_nlink != 1:
            raise ValueError("Обновление остановлено. Необычный файл в кампании.")
        required.update(p.as_posix().lower() for p in rel.parents if p != Path("."))
        entries.append((rel.as_posix().lower(), path.stat().st_size, deps16.checksum(path).lower()))
    if directories != required or fingerprint(entries) != TREE_SHA:
        raise ValueError("Обновление возможно только с неизменённой 0.16.0. Проверьте прежнюю установку.")
    if deps16.expected() != DEPS:
        raise ValueError("Набор зависимостей отличается от проверенного выпуска 0.16.0.")
    return len(entries)
