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
    return "+k5join19 "+std::to_string(l.session)+" "+std::to_string(l.host)+" "+
           std::to_string(l.guest)+" "+l.build;
}
inline Link accepted(Peer authenticatedHost, Peer self, const Str& localBuild, const Str& text) {
    expect(text.size()<256,"invite too long");
    Fields f(text);
    f.token("+k5join19");
    Link l{f.wide(),f.wide(),f.wide(),f.word(),"tyranids_race"};
    f.end();
    expect(l.host==authenticatedHost && l.guest==self && l.build==localBuild &&
           invite(l)==text,"wrong friend, session or build");
    return l;
}

struct Move { uint32_t squad,x,z; uint64_t sequence; };
inline uint32_t goal(uint32_t x,uint32_t z) {
    expect(x<255 && z<255,"outside command grid");
    return 1+x+255*z;
}

class Leader {
    Link link;
    Host sim;
    std::optional<Move> dispatch(const Order& o,Peer sender) {
        if(o.goal<1 || o.goal>255*255 || !sim.apply(sender,o)) return {};
        return Move{o.squad,(o.goal-1)%255,(o.goal-1)/255,o.sequence};
    }
public:
    Leader(const Link& l,Bytes map):link(l),sim(l,strategy(map)) {}
    const Snapshot& view() const { return sim.view(); }
    const Link& parties() const { return link; }
    bool ready() const { return sim.paired(); }
    // Send full campaign data only for initial pairing, a new map or a rejoin.
    Str publish() const {
        auto packet=ready()?sim.view().line(link,false,false):sim.state();
        expect(packet.size()<=MaxPacket,"too much state for transport");
        return packet;
    }
    // All non-local traffic is restricted to these three guest messages.
    // The returned move, if any, must be consumed by the host simulation once.
    Str receive(Peer sender,const Str& wire,std::optional<Move>& move) {
        move.reset();
        expect(sender==link.guest && wire.size()<=320,"unexpected guest");
        if(wire=="JOIN19 "+invite(link)) return publish();
        Fields f(wire);
        auto type=f.word();
        if(type=="ACK17") {
            auto ack=readReceipt(f);
            expect(encode(ack)==wire && ack.session==link.session &&
                   ack.connection==view().connection && ack.role==1,"wrong confirmation");
            if(!ready()) expect(sim.confirm(sender,ack),"confirmation rejected");
        } else {
            expect(type=="MOVE17" && ready(),"unexpected command");
            auto o=readOrder(f);
            expect(o.role==1 && o.session==link.session && o.connection==view().connection &&
                   encode(o)==wire,"bad order");
            move=dispatch(o,sender);
            // Duplicate or stale order: return current state without executing it.
        }
        return publish();
    }
    std::optional<Move> localMove(uint32_t id,uint32_t x,uint32_t z) {
        auto item=view().rows.find(id);
        if(item==view().rows.end()) return {};
        const auto& row=item->second;
        return dispatch(Order{link.session,view().connection,view().revision,view().fingerprint,
            0,id,view().slot,row.epoch,row.sequence+1,goal(x,z)},link.host);
    }
    bool begin(Bytes battle,uint32_t slot,const std::vector<Unit>& roster) {
        return sim.start(link.host,view().serial,battle,slot,roster);
    }
    bool spawn(Unit unit,uint32_t role) { return sim.produced(view().serial,unit,role); }
    bool retire(Unit unit) { return sim.retired(view().serial,unit); }
    bool finish() { return sim.end(link.host,view().serial); }
    bool advance(Bytes map) { return sim.resume(link.host,view().serial,strategy(map)); }
    bool lost(Peer who,uint64_t generation) { return sim.disconnect(who,generation); }
};

class Partner {
    Link link;
    std::unique_ptr<Guest> sim;
    uint64_t floor=1;
public:
    explicit Partner(const Link& l):link(l) { link.validate(); }
    const Link& parties() const { return link; }
    bool ready() const { return sim && sim->paired(); }
    const Snapshot& view() const { expect(bool(sim),"no map"); return sim->view(); }
    Str join() const { return "JOIN19 "+invite(link); }
    // Retain the last accepted generation across a reconnect.
    void lost() {
        if(sim) floor=view().connection+(ready()?1:0);
        sim.reset();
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
            sim=std::move(fresh);
            return ack;
        }
        expect(sim && wire.rfind("STATE17 ",0)==0,"missing campaign invitation");
        sim->receive(sender,wire+" "+hex(view().raw));
        return {};
    }
    Str move(uint32_t id,uint32_t x,uint32_t z) {
        expect(ready(),"guest not ready");
        return sim->issue(id,goal(x,z));
    }
};
} // namespace vc::session19
