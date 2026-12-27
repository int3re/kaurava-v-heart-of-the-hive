#pragma once
#include "host17.hpp"
#include <memory>
#include <optional>

// The caller owns the engine and transport. One session on the game's thread.
// Transport callbacks supply authenticated account IDs, never a packet field.
namespace vc::session19 {
using namespace lab17;
constexpr size_t MaxPacket = 448 * 1024;
constexpr size_t MaxMap = 64 * 1024;
constexpr int Channel = 0x4b3519;

inline void word(Str& dst, size_t n) {
    expect(n<=UINT32_MAX,"section length");
    for(int k=0;k<4;++k) dst.push_back(char((n>>(8*k)) & 255));
}
inline Str chunk(Bytes tag, uint32_t version, Bytes body) {
    Str dst(tag);
    word(dst,version); word(dst,body.size()); word(dst,0); // No chunk labels.
    return dst.append(body);
}

// Only the ten observed strategy sections are portable. Strip outer save
// metadata, names and unrecognised siblings; never send a tactical save.
inline Str strategy(Bytes input) {
    expect(input.size()<=1024*1024,"oversized local save");
    auto original=mapOnly(input);
    Reader file{input};
    Str header(file.take(24));
    auto root=file.next();
    Reader folder{root.data};
    auto campaign=folder.find("FOLDMMCS");
    Reader children{campaign.data};
    static const std::set<Bytes> allowed={
        "DATAMMCD","DATAMMGR","DATAMMHG","DATAMMPE","DATAMMPL",
        "DATAMMPR","DATAMMRA","DATAMMSP","DATAMMTR","DATAMMWG"
    };
    Str data;
    while(!children.tail.empty()) {
        auto part=children.next();
        expect(allowed.count(part.tag)==1,"unknown strategy section");
        data+=chunk(part.tag,part.version,part.data);
    }
    auto clean=header+chunk(root.tag,root.version,chunk(campaign.tag,campaign.version,data));
    expect(clean.size()<=MaxMap && mapOnly(clean).digest==original.digest,"nonportable strategy");
    return clean;
}

// Bind a request to one host and one guest. This text is a routing hint,
// not an access token and never an executable command.
inline Str invite(const Link& l) {
    l.validate();
    return "+k5join20 "+std::to_string(l.session)+" "+std::to_string(l.host)+" "+
           std::to_string(l.guest)+" "+l.build;
}
inline Link accepted(Peer authenticatedHost, Peer self, const Str& localBuild, const Str& text) {
    expect(text.size()<256,"invite too long");
    Fields f(text);
    f.token("+k5join20");
    Link l{f.wide(),f.wide(),f.wide(),f.word(),"tyranids_race"};
    f.end();
    expect(l.host==authenticatedHost && l.guest==self && l.build==localBuild &&
           invite(l)==text,"wrong friend, session or build");
    return l;
}

inline Link tacticalLink(Link link) { link.tactical=true; return link; }
enum class Action : uint32_t { Move, AttackMove, Stop };
struct Move { uint32_t squad,x,z; uint64_t sequence; Action action; };
using Submit = std::function<bool(const Move&)>;
inline uint32_t goal(uint32_t x,uint32_t z,Action action=Action::Move) {
    if(action==Action::Stop) {
        expect(!x && !z,"stop has no destination");
        return MaxGoal;
    }
    expect((action==Action::Move || action==Action::AttackMove) && x<255 && z<255,"bad action or target");
    return 1+x+255*z+uint32_t(action)*255*255;
}

// Only eligible allied squads can appear. A sample is independent of order
// acceptance and never increments the campaign or command counters.
struct Reading {
    uint32_t id,kind,x,z,hp,maximum;
};
using Army=std::vector<Reading>;
inline void validateReading(const Snapshot& s,const Reading& r,uint32_t previous) {
    auto it=s.rows.find(r.id);
    expect(r.id>previous && it!=s.rows.end() && it->second.active &&
           r.kind>=1 && r.kind<=9 && r.x<255 && r.z<255 &&
           r.hp>0 && r.hp<=r.maximum && r.maximum<=100000000,"bad squad observation");
}
inline Str armyFrame(const Snapshot& s,Peer session,uint64_t sample,const Army& units) {
    expect(s.phase==Phase::Fight && units.size()<=s.rows.size() && sample,"no active army");
    std::ostringstream result;
    result<<"ARMY20 "<<session<<' '<<s.connection<<' '<<s.revision<<' '<<s.fight<<' '<<sample<<' '<<units.size();
    uint32_t previous=0;
    for(const auto& r:units) {
        validateReading(s,r,previous);
        previous=r.id;
        result<<' '<<r.id<<' '<<r.kind<<' '<<r.x<<' '<<r.z<<' '<<r.hp<<' '<<r.maximum;
    }
    return result.str();
}

class Leader {
    Link link;
    Host sim;
    uint64_t sample=0;
    // Attempts differ from accepted sequence numbers. A late copy of a refused
    // order must never start moving the unit when it becomes available again.
    std::map<uint32_t,uint64_t> denied;
    bool dispatch(const Order& o,Peer sender,const Submit& submit) {
        if(!submit || !o.goal || o.goal>MaxGoal) return false;
        const auto n=o.goal-1;
        Move move{o.squad,n%255,n/255%255,o.sequence,Action(n/(255*255))};
        return sim.apply(sender,o,[&]{ return submit(move); });
    }
public:
    Leader(const Link& l,Bytes map):link(tacticalLink(l)),sim(link,strategy(map)) {}
    const Snapshot& view() const { return sim.view(); }
    const Link& parties() const { return link; }
    bool ready() const { return sim.paired(); }
    Str observe(const Army& units) {
        expect(ready() && sample<UINT64_MAX,"no current battle");
        auto packet=armyFrame(view(),link.session,sample+1,units);
        expect(packet.size()<=MaxPacket,"army frame too large");
        ++sample;
        return packet;
    }
    // Send full campaign data only for initial pairing, a new map or a rejoin.
    Str publish() const {
        auto packet=ready()?sim.view().line(link,false,false):sim.state();
        expect(packet.size()<=MaxPacket,"too much state for transport");
        return packet;
    }
    // All non-local traffic is restricted to these three guest messages.
    // A missing receiver cannot acknowledge a battle order.
    Str receive(Peer sender,const Str& wire,const Submit& submit) {
        expect(sender==link.guest && wire.size()<=320,"unexpected guest");
        if(wire=="JOIN20 "+invite(link)) return publish();
        Fields f(wire);
        auto type=f.word();
        if(type=="ACK17") {
            auto ack=readReceipt(f);
            expect(encode(ack)==wire && ack.session==link.session &&
                   ack.connection==view().connection && ack.role==1,"wrong confirmation");
            if(!ready()) expect(sim.confirm(sender,ack),"confirmation rejected");
        } else {
            expect(type=="TRY20" && ready(),"unexpected command");
            auto attempt=f.wide();
            f.token("MOVE17");
            auto o=readOrder(f);
            expect(o.role==1 && o.session==link.session && o.connection==view().connection &&
                   attempt && "TRY20 "+std::to_string(attempt)+" "+encode(o)==wire,"bad order");
            auto last=denied.find(o.squad);
            if(last!=denied.end() && attempt<=last->second) return "NO20 "+wire;
            bool refused=false;
            dispatch(o,sender,[&](const Move& m){
                refused=!submit || !submit(m);
                return !refused;
            });
            if(refused) {
                denied[o.squad]=attempt;
                return "NO20 "+wire;
            }
            // Duplicate or stale order: return current state without executing it.
        }
        return publish();
    }
    bool localMove(uint32_t id,uint32_t x,uint32_t z,const Submit& submit,Action action=Action::Move) {
        auto item=view().rows.find(id);
        if(item==view().rows.end()) return {};
        const auto& row=item->second;
        return dispatch(Order{link.session,view().connection,view().revision,view().fingerprint,
            0,id,view().slot,row.epoch,row.sequence+1,goal(x,z,action)},link.host,submit);
    }
    // The serial is captured when the local game begins a map operation.
    // Network traffic must never invoke this path. Publish only after success.
    bool prepare(uint64_t expectedSerial,Bytes map) {
        if(!ready() || expectedSerial!=view().serial || view().phase!=Phase::Map) return false;
        try { return sim.prepare(link.host,expectedSerial,strategy(map)); }
        catch(const std::invalid_argument&) { return false; }
    }
    bool begin(Bytes battle,uint32_t slot,const std::vector<Unit>& roster) {
        if(!sim.start(link.host,view().serial,battle,slot,roster)) return false;
        denied.clear();
        return true;
    }
    bool spawn(Unit unit,uint32_t role) { return sim.produced(view().serial,unit,role); }
    bool retire(Unit unit) { return sim.retired(view().serial,unit); }
    bool finish() { return sim.end(link.host,view().serial); }
    bool advance(Bytes map) { return sim.resume(link.host,view().serial,strategy(map)); }
    bool lost(Peer who,uint64_t generation) {
        if(!sim.disconnect(who,generation)) return false;
        denied.clear();
        return true;
    }
};

class Partner {
    Link link;
    std::unique_ptr<Guest> sim;
    uint64_t floor=1,attempt=0;
    std::map<uint32_t,Str> pending;
    std::optional<uint32_t> refused;
    Army units;
    uint64_t sample=0;
    void resetCommands() { pending.clear(); refused.reset(); units.clear(); sample=0; }
    void updateArmy(const Str& wire) {
        const auto& s=view();
        Fields f(wire);
        f.token("ARMY20");
        expect(s.phase==Phase::Fight && f.wide()==link.session && f.wide()==s.connection &&
               f.wide()==s.revision && f.wide()==s.fight,"old army frame");
        auto index=f.wide();
        auto count=f.number();
        expect(index>sample && count<=s.rows.size(),"stale or oversized army");
        Army next;
        for(uint32_t i=0;i<count;++i) {
            Reading r{f.number(),f.number(),f.number(),f.number(),f.number(),f.number()};
            validateReading(s,r,next.empty()?0:next.back().id);
            next.push_back(r);
        }
        f.end();
        units=std::move(next);
        sample=index;
    }
public:
    explicit Partner(const Link& l):link(tacticalLink(l)) { link.validate(); }
    const Link& parties() const { return link; }
    bool ready() const { return sim && sim->paired(); }
    const Snapshot& view() const { expect(bool(sim),"no map"); return sim->view(); }
    const Army& army() const { return units; }
    uint64_t sampleNumber() const { return sample; }
    std::optional<uint32_t> takeRefusal() {
        auto result=refused; refused.reset(); return result;
    }
    Str join() const { return "JOIN20 "+invite(link); }
    // Retain the last accepted generation across a reconnect.
    void lost() {
        if(sim) floor=view().connection+(ready()?1:0);
        sim.reset(); resetCommands();
    }
    Str receive(Peer sender,const Str& wire) {
        expect(sender==link.host && wire.size()<=MaxPacket,"unexpected host");
        if(wire.rfind("INV17 ",0)==0) {
            auto next=Snapshot::parse(wire,link,true);
            expect(next.raw.size()<=MaxMap && next.raw==strategy(next.raw),"unexpected map data");
            // Do not change the live replica after a malformed or stale invitation.
            if(sim && next.connection==view().connection) {
                expect(!ready() && wire==sim->state(),"replaced live pairing");
                return sim->receive(sender,wire);
            }
            if(sim) expect(next.connection>view().connection && next.revision>=view().revision
                && next.serial>view().serial && next.starts>=view().starts && next.applied>=view().applied,
                "old campaign state");
            auto fresh=std::make_unique<Guest>(link,next.raw,floor);
            Str ack=fresh->receive(sender,wire);
            sim=std::move(fresh); resetCommands();
            return ack;
        }
        if(ready() && wire.rfind("ARMY20 ",0)==0) {
            updateArmy(wire);
            return {};
        }
        if(ready() && wire.rfind("NO20 ",0)==0) {
            expect(wire.size()<=325,"oversized refusal");
            Fields f(wire);
            f.token("NO20"); f.token("TRY20"); f.wide(); f.token("MOVE17");
            auto o=readOrder(f);
            auto it=pending.find(o.squad);
            if(it!=pending.end() && "NO20 "+it->second==wire && sim->decline(o)) {
                pending.erase(it);
                refused=o.squad;
            }
            return {};
        }
        expect(sim && wire.rfind("STATE17 ",0)==0,"missing campaign invitation");
        auto revision=view().revision;
        sim->receive(sender,wire+" "+hex(view().raw));
        if(view().revision!=revision || view().phase!=Phase::Fight) resetCommands();
        else {
            units.erase(std::remove_if(units.begin(),units.end(),[&](const Reading& unit){
                return !view().rows.at(unit.id).active;
            }),units.end());
        }
        for(auto it=pending.begin();it!=pending.end();) {
            if(!sim->waiting(it->first)) it=pending.erase(it);
            else ++it;
        }
        return {};
    }
    Str move(uint32_t id,uint32_t x,uint32_t z,Action action=Action::Move) {
        expect(ready(),"guest not ready");
        expect(attempt<UINT64_MAX,"attempts exhausted");
        auto order=sim->issue(id,goal(x,z,action));
        auto it=pending.find(id);
        if(it!=pending.end()) return it->second;
        return pending.emplace(id,"TRY20 "+std::to_string(++attempt)+" "+order).first->second;
    }
};
} // namespace vc::session19
