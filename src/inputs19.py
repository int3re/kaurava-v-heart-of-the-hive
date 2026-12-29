"""Use the same read-only game artwork and translations for all builds."""
import os
from pathlib import Path

PRIVATE = Path(os.environ.get("K5_SOURCE_ROOT", Path(__file__).resolve().parent))
if not PRIVATE.is_absolute() or ".." in PRIVATE.parts:
    raise ValueError("K5_SOURCE_ROOT must be an absolute path")
ASSETS = PRIVATE / "assets"


def mod_inputs():
    """Prefer the shared dependency cache. Legacy standalone tools only read the profile."""
    location = os.environ.get("K5_MODS_ROOT")
    if location:
        root = Path(location)
        if not root.is_absolute() or ".." in root.parts:
            raise ValueError("K5_MODS_ROOT must be an absolute path")
        return root
    return Path(os.environ["APPDATA"]) / "Relic Entertainment/Dawn of War/Mods"
