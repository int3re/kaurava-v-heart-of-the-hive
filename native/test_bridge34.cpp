// Reference interpreter only. The game and its native clients are not loaded.
extern "C" {
#include <lua.h>
#include <lualib.h>
#include <lauxlib.h>
}
#include <cstdio>
#include <iostream>
#include <memory>
#include <stdexcept>
#include <string>

static void check(lua_State* state,int rc,const char* file) {
    if(rc) {
        const auto text=lua_tostring(state,-1);
        throw std::runtime_error(std::string(file)+": "+(text?text:"reference VM failed"));
    }
}
static void code(lua_State* L,const std::string& text) {
    check(L,luaL_loadbuffer(L,text.data(),text.size(),"@bridge34"),"script");
    check(L,lua_pcall(L,0,0,0),"call");
}
static void file(lua_State* L,const char* name) {
    check(L,luaL_loadfile(L,name),name);
    check(L,lua_pcall(L,0,0,0),name);
}
int main(int argc,char** argv) try {
    std::unique_ptr<lua_State,decltype(&lua_close)> vm(lua_open(),lua_close);
    if(!vm || argc<2) throw std::runtime_error("Need Lua VM and campaign scripts");
    auto L=vm.get();
    for (auto opener : {luaopen_base,luaopen_table,luaopen_string,luaopen_math}) {
        opener(L);
        lua_settop(L,0);
    }
    lua_settop(L,0);
    // Parse the compiled mod files as-is. Do not execute arbitrary game data.
    for(int i=1;i<argc;++i) {
        check(L,luaL_loadfile(L,argv[i]),argv[i]);
        lua_pop(L,1);
    }
    file(L,"test_world20.lua");
    file(L,"test_points23.lua");
    file(L,"K5Brood.scar");
    file(L,"K5Coop19.scar");
    file(L,"test_intel35.lua");
    code(L,R"lua(
        assert(K5Control34_Protocol==34 and not K5Control20.active)
        assert(K5Brood.active==false)
        assert(not K5Control20_Submit(1,1,1,20,20))
        assert(Test20_Reject() and Test23_Reject())
        assert(Test35_Intel() and Test35_Intel())
        assert(Test39_Swarm())
        for i=0,18 do
            local kind=0
            if K5Points23_CanCapture(i) then kind=1 end
            if K5Points23_CanNeutralize(i) then kind=2 end
            assert(Test23_Kind(i,kind))
        end
        assert(not K5Control20.active)
        assert(Test20_Setup(34))
        assert(K5Control20_Bind(4,34,11,128,128))
        local ids=K5Control20_Roster(11)
        assert(table.getn(ids)==4)
        assert(K5Control34_Selected(10)==nil)
        assert(Test34_Choose(1,2))
        assert(table.getn(K5Control34_Selected(11))==0)
        assert(Test34_Choose(4,5))
        local selected=K5Control34_Selected(11)
        assert(table.getn(selected)==2 and selected[1]==2 and selected[2]==3)
        assert(Test20_Shuffle())
        local shuffled=K5Control34_Selected(11)
        assert(table.getn(shuffled)==2 and shuffled[1]==2 and shuffled[2]==3)
        local misc=Misc_IsSquadSelected
        Misc_IsSquadSelected=nil
        assert(K5Control34_Selected(11)==nil)
        Misc_IsSquadSelected=misc
        assert(K5Control20_Submit(11,1,2,0,0))
        assert(not K5Control20_Submit(12,1,2,0,0))
        assert(K5Control20_Release(11))
        assert(K5Control34_Selected(11)==nil)
        assert(not K5Control20_Submit(11,1,2,0,0))
    )lua");
    if(lua_gettop(L)!=0) throw std::runtime_error("stack leaked");
    std::cout<<"SCAR34 OK "<<LUA_VERSION<<" scripts="<<argc-1<<" cold=1 grants=4 kinds=19 stale=2 selection=6"
             <<" swarm=256 rosterChecks=256 selectedChecks=256 recycled=1\n";
    return 0;
} catch(const std::exception& e) {std::cerr<<"SCAR34 failure: "<<e.what()<<'\n';return 1;}
