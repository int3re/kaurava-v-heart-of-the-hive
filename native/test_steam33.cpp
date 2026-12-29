#include "test_platform33.hpp"
#include <cstdlib>
#include <fstream>
extern "C" {
#include <lualib.h>
#include <lauxlib.h>
}

namespace {
using namespace offline33;
Str read() {
    Str line;
    check(bool(std::getline(std::cin,line)),"missing data");
    return line;
}
Str unhex(const Str& line) {
    check(!(line.size()%2) && line.size()<2097152,"fixture size");
    Str out;
    for(size_t n=0;n<line.size();n+=2) out+=static_cast<char>(std::stoi(line.substr(n,2),nullptr,16));
    return out;
}
size_t imports() {
    auto line=read();
    std::istringstream input(line);
    std::set<Str> exports,match;
    Str name;
    while(input>>name) exports.insert(name);
    check(compatible([&](const char* n) {
        if(!exports.count(n)) return false;
        match.insert(n); return true;
    }),"unsupported local Steam exports");
    for(const auto& item:match)
        check(!compatible([&](const char* n){return item!=n && match.count(n);}),"missing import allowed");
    auto alternate=match;
    alternate.erase("SteamAPI_SteamFriends_v017"); alternate.insert("SteamAPI_SteamFriends_v018");
    alternate.erase("SteamAPI_SteamUtils_v010"); alternate.insert("SteamAPI_SteamUtils_v011");
    check(compatible([&](const char* n){return bool(alternate.count(n));}),"SDK 1.65 compatibility");
    // Steam is intentionally absent from this process. No game DLL is copied.
    check(!currentSteamClient() && !compatible({}),"absent Steam client");
    return match.size();
}
struct Pair {
    Seat h{true},g{false};
    uint64_t now=10;
    Pair() {h.client.mate=&g.client;g.client.mate=&h.client;}
    void step(uint64_t gap=25) { now+=gap; h.tick(now); g.tick(now); }
    void agree() {
        for(int i=0;i<6;++i) step();
        auto a=h.run->menu().campaign().overview(),b=g.run->menu().campaign().overview();
        check(a && b && a->digest==b->digest && h.run->menu().controlsMap() && !g.run->menu().controlsMap() &&
              h.map.visible("Linked") && g.main.visible("Linked"),"unconfirmed campaign");
    }
    void invite(const Str& raw) {
        h.host(raw);
        h.client.availableGame=false;
        check(!h.map.press("Invite",3),"other app invited");
        h.client.availableGame=true;
        h.client.state=k_ESteamNetworkingConnectionState_Connected;
        check(!h.map.press("Invite",4) && !h.client.invites && !h.client.closes,"occupied peer");
        h.client.state=k_ESteamNetworkingConnectionState_None;
        check(h.map.press("Invite",5) && h.client.invites==1 &&
              h.client.invitation.find("+k5join33 ")==0,"explicit invitation");
        auto notice=h.client.join();
        auto foreign=notice;
        foreign.m_steamIDFriend=user(444);
        g.client.emit(foreign); step();
        auto other=notice;
        other.m_rgchConnect[7]='2';
        g.client.emit(other); step();
        g.client.availableGame=false; g.client.emit(notice); step();
        g.client.availableGame=true;
        g.client.state=k_ESteamNetworkingConnectionState_Connected;
        g.client.emit(notice); step();
        g.client.state=k_ESteamNetworkingConnectionState_None;
        g.client.emit(notice);
        check(g.main.press("NewCampaign",now) && g.main.press("Cancel",now),"guest frame replacement");
        step();
        check(!g.client.sent && !g.client.closes && !g.run->menu().network(),"invalid invite accepted");
        g.client.emit(notice);
        std::fill(std::begin(notice.m_rgchConnect),std::end(notice.m_rgchConnect),'x');
        step();
        h.client.request(user(444)); h.client.broken(user(444)); step();
        agree();
        check(h.client.requests==1 && !h.client.closes && !g.client.closes,"wrong request owner");
        check(!h.run->tick(now-1),"backwards clock");
    }
    void retry() {
        auto before=h.run->menu().campaign().ticket();
        check(before.has_value(),"no ticket");
        h.client.broken(h.client.peer); g.client.broken(g.client.peer);
        step(); // stale failure event while the underlying channel is healthy
        check(!h.client.closes && !g.client.closes,"stale failure");
        h.client.lost();g.client.lost();step();
        check(h.map.visible("Lost") && g.main.visible("Lost"),"loss not shown");
        check(h.map.press("Retry",now) && g.main.press("Retry",now),"retry");
        agree();
        auto after=h.run->menu().campaign().ticket();
        check(after && before->connection<after->connection && h.client.restarts && g.client.restarts &&
              h.client.invites==1,"generation");
        g.client.emit(SteamServersDisconnected_t{});step();
        check(g.main.visible("Lost") && g.main.press("Retry",now),"offline event");
        agree();
    }
    void watchdog() {
        for(int i=0;i<10;++i) step(3000);
        check(h.client.pings>=9 && g.client.pings>=9 && h.map.visible("Linked") &&
              g.main.visible("Linked"),"idle session timed out");
        const auto stale=g.client.previous;
        g.client.silent=true;
        for(int i=0;i<8;++i) {
            h.client.packets.emplace_back(g.client.me,stale);
            h.client.packets.emplace_back(user(444),g.client.previous);
            h.client.packets.emplace_back(g.client.me,"K5BEAT33 bad");
            step(3000);
        }
        check(h.map.visible("Lost"),"unreachable host");
        check(g.main.visible("Lost"),"unacknowledged one-way channel");
        g.client.silent=false;
        check(h.map.press("Retry",now) && g.main.press("Retry",now),"silent retry");
        agree();
        g.client.fail=true; step(3000);
        check(g.main.visible("Lost"),"failed heartbeat");
        check(g.main.press("Retry",now),"heartbeat retry");
        agree();
    }
    void prepare(const Str& data) {
        auto ticket=h.run->menu().campaign().ticket();
        check(ticket && h.run->menu().campaign().prepare(*ticket,data) && h.run->menu().refresh(),"prepare");
        agree();
        check(h.run->menu().campaign().overview()->digest==vc::inspect(data,Campaign::KauravaV).digest,
              "wrong replacement map");
    }
    void leave(bool host,bool shutdown) {
        auto& a=host?h:g;
        auto& b=host?g:h;
        auto& screen=host?h.map:g.main;
        if(shutdown) {
            a.client.emit(SteamShutdown_t{});
            check(!a.run->tick(++now) && !a.run->running(),"Steam shutdown");
        } else {
            check(screen.press("AskLeave",now) && screen.press("Keep",now) &&
                  screen.press("AskLeave",now) && screen.press("Leave",now),"leave confirmation");
        }
        b.tick(++now);
        auto& notice=host?g.main:h.map;
        check(notice.visible("Notice") && notice.press("Cancel",now) &&
              b.run->menu().controlsMap(),"solo not restored");
        h.finish(); g.finish();
    }
};
void tests(const Str& save,const Str& target) {
    for(bool lead:{true,false}) for(bool platform:{true,false}) {
        Pair p;
        p.invite(save);
        p.retry();
        p.watchdog();
        if(!target.empty()) p.prepare(target);
        p.leave(lead,platform);
    }
    {
        Pair p; p.h.host(save);
        check(p.h.map.press("Invite",10),"timeout invitation");
        p.step(90001);
        check(p.h.map.visible("Notice") && !p.h.client.closes &&
              p.h.map.press("Cancel",p.now) && p.h.run->menu().controlsMap(),"timeout");
        p.h.finish(); p.g.finish();
    }
    {
        Pair p; p.invite(save);
        p.g.client.friendly=false; p.step();
        check(p.g.main.visible("Notice") && p.g.main.press("Cancel",p.now),"lost friendship");
        p.g.finish();p.h.finish();
    }
    {
        Pair p; p.invite(save);
        std::thread wrong([&p]{p.h.client.emit(SteamServersDisconnected_t{});}); wrong.join();
        check(!p.h.run->tick(p.now) && !p.h.run->running(),"wrong callback thread");
        p.h.finish();p.g.finish();
    }
}
// A live link between two separate programs. There is no shared memory,
// inherited Steam client, game handle or shared campaign object.
struct Wire {
    Platform& api;
    std::vector<Str> waiting;
    explicit Wire(Platform& owner):api(owner) {
        api.output=[this](Str packet){waiting.push_back(std::move(packet));};
    }
    ~Wire() { api.output={}; }
    void send() {
        for(const auto& item:waiting) std::cout<<vc::lab17::hex(item)<<'\n';
        waiting.clear();
        std::cout<<std::endl;
        check(bool(std::cout),"broken peer pipe");
    }
    void receive() {
        for(int i=0;i<64;++i) {
            Str line=read();
            if(line.empty()) return;
            if(!api.accepted && api.packets.empty()) api.request(api.peer);
            api.packets.emplace_back(api.peer,vc::lab17::bytes(line));
        }
        check(false,"unbounded packet batch");
    }
};
Str fixture(const char* name) {
    std::ifstream file(name,std::ios::binary);
    check(bool(file),"missing battle fixture");
    return Str(std::istreambuf_iterator<char>(file),{});
}
struct Game {
    std::unique_ptr<lua_State,decltype(&lua_close)> state{lua_open(),lua_close};
    void run(const Str& source) {
        auto vm=state.get();
        if(luaL_loadbuffer(vm,source.data(),source.size(),"@duet33") || lua_pcall(vm,0,0,0)) {
            auto message=lua_tostring(vm,-1);
            throw std::runtime_error(message?message:"SCAR call failed");
        }
        check(!lua_gettop(vm),"stack leak");
    }
    Game() {
        auto vm=state.get();
        check(vm!=nullptr,"host VM");
        for(auto opener:{luaopen_base,luaopen_table,luaopen_math,luaopen_string}) {
            opener(vm); lua_settop(vm,0);
        }
        for(auto file:{"world.lua","points.lua","brood.scar","coop.scar"}) run(fixture(file));
        run("assert(Test26_Setup(3,0) and Test26_Shape(256,256) and Test26_Area(0))");
    }
    void solo() {
        // The live army belongs to the host throughout. The old guest
        // grants must disappear and the same seven units must still take
        // orders using only the ordinary local player/group operations.
        run(R"lua(
            assert(Test27_Release() and not K5Control20_Submit(1,1,2,0,0))
            local player=World_GetPlayerAt(4)
            local army=Player_GetSquads(player)
            for i=1,7 do
                local unit=SGroup_GetSpawnedSquadAt(army,i)
                assert(Player_GetID(Squad_GetPlayerOwner(unit))==Player_GetID(player))
                if i==1 then assert(Squad_GetBlueprintName(unit)=="tyranids_squad_genestealer") end
                SGroup_CreateIfNotFound("sg_local")
                local group=SGroup_FromName("sg_local")
                SGroup_Add(group,unit)
                Command_Squad(player,group,SCMD_Stop)
                SGroup_Destroy(group)
            end
            assert(Test27_InBattle(9,0) and Test27_Release())
        )lua");
    }
};
struct Drawing {
    bool found=false;
    void beginField() {}
    void endField() {}
    void rect(net::Rect25,uint32_t,uint32_t=0,int=0) {}
    void line(int,int,int,int,uint32_t,int) {}
    void ring(int,int,int,uint32_t,uint32_t=0,int=0) {}
    void lozenge(int,int,int,uint32_t) {}
    void label(int,int,const Str& name,int,uint32_t,net::ink25::Align=net::ink25::left,bool=false) {
        if(name=="Генокрады") found=true;
    }
};
void choose(Seat& host) {
    auto& api=host.client;
    auto& screen=host.map;
    auto& campaign=host.run->menu().campaign();
    api.two=true;
    host.host(fixture("attack.cmp"));
    auto old=screen.slot;
    check(campaign.menu().title=="Другой" && screen.press("Next",3) &&
          campaign.menu().title==api.display,"friend picker");
    check(old("K5Party","Invite",4)==ui::Route28::Rejected &&
          !screen.press("Invite 333",4) && !api.invites,"stale selection");
    api.display="Север";
    check(!screen.press("Invite",5) && !api.invites && campaign.menu().title==api.display,
          "unconfirmed contact");
    api.reverse=true;
    check(screen.press("Invite",6) && api.invites==1 && !screen.press("Invite",7),
          "multiple or redirected invites");
    api.request(user(333));
    api.broken(user(333));
    check(!api.requests && !api.closes,"different friend hijacked game");
    std::cout<<api.invitation<<std::endl;
}
void accept(Seat& guest) {
    auto code=read();
    Invite event{};
    event.m_steamIDFriend=guest.client.peer;
    check(code.size()<sizeof(event.m_rgchConnect),"oversize invitation");
    std::copy(code.begin(),code.end(),event.m_rgchConnect);
    // Both are friends. A copy of the exact same invitation is useless to
    // the other account, even though its sender and build are valid.
    Platform alternate(false);
    alternate.me=user(333);
    Film main;
    auto run=start(alternate,Campaign::KauravaV,buildTag,guest.hooks(),guest.files);
    check(run && run->menu().attach(ui::Surface::Main,main.bind()),"other account");
    alternate.emit(event);
    check(run->tick(1) && !alternate.sent && !run->menu().network() && run->close(),
          "invitation usable by an unselected friend");
    guest.client.emit(event);
}
int duet(bool host,bool loseGuest) {
    uint64_t now=10;
    constexpr int rounds=16;
    std::unique_ptr<Game> game;
    if(host) game=std::make_unique<Game>();
    Seat seat(host,[](Bytes key) {
        check(key==ui::mapKey27(3),"unexpected map request");
        return fixture("../ground.sgb");
    });
    auto& api=seat.client;
    auto& menu=seat.run->menu();
    auto& campaign=menu.campaign();
    auto& screen=host?seat.map:seat.main;
    Wire wire(api);
    if(host) choose(seat); else accept(seat);
    const net::Viewport25 viewport(1920,1080);
    uint64_t image=0,watched=0;
    std::optional<ui::Turn27> grant;
    for(int round=1;round<=rounds;++round) {
        if(host) wire.receive();
        seat.tick(now+=125);
        if(!watched && campaign.menu().page==ui::Page::Linked) watched=now;
        if(round==5) {
            auto map=campaign.overview();
            check(map && map->target==3 && menu.controlsMap()==host &&
                  api.requests==unsigned(host),"checkpoint agreement");
            if(host) {
                auto mark=campaign.ticket();
                check(mark && campaign.begin(*mark,game->state.get(),fixture("battle.sav"),4) &&
                      menu.refresh(),"start campaign battle");
            }
        }
        if(round==10) {
            check(campaign.status()==ui::Status27::Fighting,"no live combat");
            if(!host) {
                const auto frame=campaign.observe30();
                check(frame.squads.size()==7 && frame.mine==net::Ids25{1,3,5,7},"wrong broods");
                Drawing panel;
                check(campaign.down(campaign.draw(panel,viewport),viewport.project(690,182)) &&
                      panel.found && campaign.observe30().chosen==net::Ids25{1},"guest selection");
                image=campaign.draw(panel,viewport);
                check(campaign.down(image,viewport.project(865,526)) &&
                      !campaign.down(image,viewport.project(865,526)),"guest stop");
            }
        }
        if(round==12 && host) {
            game->run("assert(Test27_OneStop())");
            grant=campaign.ticket();
            check(grant && !campaign.local(*grant,1,0,0,net::Action::Stop) &&
                  campaign.local(*grant,2,0,0,net::Action::Stop),"host ownership");
            game->run("assert(Test27_InBattle(2,0))");
        }
        if(round==rounds && !host) {
            Drawing panel;
            image=campaign.draw(panel,viewport);
            check(image && campaign.observe30().pending.empty(),"unconfirmed order");
        }
        wire.send();
        if(!host) wire.receive();
    }
    if(host!=loseGuest) {
        std::cerr<<"ABRUPT33"<<std::endl;
        std::_Exit(33); // no destructors, leave packet, Steam failure or callback
    }
    Str extra;
    check(!std::getline(std::cin,extra) && std::cin.eof(),"unexpected graceful exit");
    api.silent=true;
    // The test kills the peer before the first heartbeat. The watchdog
    // therefore counts from link confirmation, not from observed pipe EOF.
    check(watched && !api.pings && now-watched<Channel::interval,"unknown timeout anchor");
    const uint64_t deadline=watched+Channel::timeout;
    while(now+1000<deadline) seat.tick(now+=1000);
    seat.tick(deadline-1);
    check(!screen.visible("Lost"),"early timeout");
    seat.tick(now=deadline);
    check(screen.visible("Lost") && !menu.network() && !campaign.ticket() &&
          !campaign.observe30().token && !menu.controlsMap(),"stale authority");
    if(host) {
        check(!campaign.local(*grant,2,0,0,net::Action::Stop),"old battle grant survived");
    } else {
        check(!campaign.down(image,viewport.project(865,526)),"old guest input survived");
    }
    check(screen.press("Cancel",now) && menu.controlsMap() && !campaign.overview() &&
          !campaign.ticket() && api.closes==1,"failed to resume solo");
    if(host) game->solo();
    seat.finish();
    std::cerr<<(host?"HOST33 SOLO 7":"GUEST33 MENU")<<std::endl;
    return 0;
}
} // namespace
int main(int argc,char** argv) {
    try {
        if(argc==3) {
            check((Str(argv[1])=="host" || Str(argv[1])=="guest") &&
                  (Str(argv[2])=="host" || Str(argv[2])=="guest"),"duet role");
            return duet(Str(argv[1])=="host",Str(argv[2])=="guest");
        }
        check(argc==1,"unexpected arguments");
        auto exports=imports();
        auto count=std::stoul(read());
        for(unsigned n=0;n<count;++n) {
            auto map=unhex(read());
            auto target=unhex(read());
            tests(map,target);
        }
        std::cout<<"STEAM33 OK exports="<<exports<<" checkpoints="<<count<<" pairs="<<6*count
                 <<" timeout="<<count<<" confirmed_exits="<<2*count<<" shutdown="<<2*count
                 <<" reconnects="<<16*count<<" one_way="<<4*count<<std::endl;
        return 0;
    } catch(const std::exception& e) { std::cerr<<e.what()<<std::endl; return 1; }
}
