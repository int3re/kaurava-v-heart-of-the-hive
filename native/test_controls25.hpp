// Offline selection model. The real Partner encodes orders, the real Leader
// checks grants. The model knows only positions and the expected alternating
// seats, never the selection adapter's decisions.
void controls25Test(const Str& build,const std::filesystem::path& fixtures) {
    auto map=readFile(fixtures/"first.cmp"),battle=readFile(fixtures/"city.sav");
    Link link{251,a,b,build,"tyranids_race"};
    Leader leader(link,map);
    auto oldProtocol=invite(link);
    check(oldProtocol.rfind("+k5join26 ",0)==0 && Channel==0x4b3526,"unversioned invitation");
    oldProtocol.replace(0,9,"+k5join25");
    bool oldRejected=false;
    try { accepted(a,b,build,oldProtocol); } catch(const std::invalid_argument&) {oldRejected=true;}
    check(oldRejected,"previous protocol accepted");
    Partner peer(accepted(a,b,build,invite(link)));
    auto join=[&]{
        auto hello=leader.receive(b,peer.join(),{});
        auto ack=peer.receive(a,hello);
        peer.receive(a,leader.receive(b,ack,{}));
        check(peer.ready() && leader.ready(),"control test link");
    };
    join();
    Selection25 ui;
    using Ids=std::set<uint32_t>;
    auto frame=[&]{ return ui.frame(&peer); };
    auto token=[&]{return frame().token;};
    auto mark=[&](uint32_t id,bool add=false){return ui.pick(&peer,token(),id,add);};
    auto box=[&](uint32_t x,uint32_t z,uint32_t u,uint32_t v,bool add=false) {
        return ui.box(&peer,token(),x,z,u,v,add);
    };
    check(!token() && !mark(1),"control on strategy screen");
    std::vector<vc::Unit> initial;
    Scene24 scene;
    for(uint32_t id=1;id<=12;++id) {
        initial.push_back({id,4});
        scene.units.push_back({id,id,id*19,(id*103)%255,100+id,200});
    }
    scene.tyrant={6500,6500};
    scene.points={{63,12,1,1,0},{95,34,2,0,1},{12,77,3,3,0},{54,165,1,0,0}};
    check(leader.begin(battle,4,initial),"selection fixture");
    auto sync=[&]{peer.receive(a,leader.publish());};
    auto snapshot=[&]{peer.receive(a,leader.observe(scene));};
    sync();
    check(!token() && !mark(1),"control before first observation");
    snapshot();
    check(token() && frame().tyrant.hp==6500 && frame().squads.size()==12 &&
          frame().points.size()==4 && frame().mine==Ids{1,3,5,7,9,11},"allied roster");
    check(mark(1) && !mark(2) && !mark(0) && !mark(6500) && frame().chosen==Ids{1},"ally or hero selected");
    check(!box(0,0,255,254) && !box(256,0,1,2) && frame().chosen==Ids{1},"bad drag");
    const auto oldClick=token();
    check(mark(3,true) && !ui.pick(&peer,oldClick,5,false) && frame().chosen==Ids{1,3},"old click reused");
    check(mark(3,true) && frame().chosen==Ids{1},"toggle failed");
    check(box(254,254,0,0) && frame().chosen==frame().mine,"reverse drag");
    std::vector<Str> out;
    auto send=[&](const Str& msg){out.push_back(msg);return true;};
    auto command=[&](Action action,uint32_t x,uint32_t z) {
        return ui.issue(&peer,token(),x,z,action,send);
    };
    std::vector<Move> moves;
    auto ack=[&](bool allow) {
        for(auto& packet:out) {
            auto answer=leader.receive(b,packet,[&](const Move& m){
                if(allow) moves.push_back(m);
                return allow;
            });
            peer.receive(a,answer);
        }
        out.clear();
    };
    for(auto invalid:{command(Action::Capture,63,12),command(Action::Capture,95,34),
                     command(Action::Neutralize,54,165),command(Action::Move,255,0),
                     command(Action::Stop,1,0),command(Action(90),0,0),command(Action::Capture,11,77)})
        check(!invalid.sent && out.empty(),"invalid dispatch");
    auto prior=token();
    auto result=command(Action::AttackMove,44,55);
    check(result.sent==6 && !result.busy && !result.failed && out.size()==6 &&
          frame().pending==frame().mine,"multi-send");
    check(!ui.issue(&peer,prior,44,55,Action::AttackMove,send).sent &&
          command(Action::Move,99,44).busy==6 && out.size()==6,"overlapped click");
    ack(true);
    check(frame().pending.empty() && moves.size()==6,"batch receipts");
    for(size_t i=0;i<6;++i) {
        auto m=moves[i];
        check(m.squad==2*i+1 && m.action==Action::AttackMove && m.sequence==1 &&
              m.x==44 && m.z==55,"wrong group destination");
    }
    // A group must send just one suitable squad to an economy target.
    check(command(Action::Capture,54,165).sent==1,"capture fanout");
    ack(true);
    check(moves.size()==7 && moves.back().squad==1 && moves.back().action==Action::Capture,"nearest squad");
    auto count=moves.size();
    check(command(Action::Capture,12,77).sent==1,"target under hostile control");
    const auto waitingToken=token();
    ack(false);
    check(token()!=waitingToken && !ui.pick(&peer,waitingToken,5,false),"refusal kept an obsolete button active");
    check(count==moves.size() && peer.takeRefusal().has_value() && frame().pending.empty(),"order refused");
    // Simulate the transport declining one local enqueue in the middle.
    size_t index=0;
    result=ui.issue(&peer,token(),0,0,Action::Stop,[&](const Str& msg) {
        return (++index!=2 && send(msg));
    });
    check(result.sent==5 && result.failed==1 && !peer.waiting(3) && peer.waiting(5) &&
          !peer.takeRefusal(),"failed enqueue locked a squad");
    result=command(Action::Move,15,16);
    check(result.sent==1 && result.busy==5 && out.size()==6,"retry disturbed successful siblings");
    ack(true);
    check(moves.back().squad==3 && moves.back().x==15 && moves.back().sequence==2,"failed send advanced sequence");
    check(mark(1) && command(Action::Move,44,73).sent==1,"unconfirmed first send");
    check(!peer.enqueue(1,44,73,Action::Move,[](const Str&){return false;}) && peer.waiting(1),
          "retry erased a previously sent order");
    ack(true);
    check(!peer.waiting(1),"pending after ack");
    // The host may have executed a command already. If its receipt is lost,
    // a timeout must replay the original identity, never a fresh command.
    check(command(Action::Move,31,42).sent==1 && out.size()==1,"missing timed order");
    auto once=out.front();
    out.clear();
    auto acceptedOrder=[&](const Move& m){moves.push_back(m);return true;};
    auto ignored=leader.receive(b,once,acceptedOrder);
    count=moves.size();
    check(peer.service(0,send) && peer.service(749,send) && out.empty(),"premature retry");
    check(peer.service(750,send) && out==std::vector<Str>{once},"changed retry");
    auto answer=leader.receive(b,out.front(),acceptedOrder);
    check(answer==ignored && count==moves.size(),"retried move ran twice");
    peer.receive(a,answer);
    out.clear();
    check(peer.service(50000,send) && out.empty() && !peer.waiting(1),"timer survived receipt");

    // Lose the *refusal*. A late replay must not start moving the squad,
    // even if the engine would accept the command on the second attempt.
    check(command(Action::Move,22,44).sent==1,"missing refused order");
    once=out.front();
    out.clear();
    auto denied=leader.receive(b,once,[](const Move&){return false;});
    check(peer.service(51000,send) && peer.service(51750,send) && out==std::vector<Str>{once},
          "refused retry identity");
    auto late=leader.receive(b,out.front(),acceptedOrder);
    check(denied==late && count==moves.size(),"refusal not idempotent");
    peer.receive(a,late);
    out.clear();
    check(!peer.waiting(1) && peer.takeRefusal()==1,"missed deferred refusal");

    // Simulate one-sided loss. The guest saw a timeout but no failure event
    // reached the host. A delayed duplicate of RESUME26 cannot drop it again.
    check(command(Action::Move,35,57).sent==1,"missing timeout order");
    once=out.front();
    out.clear();
    check(peer.service(53000,send) && peer.service(52999,send) && out.empty(),"clock rollback");
    for(auto at:{53750,55250,58250,64250}) {
        check(peer.service(at-1,send) && out.empty(),"retry storm");
        check(peer.service(at,send) && out==std::vector<Str>{once},"retry gap");
        out.clear();
    }
    check(peer.service(76249,send) && !peer.service(76250,send) && peer.waiting(1) && out.empty(),
          "unbounded resends");
    auto connection=leader.view().connection,starts=leader.view().starts;
    peer.lost();
    auto reentry=peer.join();
    check(!token() && peer.service(99999,send) && out.empty(),"retry after disconnect");
    auto malformed=[&](Peer who,const Str& wire) {
        try {leader.receive(who,wire,{});} catch(const std::invalid_argument&) {return true;}
        return false;
    };
    check(malformed(a,reentry) && malformed(b,reentry+"!") &&
          malformed(b,"RESUME26 500 "+invite(link)) && leader.ready() &&
          leader.view().connection==connection,"forged resume");
    auto hello=leader.receive(b,reentry,{});
    check(!leader.ready() && leader.view().connection==connection+1 &&
          hello==leader.receive(b,reentry,{}),"one-sided recovery");
    peer.receive(a,leader.receive(b,peer.receive(a,hello),{}));
    Str repeated;
    try { repeated=leader.receive(b,reentry,{}); } catch(const std::invalid_argument&) {}
    check(leader.ready() && peer.ready() && leader.view().starts==starts &&
          repeated==leader.publish() && leader.ready() &&
          leader.view().connection==connection+1 && malformed(b,once),"late rejoin kicked session");
    snapshot();
    check(frame().chosen.empty() && mark(1),"recovered selection");
    prior=token();
    scene.units[0].hp=70; snapshot();
    check(!ui.pick(&peer,prior,3,false) && frame().chosen==Ids{1},"stale click or lost selection on damage");
    auto vanished=scene.units.front();
    scene.units.erase(scene.units.begin()); snapshot();
    check(frame().chosen.empty() && !mark(1) && command(Action::Stop,0,0).sent==0,"missing squad still selected");
    scene.units.insert(scene.units.begin(),vanished); snapshot();
    check(frame().chosen.empty() && mark(1),"automatic re-selection");
    prior=token();
    check(leader.lost(b,leader.view().connection),"disconnect test");
    peer.lost();
    check(!token() && !frame().tyrant.visible() && frame().squads.empty() && frame().chosen.empty(),"stale lost overlay");
    join();
    check(!token(),"missing rejoin reading");
    snapshot();
    check(!ui.pick(&peer,prior,1,false) && frame().chosen.empty(),"rejoin selected previous squad");
    check(mark(1) && leader.retire({1,4}),"retire");
    sync();
    check(!mark(1) && frame().chosen.empty(),"retired grant still usable");
    scene.units.erase(scene.units.begin());
    // Twin model for click, additive toggle, reversed rectangles and clear.
    Ids model;
    unsigned seed=20261228;
    auto roll=[&]{seed=seed*1664525u+1013904223u;return seed>>8;};
    for(size_t i=0;i<4096;++i) {
        if(i%41==0) {
            for(auto& r:scene.units) {r.x=roll()%255;r.z=roll()%255;}
            snapshot();
        }
        bool extend=(roll()%2)!=0;
        if(roll()%2) {
            uint32_t id=roll()%15;
            const bool valid=id>=3 && id<=11 && id%2;
            check(mark(id,extend)==valid,"model click");
            if(valid) {
                if(!extend) model.clear();
                if(!model.erase(id)) model.insert(id);
            }
        } else {
            auto x=roll()%255,z=roll()%255,u=roll()%255,v=roll()%255;
            if(!extend) model.clear();
            for(const auto& r:scene.units)
                if(r.id%2 && r.x>=std::min(x,u) && r.x<=std::max(x,u) &&
                   r.z>=std::min(z,v) && r.z<=std::max(z,v)) model.insert(r.id);
            check(box(x,z,u,v,extend),"model drag");
        }
        check(frame().chosen==model,"selection model diverged");
    }
    auto old=token();
    check(leader.finish(),"finish selection battle");
    sync();
    check(!token() && !ui.issue(&peer,old,0,0,Action::Stop,send).sent && out.empty(),"order after battle");
    std::cout<<"GROUP OK events=4096 owned=6 capture=1 rejoin=1 enqueue=1"<<std::endl;
}
