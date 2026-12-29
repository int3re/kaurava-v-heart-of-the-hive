// Network integration checks. No SDK runtime, account, Steam calls or game.
// Two separate processes, a loopback-only socket and synthetic friend IDs.
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <winsock2.h>
#include <ws2tcpip.h>
#include "movie21.hpp"
#include "panel25.hpp"
#include "save22.hpp"
#ifdef K5_WITH_LUA
#include "campaign27.hpp"
extern "C" {
#include <lualib.h>
#include <lauxlib.h>
}
#endif
#include <iostream>
#include <deque>
#include <fstream>
#include <thread>
#include <chrono>
#include <filesystem>
#include <functional>
#include <cstring>
#include <cmath>

using namespace vc::session19;
using vc::Phase;
namespace {
void check(bool ok,const char* why) { if(!ok) throw std::runtime_error(why); }
template<class Action>
void rejected(Action action) {
    try { action(); } catch(const std::invalid_argument&) { return; }
    throw std::runtime_error("expected rejection");
}
Str readFile(const std::filesystem::path& path) {
    std::ifstream input(path,std::ios::binary);
    check(input.good(),"missing fixture");
    return {std::istreambuf_iterator<char>(input),std::istreambuf_iterator<char>()};
}
CSteamID user(uint32_t n) { return CSteamID(n,k_EUniversePublic,k_EAccountTypeIndividual); }
const Peer a=user(101).ConvertToUint64(), b=user(202).ConvertToUint64(), other=user(303).ConvertToUint64();

struct Socket {
    SOCKET handle=INVALID_SOCKET;
    Socket()=default;
    Socket(const Socket&)=delete;
    void close() {
        if(handle!=INVALID_SOCKET) closesocket(handle);
        handle=INVALID_SOCKET;
    }
    ~Socket() { close(); }
    void open() {
        close();
        handle=socket(AF_INET,SOCK_STREAM,IPPROTO_TCP);
        check(handle!=INVALID_SOCKET,"socket");
    }
    static sockaddr_in local(unsigned short port) {
        sockaddr_in addr{};
        addr.sin_family=AF_INET;
        addr.sin_addr.s_addr=htonl(INADDR_LOOPBACK);
        addr.sin_port=htons(port);
        return addr;
    }
    unsigned short listenLocal() {
        open();
        auto addr=local(0);
        check(::bind(handle,reinterpret_cast<sockaddr*>(&addr),sizeof(addr))==0,"bind");
        int len=sizeof(addr);
        check(::getsockname(handle,reinterpret_cast<sockaddr*>(&addr),&len)==0 &&
              ::listen(handle,1)==0,"listen");
        return ntohs(addr.sin_port);
    }
    void limits() {
        DWORD t=12000;
        for(int opt:{SO_RCVTIMEO,SO_SNDTIMEO})
            check(setsockopt(handle,SOL_SOCKET,opt,reinterpret_cast<const char*>(&t),sizeof(t))==0,"timeout");
        BOOL enabled=TRUE;
        check(setsockopt(handle,IPPROTO_TCP,TCP_NODELAY,reinterpret_cast<const char*>(&enabled),
              sizeof(enabled))==0,"latency");
    }
    void acceptLocal(Socket& listener) {
        close();
        sockaddr_in addr{};
        int size=sizeof(addr);
        handle=::accept(listener.handle,reinterpret_cast<sockaddr*>(&addr),&size);
        check(handle!=INVALID_SOCKET && ntohl(addr.sin_addr.s_addr)==INADDR_LOOPBACK,"accept");
        limits();
    }
    void dial(unsigned short port) {
        open();
        auto addr=local(port);
        check(::connect(handle,reinterpret_cast<sockaddr*>(&addr),sizeof(addr))==0,"connect");
        limits();
    }
    void transfer(char* buffer,size_t size,bool writing) {
        while(size) {
            // Fragment headers and bodies to exercise short writes and reads.
            int cap=static_cast<int>(std::min<size_t>(size,writing?197:107));
            int n=writing ? ::send(handle,buffer,cap,0) : ::recv(handle,buffer,cap,0);
            check(n>0,"peer disconnected or timed out");
            size-=n; buffer+=n;
        }
    }
    void put(Str payload) {
        check(!payload.empty() && payload.size()<=MaxPacket,"send length");
        uint32_t length=htonl(uint32_t(payload.size()));
        transfer(reinterpret_cast<char*>(&length),4,true);
        transfer(payload.data(),payload.size(),true);
    }
    Str get() {
        uint32_t header=0;
        transfer(reinterpret_cast<char*>(&header),4,false);
        size_t length=ntohl(header);
        check(length>0 && length<=MaxPacket,"receive length");
        Str payload(length,'\0');
        transfer(payload.data(),length,false);
        return payload;
    }
};

struct Friends {
    Peer remote;
    Socket& socket;
    bool allow=true;
    int GetFriendCount(int flags) const { return (flags==k_EFriendFlagImmediate && allow)?1:0; }
    CSteamID GetFriendByIndex(int i,int flags) const {
        check(i==0 && GetFriendCount(flags)==1,"wrong list");
        return CSteamID(remote);
    }
    EPersonaState GetFriendPersonaState(CSteamID) const { return k_EPersonaStateOnline; }
    const char* GetFriendPersonaName(CSteamID who) const {
        return who.ConvertToUint64()==remote?"Север":"";
    }
    EFriendRelationship GetFriendRelationship(CSteamID who) const {
        return allow && who.ConvertToUint64()==remote?k_EFriendRelationshipFriend:k_EFriendRelationshipNone;
    }
    bool InviteUserToGame(CSteamID who,const char* code) {
        check(who.ConvertToUint64()==remote && remote==b,"wrong invitation target");
        socket.put(code);
        return true;
    }
};

struct Message {
    Str text;
    int m_nChannel=Channel;
    SteamNetworkingIdentity m_identityPeer;
    int m_cbSize;
    const void* m_pData;
    int& count;
    Message(Str s,Peer sender,int& total):text(std::move(s)),m_identityPeer(identity(sender)),
            m_cbSize(int(text.size())),m_pData(text.data()),count(total) { ++count; }
    void Release() { --count; delete this; }
};
struct Messages {
    Peer remote;
    Socket socket;
    int outstanding=0;
    bool armed=false,drop=false,duplicate=false,rejectQueue=false;
    Str buffered;
    Peer sender;
    size_t maps=0,maxCompact=0;
    Submit submit;
    int delay=0;
    explicit Messages(Peer id):remote(id),sender(id) {}
    bool AcceptSessionWithUser(const SteamNetworkingIdentity& id) { return id.GetSteamID64()==remote; }
    bool CloseChannelWithUser(const SteamNetworkingIdentity& id,int channel) {
        check(channel==Channel && id.GetSteamID64()==remote,"wrong session closed");
        socket.close(); return true;
    }
    EResult SendMessageToUser(const SteamNetworkingIdentity& id,const void* bytes,uint32 length,int flags,int channel) {
        check(channel==Channel && flags==k_nSteamNetworkingSend_Reliable &&
              id.GetSteamID64()==remote,"unsupported transport mode");
        Str s(static_cast<const char*>(bytes),length);
        if(s.rfind("INV17 ",0)==0) {
            ++maps;
            check(s.find(hex("DATASGFI"))==Str::npos,"save metadata sent");
        }
        if(s.rfind("STATE17 ",0)==0) {
            check(s.find(hex("Relic Chunky"))==Str::npos,"resent map");
            maxCompact=std::max(maxCompact,s.size());
        }
        if(rejectQueue) { rejectQueue=false; return k_EResultFail; }
        if(drop) { drop=false; return k_EResultOK; }
        if(delay) std::this_thread::sleep_for(std::chrono::milliseconds(delay));
        socket.put(s);
        if(duplicate) { duplicate=false; socket.put(s); }
        return k_EResultOK;
    }
    int ReceiveMessagesOnChannel(int channel,Message** out,int count) {
        check(channel==Channel && count==1,"wrong receive channel");
        if(!armed) return 0;
        armed=false;
        auto s=buffered.empty()?socket.get():std::exchange(buffered,{});
        *out=new Message(std::move(s),sender,outstanding);
        return 1;
    }
};
using Endpoint=SteamEndpoint<Messages,Friends,Message>;
#include "test_front21.hpp"

using TestUI=Front<Endpoint,Friends>;
void pumpOne(TestUI& ui,vc::party21::Movie& movie,Messages& net,
             std::vector<Move>& events,uint64_t now) {
    net.armed=true;
    ui.tick(now,[&](const Move& move){
        if(!net.submit || !net.submit(move)) return false;
        events.push_back(move);
        return true;
    });
    check(movie.paint(ui.view()) && ui.view().page!=Page::Lost,"unexpected menu disconnect");
    check(net.outstanding==0 && !net.armed,"message lifetime");
}

#include "test_save22.hpp"
#include "test_controls25.hpp"
#include "test_intel35.hpp"
#include "test_board25.hpp"

#ifdef K5_WITH_LUA
struct LocalLua27 {
    static lua_State* create() {
#if defined(LUA_VERSION_NUM) && LUA_VERSION_NUM >= 501
        return luaL_newstate();
#else
        return lua_open();
#endif
    }
    std::unique_ptr<lua_State,decltype(&lua_close)> state{create(),lua_close};
    LocalLua27() {
        auto L=state.get();
        check(L!=nullptr,"no reference Lua state");
#if defined(LUA_VERSION_NUM) && LUA_VERSION_NUM >= 501
        luaL_openlibs(L);
#else
        for(auto opener:{luaopen_base,luaopen_table,luaopen_string,luaopen_math}) {
            opener(L);
            lua_settop(L,0);
        }
#endif
#ifdef K5_PACKED_SCAR34
        for(auto path:{"test_world20.lua","test_points23.lua","K5Brood.scar","K5Coop19.scar"})
#else
        for(auto path:{"test_world20.lua","test_points23.lua","K5Brood.scar","K5Points23.scar","K5Control20.scar"})
#endif
            if(luaL_loadfile(L,path) || lua_pcall(L,0,0,0)) throw std::runtime_error(lua_tostring(L,-1));
        run("Test20_Reject");
        run("Test23_Reject");
        for(int i=0;i<=18;++i) run("Test23_Kind",i,captureKind23(i)?1:neutralizeKind23(i)?2:0);
    }
    void run(const char* name,int a1=0,int a2=0) {
        auto L=state.get();
        check(lua_gettop(L)==0,"leaked stack values");
        lua_getglobal(L,name);
        lua_pushnumber(L,a1);
        lua_pushnumber(L,a2);
        if(lua_pcall(L,2,1,0)) throw std::runtime_error(lua_tostring(L,-1));
        check(lua_toboolean(L,-1)!=0,name);
        lua_pop(L,1);
    }
};
struct SimWorld : LocalLua27 {
    Battle20 battle;
    explicit SimWorld(Leader& leader):battle(state.get(),leader) {}
};
#endif

void host(const Str& build,const std::filesystem::path& fixtures,int rounds) {
    Socket listener;
    std::cout<<listener.listenLocal()<<std::endl;
    Messages pipe(b);
    pipe.socket.acceptLocal(listener);
    Friends friends{b,pipe.socket};
    Endpoint ep(pipe,friends,user(101));
    auto map=readFile(fixtures/"first.cmp");
    auto battle=readFile(fixtures/"city.sav");
    auto next=readFile(fixtures/"second.cmp");
    auto masts=readFile(fixtures/"masts.sav");
    auto home=readFile(fixtures/"home.cmp");
    check(!ep.inviteFriend(other,100,build,map),"unexpected friend");
    Services services{true,true,true,true,[](Bytes name){return name=="ContinueCampaign";},[]{return 100; }};
    Front<Endpoint,Friends> ui(ep,friends,user(101),build,services);
    Screen21 frontScreen,mapScreen;
    vc::party21::Movie start(Surface::Main,frontScreen.binding()), globe(Surface::Map,mapScreen.binding());
    check(start.bind(ui.view()) && ui.command(Surface::Main,"K5Party","ContinueCampaign",1)
          && start.paint(ui.view()),"continue failed");
    frontScreen.one("Mode");
    check(ui.command(Surface::Main,"K5Party","Host",2) && start.paint(ui.view()) && start.detach() &&
          ui.mapLoaded(home,"tyranids_race") && globe.bind(ui.view()) &&
          mapScreen.fields.at("_root.K5Roster.Title.text")=="Север","invalid friend");
    frontScreen.one(""); mapScreen.one("Roster");
    check(ui.command(Surface::Map,"K5Party","Invite",3) && globe.paint(ui.view()) &&
          ui.view().page==Page::Waiting && ui.blocksTurns(),"invitation failed");
    mapScreen.one("Waiting");
    check(!ep.inviteFriend(b,101,build,map),"second guest");
    SteamNetworkingMessagesSessionRequest_t request{};
    request.m_identityRemote=identity(other);
    check(!ep.request(request),"accepted stranger");
    request.m_identityRemote=identity(b);
    check(ep.request(request),"expected guest");
    std::vector<Move> moves;
    auto& leader=*ep.leader();
    uint64_t stamp=4;
    auto tick=[&]{ pumpOne(ui,globe,pipe,moves,++stamp); };
    auto publish=[&]{
        ui.update(++stamp);
        check(globe.paint(ui.view()) && ep.publish(),"publish");
    };
    pipe.buffered="JOIN26 "+invite(leader.parties());
    pipe.sender=other; tick(); pipe.sender=b;
    check(!ep.ready() && pipe.maps==0,"map disclosure");
    tick(); tick();
    check(globe.paint(ui.view()) && ui.view().page==Page::Linked && ui.controlsMap(),"host approval");
    mapScreen.one("Linked");
    auto summary=[&]{ return leader.view().serial; };
    StockSave save;
    auto stale=save.begin(leader).value();
    auto firstSerial=summary();
    check(mapOnly(leader.view().raw).target==UINT32_MAX && !leader.begin(battle,4,{}) &&
          !leader.prepare(firstSerial,home) && !leader.prepare(firstSerial,battle) &&
          !leader.prepare(firstSerial-1,map) && summary()==firstSerial,"provisional attack");
    pipe.buffered="PREPARE 34"; tick();
    check(summary()==firstSerial && leader.prepare(firstSerial,map) &&
          !leader.prepare(firstSerial,home) && !leader.begin(battle,4,{}),"target confirmation");
    publish();
    mapScreen.one("Waiting");
    tick();
    check(ui.controlsMap() && leader.view().starts==0 && leader.view().connection==2 &&
          mapOnly(leader.view().raw).target==34,"wrong starting province");
    check(save.complete(leader,stale,home).status==Status::Stale,"stale save from the previous selection");
    auto serial=summary();
    pipe.buffered="START"; tick();
    check(summary()==serial && !leader.begin(masts,4,{{10,4},{11,4}}),"unauthorised start");
#ifdef K5_WITH_LUA
    SimWorld world(leader);
    world.run("Test20_Setup",34);
    check(!world.battle.begin(masts,4,128,96) && !world.battle.begin(battle,2,128,96),"wrong map or slot");
    check(world.battle.begin(battle,4,128,96),"city");
    pipe.submit=world.battle.receiver();
#else
    check(leader.begin(battle,4,{{4,4},{90,7},{1,4},{3,4},{2,4}}),"city");
    pipe.submit=[](const Move&){ return true; };
#endif
    check(!save.begin(leader),"campaign save during battle");
    check(!leader.localMove(1,1,1,pipe.submit) && !leader.localMove(2,2,9,{}) &&
          leader.localMove(2,2,9,pipe.submit),"local authority");
#ifdef K5_WITH_LUA
    world.run("Test20_Reinforce");
    check(world.battle.refresh() && world.battle.refresh(),"reinforcements");
    world.run("Test20_Block",1);
#else
    check(leader.spawn({5,4},1) && leader.retire({4,4}),"new units");
    pipe.submit=[](const Move&){ return false; };
#endif
    check(!leader.view().rows.at(4).active && leader.view().rows.size()==5,"stale roster");
    publish();
    const auto pending=summary();
    tick();
    check(moves.empty() && pending==summary() && leader.view().rows.at(5).sequence==0,"false receipt");
#ifdef K5_WITH_LUA
    world.run("Test20_Block",0);
#else
    pipe.submit=[](const Move&){ return true; };
#endif
    check(!ep.publishArmy({{{4,1,1,2,500,700}},{},{}}) &&
          !ep.publishArmy({{{5,1,1,2,711,700}},{},{}}) &&
          !ep.publishArmy({{{5,1,1,2,300,700},{5,2,1,1,100,200}},{},{}}) &&
          !ep.publishArmy({{},{},{1,0}}),"illegal observations");
    auto sample=[&](int stage) {
#ifdef K5_WITH_LUA
        world.run("Test24_Stage",stage);
        auto scene=world.battle.sample();
        check(scene && scene->units.size()==4 && scene->points.size()==5 &&
              ep.publishArmy(*scene),"army sample");
#else
        Scene24 scene{{{1,4,127,127,1000,1000},{2,1,127,127,1000,1000},{3,3,127,127,1000,1000},
                       {5,4,127,127,1260,1260}},
                      {{139,64,2,1,0},{127,127,1,stage==4?1u:0u,0},
                       {142,146,1,3,1},{147,168,1,2,0},{191,191,3,3,0}},{5000,5000}};
        if(stage==2) { scene.units.back()={5,4,191,64,542,1260}; scene.tyrant.hp=4001; }
        if(stage==3) { scene.units.back()={5,4,191,64,1802,2520}; scene.tyrant={5201,6500}; }
        if(stage==4) { scene.units.back()={5,4,191,64,1260,1260}; scene.tyrant={}; }
        check(ep.publishArmy(scene),"army sample");
#endif
    };
    sample(1);
    // Drop a state reply. Two deliveries of the same order must emit one event.
    pipe.drop=true;
    tick(); tick();
    check(moves.size()==1 && moves[0].action==Action::AttackMove && moves[0].squad==5 && moves[0].x==123 && moves[0].z==77,"duplicate move");
    sample(2);
    pipe.delay=1;
    for(int i=0;i<rounds;++i) {
        tick();
        check(moves.size()==size_t(i)+2 && moves.back().sequence==uint64_t(i+1) &&
              moves.back().squad==1 && moves.back().x==uint32_t(i%255),"ordered moves");
    }
    pipe.delay=0;
    check(pipe.socket.get()=="reconnect","rejoin requested");
    uint64_t before=leader.view().applied;
    auto obsolete="TRY26 2001 0 "+encode(Order{100,leader.view().connection,leader.view().revision,leader.view().fingerprint,
                            1,5,4,leader.view().rows.at(5).epoch,2,goal(4,4)});
    ui.connectionLost();
    check(globe.paint(ui.view()) && ui.blocksTurns(),"must not advance while waiting");
    mapScreen.one("Lost");
    pipe.socket.acceptLocal(listener);
    check(ui.command(Surface::Map,"K5Party","Retry",++stamp),"host retry");
    tick(); tick();
    check(globe.paint(ui.view()) && ui.view().page==Page::Linked && !ui.controlsMap(),
          "must not advance strategy from battle");
    mapScreen.one("Linked");
    pipe.buffered=obsolete; tick();
    sample(3);
    check(leader.view().applied==before && leader.view().starts==1,"replayed after reconnect");
    tick();
    check(moves.back().sequence==2 && moves.back().action==Action::Stop && moves.back().squad==5,"continued sequence");
    // The guest's first target disappears under fog before the command arrives.
#ifdef K5_WITH_LUA
    world.run("Test23_Hide",1);
#else
    pipe.submit=[](const Move&){return false;};
#endif
    tick();
    check(leader.view().rows.at(3).sequence==0,"hidden point accepted");
#ifdef K5_WITH_LUA
    world.run("Test23_Hide",0);
#else
    pipe.submit=[](const Move&){return true;};
#endif
    pipe.drop=true;
    tick(); tick();
    check(moves.size()==size_t(rounds)+3 && moves.back().action==Action::Capture &&
          moves.back().squad==3 && moves.back().x==127 && moves.back().z==127 &&
          moves.back().sequence==1,"capture missing or duplicated");
#ifdef K5_WITH_LUA
    world.run("Test23_Captured");
#endif
    sample(4);
    check(!ep.combat().token,"host gained a guest cursor");
    for(uint32_t id:{1u,3u,5u}) {
        tick();
        check(moves.back().action==Action::AttackMove && moves.back().squad==id &&
              moves.back().x==190 && moves.back().z==70,"wrong group member");
    }
    check(leader.view().rows.at(2).sequence==1 && leader.view().rows.at(3).sequence==2 &&
          leader.view().rows.at(5).sequence==3,"guest altered host unit or lost group order");
    check(!leader.prepare(summary(),next) && leader.finish() && !save.begin(leader),"finish"); publish();
#ifdef K5_WITH_LUA
    check(!world.battle.refresh() && world.battle.release(),"city release");
    world.run("Test20_Check",34,rounds);
#endif
    check(!leader.advance(home) && !leader.advance(map) && leader.advance(next) && !ui.controlsMap(),"advance"); publish();
    check(ui.view().page==Page::Waiting && ep.connected() && ui.blocksTurns() &&
          !save.begin(leader),"next map approval");
    mapScreen.one("Waiting");
    tick();
    check(ui.controlsMap() && ep.ready(),"unconfirmed second map");
    saveTest22(leader,fixtures);
    mapScreen.one("Linked");
#ifdef K5_WITH_LUA
    world.run("Test24_Empty");
    check(ep.ready() && world.battle.begin(masts,4,128,96),"masts");
#else
    check(ep.ready() && leader.begin(masts,4,{}),"masts");
#endif
    check(leader.view().rows.empty(),"unexpected free squads");
    publish();
#ifdef K5_WITH_LUA
    auto empty=world.battle.sample();
    check(empty && empty->units.empty() && ep.publishArmy(*empty),"missing solitary Tyrant");
#else
    check(ep.publishArmy({{},{},{4600,6500}}),"commander only");
#endif
#ifdef K5_WITH_LUA
    world.run("Test20_Reinforce");
    check(world.battle.refresh(),"recruit");
#else
    check(leader.spawn({1,4},1),"recruit");
#endif
    publish();
#ifdef K5_WITH_LUA
    auto recruited=world.battle.sample();
    check(recruited && recruited->units.size()==1 && ep.publishArmy(*recruited),"first recruit not visible");
#else
    check(ep.publishArmy({{{1,4,125,133,1260,1260}},{},{4600,6500}}),"first recruit");
#endif
    tick();
    check(moves.back().sequence==1 && moves.back().squad==1 && moves.back().z==254,"new battle order");
    check(leader.view().starts==2 && moves.size()==size_t(rounds)+7 && pipe.maps==4,"unexpected final state");
#ifdef K5_WITH_LUA
    check(world.battle.release(),"masts release");
    world.run("Test20_Check",35,rounds);
#endif
    check(pipe.socket.get()=="done" && globe.detach(),"guest completion");
    std::cout<<"HOST OK starts=2 moves="<<moves.size()<<" maps="<<pipe.maps
             <<" largestState="<<pipe.maxCompact<<" connection="<<leader.view().connection<<std::endl;
    ep.leave();
}

void guest(const Str& build,unsigned short port,int rounds) {
    Messages pipe(a);
    pipe.socket.dial(port);
    Friends friends{a,pipe.socket};
    Endpoint ep(pipe,friends,user(202));
    Str text=pipe.socket.get();
    GameRichPresenceJoinRequested_t event{};
    check(text.size()<sizeof(event.m_rgchConnect),"oversized invitation");
    std::copy(text.begin(),text.end(),event.m_rgchConnect);
    event.m_steamIDFriend=user(303);
    check(!ep.acceptedInvite(event,build),"wrong host");
    event.m_steamIDFriend=user(101);
    check(!ep.acceptedInvite(event,Str(64,'f')),"wrong content");
    Services services{true,true,true,true,[](Bytes){return false;},[]{return 100; }};
    Front<Endpoint,Friends> ui(ep,friends,user(202),build,services);
    Screen21 screen;
    vc::party21::Movie join(Surface::Main,screen.binding());
    check(join.bind(ui.view()) && !ui.acceptedInvite(Surface::Map,event,1) && ui.acceptedInvite(Surface::Main,event,2) &&
          !ui.acceptedInvite(Surface::Main,event,3) && join.paint(ui.view()) &&
          ui.view().page==Page::Joining,"acceptance");
    screen.one("Joining");
    auto& p=*ep.partner();
    std::vector<Move> moves;
    uint64_t stamp=3;
    auto tick=[&]{ pumpOne(ui,join,pipe,moves,++stamp); };
    tick(); tick();
    check(join.paint(ui.view()) && ui.view().page==Page::Linked && !ui.controlsMap() &&
          !ui.blocksTurns(),"guest authority");
    screen.one("Linked");
    check(p.view().phase==Phase::Map && mapOnly(p.view().raw).target==UINT32_MAX &&
          mapOnly(p.view().raw).sites.at(31).owner==10 && !ep.order(1,1,1),"wrong first turn");
    tick();
    screen.one("Joining");
    check(!ep.ready() && ui.blocksTurns(),"premature attack");
    tick();
    check(p.view().phase==Phase::Map && p.view().connection==2 && !p.view().starts &&
          mapOnly(p.view().raw).target==34,"wrong strategy");
    tick();
    check(p.view().phase==Phase::Fight && p.view().rows.size()==5 && !p.view().rows.count(90),
         "missing roster or enemy included");
    check(!ep.order(90,1,1) && !ep.order(2,1,1) && !ep.order(4,1,1) &&
          !ep.order(1,255,1),"control over other units");
    check(!ep.order(5,1,0,Action::Stop) && !ep.order(5,0,0,Action(5)) && !ep.order(5,127,127,Action::Capture),"unsupported order");
    check(ep.order(5,120,50),"first attempt");
    tick();
    check(p.view().rows.at(5).sequence==0 && p.takeRefusal()==5 && !p.takeRefusal(),"rejected order advanced");
    tick();
    check(p.sampleNumber()==1 && p.army().size()==4 && p.army().back().hp==1260 &&
          p.army().back().maximum==1260 && p.tyrant().hp==5000 && p.tyrant().maximum==5000 &&
          p.army().back().kind==4 && p.army()[1].kind==1,"first reading");
    check(p.points().size()==5 && p.canCapture(3,127,127) && p.canCapture(3,191,191) &&
          !p.canCapture(2,127,127) && !p.canCapture(4,127,127) && !p.canCapture(1,128,127),
          "wrong flag or controller");
    for(auto marker:p.points()) if(!marker.available())
        check(!ep.order(3,marker.x,marker.z,Action::Capture),"locked point sent");
    auto oldSample=armyFrame(p.view(),100,1,p.army(),p.points(),p.tyrant());
    rejected([&]{p.receive(a,oldSample);});
    rejected([&]{p.receive(a,armyFrame(p.view(),100,2,p.army())+" 5");});
    rejected([&]{p.receive(other,armyFrame(p.view(),100,2,p.army()));});
    auto batch=armyFrame(p.view(),100,2,p.army(),p.points(),{321,400});
    const auto header=batch.find(" 321 400 ");
    check(header!=Str::npos,"missing health header");
    for(auto fields:{"0 1","1 0","100 99","1 100000001","-1 900","01 10","9 nan"}) {
        auto corrupted=batch;
        corrupted.replace(header+1,7,fields);
        rejected([&]{ p.receive(a,corrupted); });
    }
    rejected([&]{ p.receive(a,"ARMY23"+batch.substr(6)); });
    rejected([&]{ p.receive(a,"ARMY24"+batch.substr(6)); });
    const auto sceneFields=batch.find(" 2 0 0 321 400 ");
    check(sceneFields!=Str::npos,"missing control epoch");
    for(auto fields:{"3 0","1 0","0 1","2 1","2 2","2 -1","2 nan"}) {
        auto corrupted=batch;
        corrupted.replace(sceneFields+3,3,fields);
        rejected([&]{ p.receive(a,corrupted); });
    }
    check(!p.cinematic() && p.gateNumber()==0,"bad scene frame committed");
    rejected([&]{ p.receive(a,batch.substr(0,batch.size()-2)); });
    auto stub=armyFrame(p.view(),100,2,p.army());
    stub.pop_back();
    for(auto corrupt:{"2 2 3 1 0 0 2 3 1 0 0","257","1 0 0 0 1 0","1 255 3 2 0 0",
                      "1 0 0 4 2 1","1 0 0 1 4 0","1 0 0 1 1 2"})
        rejected([&]{p.receive(a,stub+corrupt);});
    check(p.sampleNumber()==1 && p.tyrant().hp==5000 && p.points().size()==5 && p.canCapture(3,127,127),"invalid reading committed");
    Board25 board;
    Viewport25 vp(1920,1061);
    auto draw=[&]{return board.display(ep.combat());};
    check(!ep.pick(ep.combat().token,2) && board.press(ep,draw(),vp,vp.project(680,290)) &&
          ep.combat().chosen==Ids25{5},"guest cursor");
    auto staleToken=ep.combat().token;
    pipe.rejectQueue=true;
    check(ep.orders(staleToken,15,28,Action::Move).failed==1 && !p.waiting(5) &&
          !ep.orders(staleToken,15,28,Action::Move).sent,"transport refusal wedged the next input");
    check(board.direct(ep,draw(),vp,vp.cell(123,77),true).sent==1,"spawned squad");
    // Run three client frames without incoming messages. Host drops the
    // first reply. The third frame must send a duplicate without a UI click.
    auto quiet=[&](uint64_t time){
        ui.tick(time,[](const Move&){return false;});
        check(ep.ready() && p.waiting(5) && !pipe.armed,"idle retry");
    };
    quiet(stamp);
    quiet(stamp+749);
    stamp+=750;
    quiet(stamp);
    tick();
    check(p.view().rows.at(5).sequence==1,"lost ack");
    tick();
    check(p.sampleNumber()==2 && p.army().size()==4 && p.army().back().hp==542 &&
          p.tyrant().hp==4001 && p.tyrant().maximum==5000 &&
          p.army().back().maximum==1260 && p.army().back().x==191 && p.army().back().z==64,"damage or position");
    for(int i=0;i<rounds;++i) {
        check(ep.order(1,i%255,12),"march"); tick();
        check(p.view().rows.at(1).sequence==uint64_t(i+1),"unexpected confirmation");
    }
    const auto leftCursor=ep.combat().token;
    check(ep.combat().chosen==Ids25{5},"selection lost after wound");
    Str previous=p.view().line(p.parties(),true);
    pipe.socket.put("reconnect");
    ui.connectionLost();
    check(join.paint(ui.view()) && ui.view().page==Page::Lost && !ep.order(5,4,4),"order offline");
    screen.one("Lost");
    pipe.socket.dial(port);
    check(ui.command(Surface::Main,"K5Party","Retry",++stamp),"retry");
    tick(); tick();
    check(join.paint(ui.view()) && ui.view().page==Page::Linked &&
          !ui.controlsMap(),"guest approval after retry");
    screen.one("Linked");
    pipe.buffered=previous; tick();
    check(p.view().connection==3 && p.view().starts==1,"wrong generation");
    rejected([&]{p.receive(a,oldSample);});
    check(p.army().empty() && p.points().empty() && !p.tyrant().visible() && p.sampleNumber()==0,"stale positions");
    tick();
    check(p.sampleNumber()==3 && p.army().size()==4 && p.army().back().hp==1802 &&
          p.army().back().maximum==2520 && p.tyrant().hp==5201 && p.tyrant().maximum==6500,"resumed sample");
    check(ep.combat().chosen.empty() && !ep.pick(leftCursor,5) && ep.pick(ep.combat().token,5) &&
          ep.orders(ep.combat().token,0,0,Action::Stop).sent==1,"after resume"); tick();
    check(p.view().rows.at(5).sequence==2,"lost progress");
    check(board.press(ep,draw(),vp,vp.project(690,239)) &&
          board.direct(ep,draw(),vp,vp.cell(128,126)).sent==1,"initial capture unavailable");
    tick();
    check(p.takeRefusal()==3 && p.view().rows.at(3).sequence==0,"hidden flag granted");
    pipe.duplicate=true;
    check(board.direct(ep,draw(),vp,vp.cell(127,127)).sent==1,"retry visible flag"); tick();
    check(p.view().rows.at(3).sequence==1 && p.points().at(1).owner==0,"receipt forced ownership");
    tick();
    check(p.sampleNumber()==4 && !p.tyrant().visible() && p.army().back().hp==1260 &&
          p.army().back().maximum==1260 && p.points().at(1).owner==1 && !p.canCapture(3,127,127),
          "missing observed ownership");
    check(!ep.orders(ep.combat().token,127,127,Action::Capture).sent &&
          board.drag(ep,draw(),vp,vp.cell(254,0),vp.cell(0,254)) && ep.combat().chosen==Ids25{1,3,5},"group selection");
    const auto oldBattle=ep.combat().token;
    check(board.direct(ep,draw(),vp,vp.cell(190,70),true).sent==3 &&
          ep.combat().pending==Ids25{1,3,5} && !ep.orders(oldBattle,190,70,Action::AttackMove).sent,
          "group send");
    tick(); tick(); tick();
    check(ep.combat().pending.empty() && p.view().rows.at(1).sequence==uint64_t(rounds)+1 &&
          p.view().rows.at(5).sequence==3,"group confirmation");
    tick(); check(p.army().empty() && p.points().empty() && !p.tyrant().visible() && p.view().phase==Phase::AwaitingGame && !ep.order(1,1,1),"unconfirmed map");
    tick();
    check(ui.view().page==Page::Joining && ep.connected() && ui.blocksTurns(),"guest confirmation");
    screen.one("Joining");
    tick();
    check(ui.view().page==Page::Linked && !ui.controlsMap() && !ui.blocksTurns(),"guest authority");
    screen.one("Linked");
    check(progress22(p.view()) && mapOnly(p.view().raw).target==35 &&
          p.view().connection==4 && p.view().rows.empty(),"wrong second territory");
    tick();
    check(p.view().phase==Phase::Fight && p.view().rows.empty() && !ep.order(1,0,254),"empty deployment");
    tick();
    check(p.sampleNumber()==5 && p.army().empty() && p.tyrant().hp==4600 && p.tyrant().maximum==6500 &&
          !ep.order(0,0,254) && !ep.order(1,0,254),"commander granted control in empty army");
    rejected([&]{p.receive(a,oldSample);});
    tick();
    check(!ep.pick(ep.combat().token,1),"grant before first recruit sample");
    tick();
    check(p.sampleNumber()==6 && ep.combat().chosen.empty() && ep.combat().mine==Ids25{1} &&
          !ep.pick(oldBattle,1) && ep.pick(ep.combat().token,1) &&
          board.direct(ep,draw(),vp,vp.cell(0,254)).sent==1,"second fight"); tick();
    check(p.view().starts==2 && p.view().rows.at(1).sequence==1 && moves.empty(),"client state diverged");
    check(join.detach(),"guest movie return");
    pipe.socket.put("done");
    std::cout<<"GUEST OK starts=2 connection=4 last=1"<<std::endl;
    ep.leave();
}

#ifdef K5_WITH_LUA
#include "test_render25.hpp"
#include "test_contact35.hpp"
#include "test_points23.hpp"
#include "test_vitality24.hpp"
#include "test_fields26.hpp"
#include "test_campaign27.hpp"
#include "test_duet27.hpp"
void terrainTest(const Str& build,const std::filesystem::path& fixtures,const std::filesystem::path& maps) {
    contact35Test();
    unsigned blocked=0,total=0;
    Layout23 points;
    uint32_t expected=31;
    for(const Str stem:{"4p_k5_cistern","4p_k5_terraces","4p_k5_glasshouse","4p_k5_breakwater","4p_k5_masts"}) {
        const auto data=readFile(maps/(stem+".sgb"));
        Terrain20 grid(stem,data);
        contact35Test(grid,build,fixtures,data);
        check(grid.territory()==expected++ && !grid.open(255,0),"wrong territory or edge");
        rejected([&]{ Terrain20 bad(stem,vc::Bytes(data).substr(0,data.size()-1)); });
        const auto h=data.find("DATAHMAP");
        check(h!=Str::npos && h+28+257*257<=data.size(),"no heights");
        for(int i=0;i<1089;++i) {
            const auto idx=(64+4*(i/33))*257+64+4*(i%33);
            check(grid.elevation()[i]==uint8_t(data[h+28+idx]),"wrong height axis");
        }
        auto badHeight=data;
        badHeight[h+20]=0;
        rejected([&]{ Terrain20 bad(stem,badHeight); });
        const auto at=data.find("DATAPRMP");
        check(at!=Str::npos && at+60+16384<=data.size(),"no grid");
        unsigned count=0,xBad=0,zBad=0,xGood=0,zGood=0;
        for(unsigned x=0;x<255;++x) for(unsigned z=0;z<255;++z) {
            auto cell=[](double t){return unsigned(64+(t-127)*63/127);};
            bool open=data[at+60+cell(z)*128+cell(x)]!=0;
            check(open==grid.open(x,z),"terrain axis or rounding");
            ++total;
            if(open) { xGood=x; zGood=z; }
            else { ++count; xBad=x; zBad=z; }
        }
        check(count && count<65025,"no terrain variation");
        blocked+=count;
        points.test(build,fixtures,grid,data,stem);
        if(grid.territory()!=34) continue;
        Link link{300,a,b,build,"tyranids_race"};
        Leader leader(link,readFile(fixtures/"first.cmp"));
        Partner peer(link);
        auto ack=peer.receive(a,leader.receive(b,peer.join(),{}));
        peer.receive(a,leader.receive(b,ack,{}));
        SimWorld world(leader);
        world.run("Test20_Setup",34);
        world.run("Test20_Square");
        auto battle=readFile(fixtures/"city.sav");
        check(!world.battle.beginMapped(battle,4,Terrain20("4p_k5_masts",readFile(maps/"4p_k5_masts.sgb"))),
              "wrong grid accepted");
        check(world.battle.beginMapped(battle,4,grid),"mapped battle");
        peer.receive(a,leader.publish());
        auto order=[&](uint32_t x,uint32_t z,Action action){
            auto code=peer.move(1,x,z,action);
            peer.receive(a,leader.receive(b,code,world.battle.receiver()));
        };
        order(xBad,zBad,Action::Move);
        check(peer.takeRefusal()==1 && peer.view().applied==0,"wall accepted");
        order(xGood,zGood,Action::AttackMove);
        order(0,0,Action::Stop);
        check(!peer.takeRefusal() && peer.view().applied==2,"clear point or stop refused");
        world.run("Test20_GridResult");
        check(world.battle.release(),"grid release");
    }
    std::cout<<"TERRAIN OK maps=5 cells="<<total<<" blocked="<<blocked<<std::endl;
    std::cout<<"CAPTURE OK sites=5 markers="<<points.flags+points.objectives+points.relics<<" flags="<<points.flags
             <<" objectives="<<points.objectives<<" relics="<<points.relics<<" retries="<<points.retries<<std::endl;
}
#endif

void soak(const Str& build,const std::filesystem::path& fixtures) {
    auto map=readFile(fixtures/"first.cmp");
    auto battle=readFile(fixtures/"city.sav");
    Link link{200,a,b,build,"tyranids_race"};
    Leader leader(link,map);
    Partner peer(accepted(a,b,build,invite(link)));
    auto join=[&]{
        auto hello=leader.receive(b,peer.join(),{});
        auto ack=peer.receive(a,hello);
        peer.receive(a,leader.receive(b,ack,{}));
        check(peer.ready() && leader.ready(),"pairing failed");
    };
    join();
#ifdef K5_WITH_LUA
    SimWorld world(leader);
    world.run("Test20_Setup",34);
    check(world.battle.begin(battle,4,128,96),"start simulation");
    auto submit=world.battle.receiver();
#else
    check(leader.begin(battle,4,{{2,4},{1,4},{4,4},{3,4}}),"start simulation");
    Submit submit=[](const Move&){return true;};
#endif
    peer.receive(a,leader.publish());
    unsigned seed=20261227;
    auto roll=[&]{ seed=seed*1664525u+1013904223u; return seed>>8; };
    unsigned calls=0,acceptedCount=0,refusals=0,retries=0;
    Str previous,oldDenial;
    for(int i=1;i<=4096;++i) {
        try {
            if(i%512==0) {
                check(leader.lost(b,leader.view().connection),"disconnect failed");
                peer.lost(); join();
                rejected([&]{leader.receive(b,previous,submit);});
                previous.clear();
            }
#ifdef K5_WITH_LUA
            if(i%13==0) {
                world.run("Test20_Shuffle");
                check(world.battle.refresh(),"changed squad ordering");
            }
#endif
            const uint32_t id=(roll()%2)*2+1;
            const auto action=Action(roll()%3);
            auto x=action==Action::Stop?0:roll()%255,z=action==Action::Stop?0:roll()%255;
            const auto before=peer.view().rows.at(id).sequence;
            const bool deny=roll()%5==0;
            auto packet=peer.move(id,x,z,action);
            auto receiver=[&](const Move& m){
                ++calls;
                check(m.squad==id && m.sequence==before+1 && m.action==action && m.x==x && m.z==z,
                      "wrong command delivered");
                if(deny) return false;
                check(submit(m),"unexpected script failure");
                return true;
            };
            rejected([&]{leader.receive(other,packet,receiver);});
            if(!oldDenial.empty()) peer.receive(a,oldDenial);
            if(!previous.empty() && roll()%2) leader.receive(b,previous,receiver);
            check(!peer.takeRefusal(),"late refusal");
            auto reply=leader.receive(b,packet,receiver);
            if(roll()%2) {
                ++retries;
                check(peer.move(id,x,z,action)==packet,"retransmission changed");
                reply=leader.receive(b,packet,receiver);
            }
            peer.receive(a,reply);
            if(deny) {
                check(peer.takeRefusal()==id,"wrong denial");
                oldDenial=reply;
                ++refusals;
            } else ++acceptedCount;
            previous=packet;
            check(calls==unsigned(i) && peer.view().rows.at(id).sequence==before+(deny?0:1) &&
                  peer.view().applied==acceptedCount && leader.view().applied==acceptedCount &&
                  leader.view().starts==1,"state divergence");
        } catch(const std::exception& e) {
            throw std::runtime_error("seed=20261227 step="+std::to_string(i)+" "+e.what());
        }
    }
#ifdef K5_WITH_LUA
    world.run("Test20_Count",int(acceptedCount));
    check(world.battle.release(),"soak release");
#endif
    std::cout<<"SOAK OK seed=20261227 attempts="<<calls<<" accepted="<<acceptedCount
             <<" denied="<<refusals<<" retried="<<retries<<" reconnects=8"<<std::endl;
}

void audit(const Str& build) {
    Str encoded;
    size_t count=0,confirmed=0,lost=0,occupied=0;
    Link link{100,a,b,build,"tyranids_race"};
    auto older=invite(link); older.replace(0,9,"+k5join20");
    rejected([&]{accepted(a,b,build,older);});
    while(std::getline(std::cin,encoded)) {
        auto map=bytes(encoded);
        Leader leader(link,map);
        Partner p(accepted(a,b,build,invite(link)));
        Submit move;
        auto raw=leader.receive(b,p.join(),move);
        rejected([&]{ p.receive(other,raw); });
        rejected([&]{ p.receive(a,raw+"xx"); });
        auto ack=p.receive(a,raw);
        auto state=leader.receive(b,ack,move);
        p.receive(a,state);
        check(p.ready() && leader.ready() && p.view().fingerprint==mapOnly(map).digest &&
              p.view().raw.find("DATASGFI")==Str::npos,"bad sanitization");
        check(vc::save22::sections(map)==vc::save22::sections(p.view().raw),
              "portable campaign payload differs");
        StockSave stock;
        auto ticket=stock.begin(leader);
        auto local=mapOnly(map);
        if(local.sites[31].owner==10) {
            check(ticket && stock.complete(leader,*ticket,map).status==Status::Confirmed,"save round trip");
            ++confirmed;
            for(const auto& site:local.sites) {
                if(!site.garrison.empty() && !site.buildings.empty()) { ++occupied; break; }
            }
        } else {
            check(!ticket,"campaign without Tyranid capital was allowed to save");
            ++lost;
        }
        ++count;
    }
    check(count>0 && count==confirmed+lost,"empty corpus");
    std::cout<<"MAPS OK "<<count<<std::endl;
    std::cout<<"SAVES OK eligible="<<confirmed<<" otherOwner="<<lost<<" occupied="<<occupied<<std::endl;
}
}
int main(int argc,char** argv) {
    try {
        check(argc>=3,"mode required");
        Str mode=argv[1],build=argv[2];
        if(mode=="audit") { audit(build); return 0; }
#ifdef K5_WITH_LUA
        if(mode=="field26" && argc==3) { field26(build);return 0; }
        if(mode=="campaign27" && argc==3) { campaign27(build);return 0; }
        if((mode=="duet-host" || mode=="duet-guest") && argc==5) {
            WSADATA wsa{};
            check(WSAStartup(MAKEWORD(2,2),&wsa)==0,"Winsock");
            duet27(build,std::filesystem::u8path(argv[3]),mode=="duet-host",argv[4]);
            WSACleanup();
            return 0;
        }
        if(mode=="vitality" && argc==4) {
            vitality24(build,std::filesystem::u8path(argv[3]));
            return 0;
        }
        if(mode=="terrain" && argc==5) {
            terrainTest(build,std::filesystem::u8path(argv[3]),std::filesystem::u8path(argv[4]));
            return 0;
        }
#endif
        if(mode=="board" && argc==3) { board25Test(); return 0; }
        if(mode=="intel35" && argc==4) { intel35Test(build,std::filesystem::u8path(argv[3]));return 0; }
        if(mode=="controls" && argc==4) { controls25Test(build,std::filesystem::u8path(argv[3])); return 0; }
        if(mode=="menu" && argc==4) { menuTest(build,std::filesystem::u8path(argv[3])); return 0; }
        if(mode=="soak" && argc==4) { soak(build,std::filesystem::u8path(argv[3])); return 0; }
        check(argc==5,"arguments");
        int rounds=std::stoi(argv[4]);
        check(rounds>=1 && rounds<=1000,"rounds");
        WSADATA wsa{};
        check(WSAStartup(MAKEWORD(2,2),&wsa)==0,"Winsock");
        if(mode=="load-host" || mode=="recorded-host")
            restart22(build,std::filesystem::u8path(argv[3]),0,mode=="recorded-host");
        else if(mode=="load-guest" || mode=="recorded-guest")
            restart22(build,{},static_cast<unsigned short>(std::stoi(argv[3])),mode=="recorded-guest");
        else if(mode=="host") host(build,std::filesystem::u8path(argv[3]),rounds);
        else if(mode=="guest") guest(build,static_cast<unsigned short>(std::stoi(argv[3])),rounds);
        else throw std::invalid_argument("bad mode");
        WSACleanup();
        return 0;
    } catch(const std::exception& e) {
        std::cerr<<e.what()<<std::endl;
        return 1;
    }
}
