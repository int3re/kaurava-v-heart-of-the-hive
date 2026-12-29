"""Import original garrison plates, derived from the local Blender scene.
Run this utility only on artwork you have permission to use."""
from pathlib import Path
import hashlib
import shutil
import struct
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
from inputs19 import ASSETS
DATA = ASSETS / "garrison15"
BLUEPRINTS = (
    "tyranids_digest_pool",
    "tyranids_gaunt_hive",
    "tyranids_warrior_hive",
    "tyranids_xeno_hive",
    "tyranids_squad_woth",
)
SIZES = (("", 256), ("_large", 1024))


def export(plates, converter):
    plates = Path(plates)
    # DDS for the garrison row and a separate mip chain for the large card.
    with tempfile.TemporaryDirectory(prefix="k5-garrison-") as temp:
        images = []
        for i, key in enumerate(BLUEPRINTS, 1):
            file = plates / (str(i) + ".png")
            buf = file.read_bytes()
            if buf[:8] != b"\x89PNG\r\n\x1a\n" or struct.unpack_from(">II", buf, 16) != (1024, 1024):
                raise ValueError(f"{key} needs a 1024 px square master")
            images.append(str(file))
        DATA.mkdir(parents=True, exist_ok=True)
        for suffix, size in SIZES:
            subprocess.run([str(converter), "-nologo", "-y", "-w", str(size), "-h", str(size),
                            "-f", "BC3_UNORM", "-m", "0", "-o", str(temp), *images], check=True)
            for i, key in enumerate(BLUEPRINTS, 1):
                file = Path(temp) / (str(i)+".dds")
                validate(file.read_bytes(), size)
                shutil.copyfile(file, DATA / f"{key}{suffix}.dds")


def validate(buf, size):
    if buf[:4] != b"DDS " or buf[84:88] != b"DXT5" or struct.unpack_from("<II", buf, 12) != (size, size):
        raise ValueError("Invalid garrison texture format or size")
    levels = struct.unpack_from("<I", buf, 28)[0]
    if levels != size.bit_length():
        raise ValueError("Incomplete garrison mip chain")
    if len(buf) != 128 + sum(max(4, size >> i) ** 2 for i in range(levels)):
        raise ValueError("Truncated or oversized garrison texture")


def build(data):
    dest = data / "art/ui/swf/icons"
    for key in BLUEPRINTS:
        for suffix, size in SIZES:
            name = f"{key}{suffix}.dds"
            plate = (DATA / name).read_bytes()
            validate(plate, size)
            (dest / name).write_bytes(plate)


def check(data):
    import re
    race = (data / "scenarios/sp/races/tyranids_race.race").read_text("latin1")
    blueprints = set(re.findall(r'Blueprint\s*=\s*"(tyranids_\w+)"', race))
    assert set(BLUEPRINTS) <= blueprints
    dest = data / "art/ui/swf/icons"
    seen = set()
    for key in BLUEPRINTS:
        for suffix, size in SIZES:
            name = f"{key}{suffix}.dds"
            buf = (dest / name).read_bytes()
            validate(buf, size)
            assert buf == (DATA / name).read_bytes(), name
            seen.add(hashlib.sha256(buf).hexdigest())
    assert len(seen) == 10
    print("GARRISON PASS - 4 building keys, 1 orbital supply key, 10 unique DDS, full mip chains")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Pass the artwork folder and path to texconv.exe")
    export(sys.argv[1], sys.argv[2])
