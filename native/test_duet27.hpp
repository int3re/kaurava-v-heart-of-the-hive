#pragma once
// A second independent test. One process sees the archived game callbacks.
// Its peer receives only the ordinary protocol messages and reads local maps.
// Socket is the same loopback-only transport double used by the earlier suite.
void duet27(const Str& build,const std::filesystem::path& data,bool hosting,const Str& source) {
    Socket wire;
    if(hosting) {
        Socket listener;
        std::cout<<listener.listenLocal()<<std::endl;
        wire.acceptLocal(listener);
    } else {
        const auto port=std::stoul(source);
        check(port>0 && port<=65535,"port");
        wire.dial(static_cast<unsigned short>(port));
    }
    const auto here=hosting?a:b,there=hosting?b:a;
    Directory friends;
    friends.people={{there,"Напарник"}};
    friends.send=true;
    Mail27 net(there),outgoing(here);
    net.otherEnd=&outgoing;
    unsigned reads=0;
    Run27 client(net,friends,CSteamID(here),build,
        {true,true,true,true,[](Bytes name){return name=="LoadCampaign";},[]{return uint64_t(722);}},
        [&](Bytes path) {
            check(path==vc::party21::mapKey27(32) || path==vc::party21::mapKey27(35),"bad local key");
            ++reads;
            return readFile(data/Str(path));
        });
    const auto stock=[&](unsigned number,bool fight=false) {
        check(hosting,"guest opened a host file");
        const auto file="savegame"+std::to_string(number)+(fight?".sav":".cmp");
        auto bytes=readFile(std::filesystem::u8path(source)/file);
        check(!bytes.empty() && bytes.size()<=(fight?16u:1u)*1024*1024,"bad archive file");
        return bytes;
    };
    uint64_t now=0;
    auto exchange=[&](unsigned cycles,uint64_t delta=10) {
        for(unsigned j=0;j<cycles;++j) {
            auto send=[&] {
                check(outgoing.waiting.size()<=16,"test pump overflow");
                wire.put(std::to_string(outgoing.waiting.size()));
                while(!outgoing.waiting.empty()) {
                    auto& s=outgoing.waiting.front();
                    check(s.find(hex("DATASGFI"))==Str::npos && s.find(hex("FOLDSVGM"))==Str::npos &&
                          s.find(hex("FOLDSCEN"))==Str::npos,"unexpected file payload");
                    wire.put(std::move(s));
                    outgoing.waiting.pop_front();
                }
            };
            auto receive=[&] {
                auto count=std::stoul(wire.get());
                check(count<=16,"too many messages");
                while(count--) net.waiting.push_back(wire.get());
            };
            if(hosting) { send(); receive(); } else { receive(); send(); }
            now+=delta;
            check(client.tick(now) && !net.outstanding && net.waiting.empty(),"duet pump");
        }
    };
    auto confirm=[&] {
        check(client.status()==Status27::Map && client.menu().page==Page::Linked &&
              client.controlsMap()==hosting && client.blocksTurns()!=hosting,"wrong seat on strategic map");
        auto cp=client.overview().value();
        auto info=std::to_string(cp.digest)+"/"+std::to_string(cp.selected)+"/"+std::to_string(cp.target);
        if(hosting) { wire.put(info);check(wire.get()==info,"host and client disagree"); }
        else { check(wire.get()==info,"client and host disagree");wire.put(info); }
        return cp;
    };
    if(hosting) {
        check(client.command(Surface::Main,"K5Party","LoadCampaign",0) &&
              client.command(Surface::Main,"K5Party","Host",0) && client.mapLoaded(stock(0),"tyranids_race") &&
              client.command(Surface::Map,"K5Party","Invite",0),"start archive");
        wire.put(friends.invitation);
    } else {
        GameRichPresenceJoinRequested_t event{};
        const auto text=wire.get();
        check(text.size()<sizeof(event.m_rgchConnect),"invite length");
        event.m_steamIDFriend=CSteamID(there);
        std::copy(text.begin(),text.end(),event.m_rgchConnect);
        check(client.onInvite(Surface::Main,event,0),"duet invite");
    }
    exchange(5);
    auto initial=confirm();
    check(initial.target==UINT32_MAX && initial.sites[31].owner==10 &&
          initial.sites[32].owner==3 && initial.sites[35].owner==3,"wrong campaign start");
    unsigned completed=0;
    const Viewport25 vp(1920,1080);
    Str oldOrder;
    auto paint=[&](bool held) {
        Svg25 drawing;
        auto id=client.draw(drawing,vp);
        check(id && (drawing.out.find("Сюжетная сцена")!=Str::npos)==held,"missing duet panel");
        return id;
    };
    for(unsigned site:{32,35}) {
        const auto target=site==32?1u:4u;
        if(hosting) check(client.prepare(client.ticket().value(),stock(target)),"duet prepare");
        exchange(5);
        auto before=confirm();
        check(before.target==site && before.sites[site].owner==3,"unexpected attack owner");
        std::unique_ptr<LocalLua27> simulation;
        if(hosting) {
            simulation=std::make_unique<LocalLua27>();
            simulation->run("Test26_Setup",int(site),0);
            simulation->run("Test26_Shape",128,128);
            simulation->run("Test26_Area",1);
            check(client.begin(client.ticket().value(),simulation->state.get(),stock(target,true),4),"duet start");
        }
        exchange(4);
        check(client.status()==Status27::Scene && !client.overview(),"map remained during NIS");
        if(hosting) simulation->run("Test26_Area",0);
        else paint(true);
        exchange(3);
        check(client.status()==Status27::Fighting && !client.overview(),"duet play");
        // Replay an old order in a different battle with the same squad id.
        if(!hosting && completed) outgoing.waiting.push_back(oldOrder);
        exchange(2);
        if(hosting) simulation->run("Test27_InBattle",0,0);
        else {
            check(client.down(paint(false),vp.project(690,182)) &&
                  client.down(paint(false),vp.project(864,523)) &&
                  outgoing.waiting.size()==1,"guest stop");
            oldOrder=outgoing.waiting.front();
            check(oldOrder.rfind("TRY26 ",0)==0,"missing order");
            if(!completed) outgoing.waiting.push_back(oldOrder);
        }
        // First battle: the original and its duplicate share one snapshot.
        // Second battle: a late duplicate needs a new, independent receipt.
        // Drop every snapshot and let the partner's real retry timer fire.
        for(unsigned pass=0;pass<=completed;++pass) {
            if(pass && !hosting) outgoing.waiting.push_back(oldOrder);
            exchange(1);
            if(!hosting) continue;
            unsigned dropped=0;
            for(auto it=outgoing.waiting.begin();it!=outgoing.waiting.end();) {
                if(it->rfind("STATE17 ",0)==0) {it=outgoing.waiting.erase(it);++dropped;}
                else ++it;
            }
            check(dropped==1,"expected one receipt per occupied tick");
        }
        exchange(1,751);
        if(!hosting) check(outgoing.waiting.size()==1 && outgoing.waiting.front()==oldOrder,"retry changed");
        exchange(3);
        if(hosting) {
            simulation->run("Test27_OneStop");
            check(client.finish(client.ticket().value()),"duet finish");
            simulation->run("Test27_Release");
        } else {
            Svg25 clean;
            check(client.draw(clean,vp) && clean.out.find("ОТПРАВЛЕНО")==Str::npos,"missing stop receipt");
        }
        exchange(2);
        Svg25 unused;
        check(client.status()==Status27::Result && !client.draw(unused,vp) && !client.overview(),
              "result leaked controls");
        if(hosting) check(client.advance(client.ticket().value(),stock(target+2)),"duet advance");
        exchange(5);
        auto after=confirm();
        check(after.target==UINT32_MAX && after.sites[31].owner==10 && after.sites[32].owner==10 &&
              after.sites[35].owner==3,"wrong campaign award");
        if(hosting) {
            auto mark=client.save().value();
            check(client.saved(mark,stock(target+2)).status==vc::save22::Status::Confirmed,"save after battle");
        } else check(!client.save(),"guest wrote save");
        ++completed;
    }
    check(client.close() && reads==2 && friends.attempts==(hosting?1u:0u),"duet leave");
    std::cout<<"DUET OK maps="<<completed<<" schemes="<<reads
             <<" strategic=5 orders=2 duplicates=2 dropped=3 retries=2 owners=10,3"<<std::endl;
}
