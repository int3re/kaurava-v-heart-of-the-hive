#pragma once
// Include after test_render25.hpp. Visibility is supplied by the sampled
// frame. These tests never enumerate map entities or make a network call.
struct Orders35 {
    uint64_t stamp=0;
    uint32_t x=0,z=0,calls=0;
    Action action=Action::Stop;
    Dispatch25 orders(uint64_t t,uint32_t u,uint32_t v,Action arg) {
        ++calls; stamp=t; x=u; z=v; action=arg;
        return {1,0,0};
    }
};

inline void contact35Test() {
    Frame25 f;
    f.token=46; f.battle=7; f.province=34;
    f.squads={{1,1,73,136,765,900},{2,3,121,164,701,800}};
    f.mine=f.chosen={1};
    f.points={{96,88,3,0,0},{160,88,2,3,0},{191,88,1,2,0},{170,189,1,0,1}};
    f.contacts={{0,0,1},{48,33,1},{90,47,2},{96,88,2},{161,88,1},{191,88,1},
                {73,136,1},{121,164,2},{170,189,1},{254,254,2}};
    Board25 board;
    const auto drawn=board.display(f);
    check(drawn && board.display(f)==drawn && board.roster().size()==1,"contact layer changed roster");
    for(auto bounds:std::vector<std::pair<int,int>>{{640,480},{1024,768},{1920,1080},{3440,1440}}) {
        Viewport25 vp(bounds.first,bounds.second);
        auto aim=[&](uint32_t x,uint32_t z,bool attack=false) {
            return board.target(vp,vp.cell(x,z),attack);
        };
        check(aim(0,0).intent==Intent25::AttackMove && aim(254,254).intent==Intent25::AttackMove &&
              aim(90,47).intent==Intent25::AttackMove &&
              aim(89,47).intent==Intent25::Move && aim(48,34).intent==Intent25::Move &&
              aim(49,33,true).intent==Intent25::AttackMove,"contact click snapped or missed");
        check(aim(96,88).intent==Intent25::Capture && aim(161,88).intent==Intent25::Capture &&
              aim(161,88).cell.x==160 && aim(191,88).intent==Intent25::Occupied &&
              aim(170,189).intent==Intent25::Blocked,"contact shadowed a point");
        check(board.squad(vp,vp.cell(73,136))==1u && !board.squad(vp,vp.cell(121,164)) &&
              !board.squad(vp,vp.cell(48,33)),"contact became selectable");
        Orders35 sink;
        check(board.direct(sink,drawn,vp,vp.cell(48,33)).sent==1 && sink.stamp==f.token &&
              sink.action==Action::AttackMove && sink.x==48 && sink.z==33 && sink.calls==1,
              "wrong mobile contact order");
        check(board.direct(sink,drawn,vp,vp.cell(90,47)).sent==1 && sink.stamp==f.token &&
              sink.action==Action::AttackMove && sink.x==90 && sink.z==47 && sink.calls==2,
              "wrong structure order");
    }

    const Viewport25 vp(1920,1080);
    const auto mobile=vp.cell(48,33);
    const auto aim=board.target(vp,mobile);
    auto marker=[](uint32_t x,uint32_t z,uint32_t kind,int space=0) {
        Svg25 probe;
        auto at=Viewport25::logical(x,z);
        const auto start=probe.out.size();
        ink25::contact(probe,at.x,at.y,kind,space);
        return probe.out.substr(start);
    };
    Svg25 preview;
    const auto unit=marker(48,33,1),structure=marker(90,47,2);
    check(unit.find("<path")!=Str::npos && structure.find("<rect")!=Str::npos &&
          marker(48,33,1)!=marker(48,33,2),"contacts differ only by colour");
    check(paint25(board,preview,nullptr,aim) && preview.out.find(unit)!=Str::npos &&
          preview.out.find(structure)!=Str::npos && preview.out.find("ПРОТИВНИК")!=Str::npos &&
          preview.out.find("Видимых позиций  10")!=Str::npos &&
          preview.out.find(marker(73,136,1,15))<preview.out.find(">1</text>") &&
          preview.out.find(marker(96,88,2,12))<preview.out.find("</g>"),"missing contact or wrong layer");

    Orders35 sink;
    // Simulate the fog returning between pointer-down and dispatch. Even if
    // a local adapter reuses a token, the stale image can no longer fire.
    f.contacts.clear();
    const auto dark=board.display(f);
    Svg25 hidden;
    check(dark!=drawn && !board.direct(sink,drawn,vp,mobile).sent && !sink.calls &&
          board.target(vp,mobile).intent==Intent25::Move && paint25(board,hidden) &&
          hidden.out.find(unit)==Str::npos && hidden.out.find(structure)==Str::npos &&
          hidden.out.find("ПРОТИВНИК")==Str::npos,"a contact survived loss of vision");
    f.contacts={{48,33,1}};
    f.pending={1};
    board.display(f);
    check(board.target(vp,mobile).intent==Intent25::Busy &&
          !board.direct(sink,board.token(),vp,mobile).sent,"contact bypassed pending order");
    f.pending.clear(); f.chosen.clear(); ++f.token;
    board.display(f);
    check(!board.target(vp,mobile).action(),"contact gave control without selection");
    f.chosen={1}; f.held=true; ++f.token;
    board.display(f);
    check(board.view().contacts.empty() && !board.direct(sink,board.token(),vp,mobile).sent &&
          !sink.calls,"contact bypassed a cinematic");
    f.held=false;
    auto bad=[&](Contacts35 list) {
        ++f.token; f.contacts=std::move(list);
        board.display(f);
        check(board.view().contacts.empty() && board.roster().size()==1 &&
              board.target(vp,mobile).intent==Intent25::Move,"invalid contacts were used");
    };
    bad({{48,33,1},{48,33,2}});
    bad({{50,33,1},{48,33,1}});
    bad({{48,33,3}});
    bad({{48,33,1},{255,48,1}});
    f.province=12; // Rokclaw has inert margins at both ends of the z axis.
    bad({{48,33,1}});
    f.province=34;
    f.contacts.clear();
    for(uint32_t x=0;x<128;++x) f.contacts.push_back({x,33,1+x%2});
    board.display(f);
    check(board.view().contacts.size()==128 && board.target(vp,mobile).intent==Intent25::AttackMove,
          "last contact batch truncated");
    f.contacts.push_back({128,33,1});
    bad(f.contacts);
    check(!board.display({}) && board.view().contacts.empty(),"contacts survived disconnect");
}

inline void contact35Test(const Terrain20& grid) {
    // Real PFDR addresses. A visible building may stand on an obstacle. Its
    // centre is informative but cannot turn that obstacle into an order.
    Frame25 f;
    f.battle=f.token=1; f.province=grid.territory();
    f.mine=f.chosen={1};
    Board25 board;
    const Viewport25 vp(1366,768);
    Orders35 sink;
    bool road=false,wall=false;
    for(uint32_t z=0;z<255 && !(road && wall);++z) for(uint32_t x=0;x<255;++x) {
        if(!grid.inside(x,z)) continue;
        const bool open=grid.open(x,z);
        if(open?road:wall) continue;
        f.squads={{1,1,127,127,700,765}};
        f.contacts={{x,z,open?1u:2u}};
        ++f.token;
        const auto drawn=board.display(f);
        auto at=vp.cell(x,z);
        const auto aim=board.target(vp,at,false,&grid);
        auto sent=board.direct(sink,drawn,vp,at,false,&grid).sent;
        if(open) {
            road=true;
            check(aim.intent==Intent25::AttackMove && sent==1 && sink.x==x && sink.z==z &&
                  sink.action==Action::AttackMove,"missed visible open cell");
        } else {
            wall=true;
            check(aim.intent==Intent25::Blocked && !sent && !aim.action(),"contact skipped terrain");
        }
    }
    check(road && wall && sink.calls==1,"missing terrain coverage");
}

// End-to-end panel input. The world supplies only a list of visible cells.
// The receiver sees a normal coordinate order even if vision changes in flight.
inline void contact35Test(const Terrain20& grid,const Str& build,
                          const std::filesystem::path& fixtures,vc::Bytes data) {
    contact35Test(grid);
    auto site=grid.territory();
    const auto prefix=std::to_string(site);
    const Link link{3500+site,a,b,build,"tyranids_race"};
    Leader host(link,readFile(fixtures/(prefix+".cmp")));
    Partner guest(link);
    auto ack=guest.receive(a,host.receive(b,guest.join(),{}));
    guest.receive(a,host.receive(b,ack,{}));
    check(host.begin(readFile(fixtures/(prefix+".sav")),4,{{1,4},{2,4}}),"contact engagement");
    guest.receive(a,host.publish());
    Panel25 panel;
    check(panel.open(vc::detail::fields26[site].stem,data),"contact terrain");
    Selection25 selection;
    Driver25 input{guest,selection,{}};
    Viewport25 vp(1920,1080);
    Cell25 here{};
    for(unsigned z=32;z<223 && !here.x;++z) for(unsigned x=32;x<223;++x) {
        if(grid.open(x,z)) { here={x,z}; break; }
    }
    check(here.x!=0,"no open contact cell");
    auto pt=vp.cell(here.x,here.z);
    Scene24 scene;
    scene.units={{1,3,111,112,700,800},{2,4,112,104,217,450}};
    auto sample=[&](uint32_t kind) {
        scene.contacts.clear();
        if(kind) scene.contacts.push_back({here.x,here.z,kind});
        guest.receive(a,host.observe(scene));
    };
    auto draw=[&](const char* label) {
        Svg25 surface;
        auto image=panel.draw(input,surface,vp,pt);
        check(image && surface.out.find(label)!=Str::npos,"contact cursor mismatch");
        return image;
    };
    auto deliver=[&](Action expected) {
        check(input.messages.size()==1 && guest.waiting(1),"unexpected contact dispatch");
        unsigned accepted=0;
        auto received=host.receive(b,input.messages.front(),[&](const Move& move) {
            ++accepted;
            check(move.action==expected && move.squad==1 && move.x==here.x && move.z==here.z,
                  "contact changed squad, cell or action in flight");
            return true;
        });
        guest.receive(a,received);
        check(accepted==1 && !guest.waiting(1) && !guest.takeRefusal(),"contact delivery failed");
        input.messages.clear();
    };
    sample(1);
    auto roster=draw("Сначала выберите отряд");
    check(panel.down(input,roster,vp.project(690,182)),"contact roster selection");
    auto image=draw("Идти с атакой к позиции врага");
    check(panel.direct(input,image,pt).sent==1 && !panel.direct(input,image,pt).sent,
          "mobile contact click repeated");
    sample(0); // target leaves sight before the host receives the order
    deliver(Action::AttackMove);
    sample(2);
    image=draw("Идти с атакой к зданию");
    sample(0);
    auto fog=draw("Идти к указанному месту");
    check(image!=fog && !panel.direct(input,image,pt).sent && panel.direct(input,fog,pt).sent==1,
          "stale structure order");
    deliver(Action::Move);
    sample(2);
    check(panel.direct(input,draw("Идти с атакой к зданию"),pt).sent==1,"structure click");
    deliver(Action::AttackMove);
    scene.points={{here.x,here.z,1,3,0}};
    sample(1);
    check(panel.direct(input,draw("Захватить точку"),pt).sent==1,"contact shadowed real capture");
    deliver(Action::Capture);
    scene.points.front().locked=1;
    sample(1);
    check(!panel.direct(input,draw("Цель недоступна"),pt).sent && input.messages.empty(),
          "contact bypassed locked capture");
    panel.close();
}
