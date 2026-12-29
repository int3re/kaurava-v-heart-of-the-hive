"""Prove the menu checks detect specific regressions in temporary test copies."""
from pathlib import Path
import subprocess
import sys
import tempfile

from test_menu28 import FLAGS, probe, require, tape

HERE = Path(__file__).resolve().parent
MUTANTS = (
    ("frame", "menu28.hpp", "*shown==frame &&", "frame.value!=0 &&", "stale mode click"),
    ("snapshot", "menu28.hpp", "|| !(*pending==token) || run.menu().page",
     "|| !token.value || run.menu().page", "old map delivered"),
    ("film", "menu28.hpp", " || !(*load==*journey)", "", "old map delivered"),
    ("link", "menu28.hpp", "*channel==token &&", "token.value!=0 &&", "network origin"),
    ("confirmation", "menu28.hpp", "if(arg==\"Keep\") { asking=false; ok=true; }",
     "if(arg==\"Keep\") { ok=true; }", "stale confirmation"),
    ("replay", "menu28.hpp", "joined.count(code) || ", "", "accepted invite replay"),
    ("identity", "departure28.hpp", "p->m_identityPeer.GetSteamID64()==remote &&", "",
     "wrong departure sender"),
    ("send", "menu28.hpp", "transport.notify();", "", "wrong departure stamp"),
)


def verify(sdk, owners, lua, lab):
    packet = tape()
    original = {name: (HERE / name).read_text("utf8")
                for name in ("menu28.hpp", "departure28.hpp", "test_menu28.cpp")}
    with tempfile.TemporaryDirectory(prefix="menu28-", dir=lab) as folder:
        private = Path(folder)
        exe = private / "probe.exe"
        for key, name, old, new, result in (("baseline", "", "", "", None), *MUTANTS):
            for source, text in original.items():
                if name == source:
                    require(text.count(old) == 1, "mutation anchor changed " + key)
                    text = text.replace(old, new)
                (private / source).write_text(text, encoding="utf8")
            command = ["cl.exe", "/nologo", "/std:c++17", "/utf-8", "/EHsc", "/Od", "/permissive-",
                       f"/I{owners / 'include'}", f"/external:I{sdk / 'public'}", f"/external:I{lua}",
                       "/external:W0", f"/I{HERE}", "test_menu28.cpp", str(lab / "ownership.obj"),
                       str(lab / "lua51.lib"), "/Fe:probe.exe"]
            built = subprocess.run(command, cwd=private, capture_output=True, timeout=120, creationflags=FLAGS)
            if built.returncode:
                raise RuntimeError(f"Compilation failed for {key} {built.stdout[-1600:]!r}")
            probe(exe, packet, result)
            print("MENU28 PROBE OK", key, flush=True)


if __name__ == "__main__":
    verify(*(Path(item).resolve(strict=True) for item in sys.argv[1:5]))
