#pragma once
// Uses the same two independent peers and synthetic city fixtures as controls25.
void intel35Test(const Str& build,const std::filesystem::path& fixtures) {
    const Link link{35,a,b,build,"tyranids_race"};
    Leader host(link,readFile(fixtures/"first.cmp"));
    Partner guest(accepted(a,b,build,invite(link)));
    Selection25 ui;
    auto frame=[&]{return ui.frame(&guest);};
    auto join=[&]{
        auto ack=guest.receive(a,host.receive(b,guest.join(),{}));
        guest.receive(a,host.receive(b,ack,{}));
        check(guest.ready() && host.ready() && guest.contacts().empty() && !frame().token,
              "contacts before a confirmed observation");
    };
    auto same=[](const Contacts35& left,const Contacts35& right) {
        if(left.size()!=right.size()) return false;
        for(size_t i=0;i<left.size();++i) {
            const auto& u=left[i]; const auto& v=right[i];
            if(u.x!=v.x || u.z!=v.z || u.kind!=v.kind) return false;
        }
        return true;
    };
    auto verify=[&](const Contacts35& expected) {
        check(same(guest.contacts(),expected) && same(frame().contacts,expected),"wrong visible cells");
    };
    auto send=[&](const Scene24& scene) {
        auto wire=host.observe(scene);
        check(guest.receive(a,wire).empty(),"unexpected contact reply");
        verify(scene.contacts);
        return wire;
    };
    join();
    check(host.begin(readFile(fixtures/"city.sav"),4,{{1,4},{2,4}}),"contact fixture");
    guest.receive(a,host.publish());
    const auto& s=host.view();
    auto legacy=send({});
    check(legacy=="ARMY26 35 "+std::to_string(s.connection)+" "+std::to_string(s.revision)+" "+
          std::to_string(s.fight)+" 1 0 0 0 0 0 0","empty ARMY26 changed");
    Scene24 scene;
    scene.units={{1,3,111,112,700,800},{2,4,0,254,217,450}};
    scene.points={{127,127,1,0,0}};
    scene.tyrant={6250,6250};
    scene.contacts={{0,0,1},{254,0,2},{0,1,1},{127,127,2},{254,254,1}};
    auto packet=send(scene);
    auto plain=armyFrame(s,link.session,2,scene.units,scene.points,scene.tyrant);
    check(packet==plain+" C35 5 0 0 1 254 0 2 0 1 1 127 127 2 254 254 1" &&
          scene.contacts.back().cell()==65024 && guest.canCapture(1,127,127) &&
          !guest.canCapture(1,0,0) && frame().mine==Ids25{1},"contact extended a grant or leaked identity");
    check(ui.pick(&guest,frame().token,1,false) && frame().chosen==Ids25{1},"selection");
    const auto token=frame().token;
    unsigned commands=0;
    check(!ui.issue(&guest,token,0,0,static_cast<Action>(5),[&](const Str&){
              ++commands; return true;
          }).sent && !commands && !guest.waiting(1),"unexpected pursuit");
    // Neither end may accept malformed observations. In particular a bad
    // suffix cannot commit the earlier health, selection or gate fields.
    auto invalid=[&](Contacts35 cells) {
        Scene24 bad;
        bad.contacts=std::move(cells);
        rejected([&]{host.observe(bad);});
    };
    invalid({{255,0,1}}); invalid({{0,255,1}}); invalid({{0,0,0}}); invalid({{0,0,3}});
    invalid({{62,7,2},{62,7,1}}); invalid({{0,1,1},{254,0,2}});
    Contacts35 limit;
    for(uint32_t n=0;n<128;++n) limit.push_back({n,3,1+n%2});
    auto oversized=limit;
    oversized.push_back({128,3,1});
    invalid(oversized);
    Scene24 film;
    film.held=true;
    film.contacts={{0,0,1}};
    rejected([&]{host.observe(film);});
    const auto fresh=armyFrame(s,link.session,3,{},{},{12,24});
    for(auto invalidTail:{" C34 1 0 0 1"," C35"," C35 0"," C35 129"," C35 1"," C35 1 0 0",
                         " C35 1 255 0 1"," C35 1 0 255 2"," C35 1 0 0 0"," C35 1 0 0 3",
                         " C35 1 00 0 1"," C35 1 -1 0 1"," C35 1 0 4294967296 1",
                         " C35 2 1 1 1 1 1 2"," C35 2 0 1 1 254 0 2"," C35 1 1 1 2 5",
                         " C35 1 1 1 2 C35 1 2 1 2"," C35 1 0 0 2 follow",
                         "  C35 1 0 0 1"," C35 1 0\t0 1"," C35 1 0 0 1 "}) {
        rejected([&]{guest.receive(a,fresh+invalidTail);});
    }
    rejected([&]{guest.receive(a,armyFrame(s,link.session,3,{},{},{},3,true)+" C35 1 0 0 2");});
    rejected([&]{guest.receive(other,fresh+" C35 1 0 0 1");});
    rejected([&]{guest.receive(a,packet);});
    verify(scene.contacts);
    check(guest.sampleNumber()==2 && frame().token==token && frame().chosen==Ids25{1} &&
          guest.army().size()==2 && guest.tyrant().hp==6250 && guest.points().size()==1 &&
          !guest.cinematic() && !guest.gateNumber(),"partial commit of a rejected contact");
    const auto small=scene;
    scene.contacts=limit;
    packet=send(scene);
    check(guest.sampleNumber()==3 && frame().token!=token && frame().chosen==Ids25{1},
          "a rejected frame advanced the host or cleared selection");
    scene.contacts.clear();
    check(send(scene).find(" C35 ")==Str::npos && frame().chosen==Ids25{1},"empty replacement");
    rejected([&]{guest.receive(a,packet);});
    verify({});
    packet=send(small);
    film.contacts.clear();
    send(film);
    check(guest.cinematic() && frame().held && frame().chosen.empty(),"old contact during scene");
    rejected([&]{guest.receive(a,packet);});
    send(scene);
    check(!guest.cinematic() && frame().chosen.empty(),"stale contact at scene exit");
    packet=send(small);
    check(host.lost(b,host.view().connection),"disconnect");
    guest.lost();
    verify({});
    check(!frame().token,"old contact after disconnect");
    join();
    rejected([&]{guest.receive(a,packet);});
    verify({});
    packet=send(small);
    check(host.finish(),"contact battle finish");
    guest.receive(a,host.publish());
    rejected([&]{guest.receive(a,packet);});
    verify({});
    check(!frame().token,"contact outside battle");
    // Reuse unit ids on another map. The old reading and cursor must stay
    // invalid even after a new observation grants the same squad id.
    check(host.advance(readFile(fixtures/"second.cmp")),"advance to next contact map");
    join();
    check(host.begin(readFile(fixtures/"masts.sav"),4,{{1,4},{2,4}}),"second contact battle");
    guest.receive(a,host.publish());
    verify({});
    send(scene);
    rejected([&]{guest.receive(a,packet);});
    verify({});
    check(frame().province==35 && !ui.pick(&guest,token,1,false) &&
          frame().chosen.empty(),"previous province still selectable");
    scene.contacts={{14,1,2}};
    send(scene);
    check(host.finish(),"second contact battle finish");
    guest.receive(a,host.publish());
    verify({});
    std::cout<<"INTEL35 OK limit=128 kinds=2 malformed=1 held=1 empty=1 lost=1 rejoin=1 finish=1"<<std::endl;
}
