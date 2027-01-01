"""Recognize intact preview releases by their verified fingerprints.

Each tree digest covers every normalized filename, size and SHA-256 from the
approved build index. verify_reference is for release QA only.
"""
import json
from hashlib import sha256
from pathlib import Path

import deps16

# Installed marker -> build.json version, exact index SHA-256, full tree digest.
SOURCES = {
    "0.16.0 preview": (
        "0.16.0 preview",
        "dce91a3ce0600b7c9b0b9c569c42ac3edaf87f4747b68d27ac3dd5b3781d516b",
        "33ba969e779f7c356a01b973b0214795fc392ef2b62f1cfa106ca7694732391e",
    ),
    "0.17.0 preview": (
        "0.17.0-preview.1",
        "44abd9ada1f231bc6f356390fad09f482168f9661a1987beb4b26107f022c72a",
        "fd913b3c49e752d1cb19921a0376fe50804b9c071cbcfbe8b5a31952e6d77ef2",
    ),
    "0.17.1 preview": (
        "0.17.1-preview.1",
        "a4ef2ef3273ff368c9c387478d43147ab76c1f7372572162e29a30e0ca868e9c",
        "b481bd48c8cefa081649e1486f7b039d379990fd349cf86128d0722e6763e41d",
    ),
    "0.18.0 preview": (
        "0.18.0-preview.1",
        "3011201a2fe43d935e200c61d1dc1274c131d123db03901b274a9acc94e307d8",
        "5d34047529781c8317cef08363ed507d3b2d5a40ced9d9818cc6a3f000975eb3",
    ),
    "0.18.1 preview": (
        "0.18.1-preview.1",
        "4aefb3abae474c909ed1036841d6bcbc3e8557dd1afa51c9393417342bc9cda1",
        "da99b26661b2a1336cc7cfb58b0eb9de687749a7595532ce42bf4006b35dde87",
    ),
    "0.18.2 preview": (
        "0.18.2-preview.1",
        "3815b99231ac7a0b056992a2ded7b09b9074a4eda7e3164f006ef68e7d96e0b5",
        "6acccbec89d7ed02cf74b6709a123b4ad3e16f2ce378dbb9ea27160081f9799f",
    ),
    "0.18.3 preview": (
        "0.18.3-preview.1",
        "311eea3f49ee07f9fb7fb496a77e9b097905cd3db5fe49df8ddb1756683070a6",
        "14353cd406eef6ce619d6beb9d59d19b685a32f9dc6671fb07ce9bb189160063",
    ),
    "0.18.4 preview": (
        "0.18.4-preview.1",
        "603dc9142a2d5da1943b7e89a5b81792fe55efea79f994df3f53e81ae7f3e533",
        "f28cb640810be607d019a136217ab8a612be2507defd8ae3f39e534b2d8e48b5",
    ),
    "0.18.5 preview": (
        "0.18.5-preview.1",
        "25f4f07d2adfb5cc5562f112e943213a3c18a170092fddd35d8af3156f728296",
        "13be58ecd0438d6c98243930a2c9574245700d6b0e0818001025bf43cb233b5c",
    ),
    "0.18.6 preview": (
        "0.18.6-preview.1",
        "28141d4ceb6c0ce9cd977816203d0a44d2c2a3d36d388eea11b7001d470d8097",
        "3730ac1108af4191e4db98e6fa03428e34338851d52ded96c4d0443b25251b38",
    ),
    "0.18.7 preview": (
        "0.18.7-preview.1",
        "3014997f92a1856b9264b7748ff53fa5cac85ac9b7948fd78effcf08cb1ae559",
        "4d0eb5f8deeeddcc0a032e4bd4fcede629606d95b52f761c063eff7f54aafea7",
    ),
    "0.18.8 preview": (
        "0.18.8-preview.1",
        "bdf60e3bf2623232fd9eb5a784daaf7958a5b2df1625868f8a5ec1b4c7f93099",
        "fbf2db4c313a1a9edcce48f898519d57a1f9097f3a8de3483aa0bf9b8ee18736",
    ),
    "0.19.0 preview": (
        "0.19.0-preview.1",
        "03168363ac003237f1478d7e75b052068bd615e1337b20128333ef8d535083fc",
        "615b359385c0a7359f22f10f402a8bbdea5be76bef04efd67d1b73bda116048a",
    ),
    "0.19.1 preview": (
        "0.19.1-preview.1",
        "0e3c8aa19c09ee32fa1114eebf514400d52ae59657cd6a43b95964c269dda9ae",
        "75b6fd11c841f16b4affd518e4ee1a244e3829c24c2926835159116306bae18a",
    ),
    "0.19.2 preview": (
        "0.19.2-preview.1",
        "0d1d40b11afb488f4e0fc074c5ef6a48699c9543f54d298652906828cdd6190c",
        "7986a4107c00a931579f23d7334c37898c73155c13b25544aaabc648dee75078",
    ),
    "0.19.3 preview": (
        "0.19.3-preview.1",
        "117f70492dc29edd585e703c6300f2db08f076b326143f430c14a4e36aea0038",
        "cad3f0f13eca4ebdeaf9e043444227ca01eed8f15dd6bb62ccbda0f54c94e1a2",
    ),
    "0.19.4 preview": (
        "0.19.4-preview.1",
        "a518c1552b5f240c1b122f75f8f255b3881cf58f4280f3d6e6aeccdaabdac6e3",
        "2ea9efb859048ca12274f8b617da894ba3be5a5bebb4dfa1ae9a93f9933ab4ca",
    ),
    "0.19.5 preview": (
        "0.19.5-preview.1",
        "007eaad90494bceae1dca72fbcf57b072fb19fb10f86a0845138d4a1593c2788",
        "e6e5c4836dcf64a8c4c75d946598016382735de15357374fcbe887e9abb6f287",
    ),
    "0.19.6 preview": (
        "0.19.6-preview.1",
        "10867506b2be0347367af743aed7b86da6f7cde04da56d9491dc22da94fec119",
        "9e0ecc3695a6fd9e02b368a9efab2d2d9a0210c0e316942145b73d6d9bb47190",
    ),
    "0.21.2 preview": (
        "0.21.2-preview.1",
        "ae40c9cd193ad73dbaa94de4f50114721be91eab3a71fdd048ee94b475249faa",
        "55c829abcdda465b3d2b2364d6a690eb53a4b485bc768875a5781729c58f40e8",
    ),
    "0.21.0 preview": (
        "0.21.0-preview.1",
        "74a9f3e70f1caa4cd925c58e28a054524fc7e8e762489df85bf5964768a758f4",
        "761ceeeb406d79a63cb4c18ccf8a5124db04ac7918e928ae655c3a8b36196607",
    ),
    "0.20.5 preview": (
        "0.20.5-preview.1",
        "09880e6f9ac4a93be470591624b819f28692766f1d6a3c1ce3200af172378664",
        "33070303d2b17aaa131af4178dbae4937c39e331aa452af63485620d02c83ae7",
    ),
    "0.20.4 preview": (
        "0.20.4-preview.1",
        "c5b704333b970fdee9082679ea89b6477f063cfafbeb077b5aa587c3a2ba47b9",
        "71681f59c45e4e2d9ef1defb4f12995b61e1ba5e3eea08abfa570a7c3ff7b8dc",
    ),
    "0.20.0 preview": (
        "0.20.0-preview.1",
        "74c567ea1ec98554c38ff390eb4907ce42379ae63b4207976758f4863ac466d7",
        "042a898ab71765932abbc2a88e05e240ca7eac25bb3b1353834f3f89454fee8d",
    ),
    "0.19.7 preview": (
        "0.19.7-preview.1",
        "026cf2c6856bf186caaea87e3f6b364c283897ed4f36586d59e0bb556ba328d4",
        "0217f9f637e9ef5a997087075599a7e47a248a1649e14b86122ca80ccbd8fb26",
    ),
}
DEPS = {
    "Tyranids": "111dc11009160753e3f61789b6f93323b505958e77eb8062b3c3f606526a61f8",
    "Tyranids_Art": "01698ea8787f724a4f53253ff9199f213b879eeea7df9ffb361a0d38909a518f",
    "FreeUI": "88416e29f784b120a164c0d58110a6f87661dbf6e37e8bf294f4c429f328b0ea",
}


def fingerprint(rows):
    serialized = json.dumps(sorted(rows), separators=(",", ":"), ensure_ascii=True)
    return sha256(serialized.encode("ascii")).hexdigest()


def verify_reference(path, marker):
    expected_version, index_sha, tree_sha = SOURCES[marker]
    raw = Path(path).read_bytes()
    if sha256(raw).hexdigest() != index_sha:
        raise ValueError(f"Unexpected {marker} index")
    meta = json.loads(raw)
    actual = fingerprint((r["file"].lower(), r["size"], r["sha"]) for r in meta["files"])
    if meta["name"] != "KauravaNative" or meta["version"] != expected_version or actual != tree_sha:
        raise ValueError(f"Unexpected {marker} contents")
    return len(meta["files"])


def installed_marker(folder):
    key = folder / "k5-build.txt"
    if not key.is_file() or deps16._linked(key) or key.stat().st_size > 64:
        return None
    raw = key.read_bytes().strip()
    return next((m for m in SOURCES if raw == m.encode("ascii")), None)


def verify(folder, report, marker):
    if not folder.is_dir() or deps16._linked(folder) or folder.resolve() != folder:
        raise ValueError("Для обновления нужна обычная папка KauravaNative.")
    if marker not in SOURCES or installed_marker(folder) != marker:
        raise ValueError("Исходная версия кампании изменилась. Повторите проверку.")
    report("Сверка установленной кампании с выпуском " + marker.split()[0])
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
    if directories != required or fingerprint(entries) != SOURCES[marker][2]:
        raise ValueError("Файлы версии "+marker.split()[0]+" отличаются от выпуска. Проверьте прежнюю установку.")
    if deps16.expected() != DEPS:
        raise ValueError("Набор зависимостей отличается от проверенного комплекта.")
    return len(entries)
