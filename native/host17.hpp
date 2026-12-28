#pragma once
#include "campaign.hpp"
#include <charconv>
#include <sstream>
#include <limits>

// Development-only, deterministic two-party model. No transport or platform
// calls. The adapter supplies the origin, never an identity from a packet.
// The build label and checkpoint fingerprints compare data, not identities.
namespace vc::lab17 {
using Str=std::string;
using Peer=uint64_t;
constexpr uint32_t StopGoal=2*255*255+1;
constexpr uint32_t LastCaptureGoal=StopGoal+255*255;
constexpr uint32_t MaxGoal=LastCaptureGoal+255*255;
struct Link {
    Peer session,host,guest;
    Str build,faction;
    // Chosen locally by the protocol adapter. Never negotiated in a packet.
    bool tactical=false;
    uint32_t goalLimit() const { return tactical?MaxGoal:65535u; }
    void validate() const {
        expect(faction=="tyranids_race","one Tyranid faction required");
        expect(session && host && guest && host!=guest,"invalid audience");
        expect(build.size()==64 && build.find_first_not_of("0123456789abcdef")==Str::npos,"bad build label");
    }
};
struct Order {
    uint64_t session,connection,revision,map;
    uint32_t role,squad,slot,epoch;
    uint64_t sequence;
    uint32_t goal; // Bounded tactical order. Decoded only by the session adapter.
};
struct Receipt {
    uint64_t session,connection,serial,fingerprint;
    uint32_t role;
};
struct Row {
    uint32_t id,owner,epoch;
    uint64_t sequence=0;
    uint32_t goal=0;
    bool active=true;
};
inline Checkpoint mapOnly(Bytes bytes) {
    auto cp=inspect(bytes,Campaign::KauravaV);
    expect(cp.place==Place::Strategy && cp.territories==36 && cp.factions==11
           && cp.sites.size()==36,"Kaurava V strategy checkpoint required");
    return cp;
}
inline Str hex(Bytes b) {
    static constexpr char digits[]="0123456789abcdef";
    Str out;
    out.reserve(2*b.size());
    for(unsigned char c:b) { out+=digits[c>>4]; out+=digits[c&15]; }
    return out;
}
inline Str bytes(Bytes b) {
    expect(b.size()%2==0 && b.size()<=2*1024*1024,"invalid lab packet length");
    auto digit=[](char c) {
        if(c>='0' && c<='9') return c-'0';
        if(c>='a' && c<='f') return c-'a'+10;
        throw std::invalid_argument("invalid lab byte");
    };
    Str out;
    out.reserve(b.size()/2);
    for(size_t i=0;i<b.size();i+=2)
        out+=static_cast<char>(16*digit(b[i])+digit(b[i+1]));
    return out;
}
struct Fields {
    std::istringstream in;
    explicit Fields(const Str& line): in(line) {
        expect(line.size()<=3*1024*1024,"oversized lab line");
    }
    Str word() { Str s; expect(bool(in>>s),"missing field"); return s; }
    void token(const Str& key) { expect(word()==key,"wrong field"); }
    uint64_t wide() {
        auto s=word();
        uint64_t v=0;
        auto r=std::from_chars(s.data(),s.data()+s.size(),v);
        expect(r.ec==std::errc{} && r.ptr==s.data()+s.size() && std::to_string(v)==s,"bad number");
        return v;
    }
    uint32_t number() {
        auto n=wide();
        expect(n<=UINT32_MAX,"number out of range");
        return uint32_t(n);
    }
    void end() { Str extra; expect(!(in>>extra),"extra data"); }
};
inline Str encode(const Order& a) {
    std::ostringstream s;
    s<<"MOVE17 "<<a.session<<' '<<a.connection<<' '<<a.revision<<' '<<a.map<<' '
     <<a.role<<' '<<a.squad<<' '<<a.slot<<' '<<a.epoch<<' '<<a.sequence<<' '<<a.goal;
    return s.str();
}
inline Order readOrder(Fields& f) {
    Order a{f.wide(),f.wide(),f.wide(),f.wide(),f.number(),f.number(),f.number(),f.number(),f.wide(),f.number()};
    f.end(); return a;
}
inline Str encode(const Receipt& a) {
    std::ostringstream s;
    s<<"ACK17 "<<a.session<<' '<<a.connection<<' '<<a.serial<<' '<<a.fingerprint<<' '<<a.role;
    return s.str();
}
inline Receipt readReceipt(Fields& f) {
    Receipt r{f.wide(),f.wide(),f.wide(),f.wide(),f.number()};
    f.end(); return r;
}

// The full map and orders are carried on each snapshot in this small lab.
// A guest can synchronise from a cold process without replaying prior orders.
struct Snapshot {
    uint64_t connection=1, revision=1, fingerprint=0, serial=1;
    Phase phase=Phase::Waiting;
    uint64_t fight=0;
    uint32_t slot=UINT32_MAX;
    uint64_t starts=0,applied=0;
    Str raw;
    std::map<uint32_t,Row> rows;
    Str line(const Link& link,bool invite,bool includeMap=true) const {
        std::ostringstream s;
        s<<(invite?"INV17":"STATE17")<<' '<<link.session<<' '<<link.host<<' '<<link.guest
         <<" 1 "<<link.faction<<' '<<link.build<<' '<<connection<<' '<<revision<<' '<<fingerprint
         <<' '<<serial<<' '<<unsigned(phase)<<' '<<fight<<' '<<slot<<' '<<starts<<' '<<applied<<' '<<rows.size();
        for(const auto& item:rows) {
            const auto& r=item.second;
            s<<' '<<r.id<<' '<<r.owner<<' '<<r.epoch<<' '<<r.sequence<<' '<<r.goal<<' '<<unsigned(r.active);
        }
        if(includeMap) s<<' '<<hex(raw);
        return s.str();
    }
    static Snapshot parse(const Str& line,const Link& link,bool invite) {
        Fields f(line);
        f.token(invite?"INV17":"STATE17");
        expect(f.wide()==link.session && f.wide()==link.host && f.wide()==link.guest,"wrong invitation");
        f.token("1"); f.token(link.faction); f.token(link.build);
        Snapshot s;
        s.connection=f.wide(); s.revision=f.wide(); s.fingerprint=f.wide(); s.serial=f.wide();
        expect(s.connection && s.revision && s.serial,"missing version");
        auto p=f.number();
        expect(p==unsigned(Phase::Map) || p==unsigned(Phase::Fight) || p==unsigned(Phase::AwaitingGame)
               || (invite && p==unsigned(Phase::Waiting)),"unsupported campaign phase");
        s.phase=Phase(p);
        s.fight=f.wide(); s.slot=f.number(); s.starts=f.wide(); s.applied=f.wide();
        auto n=f.number();
        expect(n<=4096,"lab roster too large");
        const bool combat=s.phase==Phase::Fight || s.phase==Phase::AwaitingGame;
        expect(combat ? s.fight!=0 && s.slot!=UINT32_MAX : !s.fight && s.slot==UINT32_MAX && !n,"bad roster");
        for(uint32_t i=0;i<n;++i) {
            Row r{f.number(),f.number(),f.number(),f.wide(),f.number()};
            auto live=f.number();
            r.active=live==1;
            expect(live<=1 && r.owner<2 && r.epoch && r.goal<=link.goalLimit() && (r.goal!=0)==(r.sequence!=0)
                   && s.rows.emplace(r.id,r).second,"invalid assignment");
        }
        s.raw=bytes(f.word()); f.end();
        expect(mapOnly(s.raw).digest==s.fingerprint,"different map contents");
        expect(s.line(link,invite)==line,"noncanonical state");
        return s;
    }
};

class Host {
    Link link;
    Checkpoint map;
    CampaignHost machine;
    Snapshot s;
    bool connected=false;
    void touch() {
        ++s.serial;
        s.phase=machine.phase();
        s.revision=machine.ticket().revision;
        s.fingerprint=machine.ticket().checkpoint;
    }
    void grant(const coop::OwnMsg& g) {
        expect(g.kind==coop::OwnMsg::Grant && g.owner<2 &&
               s.rows.emplace(g.netId,Row{g.netId,g.owner,g.epoch}).second,"duplicate deployment");
    }
public:
    Host(const Link& l,Str data):link(l),map(mapOnly(data)),
        machine(Mode::Host,Campaign::KauravaV,l.session,&map) {
        link.validate();
        s.fingerprint=map.digest;
        s.raw=std::move(data);
    }
    const Snapshot& view() const { return s; }
    bool paired() const { return connected; }
    Str state() const { return s.line(link,!connected); }
    bool confirm(Peer from,const Receipt& r) {
        if(connected || from!=link.guest || r.role!=1 || r.session!=link.session ||
           r.connection!=s.connection || r.serial!=s.serial || r.fingerprint!=digest(state())) return false;
        // A live battle or existing map is reattached, never initialised twice.
        if(machine.phase()==Phase::Waiting && !machine.ready(machine.ticket())) return false;
        connected=true;
        touch(); return true;
    }
    bool disconnect(Peer from,uint64_t connection) {
        if(connection!=s.connection || !connected || from!=link.guest) return false;
        connected=false;
        ++s.connection; touch();
        return true;
    }
    bool prepare(Peer from,uint64_t serial,Str bytes) {
        if(!connected || from!=link.host || serial!=s.serial || machine.phase()!=Phase::Map ||
           s.fight || !s.rows.empty() || s.slot!=UINT32_MAX || map.sites.at(31).owner!=10) return false;
        auto cp=mapOnly(bytes);
        if(!machine.prepare(machine.ticket(),cp,0)) return false;
        s.raw=std::move(bytes); map=std::move(cp);
        connected=false;
        ++s.connection;
        touch();
        return true;
    }
    bool start(Peer from,uint64_t serial,Bytes battle,uint32_t army,const std::vector<Unit>& units) {
        if(serial!=s.serial || !connected || from!=link.host || machine.phase()!=Phase::Map || army==UINT32_MAX ||
           units.size()>4096 || (units.empty() && !link.tactical)) return false;
        if(map.sites.at(31).owner!=10) return false;
        auto cp=inspect(battle,Campaign::KauravaV);
        if(!matchesKauravaBattle(map,cp) || !cp.digest) return false;
        std::set<uint32_t> seen;
        size_t eligible=0;
        for(auto u:units) {
            if(!seen.insert(u.id).second) return false;
            if(u.ownerSlot==army) ++eligible;
        }
        if((!eligible && !units.empty()) || !machine.start(0,machine.ticket(),0)) return false;
        for(auto g:machine.deploy(army,units,link.tactical)) grant(g);
        s.fight=cp.digest; s.slot=army; ++s.starts;
        touch(); return true;
    }
    // Called by the host simulation only. The guest cannot publish a roster.
    bool produced(uint64_t serial,Unit u,uint32_t requester) {
        if(serial!=s.serial || !connected || machine.phase()!=Phase::Fight || requester>1 || u.ownerSlot!=s.slot ||
           s.rows.size()>=4096 || s.rows.count(u.id)) return false;
        grant(machine.produced(u,uint8_t(requester)));
        touch(); return true;
    }
    // Retire IDs for this battle. A surviving stale packet cannot address a
    // newly raised unit with the same simulation number until the next fight.
    bool retired(uint64_t serial,Unit u) {
        auto row=s.rows.find(u.id);
        if(serial!=s.serial || !connected || machine.phase()!=Phase::Fight || u.ownerSlot!=s.slot ||
           row==s.rows.end() || !row->second.active) return false;
        row->second.active=false; touch(); return true;
    }
    bool apply(Peer from,const Order& o,const std::function<bool()>& submit={}) {
        if(!connected || o.session!=link.session || o.connection!=s.connection ||
           o.revision!=s.revision || o.map!=s.fingerprint ||
           o.role>1 || (o.role?link.guest:link.host)!=from || !o.goal || o.goal>link.goalLimit()) return false;
        auto rowIt=s.rows.find(o.squad);
        if(rowIt==s.rows.end() || !rowIt->second.active) return false;
        if(!machine.command(machine.ticket(),uint8_t(o.role),{o.squad,o.slot},o.epoch,o.sequence,submit)) return false;
        auto& row=s.rows.at(o.squad);
        row.goal=o.goal; row.sequence=o.sequence;
        ++s.applied; touch(); return true;
    }
    bool end(Peer from,uint64_t serial) {
        if(serial!=s.serial || !connected || from!=link.host || !machine.endBattle(machine.ticket(),0)) return false;
        touch(); return true;
    }
    bool resume(Peer from,uint64_t serial,Str bytes) {
        if(serial!=s.serial || !connected || from!=link.host || machine.phase()!=Phase::AwaitingGame) return false;
        auto cp=mapOnly(bytes);
        if(!machine.resume(machine.ticket(),cp,0)) return false;
        s.raw=std::move(bytes); map=std::move(cp);
        s.fight=0; s.slot=UINT32_MAX; s.rows.clear();
        connected=false; ++s.connection;
        touch(); return true;
    }
};

class Guest {
    Link link;
    uint64_t expected,floor;
    bool bound=false,live=false;
    Snapshot s;
    coop::OwnershipView rights{1};
    std::map<uint32_t,Order> pending;
    void validate(const Snapshot& next,bool invite) const {
        expect(next.connection>=floor,"older than this local pairing");
        if(invite) expect(expected==next.fingerprint,"local map not confirmed");
        if(!bound) { expect(invite,"invitation required"); return; }
        expect(next.serial>s.serial && next.revision>=s.revision && next.starts>=s.starts
               && next.applied>=s.applied,"stale snapshot");
        if(invite) expect(next.connection>s.connection,"old invitation");
        else expect(next.connection==s.connection,"wrong connection");
        if(next.revision==s.revision) {
            expect(s.fingerprint==next.fingerprint && s.fight==next.fight && s.slot==next.slot,
                   "mismatched map or battle");
            for(const auto& item:s.rows) {
                auto p=next.rows.find(item.first);
                const Row& old=item.second;
                expect(p!=next.rows.end() && p->second.owner==old.owner && p->second.epoch==old.epoch
                       && p->second.sequence>=old.sequence && (old.active || !p->second.active),"changed roster or order regression");
                if(p->second.sequence==old.sequence) expect(p->second.goal==old.goal,"different last order");
            }
        } else if(!invite) {
            expect(s.fingerprint==next.fingerprint && next.revision==s.revision+1 &&
                   (next.phase==Phase::Fight || next.phase==Phase::AwaitingGame),"new map requires invitation");
        }
    }
public:
    Guest(const Link& l,Bytes bytes,uint64_t minimum):
        link(l),expected(mapOnly(bytes).digest),floor(minimum) {
        link.validate(); expect(floor>0,"missing connection generation");
    }
    void expectMap(Bytes bytes) { expected=mapOnly(bytes).digest; }
    const Snapshot& view() const { return s; }
    bool paired() const { return live; }
    Str state() const { return bound?s.line(link,!live):"UNBOUND"; }
    Str receive(Peer from,const Str& wire) {
        expect(from==link.host,"not from host");
        const bool invite=wire.rfind("INV17 ",0)==0;
        auto next=Snapshot::parse(wire,link,invite);
        if(!bound || wire!=state()) {
            validate(next,invite);
            coop::OwnershipView fresh(1);
            for(const auto& item:next.rows) {
                const auto& r=item.second;
                if(!r.active) continue;
                coop::OwnMsg grant;
                grant.netId=r.id; grant.owner=uint8_t(r.owner); grant.epoch=r.epoch;
                expect(fresh.apply(grant)==coop::ApplyResult::Applied,"inconsistent assignment");
            }
            if(invite || next.revision!=s.revision) pending.clear();
            else for(auto p=pending.begin();p!=pending.end();) {
                auto found=next.rows.find(p->first);
                if(found==next.rows.end() || !found->second.active || found->second.sequence>=p->second.sequence)
                    p=pending.erase(p);
                else ++p;
            }
            rights=std::move(fresh);
            s=std::move(next); bound=true; live=!invite;
        }
        // Repeat the same acknowledgement if its first copy was lost.
        if(invite) return encode(Receipt{link.session,s.connection,s.serial,digest(wire),1});
        return "OK";
    }
    bool waiting(uint32_t id) const { return pending.count(id)!=0; }
    bool decline(const Order& order) {
        auto it=pending.find(order.squad);
        if(it==pending.end() || encode(it->second)!=encode(order)) return false;
        pending.erase(it);
        return true;
    }
    Str issue(uint32_t id,uint32_t goal) {
        uint32_t epoch=0;
        expect(live && s.phase==Phase::Fight && goal && goal<=link.goalLimit() &&
               rights.mayPublish(id,epoch),"control unavailable");
        auto seq=s.rows.at(id).sequence;
        expect(seq<UINT64_MAX,"counter exhausted");
        auto result=pending.emplace(id,Order{link.session,s.connection,s.revision,s.fingerprint,
            1,id,s.slot,epoch,seq+1,goal});
        expect(result.first->second.goal==goal,"previous order unacknowledged");
        return encode(result.first->second);
    }
};
} // namespace vc::lab17
