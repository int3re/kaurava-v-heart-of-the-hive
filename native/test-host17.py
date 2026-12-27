"""Two local C++ processes driven through anonymous subprocess pipes.

The driver supplies test maps and known endpoint labels. Faults apply to
whole messages on a seeded, virtual clock. No platform APIs or networking.
"""
from pathlib import Path
import collections
import contextlib
import hashlib
import random
import struct
import subprocess
import sys
import time


def u(value):
    return struct.pack("<I", value)


def text(value):
    return u(len(value)) + value


def chunk(name, version, data):
    assert len(name)==8
    return name.encode("ascii") + u(version) + u(len(data)) + u(0) + data


def root(data):
    return (b"Relic Chunky\r\n\x1a\0" + u(1) + u(1) + data).hex()


def strategy(target, supply=500, renamed=False, kept=False):
    # Synthetic data from the same schema as native/checks.cpp.
    sites=u(36)
    for i in range(36):
        ours = i==31 or (target==35 and i==34)
        sites += u(10 if ours else 3)+u(2 if ours else 1)
        if kept and i==34:
            sites += u(2)+text(b'fixture_hive')+text(b'fixture_tower')+u(1)+text(b'fixture_squad')
        else:
            sites += u(0)+u(0)
        sites += bytes(13)
    sites += u(31)+u(target)+bytes(14)
    records=[
        chunk("DATAMMCD",2001,u(1)+u(0)),
        chunk("DATAMMPL",2004,u(supply)),
        chunk("DATAMMRA",2008,u(11)+bytes(11*36+28)),
        chunk("DATAMMTR",2004,sites),
        chunk("DATAMMPR",2000,u(0)),
        chunk("DATAMMWG",2001,u(3)+u(100)+u(101)+u(102) if kept else u(2)+u(100)+u(101)),
        chunk("DATAMMGR",2002,u(0)),
        chunk("DATAMMPE",2000,u(0)),
        chunk("DATAMMSP",2000,u(0)),
        chunk("DATAMMHG",2000,u(0)),
    ]
    if renamed:
        records.reverse()
    label=text(b"renamed" if renamed else b"first")
    return root(chunk("FOLDSGMM",2000,chunk("DATASGFI",2000,label)+
                      chunk("FOLDMMCS",2002,b"".join(records))))


def battle(target):
    terrain,marker={31:(b"cistern",b"K5Hive"),32:(b"terraces",b"K5Delta"),
                    33:(b"glasshouse",b"K5Delta"),34:(b"breakwater",b"K5Port"),
                    35:(b"masts",b"K5Masts")}[target]
    module=text(b"DXP3")
    header=chunk("DATAWMHD",2001,bytes(8)+module)
    desc=chunk("DATASDSC",2,bytes(16)+module+u(0)+text(b"DATA:Scenarios\\SP\\4p_k5_"+terrain))
    info=chunk("FOLDAPPD",2,chunk("FOLDGINF",2,chunk("FOLDWMAN",2,desc)))
    config=chunk("DATALCFG",1,b"K5Brood = {}\n"+marker+b" = {}\n")
    scripts=chunk("FOLDSMEG",2002,chunk("FOLDSCAR",2,chunk("FOLDSCAR",2,config)))
    return root(chunk("FOLDSVGM",2005,header+info+chunk("FOLDSREF",2,desc)+scripts))


class Pipe:
    def __init__(self, path, mode):
        self.process=subprocess.Popen([str(path),mode],stdin=subprocess.PIPE,stdout=subprocess.PIPE,
            encoding="ascii",bufsize=1,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))

    def call(self, action):
        assert self.process.poll() is None
        self.process.stdin.write(action+"\n")
        self.process.stdin.flush()
        result=self.process.stdout.readline()
        assert result, "closed local test pipe"
        return result.rstrip()

    def want(self, action, result="OK"):
        answer=self.call(action)
        assert answer==result, (action[:68],answer[:68],result[:68])

    def close(self):
        if self.process.poll() is None:
            self.process.stdin.close()
            self.process.wait(timeout=6)
        self.process.stdout.close()
        assert self.process.returncode==0


def change(wire,index,value):
    fields=wire.split()
    fields[index]=str(value)
    return " ".join(fields)


class View:
    def __init__(self,wire):
        self.wire=wire
        p=wire.split()
        assert p[0] in ("INV17","STATE17")
        self.invite=p[0]=="INV17"
        (self.connection,self.revision,self.map,self.serial,self.phase,self.battle,
         self.slot,self.starts,self.applied,n)=map(int,p[7:17])
        assert len(p)==18+6*n
        self.rows={}
        self.retired=set()
        for i in range(17,17+6*n,6):
            ident,owner,epoch,seq,goal,active=map(int,p[i:i+6])
            self.rows[ident]=(owner,epoch,seq,goal)
            if not active:
                self.retired.add(ident)
        self.raw=p[-1]


class Pair:
    def __init__(self, path, stack, build):
        self.path,self.stack=path,stack
        self.build=build
        self.driver=hashlib.sha256(path.read_bytes()).hexdigest()
        self.host=self.start("host")
        self.guest=self.start("guest")
        self.totals=collections.Counter()
        assert self.host.process.pid!=self.guest.process.pid

    def start(self,mode):
        p=Pipe(self.path,mode)
        self.stack.callback(p.close)
        return p

    def open(self,endpoint,raw,floor=1):
        measured=hashlib.sha256(self.path.read_bytes()).hexdigest()
        assert measured==self.driver
        endpoint.want(f"OPEN 471 101 202 {self.build} tyranids_race {floor} {raw}")

    def view(self):
        return View(self.host.call("SHOW"))

    def sync(self):
        wire=self.view().wire
        self.guest.want("PEER 101 "+wire)
        assert self.guest.call("SHOW")==wire
        self.totals["equal"]+=1
        return View(wire)

    def deliver(self,endpoint,origin,wire,*,discard=False,delay=0):
        if discard:
            self.totals["lost"]+=1
            return None
        if delay:
            time.sleep(delay/100000)
            self.totals["delayed"]+=1
        return endpoint.call(f"PEER {origin} "+wire)

    def rejected(self,wire,origin=202):
        before=self.view().wire
        self.host.want(f"PEER {origin} "+wire,"NO")
        assert self.view().wire==before
        self.totals["rejected"]+=1

    def join(self):
        invite=self.view()
        assert invite.invite
        a=self.guest.call("PEER 101 "+invite.wire)
        assert a.startswith("ACK17 ")
        # Drop the first acknowledgement and retry the exact invitation.
        assert self.deliver(self.host,202,a,discard=True) is None
        assert self.view().invite
        assert self.guest.call("PEER 101 "+invite.wire)==a
        self.guest.want("ORDER 12 99","NO")
        for idx,value in ((1,999),(2,0),(3,0),(4,0),(5,0)):
            self.rejected(change(a,idx,value))
        self.rejected(a,303)
        self.host.want("PEER 202 "+a)
        self.rejected(a)
        self.sync()
        self.guest.want("PEER 101 "+invite.wire,"NO")
        return a

    def burst(self,rounds):
        rng=random.Random(19317)
        for turn in range(rounds):
            now=self.view()
            targets={12:100+turn,14:1200+turn,16:2600+turn}
            sends={i:self.guest.call(f"ORDER {i} {goal}") for i,goal in targets.items()}
            assert all(s.startswith("MOVE17 ") for s in sends.values())
            # Retain exactly one in-flight intent per unit.
            self.guest.want("ORDER 12 9999","NO")
            assert self.guest.call(f"ORDER 12 {targets[12]}")==sends[12]
            # One request lost, a different one copied. The others arrive out of order.
            lost=rng.choice(list(sends))
            live=[i for i in sends if i!=lost]
            queue=[(rng.randrange(6,10),live[0]),(1,live[1]),(3,live[1]),(12,lost)]
            assert self.deliver(self.host,202,sends[lost],discard=True) is None
            self.totals.update(duplicates=1,reordered=1)
            snapshots=[now.wire]
            seen=set()
            for delay,i in sorted(queue):
                wire=self.guest.call(f"ORDER {i} {targets[i]}") if i==lost else sends[i]
                assert wire==sends[i]
                answer=self.deliver(self.host,202,wire,delay=delay)
                assert answer==("NO" if i in seen else "OK")
                seen.add(i)
                snapshots.append(self.view().wire)
            # First transmission of latest snapshot dropped. Deliver its retry
            # ahead of two stale checkpoints, then deliver a duplicate.
            assert self.deliver(self.guest,101,snapshots[-1],discard=True) is None
            self.totals.update(duplicates=1,reordered=1)
            self.guest.want("PEER 101 "+snapshots[1])
            self.guest.want("PEER 101 "+snapshots[-1])
            self.guest.want("PEER 101 "+snapshots[-2],"NO")
            self.guest.want("PEER 101 "+snapshots[0],"NO")
            current=self.sync()
            assert current.applied==now.applied+len(sends)
            for i,goal in targets.items():
                assert current.rows[i]==(1,now.rows[i][1],now.rows[i][2]+1,goal)


def scenario(path, rounds, content=None, incompatible=()):
    seed=strategy(34)
    nextmap=strategy(35,400)
    city,wastes=battle(34),battle(35)
    build=content or hashlib.sha256(path.read_bytes()).hexdigest()
    with contextlib.ExitStack() as stack:
        pair=Pair(path,stack,build)
        h,g=pair.host,pair.guest
        h.want(f"OPEN 471 101 202 {build} ork_race 1 {seed}","NO")
        h.want(f"OPEN 471 101 101 {build} tyranids_race 1 {seed}","NO")
        pair.open(h,seed)
        invite=pair.view()
        for old in incompatible:
            assert old!=build
            # A different installation opens its own endpoint using its own
            # measured key. Neither the host invitation nor the map is altered.
            wrong=pair.start("guest")
            wrong.want(f"OPEN 471 101 202 {old} tyranids_race 1 {seed}")
            wrong.want("PEER 101 "+invite.wire,"NO")
            assert wrong.call("SHOW")=="UNBOUND"
            assert pair.view().wire==invite.wire
        if incompatible:
            print("BUILD PASS - incompatible campaign labels rejected:",len(incompatible))
        pair.open(g,strategy(34,499))
        g.want("PEER 101 "+invite.wire,"NO")
        g.want("EXPECT "+seed)
        h.want(f"START 101 {invite.serial} {city}","NO")
        for idx,value in ((1,472),(2,111),(3,303),(4,0),(5,"ork_race"),(6,"0"*64),
                          (9,0),(-1,nextmap),(-1,city)):
            g.want("PEER 101 "+change(invite.wire,idx,value),"NO")
        g.want("PEER 303 "+invite.wire,"NO")
        assert g.call("SHOW")=="UNBOUND"
        first_ack=pair.join()
        strategic=pair.view()
        assert strategic.phase==3 and strategic.starts==0
        h.want(f"START 202 {strategic.serial} {city}","NO")
        h.want(f"START 101 {strategic.serial} {wastes}","NO")
        h.want(f"START 101 {strategic.serial} {city}")
        h.want(f"START 101 {strategic.serial} {city}","NO")
        s=pair.sync()
        assert s.phase==4 and s.starts==1 and s.slot==5 and s.raw==seed
        assert {k:v[0] for k,v in s.rows.items()}=={11:0,12:1,13:0,14:1}
        h.want(f"PRODUCED {s.serial} 16 7 1","NO")
        h.want(f"PRODUCED {s.serial} 16 5 1")
        h.want(f"PRODUCED {s.serial} 16 5 0","NO")
        s=pair.sync()
        assert s.rows[16][0]==1
        g.want("ORDER 90 55","NO")
        g.want("ORDER 11 55","NO")
        # Host-side authorization is tested separately from the guest view.
        first=g.call("ORDER 12 1")
        for index,value in ((1,333),(2,0),(3,1),(4,0),(5,0),(6,11),(6,90),(7,7),
                            (8,0),(9,2),(9,0),(10,0),(10,70000)):
            pair.rejected(change(first,index,value))
        pair.rejected(first,303)
        pair.rejected(first+" 1")
        h.want("PEER 202 "+first)
        pair.rejected(first)
        host_action=change(change(change(first,5,0),6,11),10,42)
        pair.rejected(host_action)
        h.want("PEER 101 "+host_action)
        assert pair.sync().rows[11][3]==42
        pair.burst(rounds)
        unconfirmed=g.call("ORDER 16 111")
        h.want("PEER 202 "+unconfirmed)
        assert pair.deliver(g,101,pair.view().wire,discard=True) is None
        assert g.call("SHOW")!=pair.view().wire
        old=g.call("ORDER 12 999")
        before=pair.view()
        h.want(f"LOST 303 {before.connection}","NO")
        h.want(f"LOST 202 {before.connection}")
        pair.rejected(old)
        h.want(f"END 101 {pair.view().serial}","NO")
        # Stop the old guest entirely. The host process and its battle stay alive.
        g.close()
        g=pair.guest=pair.start("guest")
        pair.open(g,seed,pair.view().connection)
        g.want("PEER 101 "+before.wire,"NO")
        g.want("PEER 101 "+invite.wire,"NO")
        pair.rejected(first_ack)
        pair.join()
        rejoined=pair.view()
        pair.rejected(unconfirmed)
        assert rejoined.rows[16][3]==111
        assert rejoined.starts==before.starts==1 and rejoined.revision==before.revision
        assert rejoined.battle==before.battle and rejoined.rows==before.rows
        assert rejoined.connection>before.connection and rejoined.applied==before.applied
        h.want(f"LOST 202 {before.connection}","NO")
        h.want(f"START 101 {rejoined.serial} {city}","NO")
        pair.rejected(old)
        order=g.call("ORDER 12 888")
        assert order.split()[9]==old.split()[9] and order.split()[2]!=old.split()[2]
        h.want("PEER 202 "+order)
        now=pair.sync()
        assert now.rows[12][3]==888 and now.applied==before.applied+1
        # A dead squad remains a tombstone until the map changes.
        delayed=g.call("ORDER 14 71")
        h.want(f"RETIRED {now.serial} 14 7","NO")
        h.want(f"RETIRED {now.serial} 14 5")
        pair.rejected(delayed)
        now=pair.sync()
        assert now.retired=={14}
        g.want("ORDER 14 71","NO")
        h.want(f"PRODUCED {now.serial} 14 5 0","NO")
        h.want(f"END 202 {now.serial}","NO")
        h.want(f"END 101 {before.serial}","NO")
        h.want(f"END 101 {now.serial}")
        waiting=pair.sync()
        h.want(f"MAP 202 {waiting.serial} {nextmap}","NO")
        h.want(f"MAP 101 {waiting.serial} {strategy(34,renamed=True)}","NO")
        h.want(f"MAP 101 {waiting.serial} {nextmap}")
        g.want("PEER 101 "+pair.view().wire,"NO")
        g.want("EXPECT "+nextmap)
        pair.join()
        s=pair.view()
        assert s.raw==nextmap and not s.rows and s.starts==1
        h.want(f"START 101 {s.serial} {wastes}")
        second=pair.sync()
        assert second.starts==2 and second.battle!=before.battle and second.revision>before.revision
        pair.rejected(order)
        pair.rejected(change(order,2,second.connection))
        assert not second.retired
        h.want("PEER 202 "+g.call("ORDER 12 77"))
        end=pair.sync()
        assert end.rows[12][2:]==(1,77) and end.applied==5+3*rounds
        h.want(f"END 101 {end.serial}")
        awaiting=pair.sync()
        h.want(f"MAP 101 {awaiting.serial} {seed}","NO")
        assert pair.view().wire==awaiting.wire
        print("PASS local IPC: 2 simultaneous C++ peers, guest process restarted, 2 battle starts,"
              f" {end.applied} accepted actions, {pair.totals['equal']} identical full snapshots")
        print("Lab fault counts:",dict(pair.totals))


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    if len(sys.argv)==3:
        scenario(Path(sys.argv[1]).resolve(),int(sys.argv[2]))
    elif len(sys.argv)==7:
        from campaign_build18 import fixed, with_campaign, differences, label
        game,mods,stage,previous=map(Path,sys.argv[3:])
        shared=fixed(game,mods)
        current=with_campaign(shared,stage)
        older=with_campaign(shared,previous)
        assert differences(current,older)==["KauravaNative"]
        # The second endpoint performs a separate measurement, including
        # game and dependencies. No absolute path contributes to equality.
        guest=with_campaign(fixed(game,mods),stage)
        assert not differences(current,guest) and label(current)==label(guest)
        mismatches=[label(older)]
        for component in sorted(current):
            divergent={**guest,component:"0"*64}
            assert differences(current,divergent)==[component]
            mismatches.append(label(divergent))
        print("CONTENT PASS - separate reads match:",", ".join(sorted(current)),flush=True)
        scenario(Path(sys.argv[1]).resolve(),int(sys.argv[2]),label(current),mismatches)
    else:
        raise SystemExit("test-host17.py peer.exe rounds [game mods stage previous]")
