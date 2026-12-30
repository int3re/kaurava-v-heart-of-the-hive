// Run the actual host contract against two in-process client instances with
// independent frontends and one PUC Lua 5.0 state per battle. No game code.
#include "bridge34.hpp"
#include "test_platform33.hpp"
extern "C" {
#include <lualib.h>
#include <lauxlib.h>
}
#include <cmath>
#include <iomanip>
#include <locale>
#include <memory>
#include <set>
#include <stdexcept>
K5Session34* K5Offline34(const K5Host34*,K5Bytes34,std::unique_ptr<vc::steam33::Client>);

namespace {
using namespace offline33;
K5Bytes34 bytes(Bytes s) { return {s.data(),uint32_t(s.size())}; }
Bytes text(K5Bytes34 s) {return s.size?Bytes(s.data,s.size):Bytes{};}
Str line() { Str value; check(bool(std::getline(std::cin,value)),"missing data"); return value; }
Str raw() {
    auto src=line();
    auto nibble=[](char v)->unsigned {
        if(v>='0' && v<='9') return unsigned(v-'0');
        check(v>='a' && v<='f',"bad hex");
        return unsigned(v-'a')+10;
    };
    check(src.size() && !(src.size()%2),"odd data");
    for(size_t n=0;n<src.size();n+=2)
        src[n/2]=char(nibble(src[n])*16+nibble(src[n+1]));
    src.resize(src.size()/2); return src;
}
struct World {
    std::unique_ptr<lua_State,decltype(&lua_close)> storage{lua_open(),lua_close};
    lua_State* L=storage.get();
    void call(int rc) {
        if(rc || lua_pcall(L,0,0,0)) {
            const auto* reason=lua_tostring(L,-1);
            throw std::runtime_error(reason?reason:"reference VM failed");
        }
        check(lua_gettop(L)==0,"host leaked Lua stack");
    }
    World() {
        check(L!=nullptr,"no reference state");
        for(auto f:{luaopen_base,luaopen_math,luaopen_table,luaopen_string}) {
            f(L);lua_settop(L,0);
        }
        for(auto f:{"test_world20.lua","test_points23.lua","K5Brood.scar","K5Coop19.scar","test_intel35.lua"})
            call(luaL_loadfile(L,f));
    }
    void exec(const Str& s) {call(luaL_loadbuffer(L,s.data(),s.size(),"@tests"));}
};

struct Player {
    K5Session34* handle=nullptr;
    Platform* netApi=nullptr;
    Str path,launch;
    Bytes terrain;
    uint64_t ms=0,key=0,stamp=0,load=0,serial=111111;
    uint32_t units=0,own=0,paints=0,scenes=0,contacts=0;
    uint32_t site=36,reads=0,flagKind=0,flagOwner=0;
    bool miss=false;
    bool opened=false,screen=false,board=false,deny=false,wrong=false,sync=false;
    Str starting;
    unsigned snapshots=0;
    bool offer=false,otherRace=false;
    static int snapshot(void* p,uint64_t movie,K5Bytes34* save,K5Bytes34* race) {
        auto& s=of(p);
        if(movie!=2) return 0;
        auto n=++s.snapshots;
        *save=bytes(s.starting);
        *race=bytes(n==2 || s.otherRace?"ork_race":"tyranids_race");
        if(n==3) save->size=1024*1024+1;
        if(n==5) *save=bytes("not a campaign");
        return int(n!=1);
    }
    K5Host34 provider{};
    static Player& of(void* p) {return *static_cast<Player*>(p);}
    int button(Bytes click) {
        return K5Movie34(handle,key,bytes("K5Party"),bytes(click),ms);
    }
    explicit Player(bool host,Bytes build) {
        provider={sizeof(K5Host34),K5ABIVersion34,K5Lua50Double34,K5PluginKauravaV34,this,
            [](void*){return 0;},
            [](void* p,K5Bytes34 name,uint64_t loadId){
                auto& s=of(p);
                s.launch=Str(text(name));s.load=loadId;
                if(s.sync && loadId) {
                    s.stamp=K5Attach34(s.handle,2,loadId);
                    if(!s.stamp || !K5Loaded34(s.handle,loadId,bytes(s.starting),bytes("tyranids_race"))) return 0;
                }
                return 1;
            },
            [](void* p){return ++of(p).serial;},
            [](void* p,K5Bytes34 pathName){
                auto& s=of(p);
                if(text(pathName)!=s.path) {s.wrong=true;return K5Bytes34{};}
                ++s.reads;
                if(s.miss) {s.miss=false;return K5Bytes34{};}
                return bytes(s.terrain);
            },
            [](void* p,uint64_t movie,K5Bytes34 keyName,int value){
                if(text(keyName)=="_root.K5Ready") of(p).opened=value==1;
                if(text(keyName)=="_root.K5InviteHere._visible") of(p).offer=value==1;
                return int(movie==1 || movie==2);
            },
            [](void*,uint64_t movie,K5Bytes34,K5Bytes34){return int(movie==1 || movie==2);},
            [](void* p,uint64_t,uint64_t listener){of(p).key=listener;return 1;},
            [](void* p,const K5Scene34* f){
                auto& s=of(p);
                s.screen=bool(f);s.units=s.own=s.contacts=s.flagKind=s.flagOwner=0;
                if(!f) return 1;
                ++s.scenes;
                s.units=f->actors;
                s.contacts=f->contacts;
                if(f->province!=s.site || !f->stream || !f->battle || !f->frame ||
                   (f->actors && !f->army) || f->points>1 || (f->points && !f->flags) ||
                   bool(f->contacts)!=bool(f->visible) || f->contacts>128) {
                    s.wrong=true;return 0;
                }
                if(f->points) {
                    const auto& marker=f->flags[0];
                    if(!std::isfinite(marker.x+marker.y+marker.z)) s.wrong=true;
                    s.flagKind=marker.kind;s.flagOwner=marker.owner;
                }
                for(uint32_t i=0;i<f->contacts;++i) {
                    const auto& item=f->visible[i];
                    if(!std::isfinite(item.x+item.y+item.z) || item.kind<1 || item.kind>2) s.wrong=true;
                }
                for(uint32_t i=0;i<f->actors;++i) {
                    const auto& a=f->army[i];
                    s.own+=a.mine;
                    if(!a.instance || !a.maximum || a.hp>a.maximum ||
                       !std::isfinite(a.x+a.y+a.z+a.yaw+a.rest+a.walk+a.mix)) s.wrong=true;
                }
                return 1;
            },
            [](void* p,int32_t w,int32_t h,const K5Paint34* list,uint32_t count){
                auto& s=of(p); s.board=bool(list);
                if(!list) return 1;
                ++s.paints;
                int clip=0;
                bool label=false;
                for(uint32_t i=0;i<count;++i) {
                    if(list[i].kind==K5Clip34) ++clip;
                    if(list[i].kind==K5EndClip34) --clip;
                    if(list[i].kind==K5Label34 && text(list[i].text).find("Генокрады")!=Bytes::npos) label=true;
                    if(clip<0 || clip>1) s.wrong=true;
                }
                if(clip || !label || w!=1920 || h!=1080) s.wrong=true;
                return s.deny?0:1;
            }};
        auto bad=provider;
        bad.simulationABI=0;
        check(!K5Offline34(&bad,bytes(build),std::make_unique<Platform>(host)),"wrong Lua ABI accepted");
        bad=provider;bad.listen=nullptr;
        check(!K5Offline34(&bad,bytes(build),std::make_unique<Platform>(host)),"missing listener accepted");
        bad=provider;bad.campaign=0;
        check(!K5Offline34(&bad,bytes(build),std::make_unique<Platform>(host)),"unrelated campaign");
        check(!K5Open34(&provider,bytes(build)),"Steam unexpectedly present in test process");
        auto service=std::make_unique<Platform>(host);
        netApi=service.get();
        handle=K5Offline34(&provider,bytes(build),std::move(service));
        check(handle!=nullptr,"no offline runtime");
        stamp=K5Attach34(handle,1,0);
        check(stamp && key && opened,"campaign receiver missing");
        auto prior=key;
        check(K5Movie34(handle,key,bytes("ButtonClicked"),bytes("Back"),0)==K5Pass34,"stock event blocked");
        check(button("ContinueCampaign")==1 && button("Solo")==1 && !load && launch=="ContinueCampaign",
              "solo route");
        check(K5Movie34(handle,prior,bytes("K5Party"),bytes("Host"),0)==K5Rejected34,"stale button");
        int remote=-1;
        std::thread second([&]{remote=K5Tick34(handle,0,nullptr);});second.join();
        check(remote==0,"cross-thread pump");
    }
    void step() {
        ms+=120;
        check(K5Tick34(handle,ms,nullptr) && !netApi->live && !wrong,"tick or presentation mismatch");
    }
    uint64_t paint() {return K5Draw34(handle,1920,1080,-1,-1,0);}
    K5Turn34 turn() {K5Turn34 t{};check(K5TurnNow34(handle,&t),"missing turn");return t;}
    void close() {
        check(K5Close34(&handle) && !handle && K5Close34(&handle) && !screen && !board && !key && !opened,
              "cleanup or idempotence");
    }
    ~Player() { if(handle && !K5Close34(&handle)) K5Close34(&handle); }
};

void play(Bytes build,Bytes mode,unsigned& current) {
    const bool sync=mode=="sync",checkpointFirst=mode=="checkpoint";
    const bool direct=mode=="map";
    check(sync || checkpointFirst || mode=="deferred" || direct,"launch mode");
    auto count=std::stoul(line());
    check(count && count<=6,"itinerary size");
    // Both clients borrow the same immutable SGB. The Lua state must remain
    // valid even if an assertion fails between Begin and Finish.
    Str terrain;
    std::unique_ptr<World> vm;
    Player h(true,build),g(false,build);
    struct Unpair {
        Player &a,&b;
        ~Unpair(){if(a.handle)a.netApi->mate=nullptr;if(b.handle)b.netApi->mate=nullptr;}
    } reset{h,g};
    h.netApi->mate=g.netApi;g.netApi->mate=h.netApi;
    auto step=[&](unsigned n=1){while(n--) {h.step();g.step();}};
    auto agree=[&](Bytes saved) {
        step(6);
        K5Map34 a{},b{};
        const auto expected=net::mapOnly(saved);
        check(K5Overview34(h.handle,&a) && K5Overview34(g.handle,&b) && a.revision &&
              a.revision==b.revision && a.sites[31].owner==10 && b.sites[31].owner==10 &&
              K5CanAdvance34(h.handle) && !K5CanAdvance34(g.handle),"strategic view");
        for(const auto* peer:{&a,&b}) {
            check(peer->revision==expected.digest && peer->selected==expected.selected &&
                  peer->target==expected.target,"wrong checkpoint");
            for(uint32_t i=0;i<36;++i) {
                const auto& row=peer->sites[i];
                const auto& entry=expected.sites.at(i);
                check(row.owner==entry.owner && row.strength==entry.strength &&
                      row.buildings==entry.buildings.size() && row.garrison==entry.garrison.size(),
                      "wrong strategic province");
            }
        }
    };
    h.starting=raw();
    h.sync=sync;
    if(direct) {
        check(!K5AttachMap38(h.handle,2,0,nullptr) && !K5AttachMap38(h.handle,2,42,Player::snapshot) &&
              h.button("InviteHere")==K5Rejected34,"premature invite");
        h.stamp=K5AttachMap38(h.handle,2,0,Player::snapshot);
        check(h.stamp && h.offer && !h.opened && h.snapshots==0,"missing opt-in button");
        auto old=h.key;
        for(unsigned n=1;n<=3;++n) {
            check(h.button("InviteHere")==1 && !h.offer && !K5CanAdvance34(h.handle) &&
                  h.button("Invite")==K5Rejected34 && !h.netApi->invites && h.snapshots==n &&
                  h.button("Cancel")==1 && h.offer && K5CanAdvance34(h.handle),"invalid snapshot");
        }
        check(K5Movie34(h.handle,old,bytes("K5Party"),bytes("InviteHere"),h.ms)==K5Rejected34 &&
              h.button("InviteHere")==1 && h.snapshots==4,"stale button reached new roster");
        auto attachment=h.stamp;
        check(!K5Attach34(h.handle,2,attachment) && K5Detach34(h.handle,attachment) &&
              !K5Attach34(h.handle,2,attachment) && !K5CanAdvance34(h.handle),"reader downgrade");
        h.stamp=K5AttachMap38(h.handle,2,attachment,Player::snapshot);
        check(h.stamp && h.button("Invite")==1 && h.snapshots==5 &&
              h.button("Invite")==K5Rejected34 && !h.netApi->invites &&
              h.button("Cancel")==1 && h.offer,"late snapshot sent");
        check(h.button("InviteHere")==1 && !h.offer && !h.load && h.snapshots==6,
              "failed to open existing map");
    } else check(h.button("NewCampaign")==1 && h.button("Host")==1 && h.load,"campaign launch");
    const auto loaded=[&](uint64_t token) {
        return K5Loaded34(h.handle,token,bytes(h.starting),bytes("tyranids_race"));
    };
    if(!sync && !direct) {
        const auto cancelled=h.load,mainMovie=h.stamp;
        step(2);
        check(!K5CanAdvance34(h.handle) && h.button("Invite")==K5Rejected34 &&
              !K5Cancelled34(h.handle,cancelled+1) && K5Cancelled34(h.handle,cancelled),"cancel load");
        check(h.button("NewCampaign")==1 && h.button("Host")==1 && h.load && h.load!=cancelled &&
              !K5Attach34(h.handle,2,cancelled) && !loaded(cancelled) && !K5Cancelled34(h.handle,cancelled),
              "cancelled callback reached replacement");
        if(checkpointFirst) check(loaded(h.load) && !h.key,"checkpoint before movie");
        else check((h.stamp=K5Attach34(h.handle,2,h.load))!=0,"movie before checkpoint");
        step(2);
        check(!K5CanAdvance34(h.handle) && h.button("Invite")==K5Rejected34 &&
              !h.netApi->invites,"partial load enabled controls");
        if(checkpointFirst) check((h.stamp=K5Attach34(h.handle,2,h.load))!=0,"late movie");
        else check(loaded(h.load),"late checkpoint");
        check(!K5Detach34(h.handle,mainMovie),"stale main movie detached map");
    }
    check(!loaded(h.load) && !K5Cancelled34(h.handle,h.load),"double load");
    check(h.button("Invite")==1 && h.netApi->invites==1,"invite");
    if(direct) {
        h.otherRace=true;
        check(!K5AttachMap38(h.handle,2,h.stamp,Player::snapshot) && h.snapshots==8 &&
              !K5CanAdvance34(h.handle),"waiting map replaced");
        h.otherRace=false;
    }
    g.netApi->emit(h.netApi->join());
    agree(h.starting);
    if(direct) {
        check(h.snapshots==8 && !h.offer && h.button("InviteHere")==K5Rejected34 &&
              !K5AttachMap38(h.handle,2,0,Player::snapshot),"session replaced");
        auto ticket=h.stamp;
        check(K5Detach34(h.handle,ticket) && !K5CanAdvance34(h.handle) &&
              !K5AttachMap38(h.handle,2,ticket+1,Player::snapshot),"map not detached");
        h.otherRace=true;
        check(!K5AttachMap38(h.handle,2,ticket,Player::snapshot) && h.snapshots==9 &&
              !h.offer && !K5CanAdvance34(h.handle),"different campaign restored map");
        h.otherRace=false;
        h.stamp=K5AttachMap38(h.handle,2,ticket,Player::snapshot);
        check(h.stamp && h.snapshots==10 && !h.offer && K5CanAdvance34(h.handle),"map not restored");
    }
    const net::Viewport25 vp(1920,1080);
    const auto row=vp.project(690,182);
    std::ostringstream visited;
    std::set<unsigned> seen;
    for(unsigned n=0;n<count;++n) {
        vm=std::make_unique<World>();
        auto& game=*vm;
        unsigned site,flag,kind,road,w,d; double x,z;
        std::istringstream meta(line());
        check(bool(meta>>site>>flag>>kind>>x>>z>>road>>w>>d) && site<36 && flag<65025 && road<65025,
              "header");
        check(seen.insert(site).second,"duplicate province");
        if(n) visited<<',';
        visited<<site;
        current=h.site=g.site=site;
        h.path=g.path=line();
        terrain=raw();
        h.terrain=g.terrain=terrain;
        auto strategy=raw(),battle=raw(),after=raw();
        const auto& spec=vc::detail::fields26[site];
        check(h.path==ui::mapKey27(site) && spec.halfX==w && spec.halfZ==d &&
              net::mapOnly(strategy).target==site,"wrong scenario fixture");
        std::ostringstream setup;
        setup.imbue(std::locale::classic());
        setup<<std::setprecision(17)<<"Test26_Setup("<<site<<","
             <<int(spec.schema!=vc::detail::BattleSchema::Tables)<<") Test26_Shape("<<w<<","<<d<<") "
             <<"Test26_Point("<<kind<<","<<x<<","<<z<<") Test26_Area(1)";
        game.exec(setup.str());
        auto turn=h.turn();
        K5Save34 pending{};
        K5Turn34 guestTurn=turn;
        check(!K5TurnNow34(g.handle,&guestTurn) && !guestTurn.session && !guestTurn.connection &&
              !guestTurn.serial && !K5Prepare34(g.handle,turn,bytes(strategy)),"guest advanced campaign");
        check(!K5SaveBegin34(g.handle,&pending) && K5SaveBegin34(h.handle,&pending) &&
              !K5SaveEnd34(g.handle,pending,{},1) &&
              !K5Prepare34(h.handle,turn,bytes(strategy)) && K5SaveEnd34(h.handle,pending,{},1),"save guard");
        check(K5Prepare34(h.handle,turn,bytes(strategy)) && !K5Prepare34(h.handle,turn,bytes(strategy)),"prepare");
        agree(strategy);
        auto mark=h.turn();
        game.exec("K5Control34_Protocol=33");
        check(!K5Begin34(h.handle,mark,game.L,bytes(battle),4),"old script");
        game.exec("K5Control34_Protocol=34");
        check(!K5Begin34(g.handle,mark,game.L,bytes(battle),4) &&
              !K5Begin34(h.handle,turn,game.L,bytes(battle),4) &&
              !K5Begin34(h.handle,mark,nullptr,bytes(battle),4),"stale battle accepted");
        const auto reads=h.reads;
        h.miss=true;
        check(!K5Begin34(h.handle,mark,game.L,bytes(battle),4) && !h.miss && h.reads==reads+1 &&
              K5CanAdvance34(h.handle),"missing terrain committed battle");
        game.exec("assert(Test27_Release())");
        check(K5Begin34(h.handle,mark,game.L,bytes(battle),4) && h.reads==reads+2 &&
              !K5Begin34(h.handle,mark,game.L,bytes(battle),4),"battle start");
        const bool recover=!sync && n==0;
        const bool retryField=sync && n==0;
        const auto initialReads=g.reads;
        if(recover || retryField) g.miss=true;
        step(3);
        check(!g.paint() && !g.screen && !K5Selection34(h.handle,h.turn()),"scene not locked");
        check(!K5FieldMissing34(h.handle) && !K5RetryField34(h.handle),"leader reloaded partner panel");
        if(retryField) {
            const auto stable=h.turn();
            check(!g.miss && g.reads==initialReads+1 && K5FieldMissing34(g.handle),
                  "guest did not report missing field");
            g.miss=true;
            check(K5RetryField34(g.handle) && !K5RetryField34(g.handle) && !K5FieldMissing34(g.handle),
                  "duplicate field retry");
            step(2);
            check(!g.miss && K5FieldMissing34(g.handle) && !g.paint() && !g.screen &&
                  g.reads==initialReads+2 && K5RetryField34(g.handle),"failed field retry accepted input");
            step(3);
            check(!K5FieldMissing34(g.handle) && !K5RetryField34(g.handle) &&
                  g.reads==initialReads+3 && !g.screen && !g.paint() &&
                  stable.connection==h.turn().connection && stable.serial==h.turn().serial,
                  "field retry changed the connection or turn");
        }
        if(recover) {
            // Guest's first SGB request failed. Exercise the public Retry
            // path after a channel interruption, without a new invitation.
            check(!g.miss && g.reads==1,"failed panel repeatedly opened");
            const auto stale=h.turn();
            h.netApi->lost();g.netApi->lost();step();
            check(!g.screen && !g.paint() && h.button("Retry")==1 && g.button("Retry")==1,
                  "retry after interrupted load");
            step(6);
            check(h.turn().connection>stale.connection && !K5Finish34(h.handle,stale) &&
                  g.reads==2 && !g.screen && !g.paint(),"stale connection or missing guest terrain");
        }
        game.exec("Test26_Area(0)");
        step(4);
        K5Map34 hidden{};
        hidden.revision=1;
        check(!K5Overview34(h.handle,&hidden) && !hidden.revision &&
              !K5Overview34(g.handle,&hidden) && !K5CanAdvance34(h.handle) &&
              !K5CanAdvance34(g.handle),"strategic view leaked into battle");
        check(g.screen && g.units==7 && g.own==4 && !h.screen && g.flagKind==kind &&
              !g.flagOwner,"ownership, positions or neutral flag");
        game.exec("assert(Test35_Begin())");
        step(3);
        check(g.screen && g.contacts==3,"visible contacts");
        game.exec("Test35_Hide(1)");
        step(2);
        check(!g.contacts && g.units==7,"stale intel or lost grants");
        game.exec("Test35_Hide(0)");
        step(2);
        check(g.contacts==3,"intel failed to return");
        game.exec("validIntel35=K5Intel35_Sample K5Intel35_Sample=function() return {127,127,1,127,127,2} end");
        step(2);
        check(!g.contacts && g.units==7,"duplicate intel or lost grants");
        game.exec("K5Intel35_Sample=validIntel35 assert(Test35_End())");
        step(2);
        check(!g.contacts && g.units==7,"unavailable visibility");
        auto fresh=h.turn();
        game.exec("Test34_Choose(1,0)");
        check(K5Selection34(h.handle,fresh)==K5Partner34,"host took guest squad");
        game.exec("Test34_Choose(1,2)");
        check(K5Selection34(h.handle,fresh)==K5Partner34,"mixed selection");
        game.exec("Test34_Choose(2,8)");
        check(K5Selection34(h.handle,fresh)==K5Stock34 && !K5Selection34(h.handle,turn),
              "host blocked or stale ticket");
        auto old=g.paint();
        check(old && g.board && !h.paint(),"wrong board");
        K5Blur34(g.handle);
        check(!g.board && !K5Down34(g.handle,old,row.x,row.y,0) &&
              !K5Up34(g.handle,old,row.x,row.y),"stale input after blur");
        g.deny=true;
        check(!g.paint() && !g.board && !K5Down34(g.handle,old,row.x,row.y,0),"failed paint live");
        g.deny=false;
        check(K5Down34(g.handle,g.paint(),row.x,row.y,0),"guest selection");
        const auto goal=vp.cell(road%255,road/255);
        auto draw=g.paint();
        check(K5Direct34(g.handle,draw,goal.x,goal.y,1).sent==1 &&
              !K5Direct34(g.handle,draw,goal.x,goal.y,1).sent,"guest attack");
        step(4);
        game.exec("Test27_InBattle(1,0)");
        const auto point=vp.cell(flag%255,flag/255);
        check(K5Direct34(g.handle,g.paint(),point.x,point.y,0).sent==1,"capture");
        step(4);
        game.exec("Test26_Capture(1) Test27_InBattle(1,1)");
        step(2);
        check(g.screen && g.flagKind==kind && g.flagOwner==1,"capture not observed by guest");
        if(site==34) {
            game.exec("assert(Test39_Wave())");
            step(3);
            check(g.screen && g.units==256 && g.own==128,"large reinforcement wave");
            game.exec("Test34_Choose(256,0)");
            check(K5Selection34(h.handle,h.turn())==K5Stock34,"last host squad");
            game.exec("Test34_Choose(256,255)");
            check(K5Selection34(h.handle,h.turn())==K5Partner34,"large mixed selection");
            const auto corner=vp.cell(0,0),opposite=vp.cell(254,254);
            check(K5Down34(g.handle,g.paint(),corner.x,corner.y,0) &&
                  K5Up34(g.handle,g.paint(),opposite.x,opposite.y),"guest swarm drag");
            for(unsigned pass=1;pass<=2;++pass) {
                if(pass==2) game.exec(
                    "saved=Command_SquadPos Command_SquadPos=function(p,group,cmd,pos) "
                    "if group.key==K5Control20.groups[3] then return false end "
                    "return saved(p,group,cmd,pos) end");
                auto result=K5Direct34(g.handle,g.paint(),goal.x,goal.y,1);
                check(result.sent==128 && !result.failed && !result.busy,"mass command enqueue");
                unsigned states=0,refusals=0,repeated=0;
                for(int pump=0;pump<12;++pump) {
                    if(pump>=4) for(const auto& packet:h.netApi->packets)
                        if(packet.second.rfind("TRY26 ",0)==0) ++repeated;
                    h.step();
                    auto& inbox=g.netApi->packets;
                    for(auto it=inbox.begin();it!=inbox.end();) {
                        if(it->second.rfind("NO26 ",0)==0) ++refusals;
                        if(it->second.rfind("STATE17 ",0)==0) {
                            ++states;
                            // Lose the last cumulative acknowledgement. Only
                            // the remaining 32 orders should need a replay.
                            if(pass==1 && states==4) { it=inbox.erase(it); continue; }
                        }
                        ++it;
                    }
                    if(pump==3) check(states==(pass==1?4u:5u),"incorrect batch receipts");
                    g.step();
                }
                check(states==5 && refusals==pass-1 && repeated==(pass==1?32u:0u),"incorrect retry batch");
                game.exec("assert(Test39_Verify("+std::to_string(pass)+"))");
            }
            game.exec("Command_SquadPos=saved saved=nil");
        }
        game.exec("Test26_Area(2)");
        step(2);
        check(!g.screen && !g.board && !g.paint() && !K5Selection34(h.handle,h.turn()),"scene replaced");
        game.exec("Test26_Area(0)");
        step(3);
        check(g.screen && g.paint(),"scene resume");
        auto end=h.turn();
        check(!K5Finish34(g.handle,end),"guest ended host battle");
        game.exec("Test27_DelayRelease()");
        check(!K5Finish34(h.handle,end),"injected release interruption ignored");
        game.exec("assert(Test27_Releasing())");
        check(K5Finish34(h.handle,end),"retry cleanup");
        game.exec("assert(Test27_Release())");
        step(2);
        check(!g.screen && !g.board && !g.paint(),"stale guest artwork");
        auto map=h.turn();
        check(!K5Advance34(g.handle,map,bytes(after)) && !K5Advance34(h.handle,map,bytes(battle)) &&
              K5Advance34(h.handle,map,bytes(after)) &&
              !K5Advance34(h.handle,map,bytes(after)),"committed result");
        agree(after);
        check(K5SaveBegin34(h.handle,&pending) && K5SaveEnd34(h.handle,pending,bytes(after),0) &&
              !K5SaveEnd34(h.handle,pending,bytes(after),0),"save confirmation");
        check(lua_gettop(game.L)==0 && !g.wrong && !h.wrong,"callback failure");
        current=36;
    }
    check(h.netApi->invites==1 && !g.netApi->invites,"second invitation");
    if(direct) {
        check(h.button("AskLeave")==1 && h.button("Leave")==1 && h.offer &&
              K5CanAdvance34(h.handle) && !h.load,"return to solo on same map");
        h.starting.clear(); // The old starting bytes must never be reused.
        check(h.button("InviteHere")==1 && !h.offer && h.snapshots==11 &&
              h.button("Invite")==K5Rejected34 && h.button("Cancel")==1 &&
              h.netApi->invites==1 && h.offer,"expired solo checkpoint");
    }
    // Disarm while both local platform doubles still exist.
    h.netApi->mate=nullptr;g.netApi->mate=nullptr;
    h.close();g.close();
    std::cout<<"PLAY34 OK sites="<<count<<" synchronous="<<int(sync)<<" captures="<<count
             <<" saves="<<count<<" invitations=1 seats=2 commands="<<2*count+(seen.count(34)?255:0)<<" mode="<<mode
             <<" retries="<<int(!sync)<<" provinces="<<visited.str()<<"\n";
}
} // namespace
int main(int argc,char** argv) {
    unsigned site=36;
    try {
        check(argc==3,"build and launch mode required");
        play(argv[1],argv[2],site);
        return 0;
    } catch(const std::exception& e) {
        std::cerr<<"PLAY34 failure";
        if(argc==3) std::cerr<<" mode="<<argv[2];
        if(site<36) std::cerr<<" province="<<site;
        std::cerr<<": "<<e.what()<<'\n';
        return 1;
    }
}
