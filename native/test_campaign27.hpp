#pragma once
using vc::party21::Status27;

// Two independent endpoint queues. No live Steam interfaces or game callbacks.
// This harness uses Campaign27's public callbacks only. It cannot reach into
// a Leader / Partner to repair an out-of-date connection between stages.
struct Mail27 {
    Peer remote;
    Mail27* otherEnd=nullptr;
    int outstanding=0;
    unsigned maps=0,frames=0;
    bool reject=false;
    std::deque<Str> waiting;
    explicit Mail27(Peer recipient):remote(recipient) {}
    bool AcceptSessionWithUser(const SteamNetworkingIdentity& id) { return id.GetSteamID64()==remote; }
    bool CloseChannelWithUser(const SteamNetworkingIdentity& id,int channel) {
        check(channel==Channel && id.GetSteamID64()==remote,"wrong mailbox");
        waiting.clear(); return true;
    }
    EResult SendMessageToUser(const SteamNetworkingIdentity& id,const void* bytes,uint32 length,int flags,int channel) {
        check(channel==Channel && flags==k_nSteamNetworkingSend_Reliable &&
              id.GetSteamID64()==remote && otherEnd,"wrong campaign party");
        if(reject) { reject=false; return k_EResultFail; }
        Str s(static_cast<const char*>(bytes),length);
        if(s.rfind("INV17 ",0)==0) ++maps;
        if(s.rfind("ARMY26 ",0)==0) ++frames;
        otherEnd->waiting.push_back(std::move(s));
        return k_EResultOK;
    }
    int ReceiveMessagesOnChannel(int channel,Message** out,int count) {
        check(channel==Channel && count==1,"wrong campaign channel");
        if(waiting.empty()) return 0;
        *out=new Message(std::move(waiting.front()),remote,outstanding);
        waiting.pop_front();
        return 1;
    }
};
using Run27=vc::party21::Campaign27<Mail27,Directory,Message>;
void campaign27(const Str& build) {
    const auto count=std::stoul(line26());
    check(count && count<=36,"invalid itinerary");
    Mail27 out(b),in(a);
    out.otherEnd=&in; in.otherEnd=&out;
    Directory owner,partner;
    owner.people={{b,"Север"}}; owner.send=true;
    partner.people={{a,"Ведущий"}};
    uint64_t now=0;
    unsigned loads=0,peerLoads=0,sessions=0,starts=0;
    bool missing=false;
    Str key,data;
    auto read=[&](Bytes ask) {
        check(ask==key,"provider used wrong key");
        ++loads;
        return data;
    };
    auto second=[&](Bytes ask) {
        check(ask==key,"guest used wrong key");
        ++peerLoads;
        if(missing && peerLoads%8==1) throw std::runtime_error("unavailable test resource");
        return missing?Str{}:data;
    };
    Services services{true,true,true,true,[&](Bytes name){
        check(name=="NewCampaign","bad launcher");
        ++starts;return true;
    },[&]{return uint64_t(150+ ++sessions);}};
    Run27 server(out,owner,user(101),build,services,read);
    Run27 client(in,partner,user(202),build,services,second);
    Run27 absent(out,owner,user(101),build,services,{});
    check(!absent.menu().enabled && !absent.command(Surface::Main,"K5Party","NewCampaign",now),
          "missing provider enabled");
    auto step=[&](uint64_t delta=1) {
        now+=delta;
        check(server.tick(now) && client.tick(now),"campaign loop");
        check(!out.outstanding && !in.outstanding,"message not released");
    };
    auto agree=[&] {
        for(int i=0;i<4;++i) step();
        check(server.menu().page==Page::Linked && client.menu().page==Page::Linked &&
              client.blocksTurns() && !client.controlsMap() && !client.ticket(),"pair not confirmed");
    };
    const Viewport25 vp(1920,1080);
    auto paint=[&](const char* label="") {
        Svg25 drawing;
        auto id=client.draw(drawing,vp);
        if(*label) check(id && drawing.out.find(label)!=Str::npos,"missing campaign drawing");
        return id;
    };
    const auto home=bytes(line26());
    check(server.command(Surface::Main,"K5Party","NewCampaign",++now) &&
          server.command(Surface::Main,"K5Party","Host",++now) &&
          server.mapLoaded(home,"tyranids_race") &&
          server.command(Surface::Map,"K5Party","Invite",++now),"cannot start party");
    GameRichPresenceJoinRequested_t welcome{};
    welcome.m_steamIDFriend=user(101);
    check(owner.invitation.size()<sizeof(welcome.m_rgchConnect),"campaign invitation overflow");
    std::copy(owner.invitation.begin(),owner.invitation.end(),welcome.m_rgchConnect);
    check(!client.onInvite(Surface::Map,welcome,now) && client.onInvite(Surface::Main,welcome,now),
          "accept campaign");
    SteamNetworkingMessagesSessionRequest_t request{};
    request.m_identityRemote=identity(other);
    check(!server.onRequest(request),"stranger accepted");
    request.m_identityRemote=identity(b);check(server.onRequest(request),"guest request");
    request.m_identityRemote=identity(a);check(client.onRequest(request),"host request");
    agree();
    check(server.controlsMap() && !paint() && !client.save() && !server.tick(now-1),"no map priority");
    Str lastOrder,lastStart;
    unsigned lastSite=0;
    unsigned completed=0,confirmed=0,captured=0,changed=0,resumed=0,scenes=0,prepared=0;
    for(unsigned index=0;index<count;++index) {
        unsigned site,flag,kind,road,w,d;
        double x,z;
        std::istringstream meta(line26());
        check(bool(meta>>site>>flag>>kind>>x>>z>>road>>w>>d) && site<36 && flag<65025 && road<65025,
              "bad campaign fixture");
        key=line26();data=large26(line26());
        const auto strategy=bytes(line26()),fight=bytes(line26()),after=bytes(line26());
        const auto& spec=vc::detail::fields26[site];
        lastOrder=strategy;lastStart=fight;lastSite=site;
        LocalLua27 game;
        auto vm=game.state.get();
        game.run("Test26_Setup",int(site),int(spec.schema!=vc::detail::BattleSchema::Tables));
        game.run("Test26_Shape",int(w),int(d));
        coordinates26(game,"Test26_Point",int(kind),x,z);
        game.run("Test26_Area",1);
        auto before=server.ticket().value();
        auto pending=server.save();
        check(pending && !server.save() && server.blocksTurns() &&
              !server.prepare(before,strategy) && server.saveCancelled(*pending),"save did not block turn");
        check(server.prepare(before,strategy) && !server.prepare(before,strategy) &&
              !server.begin(before,vm,fight,4),"target not acknowledged");
        agree(); ++prepared;
        auto mark=server.ticket().value();
        check(!server.begin(before,vm,fight,4) && !server.begin(mark,nullptr,fight,4) &&
              !server.begin(mark,vm,home,4),"stale start accepted");
        missing=true;
        check(server.begin(mark,vm,fight,4) && !server.begin(mark,vm,fight,4),"battle start");
        step();
        check(client.status()==Status27::Missing && !paint() && !server.controlsMap(),"bad terrain accepted");
        step();
        check(client.status()==Status27::Missing && peerLoads==4*index+1,"repeated file open");
        missing=false;
        check(client.reloadPanel() && !client.reloadPanel(),"retry panel");
        step();
        const auto paused=paint("Сюжетная сцена");
        const auto row=vp.project(690,182);
        check(!client.down(paused,row) && server.status()==Status27::Scene,"scene permits commands");
        ++scenes;
        game.run("Test26_Area",0);
        step();
        check(client.status()==Status27::Fighting,"lost input edge");
        auto noOrders=paint("Генокрады");
        check(client.status()==Status27::Fighting && !client.down(paused,row) &&
              client.down(noOrders,row),"lost new roster");
        auto moveAt=vp.cell(road%255,road/255);
        auto issued=paint("Выбрано отрядов  1");
        check(client.direct(issued,moveAt,true).sent==1 && !client.direct(issued,moveAt,true).sent &&
              out.waiting.size()==1,"move not uniquely queued");
        // Simulate network delay through a short camera transition, shorter
        // than the normal streaming interval.
        auto late=std::move(out.waiting.front());out.waiting.pop_front();
        game.run("Test26_Area",2);
        step();
        check(client.status()==Status27::Scene && !client.down(issued,row),"short scene skipped");
        ++scenes;
        game.run("Test26_Area",0);
        out.waiting.push_back(late);
        step();
        game.run("Test27_InBattle",0,0);
        check(client.down(paint("Генокрады"),row) && client.direct(paint(),moveAt,true).sent==1,
              "failed input after scene");
        step();
        coordinates26(game,"Test26_Move",0,(int(road%255)-127)*(double(std::max(w,d)-2)/127),
                                            (int(road/255)-127)*(double(std::max(w,d)-2)/127));
        check(client.direct(paint(),vp.cell(flag%255,flag/255)).sent==1,"capture not sent");
        step();
        game.run("Test26_Capture",1);
        ++captured;
        auto hostGrant=server.ticket().value();
        check(!server.local(hostGrant,1,0,0,Action::Stop) && server.local(hostGrant,2,0,0,Action::Stop) &&
              !server.local(hostGrant,2,0,0,Action::Stop),"host ownership");
        step();
        game.run("Test27_InBattle",2,1);
        const auto initial=out.frames;
        for(int i=0;i<20;++i) step();
        check(out.frames==initial,"full sample for every tick");
        game.run("Test27_Replace");
        unsigned requests=0;
        ++now; // recruitment between two 100 ms observations
        check(server.tick(now,[&](uint32_t id)->std::optional<uint32_t>{
            check(id==8,"unexpected new squad"); ++requests;
            check(!server.tick(now),"reentrant simulation");
            return 1;
        }) && client.tick(now),"roster refresh");
        check(requests==1 && out.frames==initial+1,"missing roster update");
        Svg25 roster;
        check(client.draw(roster,vp) && roster.out.find("Генокрады")==Str::npos &&
              roster.out.find(">8</text>")!=Str::npos,"retired squad shown");
        check(client.down(paint(),vp.project(645,530)),"empty replacement squad");
        Svg25 remaining;
        const auto all=client.draw(remaining,vp);
        check(all && remaining.out.find("Выбрано отрядов  4")!=Str::npos,"missing explicit requester");
        check(client.down(all,vp.project(865,526)) && out.waiting.size()==4,"stop replacement squad");
        step();
        game.run("Test27_InBattle",6,1);
        ++changed;
        // A bad read cancels the observation. The panel expires if nobody
        // sends trustworthy state, and reopens without the former selection.
        check(client.down(paint(),row),"before stale click");
        auto previous=paint("Выбрано отрядов  1");
        game.run("Test26_BadPosition",1);
        step(Run27::periodMs);
        check(server.status()==Status27::Recovering && out.frames==initial+1 &&
              !server.local(server.ticket().value(),2,0,0,Action::Stop),"bad sample allowed input");
        step(Run27::staleMs);
        check(!paint() && client.status()==Status27::Stale && !client.down(previous,row),"stale data active");
        game.run("Test26_BadPosition",7);
        step();
        check(client.status()==Status27::Fighting && paint("Выбрано отрядов  0")!=previous,
              "recovered stale selection");
        // Host detects a transport failure first. Retry must actively resync
        // the guest, who still believes the previous connection is live.
        const auto link=server.ticket().value();
        out.reject=true;
        step(Run27::periodMs);
        check(server.status()==Status27::Lost && !server.ticket() &&
              server.command(Surface::Map,"K5Party","Retry",now) && !in.waiting.empty(),"host reconnect");
        agree(); ++resumed;
        check(!server.finish(link) && server.status()==Status27::Fighting &&
              client.status()==Status27::Fighting && paint("Выбрано отрядов  0"),"host recovery");
        // The inverse case. Guest receives a disconnect callback on its own.
        SteamNetworkingMessagesSessionFailed_t fail{};
        fail.m_info.m_identityRemote=identity(other);
        client.onFailure(fail);
        check(client.status()==Status27::Fighting,"third party disconnect");
        fail.m_info.m_identityRemote=identity(a);
        client.onFailure(fail);
        check(!paint() && client.status()==Status27::Lost &&
              client.command(Surface::Main,"K5Party","Retry",now),"guest reconnect");
        agree();++resumed;
        check(paint("Выбрано отрядов  0") && !client.down(previous,row) &&
              !server.finish(link),"guest recovery");
        game.run("Test27_InBattle",6,1);
        const auto commit=server.ticket().value();
        game.run("Test27_DelayRelease");
        check(!server.finish(commit) && server.status()==Status27::Cleanup &&
              !server.ticket() && !server.tick(now) && !server.finish(link),"partial cleanup");
        game.run("Test27_Releasing");
        check(server.finish(commit) && !server.advance(link,after),"commit battle");
        game.run("Test27_Release");
        step();
        check(!paint() && !client.down(previous,row) && client.status()==Status27::Result &&
              !client.controlsMap(),"stale chart after finish");
        auto result=server.ticket().value();
        check(!server.advance(result,strategy) && !server.advance(result,fight) &&
              server.advance(result,after) && !server.advance(result,after),"result accepted twice");
        agree();++completed;
        auto proof=server.save().value();
        check(server.saved(proof,after).status==vc::save22::Status::Confirmed &&
              server.saved(proof,after).status==vc::save22::Status::Unknown &&
              server.controlsMap() && !client.controlsMap(),"automatic map resume");
        ++confirmed;
        check(starts==1 && sessions==1 && owner.attempts==1 && peerLoads==4*completed && loads==completed,
              "campaign reread or invite");
    }
    check(owner.attempts==1 && sessions==1,"unexpected invitation");
    const auto invitations=owner.attempts;
    const auto contacts=owner.people.size()+partner.people.size();
    auto create=[&](LocalLua27& game) {
        const auto& spec=vc::detail::fields26[lastSite];
        game.run("Test26_Setup",int(lastSite),int(spec.schema!=vc::detail::BattleSchema::Tables));
        game.run("Test26_Shape",int(spec.halfX),int(spec.halfZ));
        game.run("Test26_Area",0);
        check(server.begin(server.ticket().value(),game.state.get(),lastStart,4),"extra battle");
        step();
        check(client.status()==Status27::Fighting,"extra chart");
    };
    {
        LocalLua27 game;
        check(server.prepare(server.ticket().value(),lastOrder),"defeat setup");
        agree();create(game);
        auto old=server.ticket().value();
        check(server.finish(old),"defeat end");
        // Feed a legitimate campaign snapshot with a transferred capital.
        auto lost=lastOrder;
        const auto p=lost.find("DATAMMTR");
        check(p!=Str::npos && lost.at(p+24+31*29)==10,"synthetic capital moved");
        lost.at(p+24+31*29)=3;
        check(server.advance(server.ticket().value(),lost),"defeat resume");
        agree();
        check(server.status()==Status27::Defeated && client.status()==Status27::Defeated &&
              !server.ticket() && !server.save() && !server.controlsMap() &&
              !server.prepare(old,lastOrder) && !server.begin(old,game.state.get(),lastStart,4),
              "lost hive continued");
        game.run("Test27_Release");
        check(server.close() && client.close(),"end session");
        // A lower-level caller must not bypass the eliminated campaign rule.
        Link l{711,a,b,build,"tyranids_race"};
        Leader leader(l,lost);
        Partner peer(l);
        auto ack=peer.receive(a,leader.receive(b,peer.join(),{}));
        peer.receive(a,leader.receive(b,ack,{}));
        check(leader.ready() && !leader.begin(lastStart,4,{}),"host bypassed lost hive");
    }
    {
        LocalLua27 game;
        check(server.command(Surface::Main,"K5Party","NewCampaign",++now) &&
              server.command(Surface::Main,"K5Party","Host",++now) &&
              server.mapLoaded(lastOrder,"tyranids_race") &&
              server.command(Surface::Map,"K5Party","Invite",++now),"new campaign");
        welcome={}; welcome.m_steamIDFriend=user(101);
        check(owner.invitation.size()<sizeof(welcome.m_rgchConnect),"second invitation length");
        std::copy(owner.invitation.begin(),owner.invitation.end(),welcome.m_rgchConnect);
        check(client.onInvite(Surface::Main,welcome,now),"rejoin after exit");
        agree();create(game);
        // Authority disappears while a Lua group is live. Cleanup must not
        // dereference the removed endpoint or retain any tactical group.
        owner.people.clear();
        step();
        game.run("Test27_Release");
        check(!server.ticket() && server.menu().page==Page::Notice &&
              !server.save() && server.close() && client.close() &&
              !out.outstanding && !in.outstanding,"friend removal");
    }
    std::cout<<"CAMPAIGN OK sites="<<count<<" invitations="<<invitations<<" contacts="<<contacts
             <<" prepares="<<prepared<<" returns="<<completed<<" saves="<<confirmed<<" scenes="<<scenes
             <<" captures="<<captured<<" changes="<<changed<<" resumes="<<resumed<<" defeat=1 cleanup=1"<<std::endl;
}
