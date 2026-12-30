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
constexpr int Channel = 0x4b3526;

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
    return "+k5join26 "+std::to_string(l.session)+" "+std::to_string(l.host)+" "+
           std::to_string(l.guest)+" "+l.build;
}
inline Link accepted(Peer authenticatedHost, Peer self, const Str& localBuild, const Str& text) {
    expect(text.size()<256,"invite too long");
    Fields f(text);
    f.token("+k5join26");
    Link l{f.wide(),f.wide(),f.wide(),f.word(),"tyranids_race"};
    f.end();
    expect(l.host==authenticatedHost && l.guest==self && l.build==localBuild &&
           invite(l)==text,"wrong friend, session or build");
    return l;
}

inline Link tacticalLink(Link link) { link.tactical=true; return link; }
enum class Action : uint32_t { Move, AttackMove, Stop, Capture, Neutralize };
struct Move { uint32_t squad,x,z; uint64_t sequence; Action action; };
using Submit = std::function<bool(const Move&)>;
inline uint32_t goal(uint32_t x,uint32_t z,Action action=Action::Move) {
    if(action==Action::Stop) {
        expect(!x && !z,"stop has no destination");
        return StopGoal;
    }
    expect(x<255 && z<255,"bad target");
    if(action==Action::Capture) return StopGoal+1+x+255*z;
    if(action==Action::Neutralize) return LastCaptureGoal+1+x+255*z;
    expect(action==Action::Move || action==Action::AttackMove,"bad action");
    return 1+x+255*z+uint32_t(action)*255*255;
}

// Only eligible allied squads can appear. A sample is independent of order
// acceptance and never increments the campaign or command counters.
struct Reading {
    uint32_t id,kind,x,z,hp,maximum;
};
using Army=std::vector<Reading>;
struct Vitality24 {
    uint32_t hp=0,maximum=0;
    bool visible() const { return maximum!=0; }
    bool valid() const { return hp>0 && hp<=maximum && maximum<=100000000; }
    bool header() const { return valid() || (!hp && !maximum); }
};
inline void validateReading(const Snapshot& s,const Reading& r,uint32_t previous) {
    auto it=s.rows.find(r.id);
    expect(r.id>previous && it!=s.rows.end() && it->second.active &&
           r.kind>=1 && r.kind<=17 && r.x<255 && r.z<255 &&
           Vitality24{r.hp,r.maximum}.valid(),"bad squad observation");
}
// The ids represent a type, never a world handle. Points are sorted by
// increasing grid cell. Owner: 0 neutral, 1 ours, 2 allied, 3 hostile.
struct Point23 {
    uint32_t x,z,kind,owner,locked;
    uint32_t cell() const { return x+z*255; }
    bool available() const { return !locked && (!owner || owner==3); }
};
using Points23=std::vector<Point23>;
// Each observation is a visible cell, never a persistent enemy identity or
// an order target. Kind 1 marks a mobile contact, kind 2 a structure.
struct Contact35 {
    uint32_t x,z,kind;
    uint32_t cell() const { return x+255*z; }
};
using Contacts35=std::vector<Contact35>;
constexpr size_t MaxContacts35=128;
inline void validateContact35(const Contact35& item,const Contact35* previous) {
    expect(item.x<255 && item.z<255 && (item.kind==1 || item.kind==2) &&
           (!previous || previous->cell()<item.cell()),"invalid or ambiguous visible contact");
}
inline Str contactFields35(const Contacts35& contacts) {
    // Omission means an empty replacement, not a delta. Keep an observation
    // with no visible opponents byte-identical to the original ARMY26 frame.
    if(contacts.empty()) return {};
    expect(contacts.size()<=MaxContacts35,"too many visible contacts");
    std::ostringstream result;
    result<<" C35 "<<contacts.size();
    const Contact35* last=nullptr;
    for(const auto& item:contacts) {
        validateContact35(item,last);
        result<<' '<<item.x<<' '<<item.z<<' '<<item.kind;
        last=&item;
    }
    return result.str();
}
// The shared commander is observation-only. No grant, command target or position.
struct Scene24 {
    Army units;
    Points23 points;
    Vitality24 tyrant;
    bool held=false;
    Contacts35 contacts{};
};
inline bool captureKind23(uint32_t kind) {
    return (kind>=1 && kind<=5) || kind==12;
}
inline bool neutralizeKind23(uint32_t kind) { return kind==6 || kind==14; }
inline void validatePoint23(const Point23& p,const Point23* previous) {
    expect(p.x<255 && p.z<255 && p.kind>=1 && p.kind<=3 && p.owner<=3 && p.locked<=1 &&
           (!previous || previous->cell()<p.cell()),"invalid or ambiguous capture point");
}
inline Str armyFrame(const Snapshot& s,Peer session,uint64_t sample,const Army& units,const Points23& points={},
                     Vitality24 tyrant={},uint64_t gate=0,bool held=false,const Contacts35& contacts={}) {
    expect(gate<=sample && (!held || (gate && units.empty() && points.empty() &&
           contacts.empty() && !tyrant.visible())),"bad cinematics");
    expect(tyrant.header(),"bad commander observation");
    expect(s.phase==Phase::Fight && units.size()<=s.rows.size() && sample,"no active army");
    std::ostringstream result;
    result<<"ARMY26 "<<session<<' '<<s.connection<<' '<<s.revision<<' '<<s.fight<<' '<<sample
          <<' '<<gate<<' '<<unsigned(held)<<' '<<tyrant.hp<<' '<<tyrant.maximum<<' '<<units.size();
    uint32_t previous=0;
    for(const auto& r:units) {
        validateReading(s,r,previous);
        previous=r.id;
        result<<' '<<r.id<<' '<<r.kind<<' '<<r.x<<' '<<r.z<<' '<<r.hp<<' '<<r.maximum;
    }
    expect(points.size()<=256,"too many visible points");
    result<<' '<<points.size();
    const Point23* prev=nullptr;
    for(const auto& p:points) {
        validatePoint23(p,prev);
        result<<' '<<p.x<<' '<<p.z<<' '<<p.kind<<' '<<p.owner<<' '<<p.locked;
        prev=&p;
    }
    if(!contacts.empty()) result<<contactFields35(contacts);
    return result.str();
}

class Leader {
    Link link;
    Host sim;
    uint64_t sample=0,gate=0;
    bool held=false;
    // Attempts differ from accepted sequence numbers. A late copy of a refused
    // order must never start moving the unit when it becomes available again.
    std::map<uint32_t,uint64_t> denied;
    bool dispatch(const Order& o,Peer sender,const Submit& submit) {
        if(!submit || !o.goal || o.goal>MaxGoal) return false;
        const auto base=o.goal>LastCaptureGoal?LastCaptureGoal:o.goal>StopGoal?StopGoal:0u;
        const auto n=o.goal-base-1;
        const auto action=base==LastCaptureGoal?Action::Neutralize:base?Action::Capture:Action(n/(255*255));
        Move move{o.squad,n%255,n/255%255,o.sequence,action};
        return sim.apply(sender,o,[&]{ return submit(move); });
    }
public:
    Leader(const Link& l,Bytes map):link(tacticalLink(l)),sim(link,strategy(map)) {}
    const Snapshot& view() const { return sim.view(); }
    const Link& parties() const { return link; }
    bool ready() const { return sim.paired(); }
    Str observe(const Scene24& scene) {
        expect(ready() && sample<UINT64_MAX,"no current battle");
        // Tag orders with the last input transition. Even if the guest misses
        // both edges of a cutscene, an older click must stay on the old side.
        const auto nextGate=scene.held==held?gate:sample+1;
        auto packet=armyFrame(view(),link.session,sample+1,scene.units,scene.points,scene.tyrant,
                              nextGate,scene.held,scene.contacts);
        expect(packet.size()<=MaxPacket,"army frame too large");
        ++sample;
        gate=nextGate; held=scene.held;
        return packet;
    }
    // Send full campaign data only for initial pairing, a new map or a rejoin.
    Str publish() const {
        auto packet=ready()?sim.view().line(link,false,false):sim.state();
        expect(packet.size()<=MaxPacket,"too much state for transport");
        return packet;
    }
    // Only the invited peer can send join, resume, receipt or order messages.
    // A missing receiver cannot acknowledge a battle order.
    // A channel consuming consecutive orders may acknowledge their counters
    // with one publish() at the end of this tick. Refusals stay individual.
    Str receive(Peer sender,const Str& wire,const Submit& submit,bool deferState=false) {
        expect(sender==link.guest && wire.size()<=320,"unexpected guest");
        if(wire=="JOIN26 "+invite(link)) return publish();
        Fields f(wire);
        auto type=f.word();
        if(type=="RESUME26") {
            // The guest may detect the broken connection before the host.
            // Retire that generation once. A duplicate must not kick a newer one.
            const auto previous=f.wide();
            expect(previous && previous<=view().connection &&
                   "RESUME26 "+std::to_string(previous)+" "+invite(link)==wire,"bad rejoin");
            if(previous==view().connection && ready())
                expect(lost(sender,previous),"cannot retire old generation");
            return publish();
        }
        if(type=="ACK17") {
            auto ack=readReceipt(f);
            expect(encode(ack)==wire && ack.session==link.session &&
                   ack.connection==view().connection && ack.role==1,"wrong confirmation");
            if(!ready()) expect(sim.confirm(sender,ack),"confirmation rejected");
        } else {
            expect(type=="TRY26" && ready(),"unexpected command");
            auto attempt=f.wide(),issued=f.wide();
            f.token("MOVE17");
            auto o=readOrder(f);
            expect(o.role==1 && o.session==link.session && o.connection==view().connection &&
                   attempt && "TRY26 "+std::to_string(attempt)+" "+std::to_string(issued)+" "+encode(o)==wire,"bad order");
            auto last=denied.find(o.squad);
            if(last!=denied.end() && attempt<=last->second) return "NO26 "+wire;
            bool refused=false;
            dispatch(o,sender,[&](const Move& m){
                refused=held || issued!=gate || !submit || !submit(m);
                return !refused;
            });
            if(refused) {
                denied[o.squad]=attempt;
                return "NO26 "+wire;
            }
            // Duplicate or stale order: return current state without executing it.
            if(deferState) return {};
        }
        return publish();
    }
    bool localMove(uint32_t id,uint32_t x,uint32_t z,const Submit& submit,Action action=Action::Move) {
        if(held) return false;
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
        // Observation numbers increase across battles in this session.
        gate=0; held=false;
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
    uint64_t floor=1,attempt=0,retired=0;
    struct Demand {
        Str wire;
        std::optional<uint64_t> start;
        unsigned retries=0;
    };
    std::map<uint32_t,Demand> pending;
    std::optional<uint32_t> refused;
    Army units;
    Points23 targets;
    Contacts35 sightings;
    Vitality24 commander;
    uint64_t sample=0,gate=0;
    bool held=false;
    void resetCommands() {
        pending.clear(); refused.reset(); units.clear(); targets.clear(); sightings.clear();
        commander={}; sample=0; gate=0; held=false;
    }
    void updateArmy(const Str& wire) {
        const auto& s=view();
        Fields f(wire);
        f.token("ARMY26");
        expect(s.phase==Phase::Fight && f.wide()==link.session && f.wide()==s.connection &&
               f.wide()==s.revision && f.wide()==s.fight,"old army frame");
        auto index=f.wide(),nextGate=f.wide();
        auto lock=f.number();
        expect(lock<=1 && nextGate<=index && ((nextGate==gate && bool(lock)==held) || nextGate>sample),
               "inconsistent input transition");
        Vitality24 nextCommander{f.number(),f.number()};
        expect(nextCommander.header(),"bad commander observation");
        auto count=f.number();
        expect(index>sample && count<=s.rows.size(),"stale or oversized army");
        Army next;
        for(uint32_t i=0;i<count;++i) {
            Reading r{f.number(),f.number(),f.number(),f.number(),f.number(),f.number()};
            validateReading(s,r,next.empty()?0:next.back().id);
            next.push_back(r);
        }
        auto total=f.number();
        expect(total<=256,"too many visible points");
        Points23 nextPoints;
        for(uint32_t i=0;i<total;++i) {
            Point23 point{f.number(),f.number(),f.number(),f.number(),f.number()};
            validatePoint23(point,nextPoints.empty()?nullptr:&nextPoints.back());
            nextPoints.push_back(point);
        }
        Contacts35 nextContacts;
        if(!f.in.eof()) {
            const std::streamoff offset=f.in.tellg();
            expect(offset>0 && size_t(offset)<wire.size(),"invalid contact section");
            f.token("C35");
            auto n=f.number();
            expect(!lock && n && n<=MaxContacts35,"invalid visible contact count");
            nextContacts.reserve(n);
            for(uint32_t i=0;i<n;++i) nextContacts.push_back({f.number(),f.number(),f.number()});
            // The common encoder checks bounds, kinds and strict cell order
            // before a single field of this observation is committed.
            expect(contactFields35(nextContacts)==Bytes(wire).substr(size_t(offset)),"noncanonical contacts");
        }
        f.end();
        expect(!lock || (next.empty() && nextPoints.empty() && !nextCommander.visible()),"cinematic data leak");
        gate=nextGate; held=lock!=0;
        units=std::move(next);
        targets=std::move(nextPoints);
        sightings=std::move(nextContacts);
        commander=nextCommander;
        sample=index;
    }
public:
    explicit Partner(const Link& l):link(tacticalLink(l)) { link.validate(); }
    const Link& parties() const { return link; }
    bool ready() const { return sim && sim->paired(); }
    const Snapshot& view() const { expect(bool(sim),"no map"); return sim->view(); }
    const Army& army() const { return units; }
    Vitality24 tyrant() const { return commander; }
    const Points23& points() const { return targets; }
    const Contacts35& contacts() const { return sightings; }
    bool pointOrder(uint32_t id,uint32_t x,uint32_t z,Action action) const {
        if(action!=Action::Capture && action!=Action::Neutralize) return false;
        if(!ready() || view().phase!=Phase::Fight || x>=255 || z>=255) return false;
        const auto it=view().rows.find(id);
        if(it==view().rows.end() || !it->second.active || it->second.owner!=1) return false;
        return std::any_of(units.begin(),units.end(),[&](const Reading& unit){
            return unit.id==id && (action==Action::Capture?captureKind23(unit.kind):neutralizeKind23(unit.kind));
        }) && std::any_of(targets.begin(),targets.end(),[&](const Point23& p){
            return p.x==x && p.z==z && p.available() && (action==Action::Capture || p.owner==3);
        });
    }
    bool canCapture(uint32_t id,uint32_t x,uint32_t z) const {
        return pointOrder(id,x,z,Action::Capture);
    }
    bool canNeutralize(uint32_t id,uint32_t x,uint32_t z) const {
        return pointOrder(id,x,z,Action::Neutralize);
    }
    bool waiting(uint32_t id) const { return pending.count(id)!=0; }
    template<class Send>
    bool enqueue(uint32_t id,uint32_t x,uint32_t z,Action action,Send&& send) {
        const bool repeat=waiting(id);
        const auto packet=move(id,x,z,action);
        if(send(packet)) return true;
        // A transport failure before enqueue has no host receipt to wait for.
        // On failed retransmission keep the already issued intent intact.
        if(!repeat) {
            Fields fields(packet);
            fields.token("TRY26"); fields.wide(); fields.wide(); fields.token("MOVE17");
            const auto o=readOrder(fields);
            expect(sim->decline(o),"new local intent was lost");
            pending.erase(id);
        }
        return false;
    }
    // Run after processing incoming packets. Time is the client's monotonic
    // clock in ms. A retry is byte-for-byte identical, including attempt and
    // sequence. A refusal by the transport does not erase the first attempt.
    // False means no receipt after four retries. Re-pair, never forge an ACK.
    template<class Send> bool service(uint64_t now,Send&& send) {
        size_t budget=32;
        for(auto& item:pending) {
            auto& demand=item.second;
            if(!demand.start) { demand.start=now; continue; }
            const auto sent=*demand.start;
            if(now<sent || now-sent<(uint64_t(750)<<demand.retries)) continue;
            if(demand.retries>=4) return false;
            if(!budget) continue;
            --budget;
            send(demand.wire);
            demand.start=now;
            ++demand.retries;
        }
        return true;
    }
    uint64_t sampleNumber() const { return sample; }
    bool cinematic() const { return held; }
    uint64_t gateNumber() const { return gate; }
    std::optional<uint32_t> takeRefusal() {
        auto result=refused; refused.reset(); return result;
    }
    Str join() const {
        return retired?"RESUME26 "+std::to_string(retired)+" "+invite(link):"JOIN26 "+invite(link);
    }
    // Retain the last accepted generation across a reconnect.
    void lost() {
        if(sim) {
            retired=view().connection;
            floor=retired+(ready()?1:0);
        }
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
        if(ready() && wire.rfind("ARMY26 ",0)==0) {
            updateArmy(wire);
            return {};
        }
        if(ready() && wire.rfind("NO26 ",0)==0) {
            expect(wire.size()<=325,"oversized refusal");
            Fields f(wire);
            f.token("NO26"); f.token("TRY26"); f.wide(); f.wide(); f.token("MOVE17");
            auto o=readOrder(f);
            auto it=pending.find(o.squad);
            if(it!=pending.end() && "NO26 "+it->second.wire==wire && sim->decline(o)) {
                pending.erase(it);
                refused=o.squad;
            }
            return {};
        }
        expect(sim && wire.rfind("STATE17 ",0)==0,"missing campaign invitation");
        auto revision=view().revision,starts=view().starts;
        sim->receive(sender,wire+" "+hex(view().raw));
        if(view().revision!=revision || view().starts!=starts || view().phase!=Phase::Fight) resetCommands();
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
        expect(ready() && !held,"guest not ready");
        expect(attempt<UINT64_MAX,"attempts exhausted");
        // A retry is the original intent until the host answers. The host
        // still checks the point against the current world, including fog.
        if((action==Action::Capture || action==Action::Neutralize) && !pending.count(id))
            expect(pointOrder(id,x,z,action),"point or squad unavailable");
        auto order=sim->issue(id,goal(x,z,action));
        auto it=pending.find(id);
        if(it!=pending.end()) return it->second.wire;
        Demand demand{"TRY26 "+std::to_string(++attempt)+" "+std::to_string(gate)+" "+order,{},0};
        return pending.emplace(id,std::move(demand)).first->second.wire;
    }
};
} // namespace vc::session19
