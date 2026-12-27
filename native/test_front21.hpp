// Included from loop19.cpp after the transport test double. No game, SDK
// runtime, personal identifiers, user files, or messages to real accounts.
using vc::Bytes;
using vc::party21::Page;
using vc::party21::Surface;
using vc::party21::Services;
using vc::party21::Front;

struct Directory {
    struct Person {
        Peer id;
        const char* name;
        EPersonaState state=k_EPersonaStateOnline;
        EFriendRelationship status=k_EFriendRelationshipFriend;
    };
    std::vector<Person> people;
    bool send=false;
    Peer to=0;
    uint32_t attempts=0;
    Str invitation;
    int GetFriendCount(int flags) const {
        check(flags==k_EFriendFlagImmediate,"unsupported friends filter");
        return int(people.size());
    }
    CSteamID GetFriendByIndex(int i,int flags) const {
        check(i>=0 && i<GetFriendCount(flags),"bad friend index");
        return CSteamID(people.at(i).id);
    }
    Person lookup(CSteamID who) const {
        for(auto& row:people) if(row.id==who.ConvertToUint64()) return row;
        return {0,"",k_EPersonaStateOffline,k_EFriendRelationshipNone};
    }
    EFriendRelationship GetFriendRelationship(CSteamID who) const { return lookup(who).status; }
    EPersonaState GetFriendPersonaState(CSteamID who) const { return lookup(who).state; }
    const char* GetFriendPersonaName(CSteamID who) const { return lookup(who).name; }
    bool InviteUserToGame(CSteamID who,const char* code) {
        ++attempts;
        to=who.ConvertToUint64(); invitation=code;
        return send;
    }
};
using DirectoryLink=SteamEndpoint<Messages,Directory,Message>;

struct Screen21 {
    std::map<Str,bool> flags;
    std::map<Str,Str> fields;
    Str failOn;
    unsigned writes=0;
    vc::party21::Binding binding() {
        return {[this](const Str& name,bool value){
                     ++writes;
                     if(name==failOn) return false;
                     flags[name]=value; return true;
                 },[this](const Str& name,const Str& value){
                     ++writes;
                     if(name==failOn) return false;
                     fields[name]=value; return true;
                 }};
    }
    void one(Str expected) const {
        int n=0;
        for(auto& row:flags) if(row.first!="_root.K5Ready" && row.second) {
            ++n;
            check(row.first=="_root.K5"+expected+"._visible","wrong movie layer");
        }
        check(n==int(!expected.empty()),"overlapping dialogs");
    }
};

void movieTest() {
    using vc::party21::Movie;
    using vc::party21::Presentation;
    const Presentation idle{Page::Closed,"","",true};
    Screen21 a1;
    Movie main(Surface::Main,a1.binding());
    check(!main.bind({}) && !a1.flags.at("_root.K5Ready") && !main.ready(),"inactive movie");
    check(main.bind(idle) && a1.flags.at("_root.K5Ready"),"menu host lost");
    check(main.paint({Page::Mode,"","",true}),"mode view");
    a1.one("Mode");
    auto writes=a1.writes;
    check(main.paint({Page::Mode,"","",true}) && a1.writes==writes,"redundant redraw");
    check(main.paint({Page::Loading,"","",true}),"hide while loading");
    a1.one("");
    check(!main.paint({Page::Waiting,"","",true}) && !main.ready() &&
          !a1.flags.at("_root.K5Ready"),"wrong movie surface");
    Screen21 m;
    Movie map(Surface::Map,m.binding());
    check(map.bind({Page::Roster,"Север","В сети",true}),"roster unavailable");
    m.one("Roster");
    check(m.fields.at("_root.K5Roster.Title.text")=="Север" &&
          m.fields.at("_root.K5Roster.Detail.text")=="В сети","bad roster data");
    check(map.paint({Page::Waiting,"Север","",true}) &&
          m.fields.at("_root.K5Roster.Title.text").empty(),"prior user in hidden panel");
    m.one("Waiting");
    check(map.paint({Page::Linked,"Север","",true}),"missing status");
    m.one("Linked");
    m.failOn="_root.K5Notice.Detail.text";
    check(!map.paint({Page::Notice,"Ошибка","",true}) && !map.ready(),"partial notice");
    m.one("");
    m.failOn.clear();
    check(map.bind(idle) && map.detach(),"movie reuse");
    check(!m.flags.count("_root.K5Ready"),"foreign variable");
    for(auto& row:m.fields) check(row.second.empty(),"left player data");
    a1.failOn="_root.K5Joining.Title.text";
    check(!main.bind(idle) && !a1.flags.at("_root.K5Ready"),"incomplete movie activated");
    Movie absent(Surface::Main,{});
    check(!absent.bind(idle) && !absent.detach(),"missing binding");
}

void menuTest(const Str& build,const std::filesystem::path& fixtures) {
    movieTest();
    auto map=readFile(fixtures/"first.cmp");
    auto battle=readFile(fixtures/"city.sav");
    auto lost=map;
    auto header=lost.find("DATAMMTR");
    check(header!=Str::npos && lost.at(header+24+31*29)==10,"synthetic capital");
    lost.at(header+24+31*29)=3;
    check(mapOnly(lost).sites.at(31).owner==3,"capital transferred");
    using vc::party21::label;
    check(label(nullptr).empty() && label("<$\r\n>").empty() && label("   Рой    IV ")=="Рой IV" &&
          label("В\u202eе\u200dт\u200bер")=="Ветер" && label("\xf4\x90\x80\x80").empty() &&
          label("\xf0\x80\x80\xaf").empty() && label("\xe2\x82").empty() &&
          label("\xed\xa0\x80").empty() && label("1234567890123456789👏🏻")=="1234567890123456789👏…","friend label");
    Directory d;
    Messages pipe(b);
    DirectoryLink ep(pipe,d,user(101));
    uint64_t session=77;
    bool dispatch=true;
    Str sent;
    int clicks=0;
    Services svc{true,true,true,true,[&](Bytes path){sent=Str(path);++clicks;return dispatch;},
                 [&](){return session;}};
    using UI=Front<DirectoryLink,Directory>;
    constexpr auto main=Surface::Main;
    constexpr auto world=Surface::Map;
    for(int missing=0;missing<6;++missing) {
        Services partial=svc;
        switch(missing) {
            case 0: partial.movie=false; break;
            case 1: partial.steam=false; break;
            case 2: partial.simulation=false; break;
            case 3: partial.guestView=false; break;
            case 4: partial.stock={}; break;
            case 5: partial.freshSession={}; break;
        }
        UI closed(ep,d,user(101),build,partial);
        check(!closed.view().enabled && !closed.command(main,"K5Party","NewCampaign",0)
              && !closed.mapLoaded(map,"tyranids_race") && !closed.blocksTurns(),"unguarded activation");
    }
    UI ui(ep,d,user(101),build,svc);
    auto cmd=[&](Surface source,Bytes arg){return ui.command(source,"K5Party",arg,500);};
    auto launch=[&](){return cmd(main,"LoadCampaign") && cmd(main,"Host");};
    check(!ui.command(main,"ButtonClicked","NewCampaign",0) && !cmd(world,"NewCampaign") &&
          !cmd(main,"Menu") && !cmd(main,"Invite") && !cmd(main,"Host") && !clicks,"foreign command");
    for(auto button:{"NewCampaign","ContinueCampaign","LoadCampaign"}) {
        int initial=clicks;
        check(cmd(main,button) && ui.view().page==Page::Mode && ui.blocksTurns() &&
              !cmd(world,"Solo") && !cmd(main,"NewCampaign") && cmd(main,"Cancel") &&
              ui.view().page==Page::Closed && initial==clicks,"mode cancelled");
        check(cmd(main,button) && cmd(main,"Solo") && !cmd(main,"Solo") &&
              clicks==initial+1 && sent==button && ui.controlsMap(),"solo route");
        check(cmd(main,button) && cmd(main,"Host") && ui.view().page==Page::Loading &&
              sent==button && clicks==initial+2 && !cmd(world,"Invite"),"host route");
        ui.leave(); // user backs out of the stock load/race selection dialog
        check(!ui.mapLoaded(map,"tyranids_race") && ui.controlsMap(),"stale load");
    }
    dispatch=false;
    check(!launch() && ui.view().page==Page::Closed,"stock menu failure");
    dispatch=true;
    for(auto& blob:{Str(),battle,lost,map}) {
        check(launch() && !ui.mapLoaded(blob,blob==map?"ork_race":"tyranids_race") &&
              ui.view().page==Page::Notice && !cmd(world,"Invite") && cmd(world,"Cancel") &&
              ui.controlsMap(),"invalid strategy accepted");
    }
    check(launch() && ui.mapLoaded(map,"tyranids_race") && !ui.mapLoaded(map,"tyranids_race") &&
          ui.view().page==Page::Empty && !cmd(world,"Next") && !cmd(world,"Invite"),"empty roster");
    d.people={{b,"Жук"}, {a,"Я"}, {other,"Арфа"}, {b,"Дубль"},
             {user(555).ConvertToUint64(),"Нет",k_EPersonaStateOffline},
             {user(666).ConvertToUint64(),"Невидимый",k_EPersonaStateInvisible},
             {user(777).ConvertToUint64(),"Чужой",k_EPersonaStateOnline,k_EFriendRelationshipBlocked},
             {user(888).ConvertToUint64(),"<>$"}};
    check(cmd(world,"Refresh") && ui.view().title=="Арфа" && cmd(world,"Prev") &&
          ui.view().title=="Жук" && cmd(world,"Refresh") && ui.view().title=="Жук" &&
          cmd(world,"Next") && ui.view().title=="Арфа" && cmd(world,"Next") &&
          !cmd(main,"Invite") && !d.attempts,"roster selection");
    d.people.at(0).name="Вереск";
    check(!cmd(world,"Invite") && ui.view().title=="Вереск" && !d.attempts,"stale persona");
    d.people.at(0).state=k_EPersonaStateOffline;
    check(!cmd(world,"Invite") && ui.view().title=="Арфа" && !d.attempts,"friend went offline");
    d.people.at(0).state=k_EPersonaStateOnline;
    check(cmd(world,"Refresh") && cmd(world,"Next") && ui.view().title=="Вереск" &&
          !cmd(world,"Invite") && d.attempts==1 && !ep.leader(),"Steam refusal");
    d.send=true;
    check(!cmd(world,"Invite") && d.attempts==1,"reused session");
    ++session;
    check(cmd(world,"Invite") && ui.view().page==Page::Waiting && !cmd(world,"Invite") &&
          !cmd(world,"Refresh") && d.to==b && d.attempts==2 && !ui.controlsMap() &&
          accepted(a,b,build,d.invitation).session==session,"invite dispatch");
    ui.tick(1,[](const Move&){return false;});
    ui.update(500+UI::timeoutMs-1);
    check(ui.view().page==Page::Waiting && ep.leader(),"early expiry");
    ui.update(500+UI::timeoutMs);
    check(ui.view().page==Page::Notice && !ep.leader() && cmd(world,"Cancel") &&
          ui.controlsMap(),"timeout released map");
    auto start=[&](){
        ++session;
        return launch() && ui.mapLoaded(map,"tyranids_race") && cmd(world,"Next") && cmd(world,"Invite");
    };
    check(start() && cmd(world,"Cancel") && !ep.leader() && !ui.blocksTurns(),"cancel waiting");
    check(start(),"restart");
    SteamNetworkingMessagesSessionFailed_t fail{};
    fail.m_info.m_identityRemote=identity(other);
    ep.failed(fail); ui.update(501);
    check(ui.view().page==Page::Waiting,"other player failure");
    fail.m_info.m_identityRemote=identity(b);
    ep.failed(fail); ui.update(502);
    check(ui.view().page==Page::Lost && !cmd(main,"Retry") && cmd(world,"Retry") &&
          ui.view().page==Page::Waiting,"retry with same player");
    d.people.at(0).status=k_EFriendRelationshipBlocked;
    ui.tick(503,[](const Move&){return false;});
    check(ui.view().page==Page::Notice && !ep.leader() && cmd(world,"Cancel"),"friend removed");
    std::cout<<"MENU OK launchers=3 guards=6 roster=2 timeout=1 retry=1"<<std::endl;
}
