"""Prove the offline controls checks fail for specific regressions.

Called by check-network19.ps1 -Mutations from the isolated output directory.
Compile against local copies only. Compilation errors, a timeout and a crash
are not detections. Each variant must hit its own expected test assertion.
"""
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
HEADERS = ("board25.hpp", "terrain20.hpp", "session19.hpp", "controls25.hpp")
CASES = (
    ("ownership", "controls25.hpp", "found->second.owner==1",
     "found->second.owner==0", "allied roster"),
    ("stale", "controls25.hpp", "return scope && token==stamp;",
     "return bool(scope);", "old click reused"),
    ("toggle", "controls25.hpp", "if(!selected.erase(id))",
     "if(true)", "toggle failed"),
    ("rectangle", "controls25.hpp", "if(x>u) std::swap(x,u);",
     "", "reverse drag"),
    ("nearest", "controls25.hpp", "if(d<distance)",
     "if(true)", "nearest squad"),
    ("busy", "controls25.hpp", "&& waiting==busy",
     "&& (busy.empty() || waiting==busy)", "refusal kept an obsolete button active"),
    ("send", "session19.hpp", "if(!repeat) {",
     "if(false) {", "failed enqueue locked a squad"),
    ("retry", "session19.hpp", "if(!repeat) {",
     "if(true) {", "retry erased a previously sent order"),
    ("vanish", "controls25.hpp", "!find(*p,id) || s.rows.at(id).epoch",
     "s.rows.at(id).epoch", "missing squad still selected"),
    ("edge", "board25.hpp", "x>=510 || y>=510",
     "x>=509 || y>=509", "pixel rounding"),
    ("page", "board25.hpp", "drawn!=token()) return false;\n        if(forward",
     "false) return false;\n        if(forward", "page cursor"),
    ("occupied", "board25.hpp", "if(!best->available())",
     "if(false)", "point command confused with movement"),
    ("neutralizer", "board25.hpp", "best->owner==3 && neutralizeKind23",
     "neutralizeKind23", "lictor click"),
    ("stack", "board25.hpp", "if(ambiguous || best->locked)",
     "if(best->locked)", "ambiguous click"),
    ("camera", "board25.hpp", "anchor->viewport.same(vp)",
     "true", "drag crossed resize"),
    ("rejoin", "board25.hpp", "anchor->battle==board.view().battle &&",
     "", "drag changed battle"),
    ("walking", "board25.hpp", "|| board.squad(vp,end)!=start.squad",
     "", "redirected moving click"),
    ("availability", "board25.hpp", "if(busy) return {Intent25::Busy,exact};",
     "", "busy neutralizer"),
    ("priority", "board25.hpp", "if(ambiguous || best->locked)",
     "if(busy) return {Intent25::Busy,exact}; if(ambiguous || best->locked)", "ambiguous click"),
    ("jitter", "board25.hpp", "auto jitter=vp.length(4);",
     "auto jitter=0;", "click jitter"),
    ("wait", "session19.hpp", "uint64_t(750)<<demand.retries",
     "uint64_t(749)<<demand.retries", "premature retry"),
    ("gap", "session19.hpp", "uint64_t(750)<<demand.retries",
     "uint64_t(750)", "retry storm"),
    ("limit", "session19.hpp", "if(demand.retries>=4)",
     "if(demand.retries>=5)", "unbounded resends"),
    ("recover", "session19.hpp", "if(previous==view().connection && ready())",
     "if(false)", "one-sided recovery"),
    ("late", "session19.hpp", "if(previous==view().connection && ready())",
     "if(ready() && previous<=view().connection)", "late rejoin kicked session"),
)

HARNESS = r"""
#include "board25.hpp"
#include <iostream>
#include <fstream>
#include <filesystem>
using namespace vc::session19;
const Peer a=101,b=202;
struct Failure { const char* message; };
void check(bool valid,const char* why) { if(!valid) throw Failure{why}; }
Str readFile(const std::filesystem::path& path) {
    std::ifstream in(path,std::ios::binary);
    check(in.good(),"missing fixture");
    return {std::istreambuf_iterator<char>(in),std::istreambuf_iterator<char>()};
}
#include "test_controls25.hpp"
#include "test_board25.hpp"
int main() {
    try {
        controls25Test(Str(64,'a'),".");
        board25Test();
        return 0;
    } catch (Failure e) {
        std::cerr<<e.message;
        return 2;
    } catch (const std::exception& e) {
        std::cerr<<e.what();
        return 3;
    }
}
"""


def verify(owners, obj):
    source = {name: (HERE/name).read_text(encoding="utf-8") for name in HEADERS}
    fixtures = runpy.run_path(str(HERE/"test-host17.py"))
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    with tempfile.TemporaryDirectory(prefix="control-", dir=obj.parent) as temp:
        work = Path(temp)
        (work/"first.cmp").write_bytes(bytes.fromhex(fixtures["strategy"](34)))
        (work/"city.sav").write_bytes(bytes.fromhex(fixtures["battle"](34)))
        (work/"main.cpp").write_text(HARNESS, encoding="utf-8")
        for key, header, old, new, expected in (("base", None, "", "", ""), *CASES):
            for name, content in source.items():
                if header == name:
                    if content.count(old) != 1 or old == new:
                        raise ValueError(f"{key}: edit no longer unique")
                    content = content.replace(old, new)
                (work/name).write_text(content, encoding="utf-8")
            cmd = ["cl.exe", "/nologo", "/std:c++17", "/EHsc", "/utf-8",
                   "/permissive-", f"/I{owners/'include'}", f"/I{HERE}",
                   "main.cpp", str(obj), "/Fe:probe.exe"]
            subprocess.run(cmd, check=True, cwd=work, creationflags=flags, timeout=90)
            proc = subprocess.run([work/"probe.exe"], cwd=work, capture_output=True,
                                  creationflags=flags, timeout=30)
            if (proc.returncode != (2 if header else 0) or
                    proc.stderr.decode("utf-8", errors="replace").strip() != expected):
                raise RuntimeError(f"{key} expected {expected!r}, got {proc.returncode}, {proc.stderr!r}")
            if not header and not (b"GROUP OK" in proc.stdout and b"BOARD OK" in proc.stdout):
                raise RuntimeError("baseline did not run both suites")
            print("PROBE OK", key, flush=True)
    print(f"MUTATIONS OK baseline=1 rejected={len(CASES)}", flush=True)


if __name__ == "__main__":
    verify(Path(sys.argv[1]).resolve(strict=True), Path(sys.argv[2]).resolve(strict=True))
