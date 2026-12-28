"""Prove the integrated test catches regressions at subsystem boundaries."""
from pathlib import Path
import sys
from test_campaign27 import generate
from test_faults26 import probes

SCAR = (
    ("interrupt", "K5Control20.scar", "s.releasing=true", "s.active=false", "Test27_Releasing"),
    ("admission", "K5Control20.scar", "if s.releasing then return end", "", "Test27_Releasing"),
)
FLOW = (
    ("no-reader", "hooks.guestView && present", "hooks.guestView", "missing provider enabled"),
    ("file-loop", "if(!field || *field!=key)", "if(!field || !showing || *field!=key)", "repeated file open"),
    ("missed-edge", " && paused==*held", "", "lost input edge"),
    ("spam", "ms-lastSent<periodMs", "ms-lastSent<1", "full sample for every tick"),
    ("pulse", "!requester && !unreadable", "!unreadable", "missing roster update"),
    ("new-grant", "s.serial!=serial && !broadcast()", "s.serial!=serial && !requester && !broadcast()",
     "retired squad shown"),
    ("no-requester", "battle->refresh(requester)", "battle->refresh()", "missing roster update"),
    ("stale", "if(ms-seenAt>=staleMs)", "if(false)", "stale data active"),
    ("host-lost", "if(resuming && !broadcast())", "if(false)", "host reconnect"),
    ("clock", "if(inside || ms<clock) return false;\n        inside=true;",
     "if(inside) return false;\n        inside=true;", "no map priority"),
    ("save", " || saves.busy() ||", " ||", "save did not block turn"),
    ("defeat", "eliminated=mapOnly(s.raw).sites.at(31).owner!=10;", "eliminated=false;", "lost hive continued"),
    ("removal", "if(parent && parent.get()!=ep.leader() && !unbind())", "if(false)", "Test27_Release"),
)
NATIVE = (
    *((label, "campaign27.hpp", a, b, error) for label, a, b, error in FLOW),
    ("unchecked-fight", "host17.hpp", "if(map.sites.at(31).owner!=10) return false;",
     "", "host bypassed lost hive"),
    ("wrong-controller", "battle20.hpp", "role.value_or(u.id%2)", "u.id%2", "missing explicit requester"),
)


def verify(sdk, owners, lua, exe, game, data, build):
    packet = generate(game, data, [30])
    expected = ("CAMPAIGN OK sites=1 invitations=1 contacts=2 prepares=1 returns=1 "
                "saves=1 scenes=2 captures=1 changes=1 resumes=2 defeat=1 cleanup=1")
    probes(sdk, owners, lua, exe, game, data, build, "campaign27", packet, expected, SCAR, NATIVE)
    print(f"CAMPAIGN FAULTS OK baseline=1 native={len(NATIVE)} scar={len(SCAR)}", flush=True)


if __name__ == "__main__":
    verify(*(Path(arg).resolve(strict=True) for arg in sys.argv[1:7]), sys.argv[7])
