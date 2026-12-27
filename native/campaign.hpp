#pragma once
#include <functional>
#include "checkpoint.hpp"
#include <set>
#include "coop/ownership.h"

namespace vc {
// Native-side state machine. An engine adapter must supply session identity,
// authenticated sender, engine-issued checkpoints and the real session transport.
enum class Mode { Solo, Host, Guest };
enum class Phase { Stock, Waiting, ChooseCampaignStart, Map, Fight, AwaitingGame, Finished };
struct Unit {
    uint32_t id;
    uint32_t ownerSlot; // Native player slot, not the race. Mirror opponents may use the same race.
};
struct Ticket {
    uint64_t session,revision,checkpoint;
    Campaign campaign;
    Place place;
    bool operator==(const Ticket& t) const {
        return t.session==session && t.revision==revision && t.checkpoint==checkpoint
            && t.campaign==campaign && t.place==place;
    }
};
class CampaignHost {
    Ticket current;
    Phase phase_;
    uint64_t nextOrder=0;
    std::set<uint64_t> seenMaps;
    coop::OwnershipService squads;
    std::map<uint32_t,uint64_t> last;
    uint32_t activeSlot=UINT32_MAX;
    uint8_t nextPlayer=0;
    coop::OwnMsg assign(Unit unit,uint8_t player) {
        expect(phase_==Phase::Fight && activeSlot!=UINT32_MAX && unit.ownerSlot==activeSlot,
               "squad outside shared army");
        expect(player<2 && !last.count(unit.id),"invalid grant");
        coop::OwnershipService::Out out;
        squads.track(unit.id,{coop::Presence{player,true,true}},0,out);
        expect(out.size()==1 && out.front().owner==player,"invalid owner");
        last.emplace(unit.id,0);
        return out.front();
    }
public:
    CampaignHost(Mode mode,Campaign game,uint64_t id,const Checkpoint* save=nullptr)
        : current{id,1,save?save->digest:0,game,save?save->place:Place::NewGame},
          phase_(mode==Mode::Solo?Phase::Stock:Phase::Waiting) {
        expect(mode!=Mode::Guest,"guests cannot originate a campaign");
        expect(!save || save->game==game,"wrong campaign");
        expect(mode==Mode::Solo || id!=0,"missing session id");
        if(save && save->place==Place::Strategy) {
            expect(strategic(game),"unexpected strategic checkpoint");
            seenMaps.insert(save->digest);
        }
    }
    Ticket ticket() const { return current; }
    Phase phase() const { return phase_; }
    bool ready(const Ticket& guest) {
        if(phase_!=Phase::Waiting || !(guest==current)) return false;
        phase_=current.place==Place::Battle ? Phase::Fight :
            (current.place==Place::NewGame ? Phase::ChooseCampaignStart : Phase::Map);
        squads.playerJoined(0); squads.playerJoined(1);
        return true;
    }
    // A verified campaign save can precede the choice of a destination.
    // Accept a stock map event only on the host simulation thread. A change
    // of selection is not a battle, and never starts or resolves one.
    bool prepare(const Ticket& t,const Checkpoint& saved,uint8_t player) {
        if(player!=0 || !(t==current) || phase_!=Phase::Map || current.campaign!=Campaign::KauravaV ||
           current.place!=Place::Strategy || saved.game!=current.campaign || saved.place!=Place::Strategy ||
           saved.digest==current.checkpoint || saved.sites.size()!=36 || saved.sites[31].owner!=10 ||
           activeSlot!=UINT32_MAX || nextOrder!=0) return false;
        // Selecting and clearing the same target is allowed before combat.
        // Old pre-battle snapshots cannot serve as post-battle results.
        seenMaps.insert(saved.digest);
        current.checkpoint=saved.digest; ++current.revision;
        return true;
    }
    // A strategic order must be accepted exactly once and only from the host.
    bool start(uint8_t player,const Ticket& t,uint64_t sequence) {
        if((phase_!=Phase::Map && phase_!=Phase::ChooseCampaignStart)
           || player!=0 || !(t==current) || sequence!=nextOrder) return false;
        ++nextOrder;
        ++current.revision;
        phase_=Phase::Fight;
        return true;
    }
    // Only the host adapter can call these using engine data. One army, two controllers.
    std::vector<coop::OwnMsg> deploy(uint32_t slot,std::vector<Unit> units,bool guestFirst=false) {
        expect(phase_==Phase::Fight && slot!=UINT32_MAX && activeSlot==UINT32_MAX,"invalid deployment");
        std::sort(units.begin(),units.end(),[](Unit a,Unit b){return a.id<b.id;});
        for(size_t i=1;i<units.size();++i)
            expect(units[i-1].id!=units[i].id,"duplicate squad id");
        activeSlot=slot;
        nextPlayer=guestFirst?1:0;
        std::vector<coop::OwnMsg> grants;
        for(auto unit:units) if(unit.ownerSlot==slot) {
            grants.push_back(assign(unit,nextPlayer));
            nextPlayer^=1;
        }
        return grants;
    }
    coop::OwnMsg produced(Unit unit,uint8_t orderedBy) {
        return assign(unit,orderedBy);
    }
    bool command(const Ticket& t,uint8_t player,Unit unit,uint32_t epoch,uint64_t seq,
                 const std::function<bool()>& submit={}) {
        auto squad=unit.id;
        if(phase_!=Phase::Fight || unit.ownerSlot!=activeSlot || !(t==current) || player>1 || !last.count(squad)
           || squads.ownerOf(squad)!=player || squads.epochOf(squad)!=epoch
           || seq==0 || seq-1!=last.at(squad)) return false;
        // Simulation thread only. Commit after the engine accepted the order.
        if(submit && !submit()) return false;
        last.at(squad)=seq;
        return true;
    }
    bool endBattle(const Ticket& t,uint8_t player) {
        if(phase_!=Phase::Fight || player!=0 || !(t==current)) return false;
        phase_=Phase::AwaitingGame;
        return true;
    }
    // No province is claimed based on a client result. The host engine must
    // finish resolving victory/defeat and provide a fresh native checkpoint.
    bool resume(const Ticket& t,const Checkpoint& saved,uint8_t player) {
        if(phase_!=Phase::AwaitingGame || player!=0 || !(t==current)
           || saved.game!=current.campaign || saved.digest==current.checkpoint
           || saved.place==Place::NewGame) return false;
        // A -> B -> A and A -> battle -> renamed A are both repeats.
        if(saved.place==Place::Strategy &&
           (!strategic(current.campaign) || !seenMaps.insert(saved.digest).second)) return false;
        current.checkpoint=saved.digest; current.place=saved.place; ++current.revision;
        squads=coop::OwnershipService{}; last.clear(); nextOrder=0;
        activeSlot=UINT32_MAX; nextPlayer=0;
        phase_=saved.place==Place::Complete?Phase::Finished:Phase::Waiting;
        return true;
    }
};
} // namespace vc
