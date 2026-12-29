// Diagnostic binary only. Reuse the opaque two-client queues and Lua fixtures.
// The legacy executable entry point is not called. No socket or Steam startup.
#define main unusedNetworkTests30
#include "loop19.cpp"
#undef main
#include "scene30.hpp"
#include <iomanip>

namespace {
struct Screen30 final:Surface30 {
    View30 view{};
    unsigned writes=0,clears=0;
    bool reject=false;
    bool replace(const Ground30& field,const View30& next) override {
        check(next.province==field.field().territory(),"wrong local map");
        ++writes;
        if(reject) return false;
        view=next;
        return true;
    }
    void clear() noexcept override { ++clears;view={}; }
    const Actor30& at(uint32_t id) const {
        for(auto& actor:view.actors) if(actor.id==id) return actor;
        throw std::runtime_error("missing local model");
    }
    void save(const char* label) const {
        std::cout<<"VIEW "<<label<<' '<<view.province<<' '<<view.tyrant.hp<<' '<<view.tyrant.maximum
                 <<' '<<view.actors.size()<<' '<<view.points.size()<<'\n';
        for(const auto& actor:view.actors) {
            auto pos=actor.position;
            std::cout<<"UNIT "<<actor.id<<' '<<actor.kind<<' '<<actor.instance<<' '<<actor.hp<<' '<<actor.maximum
                     <<' '<<actor.mine<<' '<<actor.selected<<' '<<actor.pending<<' '<<pos.x<<' '<<pos.y<<' '
                     <<pos.z<<' '<<actor.yaw<<' '<<actor.restPhase<<' '<<actor.walkPhase<<' '<<actor.walking<<'\n';
        }
        for(const auto& marker:view.points)
            std::cout<<"MARK "<<marker.point.x<<' '<<marker.point.z<<' '<<marker.position.x<<' '
                     <<marker.position.y<<' '<<marker.position.z<<'\n';
    }
};
struct Fixture30 {
    Frame25 next;
    unsigned reads=0;
    Frame25 observe30() { ++reads;return next; }
};
bool near30(double lhs,double rhs) { return std::abs(lhs-rhs)<.00001; }

void lifecycle30(const Str& sgb) {
    // All values arrive through the same synchronous observer as the game.
    Screen30 screen;
    bool corrupt=false,missing=false;
    Fixture30 f;
    Scene30 scene(screen,[&](uint32_t site) {
        check(site==34,"illegal local map request");
        if(missing) return Str{};
        auto result=sgb;
        if(corrupt) result.at(result.find("DATAHMAP")+97)^=1;
        return result;
    });
    auto key=scene.connect();
    auto& t=f.next;
    t.token=t.battle=1; t.province=34;
    t.tyrant={4275,5000};t.points={{127,127,1,1,0}};
    for(uint32_t i=1;i<=17;++i) t.squads.push_back({i,i,127,127,349,500});
    t.mine={1,3,7};t.chosen={1};t.pending={7};
    const auto draw=[&](uint64_t ms){return scene.draw(key,f,ms);};
    check(draw(0)==Draw30::Visible && screen.view.actors.size()==17,"17 model families");
    auto first=screen.at(1);
    check(first.selected && first.mine && !first.pending && screen.at(7).pending &&
          !screen.at(2).mine && first.position.x==0 && first.position.z==0,"incorrect guest roles");
    auto& unit=t.squads[0];
    ++t.token;unit.x=137;
    check(draw(100)==Draw30::Visible && screen.at(1).position.x==0,"initial teleport");
    check(draw(150)==Draw30::Visible && screen.at(1).instance==first.instance &&
          near30(screen.at(1).position.x,126.*5/127) && near30(screen.at(1).yaw,.7853981634) &&
          screen.at(1).walking>.6 && screen.at(1).walking<1,"wrong halfway pose");
    ++t.token;t.chosen.clear();unit.hp=210;
    check(draw(160)==Draw30::Visible && !screen.at(1).selected && screen.at(1).hp==210,
          "selection refresh restarted locomotion");
    check(draw(200)==Draw30::Visible && near30(screen.at(1).position.x,126.*10/127) &&
          near30(screen.at(1).walking,1),"final stride delayed");
    check(draw(320)==Draw30::Visible && screen.at(1).walking==0,"no return to rest");
    ++t.token;unit.z=0;
    check(draw(400)==Draw30::Visible && near30(screen.at(1).position.z,-126) &&
          screen.at(1).walking==0,"invented long run");
    ++t.token;unit.z=6;
    check(draw(1001)==Draw30::Visible && screen.at(1).walking==0,"old sample interpolated");
    for(uint64_t ms=1100;ms<=1700;ms+=100) {
        ++t.token;check(draw(ms)==Draw30::Visible,"rest sample");
    }
    ++t.token;unit.z=10;
    check(draw(1800)==Draw30::Visible && draw(1860)==Draw30::Visible &&
          screen.at(1).walking>.8,"first step after long idle");
    ++t.token;unit.z=12;
    auto midpoint=screen.at(1).position.z;
    check(draw(1860)==Draw30::Visible && near30(screen.at(1).position.z,midpoint),"motion discontinuity");
    ++t.token;unit.z=8;unit.x=138;
    check(draw(1960)==Draw30::Visible && draw(2060)==Draw30::Visible,"orientation sample");
    ++t.token;unit.z=4;unit.x=137;
    check(draw(2060)==Draw30::Visible && draw(2110)==Draw30::Visible &&
          std::abs(screen.at(1).yaw)>3.10,"turned through long arc");
    const auto recent=t;
    ++t.token;t.squads.erase(t.squads.begin());t.mine.erase(1);
    check(draw(2160)==Draw30::Visible && screen.view.actors.size()==16 &&
          screen.view.actors.front().id==2,"absent actor not dropped");
    t=recent;
    check(draw(2161)==Draw30::Ignored && screen.view.actors.size()==16,"old frame restored absent actor");
    t.token+=2;
    check(draw(2200)==Draw30::Visible && screen.at(1).instance!=first.instance,"reused a retired actor");
    const auto instance=screen.at(1).instance;
    ++t.token;t.squads[0].kind=4;
    check(draw(2300)==Draw30::Visible && screen.at(1).instance!=instance,"wrong rig reused");
    check(draw(5299)==Draw30::Visible && draw(5300)==Draw30::Hidden && !screen.view.stream,
          "expired picture stayed visible");
    check(draw(5301)==Draw30::Ignored && !screen.view.stream,"replay restored expired picture");
    auto oldKey=key;
    key=scene.connect();t=recent;t.token=1;
    check(draw(0)==Draw30::Visible,"new stream rejected");
    auto reads=f.reads;
    check(!scene.disconnect(oldKey) && scene.draw(oldKey,f,99999)==Draw30::Ignored &&
          f.reads==reads && screen.view.stream==key.id,"delayed departure cleared new stream");
    ++t.token;t.battle=t.token;
    first=screen.at(1);
    check(draw(10)==Draw30::Visible && screen.at(1).instance!=first.instance,"reused battle actor");
    check(draw(9)==Draw30::Ignored,"backwards clock");
    auto valid=t;
    auto malformed=[&](auto damage,const char* why) {
        t=valid;t.token=3;
        damage();
        check(draw(11)==Draw30::Invalid && !screen.view.stream,why);
    };
    malformed([&]{t.squads[0].kind=18;},"non-networked actor leaked");
    malformed([&]{t.squads[0].id=0;},"zero actor id");
    malformed([&]{t.squads[1].id=1;},"duplicate actor");
    malformed([&]{t.squads[0].z=255;},"outside grid");
    malformed([&]{t.squads[0].hp=501;},"bad health");
    malformed([&]{t.held=true;},"cutscene with units");
    malformed([&]{t.chosen={2};},"host actor selected");
    malformed([&]{t.mine={46};},"hidden actor selected");
    malformed([&]{t.tyrant.maximum=0;},"invalid commander health");
    malformed([&]{t.points[0].kind=4;},"invalid point");
    malformed([&]{t.province=32;},"wrong province");
    malformed([&]{t.province=36;},"non-Kaurava battlefield");
    t=valid;t.token=4;
    screen.reject=true;
    check(draw(12)==Draw30::Invalid && !screen.view.stream,"stale surface after renderer loss");
    screen.reject=false;
    ++t.token;
    check(draw(13)==Draw30::Visible && scene.disconnect(key) && !screen.view.stream,"disconnect");
    key=scene.connect();corrupt=true;
    check(draw(1)==Draw30::Invalid && !screen.view.stream,"corrupt SGB accepted");
    corrupt=false;missing=true;++t.token;
    check(draw(2)==Draw30::Invalid && !screen.view.stream,"missing SGB accepted");
    missing=false;++t.token;
    check(draw(3)==Draw30::Visible,"map retry");
    ++t.token;t.squads.clear();t.mine.clear();t.pending.clear();t.chosen.clear();
    check(draw(4)==Draw30::Visible && screen.view.actors.empty() && screen.view.tyrant.visible(),
          "commander acquired a simulated position");
    t={};
    check(draw(5)==Draw30::Hidden && !screen.view.stream,"empty view retained world");
    rejected([]{rig30(0);});rejected([]{rig30(18);});
    Ground30 ground("4p_k5_breakwater",sgb);
    rejected([&]{ground.height(129,0);});
    rejected([&]{ground.height(0,std::numeric_limits<double>::quiet_NaN());});
    rejected([&]{ground.metres(255);});
    rejected([&]{Ground30 bad("4p_k5_masts",sgb);});
}


void play30() {
    const auto count=std::stoul(line26());
    check(count && count<=36,"invalid route");
    auto home=bytes(line26());
    Str data,key;
    const Str build(64,'b');
    Mail27 up(b),down(a);up.otherEnd=&down;down.otherEnd=&up;
    Directory owner,guest;owner.people={{b,"Друг"}};owner.send=true;guest.people={{a,"Ведущий"}};
    uint64_t now=0;
    Services services{true,true,true,true,[](Bytes k){return k=="NewCampaign";},[]{return uint64_t(901);}};
    auto load=[&](Bytes query){check(query==key,"provider path mismatch");return data;};
    Run27 server(up,owner,user(101),build,services,load),client(down,guest,user(202),build,services,load);
    Screen30 screen;
    unsigned reads=0;
    Scene30 observer(screen,[&](uint32_t site){
        ++reads;return load(vc::party21::mapKey27(site));
    });
    const auto channel=observer.connect();
    auto step=[&](uint64_t elapsed=1) {
        now+=elapsed;
        check(server.tick(now) && client.tick(now),"campaign loop");
        check(!server.observe30().token,"host acquired partner view");
        const auto status=observer.draw(channel,client,now);
        if(client.status()==Status27::Fighting)
            check(status==Draw30::Visible && screen.view.stream==channel.id,"missing battlefield");
        else check(!screen.view.stream && status!=Draw30::Visible,"world remained after campaign transition");
        check(!up.outstanding && !down.outstanding,"network packet leak");
    };
    auto settle=[&] {
        for(int i=0;i<5;++i) step();
        check(client.menu().page==Page::Linked && server.menu().page==Page::Linked,"failed to connect");
    };
    check(server.command(Surface::Main,"K5Party","NewCampaign",++now) &&
          server.command(Surface::Main,"K5Party","Host",++now) &&
          server.mapLoaded(home,"tyranids_race") &&
          server.command(Surface::Map,"K5Party","Invite",++now),"cannot begin campaign");
    GameRichPresenceJoinRequested_t welcome{};
    welcome.m_steamIDFriend=user(101);
    check(owner.invitation.size()<sizeof(welcome.m_rgchConnect),"invite length");
    std::copy(owner.invitation.begin(),owner.invitation.end(),welcome.m_rgchConnect);
    check(client.onInvite(Surface::Main,welcome,now),"join");
    settle();
    for(unsigned index=0;index<count;++index) {
        unsigned site,flag,kind,road,w,d;
        double x,z;
        std::istringstream meta(line26());
        check(bool(meta>>site>>flag>>kind>>x>>z>>road>>w>>d) && site<36,"bad map fixture");
        key=line26();data=large26(line26());
        auto strategy=bytes(line26()),fight=bytes(line26()),result=bytes(line26());
        if(!index) {
            check(site==34,"start at port");
            lifecycle30(data);
        }
        const auto& spec=vc::detail::fields26[site];
        Ground30 ground(spec.stem,data);
        for(unsigned iz=0;iz<=8;++iz) for(unsigned ix=0;ix<=8;++ix) {
            double u=(int(ix)-4)*(w-3.75)/4.,v=(int(iz)-4)*(d-1.25)/4.;
            std::cout<<"RELIEF "<<site<<' '<<u<<' '<<v<<' '<<ground.height(u,v)<<'\n';
        }
        if(w!=d) {
            Screen30 crop;
            Scene30 edge(crop,[&](uint32_t){return data;});
            auto tag=edge.connect();
            Fixture30 bounds;bounds.next.token=1;bounds.next.battle=1;bounds.next.province=site;
            bounds.next.squads={{1,2,127,127,2,5},{2,2,0,0,5,5}};
            bounds.next.points={{0,0,1,1,0},{127,127,3,0,0}};
            check(edge.draw(tag,bounds,0)==Draw30::Visible && crop.view.actors.size()==1 &&
                  crop.view.points.size()==1,"rectangular map margin acquired a model");
        }
        LocalLua27 world;
        world.run("Test26_Setup",int(site),int(spec.schema!=vc::detail::BattleSchema::Tables));
        world.run("Test26_Shape",int(w),int(d));
        coordinates26(world,"Test26_Point",int(kind),x,z);
        const auto formation=[&](double dx,double dz) {
            constexpr std::array<std::array<double,2>,7> layout{{
                {-4,4},{5,-3},{0,0},{7,2},{-6,-3},{3,6},{-1,8}
            }};
            int id=0;
            for(const auto& offset:layout)
                coordinates26(world,"Test26_Soldier",++id,offset[0]+dx,offset[1]+dz);
        };
        formation(1,-2);world.run("Test26_Area",1);
        check(server.prepare(server.ticket().value(),strategy),"attack");
        settle();
        check(server.begin(server.ticket().value(),world.state.get(),fight,4),"battle");
        settle();
        check(client.status()==Status27::Scene && !screen.view.stream,"intro exposed location");
        world.run("Test26_Area",0);step();
        check(screen.view.province==site && screen.view.tyrant.hp==4275 && screen.view.tyrant.maximum==5000 &&
              screen.view.actors.size()==7 && screen.view.points.size()==1,"wrong observed actors");
        check(screen.at(1).kind==3 && screen.at(2).kind==4 && screen.at(3).kind==8 &&
              screen.at(1).mine && !screen.at(2).mine,"bad hero or ownership");
        screen.save("idle");
        const auto initial=screen.at(1).instance;
        formation(0,0);
        step(100);step(50);
        screen.save("moving");
        check(screen.at(1).instance==initial && screen.at(1).walking>.6,"moving sample lost");
        step(145);
        screen.save("settled");
        check(screen.at(1).walking==0 && screen.at(1).instance==initial,"bad gait release");
        world.run("Test26_Area",2);step();
        check(!screen.view.stream,"held view not retired");
        world.run("Test26_Area",0);step();
        check(screen.at(1).instance!=initial,"retained actor across cutscene");
        world.run("Test27_Replace");step(100);
        check(screen.view.actors.size()==7 && screen.view.actors.front().id==2 &&
              screen.view.actors.back().id==8,"dead actor was reused");
        world.run("Test26_BadPosition",1);
        step(100);
        step(Run27::staleMs);
        check(client.status()==Status27::Stale && !client.observe30().token && !screen.view.stream,
              "bad sample did not retire stale world");
        world.run("Test26_BadPosition",7);step();
        check(client.status()==Status27::Fighting && screen.view.stream,"did not recover");
        // A dropped observation and a restart at either end. Every new
        // connection must acquire fresh local actor lifetimes.
        const auto before=screen.at(2).instance;
        up.reject=true;step(100);
        check(server.status()==Status27::Lost && server.command(Surface::Map,"K5Party","Retry",now),
              "host retry");
        settle();
        const auto after=screen.at(2).instance;
        check(after!=before,"host reconnect inherited a model");
        SteamNetworkingMessagesSessionFailed_t fail{};
        fail.m_info.m_identityRemote=identity(a);
        client.onFailure(fail);
        check(observer.draw(channel,client,now)==Draw30::Hidden && !screen.view.stream &&
              client.command(Surface::Main,"K5Party","Retry",now),"guest loss did not clear scene");
        settle();
        check(screen.at(2).instance!=after,"guest reconnect inherited a model");
        world.run("Test27_InBattle",0,0);
        check(server.finish(server.ticket().value()),"battle result");
        world.run("Test27_Release");step();
        check(!screen.view.stream && client.status()==Status27::Result,"battle result left ghosts");
        check(server.advance(server.ticket().value(),result),"advance");
        settle();
        check(server.saved(server.save().value(),result).status==vc::save22::Status::Confirmed,"save");
    }
    check(reads==count && owner.attempts==1,"reloaded terrain or repeated invite");
    std::cout<<"SCENE OK sites="<<count<<" reconnects="<<count*2<<" commands=0\n";
}
} // namespace

int main() {
    try {
        std::cout<<std::setprecision(14);
        for(uint32_t i=1;i<=17;++i) {
            const auto& m=rig30(i);
            std::cout<<"RIG "<<i<<' '<<m.stem<<' '<<m.rest<<' '<<m.walk<<' '
                     <<m.restFrames<<' '<<m.walkFrames<<' '<<m.layerA<<' '<<m.layerB<<' '<<m.layerC<<'\n';
        }
        play30();
        return 0;
    } catch(const std::exception& e) {
        std::cerr<<e.what()<<'\n';
        return 1;
    }
}
