"""Prepare verified DE dependency trees in the caller's empty staging area.

Windows x64, Python 3.11+. No game, user profile or installed mod discovery.
The caller owns stage and temp. An explicit offline directory forbids network
access. Both download tools come from the SHA-pinned upstream 7-Zip release.
"""
from pathlib import Path
import hashlib
import os
import re
import shutil
import stat
import subprocess
import tempfile

BASE = Path(__file__).resolve().parent
NAMES = ("Tyranids", "Tyranids_Art", "FreeUI")
SEVEN = "https://github.com/ip7z/7zip/releases/download/26.06/"
MODDB = "https://www.moddb.com"
PAGES = {
    "tyr.bin": MODDB + "/mods/tyranid-mod/downloads/tyranid-mod-v05b3",
    "freeui.bin": MODDB + "/mods/unification-mod-dawn-of-war-soulstorm/downloads/freeui",
}
# Use the same input bytes as the previous offline cache. One Tyranid package
# supplies both modules. Never run its installer or extract the mod manager.
PACK = {
    "7zr.exe": (SEVEN + "7zr.exe", "E80DB2DAD715A6C5ADABE292D31ED54E11F4E9B99CA349827B50573B175891BC"),
    "7z2606-x64.exe": (SEVEN + "7z2606-x64.exe", "9B697F65ECC2D9B0152F5EE96D72DDE522A7827690349D9307935DACF40F42EC"),
    "tyr.bin": ("205757", "2A34EC666E76EB5618F7B19B328937A04B983DECD063DA2AA9BC8BE9AAACA7F6"),
    "freeui.bin": ("132081", "E50C427D7A14A5C2639426AC586B5AD9EFD5566206B4750F22A6679B818FCBF3"),
}
ORIGINAL = {"tyr.bin": "Tyranid_Mod_v0.5b3.exe", "freeui.bin": "FreeUI_2.78.rar"}
_SIZES = {"7zr.exe": 600064, "7z2606-x64.exe": 1659704, "tyr.bin": 98207484, "freeui.bin": 59409}
_TOOLS = {
    "7z.exe": "DC0493429FE28136FCB177A0E77C9875CBB3B0BFF5F2F8EEBA4DF302E98CEF76",
    "7z.dll": "500DB9EB17F3C21B729BA41DD02ECFE1823DA05028C7E4BA129084CC74CC364E",
}
_INNER = "TyranidMod_v05b3.7z"
_INNER_SHA = "33B8E40D5283F6FF8E43A271B37E26446085B7189BBE0646BA6C61B2B490FF3A"


def checksum(path):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest().upper()


def _linked(path):
    return bool(path.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def tree_hash(path):
    """Match the existing K5 file order and hash format on Windows."""
    root = Path(path)
    if not root.is_dir() or _linked(root):
        raise ValueError(f"Нет обычного каталога модуля {root}")
    h = hashlib.sha256()
    for f in sorted(root.rglob("*")):
        if _linked(f):
            raise ValueError(f"Ссылка в модуле {f}")
        if f.is_file():
            h.update(f.relative_to(root).as_posix().lower().encode("utf-8") + b"\0")
            h.update(checksum(f).encode("ascii"))
    return h.hexdigest()


def expected():
    entries = {}
    for line in (BASE / "manifest.txt").read_text("ascii").splitlines():
        if not line.strip():
            continue
        name, digest = line.split()
        if name in entries or not re.fullmatch(r"[a-fA-F0-9]{64}", digest):
            raise ValueError("Повреждён манифест зависимостей")
        entries[name] = digest.lower()
    if set(entries) != set(NAMES):
        raise ValueError("Не найден полный список трёх зависимостей кампании")
    return entries


def without_objective(raw: bytes) -> bytes:
    """Drop exactly the old objective module and renumber remaining dependencies."""
    links = re.compile(rb"(?im)^RequiredMod\.(\d+)[ \t]*=[ \t]*([\w_]+)[ \t]*(?:\r?\n|$)")
    keep = [b"freeui", b"tyranids_art", b"dxp3", b"dxp2", b"wxp", b"w40k"]
    names = [(int(n), v.lower()) for n, v in links.findall(raw)]
    if names == list(enumerate(keep, 1)):
        return raw
    if names != list(enumerate([b"objective_points_ss"] + keep, 1)):
        raise ValueError("Неожиданные зависимости в Tyranids.module")

    def rewrite(m):
        number = int(m[1])
        if number == 1:
            return b""
        return m[0].replace(m[1], str(number - 1).encode("ascii"), 1)

    return links.sub(rewrite, raw)


def _template(name):
    # Text checkouts can use LF. Manifest hashes use the original CRLF bytes.
    data = (BASE / "config" / (name + ".module")).read_bytes()
    data = data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
    return without_objective(data) if name == "Tyranids" else data


def _fetch(url, dest, limit):
    curl = Path(os.environ["SystemRoot"]) / "System32" / "curl.exe"
    try:
        ret = subprocess.run(
            [curl, "-q", "-fsSL", "--proto", "=https", "--proto-redir", "=https",
             "--connect-timeout", "18", "--max-time", "300", "--max-filesize", str(limit),
             "--max-redirs", "6", "--output", dest, "--write-out", "%{response_code}", url],
            cwd=dest.parent, stdin=subprocess.DEVNULL, capture_output=True,
            creationflags=subprocess.CREATE_NO_WINDOW, timeout=315,
        )
    except (OSError, subprocess.TimeoutExpired) as e:
        raise RuntimeError(f"Не удалось получить {dest.name}. Проверьте сеть или выберите локальный кэш.") from e
    if ret.returncode or not dest.is_file():
        status = ret.stdout.decode("ascii", "ignore")[:3]
        raise RuntimeError(f"Загрузка {dest.name} не удалась (HTTP {status}, curl {ret.returncode}). "
                           "Выберите папку с проверенными исходными архивами.")


def _source(name, work, offline):
    source, digest = PACK[name]
    dest = work / name
    display = ORIGINAL.get(name, name)
    if offline is not None:
        # Accept the previous .bin cache names or filenames saved by a browser.
        item = offline / name
        if not item.is_file():
            item = offline / display
        if not item.is_file():
            raise FileNotFoundError(f"В локальном кэше отсутствует {display}")
        if item.stat().st_size != _SIZES[name]:
            raise ValueError(f"Размер {item.name} не совпадает с проверенным файлом")
        shutil.copyfile(item, dest)
    else:
        if name in PAGES:
            # Follow only the download link published on ModDB's start page.
            start = work / (name + ".html")
            _fetch(MODDB + "/downloads/start/" + source, start, 1024 * 1024)
            html = start.read_text("utf8", errors="replace")
            match = re.search(r"""href=["'](?:https://www\.moddb\.com)?(/downloads/mirror/"""
                              + source + r"""/[0-9]+/[a-fA-F0-9]+)["']""", html)
            if not match:
                raise RuntimeError(f"ModDB не выдал ссылку на {display}. Страница файла {PAGES[name]}")
            source = MODDB + match[1]
        _fetch(source, dest, _SIZES[name])
    if dest.stat().st_size != _SIZES[name] or checksum(dest) != digest:
        raise ValueError(f"Проверка SHA-256 не пройдена для {display}. Установка остановлена.")


def _extract(program, archive, out, *filters):
    try:
        subprocess.run(
            [program, "x", archive, "-o" + str(out), "-y", *filters],
            cwd=program.parent, check=True, stdin=subprocess.DEVNULL, capture_output=True,
            creationflags=subprocess.CREATE_NO_WINDOW, timeout=300,
        )
    except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as e:
        raise RuntimeError(f"Не удалось распаковать {archive.name}. Проверьте место на диске.") from e


def _stage(work, selected, modules, digests, progress):
    tool = work / "tool"
    _extract(work / "7zr.exe", work / "7z2606-x64.exe", tool, *_TOOLS)
    for name, digest in _TOOLS.items():
        if checksum(tool / name) != digest:
            raise ValueError(f"Проверка SHA-256 не пройдена для {name}")
    seven = tool / "7z.exe"
    raw = work / "raw"
    races = [n for n in selected if n != "FreeUI"]
    if races:
        progress("Распаковка Tyranid Mod 0.5b3")
        _extract(seven, work / "tyr.bin", raw, _INNER)
        if checksum(raw / _INNER) != _INNER_SHA:
            raise ValueError("Не совпала контрольная сумма внутреннего архива Tyranid Mod")
        _extract(seven, raw / _INNER, raw, *races, "-xr!*.exe", "-xr!*.cmd", "-xr!*.dll")
    if "FreeUI" in selected:
        progress("Распаковка FreeUI 2.78")
        _extract(seven, work / "freeui.bin", raw, "FreeUI")
    ready = work / "ready"
    for name in selected:
        progress("Проверка файлов " + name)
        folder = ready / name
        folder.mkdir(parents=True)
        (folder / (name + ".module")).write_bytes(modules[name])
        (raw / name).rename(folder / name)
        if tree_hash(folder) != digests[name]:
            raise ValueError(f"Не совпала контрольная сумма распакованного модуля {name}")
    return ready


def prepare(names, stage: Path, temp: Path, offline: Path | None, progress=print):
    """Build only missing dependencies. Return a name → SHA-256 mapping.

    Pass two distinct empty directories (or paths to create). No files are
    published to stage until all requested modules have passed verification.
    Supplying offline never falls back to the network.
    """
    requested = {names} if isinstance(names, str) else set(names)
    if not requested.issubset(NAMES):
        raise ValueError("Допустимы только " + ", ".join(NAMES))
    if not requested:
        return {}
    selected = tuple(n for n in NAMES if n in requested)
    stage, temp = Path(stage).resolve(), Path(temp).resolve()
    if stage == temp or stage in temp.parents or temp in stage.parents:
        raise ValueError("Нужны два отдельных каталога для подготовки файлов")
    if offline is not None:
        offline = Path(offline).resolve()
        if not offline.is_dir():
            raise FileNotFoundError(f"Не найден каталог кэша {offline}")
    for path in (stage, temp):
        path.mkdir(parents=True, exist_ok=True)
        if any(path.iterdir()):
            raise FileExistsError(f"Требуется пустая папка {path}")
    digests = expected()
    modules = {name: _template(name) for name in selected}
    sources = ["7zr.exe", "7z2606-x64.exe"]
    if requested & {"Tyranids", "Tyranids_Art"}:
        sources.append("tyr.bin")
    if "FreeUI" in selected:
        sources.append("freeui.bin")
    with tempfile.TemporaryDirectory(prefix="de-", dir=temp) as td:
        work = Path(td)
        for name in sources:
            progress(("Проверка кэша " if offline else "Загрузка и проверка ") + ORIGINAL.get(name, name))
            _source(name, work, offline)
        ready = _stage(work, selected, modules, digests, progress)
        for name in selected:
            out = stage / name
            if out.exists():
                raise FileExistsError(f"Модуль уже существует в папке подготовки {out}")
            if ready.stat().st_dev == stage.stat().st_dev:
                (ready / name).rename(out)
            else:
                shutil.copytree(ready / name, out)
                if tree_hash(out) != digests[name]:
                    raise ValueError(f"Ошибка копирования {name} между дисками")
    return {n: digests[n] for n in selected}
