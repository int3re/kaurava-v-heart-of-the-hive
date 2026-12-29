#pragma once
#include "session19.hpp"
#include <tuple>

// Local to the guest. The renderer gets values, never a pointer to a game squad.
// All methods run on the same thread as the endpoint pump.
namespace vc::session19 {
using Ids25=std::set<uint32_t>;
struct Frame25 {
    uint64_t token=0,battle=0;
    uint32_t province=UINT32_MAX;
    Vitality24 tyrant;
    Army squads;
    Points23 points;
    Ids25 mine,chosen,pending;
    bool held=false;
    Contacts35 contacts{};
};
struct Dispatch25 {
    // Sent means enqueued. Only a later state from the host acknowledges it.
    uint32_t sent=0,busy=0,failed=0;
};
class Selection25 {
    using Scope=std::tuple<Peer,Peer,Peer,uint64_t,uint64_t,uint64_t,uint64_t,uint64_t,uint64_t>;
    std::optional<Scope> scope;
    uint64_t stamp=0,sample=0,serial=0,context=0;
    uint32_t province=UINT32_MAX;
    Ids25 waiting;
    std::map<uint32_t,uint32_t> selected; // squad -> grant epoch

    void advance() {
        expect(stamp<UINT64_MAX,"selection token exhausted");
        ++stamp;
    }
    static bool owned(const Partner& p,uint32_t id) {
        const auto& rows=p.view().rows;
        auto found=rows.find(id);
        return found!=rows.end() && found->second.active && found->second.owner==1;
    }
    static const Reading* find(const Partner& p,uint32_t id) {
        const auto& army=p.army();
        auto it=std::lower_bound(army.begin(),army.end(),id,
            [](const Reading& unit,uint32_t wanted){return unit.id<wanted;});
        return it!=army.end() && it->id==id ? &*it : nullptr;
    }
    bool live(const Partner* p,uint64_t token) {
        observe(p);
        return scope && token==stamp;
    }
public:
    void clear() {
        if(scope) advance();
        scope.reset(); sample=0; serial=0; selected.clear(); waiting.clear();
    }
    // Called even for intermediate observations consumed within one tick.
    // Once an attached or absent squad disappears, it must be selected anew.
    void observe(const Partner* p) {
        if(!p || !p->ready() || p->view().phase!=Phase::Fight || !p->sampleNumber()) {
            clear();
            return;
        }
        const auto& s=p->view();
        const auto& link=p->parties();
        Scope next{link.session,link.host,link.guest,s.connection,s.revision,s.fingerprint,s.fight,s.starts,p->gateNumber()};
        if(!scope || *scope!=next) {
            clear();
            province=mapOnly(s.raw).target;
            context=stamp+1;
            scope=next;
        }
        Ids25 busy;
        for(const auto& r:p->army()) if(p->waiting(r.id)) busy.insert(r.id);
        if(sample==p->sampleNumber() && serial==s.serial && waiting==busy) return;
        waiting=std::move(busy);
        for(auto it=selected.begin();it!=selected.end();) {
            const auto id=it->first;
            if(!owned(*p,id) || !find(*p,id) || s.rows.at(id).epoch!=it->second) it=selected.erase(it);
            else ++it;
        }
        sample=p->sampleNumber();
        serial=s.serial;
        advance();
    }
    Frame25 frame(const Partner* p) {
        observe(p);
        Frame25 result;
        if(!scope) return result;
        result.token=stamp; result.battle=context; result.province=province;
        result.held=p->cinematic();
        result.tyrant=p->tyrant();
        result.squads=p->army(); result.points=p->points(); result.pending=waiting;
        result.contacts=p->contacts();
        for(const auto& r:result.squads) if(owned(*p,r.id)) {
            result.mine.insert(r.id);
            if(selected.count(r.id)) result.chosen.insert(r.id);
        }
        return result;
    }
    bool pick(const Partner* p,uint64_t token,uint32_t id,bool extend) {
        if(!live(p,token) || !owned(*p,id) || !find(*p,id)) return false;
        if(!extend) selected.clear();
        if(!selected.erase(id)) selected.emplace(id,p->view().rows.at(id).epoch);
        advance();
        return true;
    }
    bool box(const Partner* p,uint64_t token,uint32_t x,uint32_t z,uint32_t u,uint32_t v,bool extend) {
        if(!live(p,token) || x>=255 || z>=255 || u>=255 || v>=255) return false;
        if(x>u) std::swap(x,u);
        if(z>v) std::swap(z,v);
        if(!extend) selected.clear();
        for(const auto& r:p->army()) {
            if(r.x>=x && r.x<=u && r.z>=z && r.z<=v && owned(*p,r.id))
                selected.emplace(r.id,p->view().rows.at(r.id).epoch);
        }
        advance();
        return true;
    }
    template<class Send>
    Dispatch25 issue(Partner* p,uint64_t token,uint32_t x,uint32_t z,Action action,Send&& send) {
        Dispatch25 result;
        if(!live(p,token) || x>=255 || z>=255 || uint32_t(action)>uint32_t(Action::Neutralize) ||
           (action==Action::Stop && (x || z))) return result;
        const bool point=action==Action::Capture || action==Action::Neutralize;
        uint32_t nearest=0;
        int distance=INT32_MAX;
        auto submit=[&](uint32_t id) {
            if(p->enqueue(id,x,z,action,send)) ++result.sent;
            else ++result.failed;
        };
        // Map iteration gives a deterministic order, also for distance ties.
        for(const auto& item:selected) {
            auto id=item.first;
            if(p->waiting(id)) { ++result.busy; continue; }
            if(!point) { submit(id); continue; }
            if(!p->pointOrder(id,x,z,action)) continue;
            const auto& unit=*find(*p,id);
            int dx=int(unit.x)-int(x),dz=int(unit.z)-int(z);
            int d=dx*dx+dz*dz;
            if(d<distance) { distance=d; nearest=id; }
        }
        if(nearest) submit(nearest);
        if(result.sent || result.failed) advance();
        return result;
    }
};
} // namespace vc::session19
