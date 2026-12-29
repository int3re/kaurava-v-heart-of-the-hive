// Recorded .cmp in memory, local host/guest transport, simulated next battle.
// No save bytes, labels or paths in diagnostics. No engine or Steam imports.
#include "battle20.hpp"
#include "save22.hpp"
extern "C" {
#include <lualib.h>
#include <lauxlib.h>
}
#include <iostream>

namespace {
using namespace vc;
using namespace vc::session19;
using vc::save22::Status;
constexpr uint32_t City = 34, Slot = 4;
constexpr Bytes Warriors = "k5_tyranids_squad_warrior";
constexpr Bytes HeroWings = "tyranids_hivetyrant_wings_research";

Str input() {
    Str line;
    expect(bool(std::getline(std::cin,line)),"missing checkpoint input");
    return lab17::bytes(line);
}

Bytes section(Bytes raw,Bytes name) {
    Reader in{raw};
    in.take(24);
    const auto state=Reader{in.next().data}.find("FOLDMMCS");
    return Reader{state.data}.find(name).data;
}

// This is the observed 0.19 first-victory layout, not a general save importer.
// DATAMMHG is empty here. The paid flag follows the blueprint in DATAMMPL.
Bytes verifyMap(Bytes raw,uint32_t target) {
    const auto cp=mapOnly(raw);
    expect(cp.selected==32 && cp.target==target && cp.wargear==std::vector<uint32_t>{3732},
           "unexpected Basin selection, target or purchased research");
    for(size_t i=0;i<cp.sites.size();++i)
        expect((cp.sites[i].owner==10)==(i==31 || i==32),"unexpected Tyranid territory");
    expect(cp.sites[31].strength==10 && cp.sites[32].strength==1 &&
           cp.sites[32].garrison.empty() && cp.sites[City].owner==3,"wrong home, Basin or city");
    Reader factions{section(raw,"DATAMMRA")};
    expect(factions.number()==11,"wrong faction count");
    factions.take(10*36);
    expect(factions.number()==425,"wrong influence after hiring");
    Reader promotions{section(raw,"DATAMMPR")};
    expect(promotions.number()==10 && promotions.number()==1,"missing first victory");
    for(int i=1;i<10;++i) expect(promotions.number()==0,"unexpected promotion");
    expect(promotions.tail.empty(),"unknown promotion suffix");
    Reader player{section(raw,"DATAMMPL")};
    expect(player.number()==10,"wrong player faction");
    player.take(17);
    expect(player.number()==1,"expected one guard slot");
    auto blueprint=player.text();
    expect(blueprint==Warriors && player.take(1)[0]==1,"missing or unhired Warrior guard");
    return blueprint;
}

// Change a byte in a disposable copy of a known section. Keep the recorded
// source immutable. A strategic target is never guessed by the actual client.
Str changed(const Str& source,Bytes tag,size_t offset,char value) {
    auto part=section(source,tag);
    expect(offset<part.size(),"fixture outside section");
    Str copy=source;
    copy.at(size_t(part.data()-source.data())+offset)=value;
    return copy;
}

void checkSaves(Leader& host,const Str& raw) {
    save22::StockSave saves;
    auto compare=[&](Bytes data,Status status) {
        const auto mark=saves.begin(host);
        expect(mark && saves.complete(host,*mark,data).status==status && !saves.busy(),
               "save transaction failed");
        expect(saves.complete(host,*mark,data).status==Status::Unknown,"repeated save receipt");
    };
    compare(raw,Status::Confirmed);
    compare(host.view().raw,Status::Confirmed);
    compare(Bytes(raw).substr(0,raw.size()-1),Status::Invalid);
    compare(changed(raw,"DATAMMWG",4,0),Status::Different);
    compare(changed(raw,"DATAMMPL",29+Warriors.size(),0),Status::Different);
    compare(changed(raw,"DATAMMRA",4+10*36,0),Status::Different);
    compare(changed(raw,"DATAMMPR",4,0),Status::Different);
}

void execute(lua_State* L,int load) {
    expect(load==0,"Lua fixture failed to load");
    if(lua_pcall(L,0,0,0)) {
        const char* message=lua_tostring(L,-1);
        throw std::runtime_error(message?message:"SCAR fixture failed");
    }
}
void script(lua_State* L,Bytes program) {
    execute(L,luaL_loadbuffer(L,program.data(),program.size(),"@checkpoint36"));
}

void world(lua_State* L,Bytes paid,bool late) {
    for(auto open:{luaopen_base,luaopen_table,luaopen_string,luaopen_math}) {
        open(L);
        lua_settop(L,0);
    }
    for(auto path:{"test_world20.lua","test_points23.lua","K5Brood.scar","K5Coop19.scar",
                   "K5Gear.scar","K5Escort.scar"})
        execute(L,luaL_loadfile(L,path));
    // The recorded fixture maps 3732 to wings. It is not a universal engine id.
    lua_pushlstring(L,paid.data(),paid.size());
    lua_setglobal(L,"paid36");
    lua_pushlstring(L,HeroWings.data(),HeroWings.size());
    lua_setglobal(L,"wings36");
    lua_pushboolean(L,int(late));
    lua_setglobal(L,"late36");
    script(L,R"lua(
        assert(K5Control34_Protocol==34 and not K5Control20.active and not K5Brood.active)
        assert(Test20_Setup(34))
        local p=World_GetPlayerAt(4)
        local army=Player_GetSquads(p)
        while table.getn(army)>2 do table.remove(army) end
        assert(army[1].name=="tyranids_squad_hive_tyrant_hg_dxp3")
        assert(K5Control20_Types[paid36]==4 and not K5Escort_Cost(paid36))
        assert(K5Escort_Cost("tyranids_squad_warrior")==4)
        function Spawn36()
            table.insert(army,{name=paid36,owner=Player_GetID(p)})
        end
        local forward=Command_SquadPos
        orders36=0
        function Command_SquadPos(player,group,cmd,pos)
            assert(group[1]==army[3] and group[1].name==paid36)
            assert(cmd==SCMD_AttackMove and pos.x==0 and pos.z==0)
            forward(player,group,cmd,pos)
            orders36=orders36+1
        end
        if not late36 then Spawn36() end
        -- Exercise both stock engine orderings, before and after the SCAR rule.
        RS_Complete=2
        local active=late36
        local calls=0
        function Player_GetResearchState(player,key)
            assert(Player_GetID(player)==Player_GetID(p))
            if active and key==wings36 then return RS_Complete end
            return 0
        end
        function MetaMap_UpdatePlayerWargear(player)
            assert(not active and Player_GetID(player)==Player_GetID(p))
            calls=calls+1
            active=true
        end
        local pending
        function Rule_AddOneShot(callback,delay)
            assert(not pending and delay==1)
            pending=callback
        end
        function print() end
        K5Gear_Init()
        K5Gear_Init()
        assert(pending==K5Gear_Check and K5Gear.slot==4)
        pending()
        assert(K5Gear.checked)
        K5Gear_Report(p)
        local count,flags=K5Gear_States(p)
        assert(count==1 and flags=="0000010000")
        assert(calls==(late36 and 0 or 1))
        assert(table.getn(army)==(late36 and 2 or 3))
    )lua");
}

void rehearse(const Str& raw,const Str& city,const Str& other,const Str& grid,bool late) {
    const Link link{late?102u:101u,11,22,Str(64,'a'),"tyranids_race"};
    Leader host(link,raw);
    Partner peer(link);
    auto pair=[&] {
        auto hello=host.receive(link.guest,peer.join(),{});
        auto ack=peer.receive(link.host,hello);
        peer.receive(link.host,host.receive(link.guest,ack,{}));
        expect(host.ready() && peer.ready() && host.view().raw==peer.view().raw,"pairing failed");
    };
    pair();
    const auto& clean=host.view().raw;
    expect(clean!=raw && clean.find("DATASGFI")==Str::npos &&
           save22::sections(raw)==save22::sections(peer.view().raw),"strategic data changed or leaked labels");
    verifyMap(peer.view().raw,UINT32_MAX);
    checkSaves(host,raw);
    expect(host.view().rows.empty() && !host.begin(city,Slot,{}),"attack started before selection");
    // All ten strategy blocks are kept. Only the pending target is synthetic.
    auto next=clean;
    const auto sites=section(clean,"DATAMMTR");
    Str target;
    word(target,City);
    // readK5Sites has already validated the 14 bytes following this field.
    next.replace(size_t(sites.data()-clean.data())+sites.size()-18,4,target);
    expect(host.prepare(host.view().serial,next),"host could not prepare city");
    pair();
    auto name=verifyMap(peer.view().raw,City);
    std::unique_ptr<lua_State,decltype(&lua_close)> vm(lua_open(),lua_close);
    expect(bool(vm),"Lua 5.0.3 unavailable");
    world(vm.get(),name,late);
    Battle20 battle(vm.get(),host);
    Terrain20 ground("4p_k5_breakwater",grid);
    expect(!battle.beginMapped(other,Slot,ground) && !battle.bound(),"accepted a different mission");
    expect(battle.beginMapped(city,Slot,ground) && battle.bound(),"city deployment failed");
    if(late) {
        expect(host.view().rows.empty() && battle.refresh() && host.view().rows.empty(),"invented a guard");
        script(vm.get(),"Spawn36()");
    }
    expect(battle.refresh() && battle.refresh(),"unable to refresh guard");
    peer.receive(link.host,host.publish());
    auto checkGuard=[&] {
        auto frame=battle.sample();
        expect(frame && !frame->held && frame->units.size()==1,"invalid guard sample");
        peer.receive(link.host,host.observe(*frame));
        expect(peer.view().rows.size()==1 && peer.view().rows.at(1).owner==1 &&
               peer.army().size()==1 && peer.army()[0].kind==4 && peer.army()[0].id==1 &&
               peer.tyrant().hp==5000 && peer.tyrant().maximum==5000,"wrong army or commander ownership");
    };
    checkGuard();
    script(vm.get(),"assert(Test34_Choose(1,2))");
    expect(battle.selected()==Battle20::Selection::Allowed,"commander or builder blocked");
    script(vm.get(),"assert(Test34_Choose(1,3))");
    expect(battle.selected()==Battle20::Selection::Partner &&
           !host.localMove(1,127,127,battle.receiver()),"host used the partner guard");
    const auto order=peer.move(1,127,127,Action::AttackMove);
    peer.receive(link.host,host.receive(link.guest,order,battle.receiver()));
    host.receive(link.guest,order,battle.receiver());
    expect(!peer.waiting(1) && host.view().applied==1,"lost or repeated Warrior command");
    expect(host.lost(link.guest,host.view().connection),"disconnect failed");
    peer.lost();
    pair();
    verifyMap(peer.view().raw,City);
    checkGuard();
    bool refused=false;
    try { host.receive(link.guest,order,battle.receiver()); }
    catch(const std::invalid_argument&) { refused=true; }
    expect(refused && host.view().applied==1,"stale order replayed");
    script(vm.get(),R"lua(
        assert(orders36==1)
        local army=Player_GetSquads(World_GetPlayerAt(4))
        army[3].hp=0
    )lua");
    expect(battle.refresh() && battle.refresh(),"retire dead guard");
    peer.receive(link.host,host.publish());
    const auto empty=battle.sample();
    expect(empty && empty->units.empty() && empty->tyrant.visible(),"recycled dead guard");
    peer.receive(link.host,host.observe(*empty));
    expect(peer.army().empty() && !peer.view().rows.at(1).active,"dead guard still shown");
    refused=false;
    try { peer.move(1,127,127); }
    catch(const std::invalid_argument&) { refused=true; }
    expect(refused && host.view().applied==1,"dead guard accepted a command");
    expect(battle.release() && host.finish() && !host.advance(raw),"replayed pre-battle save");
    script(vm.get(),"assert(not K5Control20.active and not K5Control20_Submit(1,1,1,127,127))");
}
}

int main() try {
    static_assert(sizeof(void*)==8 && sizeof(lua_Number)==8,"Win64 and Lua double required");
    const auto raw=input(), city=input(), other=input(), grid=input();
    verifyMap(raw,UINT32_MAX);
    for(bool late:{false,true}) rehearse(raw,city,other,grid,late);
    std::cout<<"CHECKPOINT36 PASS recorded=31+32 influence=425 promotion=1 wings=3732 hired=warrior"
             <<" | simulated city immediate+delayed, guest=1, reconnect, stale orders and dead guard rejected\n";
    return 0;
} catch(const std::exception& e) {
    std::cerr<<"checkpoint36: "<<e.what()<<'\n';
    return 1;
}
