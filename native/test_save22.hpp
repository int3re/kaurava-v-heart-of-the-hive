// Test-only adapter for a native .cmp already committed by the host. A cold
// guest receives only an initial strategic snapshot, never a file to install.
using vc::save22::StockSave;
using vc::save22::Status;
bool progress22(const Snapshot& s) {
    auto cp=mapOnly(s.raw);
    auto& city=cp.sites.at(34);
    return s.phase==Phase::Map && s.rows.empty() && cp.target==35 &&
           city.owner==10 && city.buildings==std::vector<Str>{"fixture_hive","fixture_tower"} &&
           city.garrison==std::vector<Str>{"fixture_squad"} &&
           cp.wargear==std::vector<uint32_t>{100,101,102} && cp.sites.at(31).owner==10;
}
void saveTest22(Leader& leader,const std::filesystem::path& folder) {
    StockSave store;
    auto first=store.begin(leader);
    check(first && store.busy() && !store.begin(leader) && store.cancel(*first),"transaction overlap");
    auto second=store.begin(leader);
    check(second && store.complete(leader,*first,"").status==Status::Unknown &&
          store.busy(),"obsolete callback");
    auto file=readFile(folder/"second.cmp");
    auto equivalent=readFile(folder/"named.cmp");
    auto wrong=readFile(folder/"first.cmp");
    auto battle=readFile(folder/"masts.sav");
    check(store.complete(leader,*second,battle).status==Status::Invalid && !store.busy(),
          "battle was treated as a strategy save");
    check(store.complete(leader,store.begin(leader).value(),wrong).status==Status::Different,
          "previous map accepted");
    auto changed=file;
    auto at=changed.find("fixture_squad");
    check(at!=Str::npos,"missing garrison");
    changed[at]='x';
    check(store.complete(leader,store.begin(leader).value(),changed).status==Status::Different,
          "garrison mismatch ignored");
    check(store.complete(leader,store.begin(leader).value(),file.substr(0,file.size()-7)).status==Status::Invalid,
          "truncated save accepted");
    check(file!=equivalent && store.complete(leader,store.begin(leader).value(),equivalent).status==Status::Confirmed,
          "renamed save should match");
    auto request=store.begin(leader).value();
    auto result=store.complete(leader,request,file);
    check(result.status==Status::Confirmed && result.revision==leader.view().revision &&
          store.complete(leader,request,file).status==Status::Unknown && progress22(leader.view()),
          "save did not match committed campaign");
}
void restart22(const Str& build,const std::filesystem::path& input,unsigned short port,bool recorded) {
    const bool hosting=!port;
    Socket listener;
    const auto me=hosting?user(101):user(202);
    Messages pipe(hosting?b:a);
    Friends friends{hosting?b:a,pipe.socket};
    Endpoint ep(pipe,friends,me);
    Services services{true,true,true,true,[](Bytes k){return k=="LoadCampaign";},[]{return 200;}};
    TestUI ui(ep,friends,me,build,services);
    Screen21 screen;
    vc::party21::Movie panel(hosting?Surface::Map:Surface::Main,screen.binding());
    if(hosting) {
        auto stock=readFile(recorded?input:input/"second.cmp");
        std::cout<<listener.listenLocal()<<std::endl;
        pipe.socket.acceptLocal(listener);
        check(ui.command(Surface::Main,"K5Party","LoadCampaign",1) &&
              ui.command(Surface::Main,"K5Party","Host",2) &&
              ui.mapLoaded(stock,"tyranids_race") && panel.bind(ui.view()) &&
              ui.command(Surface::Map,"K5Party","Invite",3),"resume dialog");
        check(ep.leader() && ep.leader()->parties().session==200,"previous campaign identity");
        auto obsolete=invite({100,a,b,build,"tyranids_race"});
        pipe.buffered="JOIN23 "+obsolete;
        pipe.armed=true;
        ui.tick(4,[](const Move&){return false;});
        check(!pipe.armed && !ep.ready() && !pipe.maps && !pipe.outstanding,"old session resumed");
        SteamNetworkingMessagesSessionRequest_t request{};
        request.m_identityRemote=identity(b);
        check(ep.request(request),"new peer refused");
    } else {
        pipe.socket.dial(port);
        auto code=pipe.socket.get();
        GameRichPresenceJoinRequested_t accept{};
        check(code.size()<sizeof(accept.m_rgchConnect),"bad code");
        std::copy(code.begin(),code.end(),accept.m_rgchConnect);
        accept.m_steamIDFriend=user(101);
        check(panel.bind(ui.view()) && ui.acceptedInvite(Surface::Main,accept,3),"rejoin refused");
    }
    std::vector<Move> moves;
    pumpOne(ui,panel,pipe,moves,5);
    pumpOne(ui,panel,pipe,moves,6);
    screen.one("Linked");
    auto& state=hosting?ep.leader()->view():ep.partner()->view();
    check((recorded || progress22(state)) && state.phase==Phase::Map && state.rows.empty() &&
          state.connection==1 && state.starts==0 && !state.applied &&
          (ui.controlsMap()==hosting) && moves.empty() && state.raw.find("DATASGFI")==Str::npos,
          "restart diverged");
    auto cp=mapOnly(state.raw);
    check(cp.sites.at(31).owner==10,"inactive mothership");
    if(hosting) {
        auto stock=readFile(recorded?input:input/"second.cmp");
        check(vc::save22::sections(stock)==vc::save22::sections(state.raw),"changed strategic data");
        check(pipe.socket.get()=="loaded" && pipe.maps==1,"missing cold guest");
    } else {
        pipe.socket.put("loaded");
    }
    const auto& site=cp.sites.at(recorded?32:34);
    std::cout<<"RELOAD "<<(hosting?"HOST":"GUEST")<<" OK province="<<(recorded?32:34)
             <<" owner="<<site.owner<<" structures="<<site.buildings.size()
             <<" garrison="<<site.garrison.size()<<" wargear="<<cp.wargear.size()
             <<" map="<<cp.digest<<std::endl;
    check(panel.detach(),"movie cleanup");
    ui.leave();
}
