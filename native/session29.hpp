#pragma once
#include "kronus29.hpp"
#include "campaign.hpp"
#include <optional>

// DXP2-only adapter. One campaign, one native player slot, two controllers.
// A caller must supply authenticated peer IDs and trusted engine events.
// This file never opens a socket or executes game, Lua or platform code.
namespace vc::kronus29 {
namespace wire {
inline void word(Str& out,uint64_t value) {
    expect(value<=UINT32_MAX,"integer outside packet");
    for(int i=0;i<4;++i) out.push_back(static_cast<char>((value>>(8*i))&255));
}
inline void wide(Str& out,uint64_t value) {
    word(out,value&UINT32_MAX);
    word(out,value>>32);
}
inline uint64_t wide(Reader& in) {
    auto lo=in.number();
    return lo|(uint64_t(in.number())<<32);
}
inline Str chunk(Bytes tag,uint32_t version,Bytes body) {
    Str out(tag);
    word(out,version);
    word(out,body.size());
    word(out,0);
    return out.append(body);
}
inline constexpr size_t maxMap=64*1024;
inline constexpr size_t maxRoster=256;
} // namespace wire

// Preserve the eight strategy payloads as opaque bytes. No assumptions about
// the offset of a target, army or owner in the DXP2 version 2002 table.
// Exclude descriptions, outer siblings and all chunk labels. Canonical order
// makes a renamed or reordered copy the same strategic state.
inline Str portable(Bytes raw) {
    expect(raw.size()<=1024*1024,"oversized local checkpoint");
    auto source=inspect(raw,Campaign::DarkCrusade);
    expect(source.place==Place::Strategy && source.territories==25,"not a Kronus map");
    Reader file{raw};
    Str header(file.take(24));
    auto root=file.next();
    auto campaign=Reader{root.data}.find("FOLDMMCS");
    Reader state{campaign.data};
    std::map<Bytes,Reader::Chunk> sections;
    while(!state.tail.empty()) {
        auto block=state.next();
        expect(sections.emplace(block.tag,block).second,"duplicate Kronus block");
    }
    // inspect requires every one of these tags. Reject unsupported suffixes
    // rather than forwarding arbitrary extra chunks to a second process.
    expect(sections.size()==8,"unsupported Kronus block set");
    Str clean;
    for(Bytes tag:{"DATAMMCD","DATAMMHG","DATAMMPE","DATAMMPL","DATAMMRA","DATAMMSP","DATAMMTR","DATAMMWG"}) {
        auto it=sections.find(tag);
        expect(it!=sections.end(),"missing Kronus block");
        auto part=it->second;
        clean+=wire::chunk(tag,part.version,part.data);
    }
    clean=header+wire::chunk(root.tag,root.version,wire::chunk(campaign.tag,campaign.version,clean));
    expect(clean.size()<=wire::maxMap && inspect(clean,Campaign::DarkCrusade).digest==source.digest,
           "nonportable Kronus map");
    return clean;
}

// The original engine event supplies BOTH territory and role. Fourteen
// territories reuse one SGB for all three roles, so a save cannot decide it.
inline void match(const Catalog& db,uint32_t site,Route use,Bytes saved) {
    expect(saved.size()<=32*1024*1024,"oversized local battle");
    auto checkpoint=inspect(saved,Campaign::DarkCrusade);
    expect(checkpoint.place==Place::Battle && local::lower(checkpoint.scenario)==
           "data:scenarios\\sp\\"+local::lower(db.stem(site,use)),"wrong Kronus battlefield");
    Reader file{saved};
    file.take(24);
    Reader body{file.next().data};
    auto ref=body.find("FOLDSREF",false);
    if(!ref.tag.empty()) {
        Reader nested=body;
        for(Bytes tag:{"FOLDAPPD","FOLDGINF","FOLDWMAN"}) nested.tail=nested.find(tag).data;
        auto expected=nested.find("DATASDSC");
        auto actual=Reader{ref.data}.find("DATASDSC");
        expect(expected.version==actual.version && expected.data==actual.data,"conflicting battlefield descriptors");
    }
}

using Peer=uint64_t;
struct Link {
    Peer host,guest;
    uint64_t session,build;
    Str army;
    void validate(const Catalog& db) const {
        expect(host && guest && host!=guest && session && build,"invalid campaign link");
        db.race(army);
    }
};
struct Actor {
    uint32_t id,slot;
    Str blueprint; // Engine adapter supplies the squad blueprint stem.
};
struct Recruit {
    Actor unit;
    uint32_t buyer;
};
struct Grant {
    uint32_t owner,epoch;
};
struct View {
    uint64_t serial=0,token=0,map=0;
    Phase phase=Phase::Waiting;
    Str strategy;
    uint32_t site=UINT32_MAX,slot=UINT32_MAX;
    bool cinematic=false;
    Route route=Route::Attack;
    std::map<uint32_t,Grant> grants;
};
enum class Action : uint32_t { Move,AttackMove,Stop,Capture,Neutralize };
struct Move {
    uint32_t squad,x,z;
    Action action=Action::Move;
    bool valid(const Field& field) const {
        if(action==Action::Stop) return !x && !z;
        if(action==Action::Capture || action==Action::Neutralize) return field.point(x,z)!=nullptr;
        return (action==Action::Move || action==Action::AttackMove) && field.open(x,z);
    }
};
// The engine callback must verify live entity, visibility, eligibility, path,
// current point owner, cutscene state and anything else that changes mid-turn.
using Submit=std::function<bool(const Move&)>;

namespace wire {
inline Str mark(Bytes tag,const Link& pair,const View& current) {
    Str out(tag);
    wide(out,pair.session);
    wide(out,current.serial);
    wide(out,current.token);
    return out;
}
inline Str frame(const Link& pair,const Catalog& db,const View& previous,View& next) {
    expect(previous.serial!=UINT64_MAX,"exhausted Kronus session");
    next.serial=previous.serial+1;
    Str packet="D29P";
    wide(packet,pair.session);
    wide(packet,pair.build);
    wide(packet,db.stamp());
    wide(packet,digest(pair.army));
    wide(packet,next.serial);
    wide(packet,previous.token);
    wide(packet,next.map);
    if(next.phase==Phase::Map) {
        word(packet,1);
        word(packet,next.strategy.size());
        packet+=next.strategy;
    } else {
        expect(next.phase==Phase::Fight && next.grants.size()<=maxRoster,"bad launch");
        word(packet,previous.phase==Phase::Fight?3:2);
        word(packet,next.site);
        word(packet,index(next.route));
        wide(packet,db.field(next.site,next.route).signature);
        word(packet,next.slot);
        word(packet,next.grants.size());
        for(const auto& item:next.grants) {
            word(packet,item.first);
            word(packet,item.second.owner);
            word(packet,item.second.epoch);
        }
        word(packet,next.cinematic?1:0);
    }
    next.token=digest(packet);
    return packet;
}
inline View read(Bytes packet,const Link& pair,const Catalog& db,const View& previous) {
    expect(packet.size()<=maxMap+128 && previous.serial!=UINT64_MAX,"invalid Kronus proposal");
    Reader in{packet};
    expect(in.take(4)=="D29P" && wide(in)==pair.session && wide(in)==pair.build &&
           wide(in)==db.stamp() && wide(in)==digest(pair.army),"wrong campaign peer or data");
    View state;
    state.serial=wide(in);
    expect(state.serial==previous.serial+1 && wide(in)==previous.token,"stale Kronus proposal");
    state.map=wide(in);
    auto type=in.number();
    if(type==1) {
        expect(previous.phase==Phase::Waiting || previous.phase==Phase::Fight,"unexpected map");
        auto raw=in.text();
        state.strategy=portable(raw);
        expect(state.strategy==raw && inspect(raw,Campaign::DarkCrusade).digest==state.map,
               "bad portable map");
        state.phase=Phase::Map;
    } else {
        expect(((type==2 && previous.phase==Phase::Map) || (type==3 && previous.phase==Phase::Fight)) &&
               state.map==previous.map,"unexpected battle");
        state.phase=Phase::Fight;
        state.strategy=previous.strategy;
        state.site=in.number();
        state.route=static_cast<Route>(in.number());
        expect(wide(in)==db.field(state.site,state.route).signature,"wrong local scenario");
        state.slot=in.number();
        const auto count=in.number();
        expect(state.slot!=UINT32_MAX && count<=maxRoster && count*12+4==in.tail.size(),"bad shared slot");
        if(type==3) expect(state.site==previous.site && state.route==previous.route && state.slot==previous.slot,
                           "battle changed during roster update");
        for(uint32_t n=0;n<count;++n) {
            auto id=in.number(),owner=in.number(),epoch=in.number();
            expect(owner<2 && epoch>0 && state.grants.emplace(id,Grant{owner,epoch}).second,"invalid squad grant");
            auto prior=previous.grants.find(id);
            if(type==3 && prior!=previous.grants.end())
                expect(prior->second.owner==owner && prior->second.epoch==epoch,"surviving grant changed");
        }
        auto gate=in.number();
        expect(gate<=1,"bad cutscene flag");
        state.cinematic=gate!=0;
    }
    expect(in.tail.empty(),"unknown Kronus suffix");
    // Enforce a single wire representation, including ordered actor IDs.
    expect(frame(pair,db,previous,state)==packet,"noncanonical Kronus proposal");
    return state;
}
struct Pending {
    View next;
    Str proposal;
    std::optional<CampaignHost> engine;
    bool accepted=false;
};
} // namespace wire

class Leader {
    const Catalog& db;
    Link pair;
    View current;
    std::optional<CampaignHost> engine;
    std::optional<wire::Pending> staged;
    Str propose(View state,CampaignHost next) {
        auto proposal=wire::frame(pair,db,current,state);
        staged=wire::Pending{std::move(state),proposal,std::move(next),false};
        return proposal;
    }
    bool dispatch(uint8_t owner,Move order,uint32_t epoch,uint64_t seq,const Submit& submit) {
        if(!ready() || current.phase!=Phase::Fight || current.cinematic || !current.grants.count(order.squad) || !submit ||
           !order.valid(db.field(current.site,current.route))) return false;
        return engine->command(engine->ticket(),owner,{order.squad,current.slot},epoch,seq,
                               [&]{ return submit(order); });
    }
public:
    Leader(const Catalog& local,Link link):db(local),pair(std::move(link)) { pair.validate(db); }
    Leader(Catalog&&,Link)=delete;
    Leader(const Leader&)=delete;
    Leader& operator=(const Leader&)=delete;
    const View& view() const { return current; }
    bool ready() const { return engine.has_value() && !staged; }
    // Called only by the local strategy callback. No remote winner/status flag.
    Str strategy(Bytes checkpoint) {
        expect(!staged && (!engine || current.phase==Phase::Fight),"unexpected strategy callback");
        View state;
        state.strategy=portable(checkpoint);
        auto map=inspect(state.strategy,Campaign::DarkCrusade);
        state.map=map.digest;
        state.phase=Phase::Map;
        auto next=engine ? *engine : CampaignHost(Mode::Host,Campaign::DarkCrusade,pair.session,&map);
        if(engine) expect(next.endBattle(next.ticket(),0) && next.resume(next.ticket(),map,0),
                          "missing new strategic result");
        expect(next.ready(next.ticket()),"campaign map not ready");
        return propose(std::move(state),std::move(next));
    }
    // Local simulation only. A matching .sav is corroboration, never a request
    // to start a mission or a replacement for the engine's own role decision.
    Str battle(const Str& province,Route use,Bytes checkpoint,Bytes activeArmy,uint32_t slot,
               std::vector<Actor> units,bool scene=false) {
        expect(ready() && current.phase==Phase::Map && slot!=UINT32_MAX && activeArmy==pair.army,
               "unexpected battle callback or race");
        const auto site=db.id(province);
        match(db,site,use,checkpoint);
        auto next=*engine;
        expect(next.start(0,next.ticket(),0),"unconfirmed campaign departure");
        next.deploy(slot,{});
        View state=current;
        state.phase=Phase::Fight;
        state.site=site;
        state.route=use;
        state.slot=slot;
        state.cinematic=scene;
        const auto& commander=db.race(pair.army).commander;
        auto byId=[](const Actor& a,const Actor& b){ return a.id<b.id; };
        std::sort(units.begin(),units.end(),byId);
        uint8_t seat=1;
        std::set<uint32_t> seen;
        for(const auto& unit:units) {
            expect(seen.insert(unit.id).second,"duplicate engine unit");
            if(unit.slot!=slot) continue;
            expect(local::identifier(unit.blueprint),"invalid squad blueprint");
            bool hero=local::lower(unit.blueprint)==commander;
            auto grant=next.produced({unit.id,slot},hero?uint8_t(0):seat);
            state.grants.emplace(grant.netId,Grant{grant.owner,grant.epoch});
            if(!hero) seat^=1;
        }
        return propose(std::move(state),std::move(next));
    }
    // One atomic engine observation. Deaths retire a grant immediately when
    // committed. CampaignHost refuses to recycle an ID within this battle.
    // A replacement commander stays on the host regardless of its purchaser.
    Str update(bool scene,const std::vector<uint32_t>& lost,const std::vector<Recruit>& added) {
        expect(ready() && current.phase==Phase::Fight,"no confirmed battle");
        expect(scene!=current.cinematic || !lost.empty() || !added.empty(),"unchanged battle");
        auto next=*engine;
        View state=current;
        state.cinematic=scene;
        for(auto id:lost) expect(state.grants.erase(id)==1,"unknown lost squad");
        const auto& commander=db.race(pair.army).commander;
        for(const auto& recruit:added) {
            const auto& unit=recruit.unit;
            expect(recruit.buyer<2 && unit.slot==state.slot && local::identifier(unit.blueprint),
                   "invalid production event");
            auto owner=local::lower(unit.blueprint)==commander?0u:recruit.buyer;
            auto grant=next.produced({unit.id,unit.slot},static_cast<uint8_t>(owner));
            expect(state.grants.emplace(unit.id,Grant{grant.owner,grant.epoch}).second,"duplicate production event");
        }
        return propose(std::move(state),std::move(next));
    }
    Str acknowledge(Peer from,Bytes packet) {
        expect(from==pair.guest && staged && packet==wire::mark("D29A",pair,staged->next),"bad proposal receipt");
        staged->accepted=true;
        return retry();
    }
    Str retry() const {
        expect(staged.has_value(),"no pending transition");
        return staged->accepted?wire::mark("D29C",pair,staged->next):staged->proposal;
    }
    void complete(Peer from,Bytes packet) {
        expect(from==pair.guest && staged && staged->accepted &&
               packet==wire::mark("D29R",pair,staged->next),"unconfirmed Kronus transition");
        current=std::move(staged->next);
        engine=std::move(staged->engine);
        staged.reset();
    }
    bool localMove(Move order,uint32_t epoch,uint64_t seq,const Submit& submit) {
        return dispatch(0,order,epoch,seq,submit);
    }
    bool remoteMove(Peer from,Bytes packet,const Submit& submit) {
        if(from!=pair.guest || !ready() || current.phase!=Phase::Fight || packet.size()!=56 ||
           packet.substr(0,28)!=wire::mark("D29M",pair,current)) return false;
        Reader in{packet.substr(28)};
        Move order{in.number(),in.number(),in.number(),static_cast<Action>(in.number())};
        auto epoch=in.number();
        auto seq=wire::wide(in);
        return dispatch(1,order,epoch,seq,submit);
    }
};

class Partner {
    const Catalog& db;
    Link pair;
    View current;
    std::set<uint64_t> seen;
    std::optional<View> staged;
    Str original;
public:
    Partner(const Catalog& local,Link link):db(local),pair(std::move(link)) { pair.validate(db); }
    Partner(Catalog&&,Link)=delete;
    Partner(const Partner&)=delete;
    Partner& operator=(const Partner&)=delete;
    const View& view() const { return current; }
    Str prepare(Peer from,Bytes packet) {
        expect(from==pair.host,"unverified host");
        if(staged) expect(packet==original,"different pending proposal");
        else {
            auto state=wire::read(packet,pair,db,current);
            expect(state.phase!=Phase::Map || !seen.count(state.map),"replayed strategic state");
            original=Str(packet);
            staged=std::move(state);
        }
        return wire::mark("D29A",pair,*staged);
    }
    Str commit(Peer from,Bytes packet) {
        expect(from==pair.host && (staged || current.serial) &&
               packet==wire::mark("D29C",pair,staged?*staged:current),"invalid Kronus commit");
        if(staged) {
            if(staged->phase==Phase::Map) seen.insert(staged->map);
            current=std::move(*staged);
            staged.reset();
            original.clear();
        }
        return wire::mark("D29R",pair,current);
    }
    Str move(Move order,uint64_t sequence) const {
        auto it=current.grants.find(order.squad);
        expect(!staged && !current.cinematic && current.phase==Phase::Fight && it!=current.grants.end() && it->second.owner==1 &&
               sequence && order.valid(db.field(current.site,current.route)),"unavailable squad or position");
        Str packet=wire::mark("D29M",pair,current);
        for(auto n:{order.squad,order.x,order.z,static_cast<uint32_t>(order.action),it->second.epoch}) wire::word(packet,n);
        wire::wide(packet,sequence);
        return packet;
    }
};
} // namespace vc::kronus29
