#pragma once
#include "terrain20.hpp"
extern "C" {
#include <lua.h>
}

// The embedding host supplies a compatible Lua state on its simulation thread.
// No interpreter lookup, engine address assumptions or guest script execution.
namespace vc::session19 {
class Battle20 {
    lua_State* L;
    Leader& host;
    uint32_t battle=0;
    std::optional<Terrain20> terrain;
    struct Stack {
        lua_State* L;
        int top;
        explicit Stack(lua_State* state):L(state),top(lua_gettop(state)) {}
        ~Stack(){ lua_settop(L,top); }
    };
    bool call(const char* name,std::initializer_list<uint32_t> args) {
        if(!lua_checkstack(L,16)) return false;
        // The game exports the 5.0 table API. The globals pseudo-index is
        // supplied by the actual target headers, never by the 5.1 test VM.
        lua_pushstring(L,name);
        lua_rawget(L,LUA_GLOBALSINDEX);
        if(!lua_isfunction(L,-1)) return false;
        for(auto n:args) lua_pushnumber(L,n);
        return lua_pcall(L,int(args.size()),1,0)==0;
    }
    bool acceptedCall(const char* name,std::initializer_list<uint32_t> args) {
        Stack frame(L);
        return call(name,args) && lua_isboolean(L,-1) && lua_toboolean(L,-1);
    }
    // Both the game and reference VM expose lua_next and lua_rawget. They
    // disagree on the array length ABI and on the result for a sparse array.
    // A truncated roster would silently retire squads still on the field.
    size_t arrayCount(size_t limit,bool withHeld=false) {
        Stack frame(L);
        const int table=frame.top;
        size_t count=0,last=0;
        lua_pushnil(L);
        while(lua_next(L,table)) {
            if(lua_type(L,-2)==LUA_TNUMBER) {
                const double key=lua_tonumber(L,-2);
                if(!(key>=1 && key<=double(limit)) || key!=double(size_t(key)) ||
                   lua_type(L,-1)!=LUA_TNUMBER || ++count>limit) return limit+1;
                last=std::max(last,size_t(key));
            } else {
                if(!withHeld || lua_type(L,-2)!=LUA_TSTRING || !lua_isboolean(L,-1)) return limit+1;
                lua_pushliteral(L,"held");
                if(!lua_rawequal(L,-1,-3)) return limit+1;
                lua_pop(L,1);
            }
            lua_pop(L,1);
        }
        return count==last?count:limit+1;
    }
    bool read(uint32_t slot,std::vector<Unit>& units,const char* operation="K5Control20_Roster") {
        Stack frame(L);
        if(!call(operation,{battle}) || !lua_istable(L,-1)) return false;
        const size_t count=arrayCount(4096);
        if(count>4096) return false;
        for(int i=1;i<=int(count);++i) {
            lua_rawgeti(L,-1,i);
            const auto v=lua_tonumber(L,-1);
            if(lua_type(L,-1)!=LUA_TNUMBER || !(v>=1 && v<=4096) || v!=uint32_t(v) ||
               (!units.empty() && units.back().id>=uint32_t(v))) return false;
            units.push_back({uint32_t(v),slot});
            lua_pop(L,1);
        }
        return true;
    }
    bool live() const {
        return battle && host.ready() && host.view().phase==Phase::Fight && host.view().starts==battle;
    }
    bool submit(const Move& m) {
        // A flag itself can occupy a blocked cell. Capturing uses an
        // actual target entity, with the path resolved by the game.
        if(terrain && (m.action==Action::Move || m.action==Action::AttackMove) &&
           !terrain->open(m.x,m.z)) return false;
        return live() && acceptedCall("K5Control20_Submit",{battle,m.squad,uint32_t(m.action),m.x,m.z});
    }
public:
    Battle20(lua_State* state,Leader& leader):L(state),host(leader) {
        expect(L!=nullptr,"no simulation context");
    }
    Battle20(const Battle20&)=delete;
    Battle20& operator=(const Battle20&)=delete;
    // Explicit release before the host disposes its VM or leaves a battle.
    bool bound() const { return battle!=0; }
    enum class Selection { Allowed, Partner, Unavailable };
    // Called by the engine before a *stock* order to the live selection.
    // A mixed order is denied as a whole. Never replay it after reconnecting.
    Selection selected() {
        std::vector<Unit> units;
        if(!live() || !read(host.view().slot,units,"K5Control34_Selected")) return Selection::Unavailable;
        const auto& rows=host.view().rows;
        for(const auto& selectedUnit:units) {
            const auto row=rows.find(selectedUnit.id);
            if(row==rows.end() || !row->second.active) return Selection::Unavailable;
            if(row->second.owner) return Selection::Partner;
        }
        return Selection::Allowed;
    }
    bool release() {
        if(!battle) return true;
        if(!acceptedCall("K5Control20_Release",{battle})) return false;
        terrain.reset();
        battle=0;
        return true;
    }
private:
    bool bind(Bytes save,uint32_t slot,uint32_t halfX,uint32_t halfZ,bool mapped) {
        if(battle || !host.ready() || host.view().phase!=Phase::Map || host.view().starts>=1000000) return false;
        auto map=mapOnly(host.view().raw);
        if(!matchesKauravaBattle(map,inspect(save,Campaign::KauravaV))) return false;
        const auto token=uint32_t(host.view().starts+1);
        const auto& field=detail::fields26[map.target];
        if(!mapped && map.target<31) return false;
        const auto layout=mapped?(field.schema==detail::BattleSchema::Tables?1u:2u):0u;
        if(!acceptedCall("K5Control20_Bind",{slot,map.target,token,halfX,halfZ,layout})) return false;
        battle=token;
        try {
            std::vector<Unit> units;
            if(read(slot,units) && host.begin(save,slot,units)) return true;
        } catch(...) { release(); throw; }
        release();
        return false;
    }
public:
    // The old unmapped adapter is limited to the five original K5 fixtures.
    bool begin(Bytes save,uint32_t slot,uint32_t halfX,uint32_t halfZ) {
        return bind(save,slot,halfX,halfZ,false);
    }
    bool beginMapped(Bytes save,uint32_t slot,Terrain20 grid) {
        if(mapOnly(host.view().raw).target!=grid.territory() ||
           !bind(save,slot,grid.halfX(),grid.halfZ(),true)) return false;
        terrain=std::move(grid);
        return true;
    }
    // Call before processing inputs on a roster change. Only the authoritative
    // producer may supply an explicit controller. Otherwise alternate broods.
    using Requester=std::function<std::optional<uint32_t>(uint32_t)>;
    bool refresh(const Requester& requester={}) {
        if(!live()) return false;
        const auto& s=host.view();
        std::vector<Unit> units;
        if(!read(s.slot,units)) return false; // a failed read is not an empty army
        std::set<uint32_t> observed;
        std::vector<std::pair<Unit,uint32_t>> additions;
        for(auto u:units) {
            observed.insert(u.id);
            auto it=s.rows.find(u.id);
            if(it!=s.rows.end()) {
                if(!it->second.active) return false;
                continue;
            }
            auto role=requester?requester(u.id):std::optional<uint32_t>{};
            if(role && *role>1) return false;
            additions.emplace_back(u,role.value_or(u.id%2));
        }
        if(s.rows.size()+additions.size()>4096) return false;
        for(const auto& item:s.rows)
            if(item.second.active && !observed.count(item.first) && !host.retire({item.first,s.slot})) return false;
        for(const auto& a:additions) if(!host.spawn(a.first,a.second)) return false;
        return true;
    }
    std::optional<Points23> points() {
        Stack frame(L);
        if(!live() || !call("K5Points23_Sample",{battle}) || !lua_istable(L,-1)) return {};
        const size_t count=arrayCount(256*5);
        if(count%5 || count>256*5) return {};
        Points23 next;
        int index=0;
        while(index<int(count)) {
            uint32_t values[5];
            for(auto& out:values) {
                lua_rawgeti(L,-1,++index);
                const auto n=lua_tonumber(L,-1);
                if(lua_type(L,-1)!=LUA_TNUMBER || !(n>=0 && n<=254) || n!=uint32_t(n)) return {};
                out=uint32_t(n);
                lua_pop(L,1);
            }
            Point23 point{values[0],values[1],values[2],values[3],values[4]};
            try { validatePoint23(point,next.empty()?nullptr:&next.back()); }
            catch(const std::invalid_argument&) { return {}; }
            next.push_back(point);
        }
        return next;
    }
    // Intel is supplementary. Missing or invalid visibility must clear
    // previous contacts, while the rest of a valid frame remains useful.
    Contacts35 contacts() {
        Stack frame(L);
        if(!live() || !call("K5Intel35_Sample",{battle}) || !lua_istable(L,-1)) return {};
        const size_t count=arrayCount(MaxContacts35*3);
        if(count%3 || count>MaxContacts35*3) return {};
        Contacts35 next;
        int index=0;
        while(index<int(count)) {
            uint32_t values[3];
            for(auto& out:values) {
                lua_rawgeti(L,-1,++index);
                const double n=lua_tonumber(L,-1);
                if(lua_type(L,-1)!=LUA_TNUMBER || !(n>=0 && n<=254) || n!=uint32_t(n)) return {};
                out=uint32_t(n);
                lua_pop(L,1);
            }
            Contact35 contact{values[0],values[1],values[2]};
            try { validateContact35(contact,next.empty()?nullptr:&next.back()); }
            catch(const std::invalid_argument&) { return {}; }
            if(terrain && !terrain->inside(contact.x,contact.z)) return {};
            next.push_back(contact);
        }
        return next;
    }
    // One observation on the host simulation thread. A rejected SCAR read
    // must not clear a partner's last valid squad, commander or point data.
    std::optional<bool> held() {
        Stack frame(L);
        if(!live() || !call("K5Control27_Held",{battle}) || !lua_isboolean(L,-1)) return {};
        return lua_toboolean(L,-1)!=0;
    }
    std::optional<Scene24> sample() {
        Stack frame(L);
        if(!live() || !call("K5Control20_Sample",{battle}) || !lua_istable(L,-1)) return {};
        const size_t count=arrayCount(2+4096*6,true);
        if(count<2 || (count-2)%6 || count>2+4096*6) return {};
        int index=0;
        auto number=[&](uint32_t& out) {
            lua_rawgeti(L,-1,++index);
            const double n=lua_tonumber(L,-1);
            if(lua_type(L,-1)!=LUA_TNUMBER || !(n>=0 && n<=UINT32_MAX) || n!=uint32_t(n)) return false;
            out=uint32_t(n);
            lua_pop(L,1);
            return true;
        };
        Scene24 next;
        lua_pushliteral(L,"held");
        lua_rawget(L,-2);
        if(!lua_isnil(L,-1) && !lua_isboolean(L,-1)) return {};
        next.held=lua_toboolean(L,-1)!=0;
        lua_pop(L,1);
        if(!number(next.tyrant.hp) || !number(next.tyrant.maximum) || !next.tyrant.header()) return {};
        while(index<int(count)) {
            Reading r{};
            if(!number(r.id) || !number(r.kind) || !number(r.x) || !number(r.z) ||
               !number(r.hp) || !number(r.maximum)) return {};
            try { validateReading(host.view(),r,next.units.empty()?0:next.units.back().id); }
            catch(const std::invalid_argument&) { return {}; }
            next.units.push_back(r);
        }
        auto flags=points();
        if(!flags) return {};
        next.points=std::move(*flags);
        if(!next.held) next.contacts=contacts();
        if(next.held && (next.tyrant.visible() || !next.units.empty() || !next.points.empty())) return {};
        return next;
    }
    Submit receiver() { return [this](const Move& m){return submit(m);}; }
};
}
