#pragma once
// Local numeric fixtures only. The guest receives the normal protocol.
void vitality24(const Str& build,const std::filesystem::path& fixtures) {
    Link link{2400,a,b,build,"tyranids_race"};
    Leader leader(link,readFile(fixtures/"first.cmp"));
    Partner peer(link);
    const auto join=[&] {
        auto ack=peer.receive(a,leader.receive(b,peer.join(),{}));
        peer.receive(a,leader.receive(b,ack,{}));
        check(leader.ready() && peer.ready(),"vitality pairing");
    };
    join();
    SimWorld world(leader);
    world.run("Test24_Setup");
    check(world.battle.begin(readFile(fixtures/"city.sav"),4,128,96),"vitality battle");
    peer.receive(a,leader.publish());
    check(leader.view().rows.size()==31 && !leader.view().rows.count(0),"granted commander");
    rejected([&]{ peer.move(0,20,20); });
    check(!leader.localMove(0,5,5,world.battle.receiver()),"commander is a tactical grant");
    std::ifstream input(fixtures/"health24.txt");
    int frames=0,squads=0,rejoins=0,commanders=0;
    for(int batch=0;batch<24;++batch) {
        uint32_t types[32]{},maximum[32]{};
        for(int i=0;i<32;++i) {
            check(bool(input>>types[i]>>maximum[i]) && types[i]<=17 && bool(types[i])==bool(i)
                  && maximum[i]>32000 && maximum[i]<=100000000,"bad private test fixture");
            world.run("Test24_Unit",i,int(maximum[i]));
        }
        for(int damaged=0;damaged<2;++damaged) {
            if(damaged) world.run("Test24_Wound");
            auto scene=world.battle.sample();
            check(scene && scene->units.size()==31 && scene->points.size()==5,"vitality reading");
            auto packet=leader.observe(*scene);
            peer.receive(a,packet);
            ++frames;
            check(peer.sampleNumber()==uint64_t(frames) && peer.army().size()==31 &&
                  peer.points().size()==5 && peer.tyrant().visible(),"partial vitality frame");
            rejected([&]{ peer.receive(a,packet); });
            for(int i=0;i<32;++i) {
                const auto maxHp=(maximum[i]+999)/1000;
                const auto hp=(maximum[i]+999-damaged*(1000*i+250))/1000;
                if(i==0) {
                    check(peer.tyrant().hp==hp && peer.tyrant().maximum==maxHp,"commander changed");
                    ++commanders;
                } else {
                    const auto& r=peer.army()[i-1];
                    check(r.kind==types[i] && r.id==uint32_t(i) && r.hp==hp && r.maximum==maxHp,
                          "squad health changed");
                    ++squads;
                }
            }
            if(frames%16==0) {
                check(leader.lost(b,leader.view().connection),"disconnect");
                peer.lost();
                check(!peer.tyrant().visible() && peer.army().empty() && !peer.sampleNumber(),"cached health");
                join();
                rejected([&]{ peer.receive(a,packet); });
                check(!peer.tyrant().visible() && peer.army().empty(),"restored stale health");
                ++rejoins;
            }
        }
    }
    Str extra;
    check(!(input>>extra),"extra fixture data");
    for(int fault=0;fault<=13;++fault) {
        world.run("Test24_Fault",fault);
        auto scene=world.battle.sample();
        if(fault>=1 && fault<=5) {
            check(!scene && peer.tyrant().hp==2 && peer.army().at(0).hp==1,"fault changed HUD");
            if(fault==3) check(!world.battle.refresh() && leader.view().rows.at(1).active,
                               "read error retired a live squad");
            continue;
        }
        check(bool(scene),"missing valid frame");
        peer.receive(a,leader.observe(*scene));
        const auto hidden=(fault>=6 && fault<=8) || fault==10 || fault==13;
        check(peer.tyrant().visible()!=hidden && peer.tyrant().hp==(hidden?0u:2u) &&
              peer.tyrant().maximum==(hidden?0u:5000u),"commander visibility");
        check(peer.army().size()==(fault==12?30u:31u) &&
              peer.army().front().id==(fault==12?2u:1u),"fallen unit still visible");
    }
    check(leader.view().applied==0 && !peer.view().applied && peer.view().rows.size()==31,
          "health changed grants or executed an order");
    check(world.battle.release(),"vitality cleanup");
    std::cout<<"VITALITY OK sets=24 frames="<<frames<<" squads="<<squads<<" commanders="<<commanders
             <<" rejoins="<<rejoins<<" faults=13"<<std::endl;
}
