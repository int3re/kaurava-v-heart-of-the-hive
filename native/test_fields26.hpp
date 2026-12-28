#pragma once
// Local harness only. An independent Python reader sends reference grids
// and private captures over stdin. Nothing here is an engine entry point.
Str line26() {
    Str text;
    check(bool(std::getline(std::cin,text)) && !text.empty(),"missing local test input");
    return text;
}
Str large26(vc::Bytes data) {
    check(data.size()<=32*1024*1024 && data.size()%2==0,"oversize test input");
    Str out;
    while(!data.empty()) {
        auto part=data.substr(0,1024*1024);
        out+=bytes(part);
        data.remove_prefix(part.size());
    }
    return out;
}
void coordinates26(LocalLua27& world,const char* name,int id,double x,double z) {
    auto L=world.state.get();
    check(lua_gettop(L)==0,"unbalanced stack");
    lua_getglobal(L,name);
    lua_pushinteger(L,id);lua_pushnumber(L,x);lua_pushnumber(L,z);
    if(lua_pcall(L,3,1,0)) throw std::runtime_error(lua_tostring(L,-1));
    check(lua_toboolean(L,-1)!=0,name);
    lua_pop(L,1);
}
void field26(const Str& build) {
    std::istringstream meta(line26());
    unsigned site,w,d,n,records,pictures;
    check(bool(meta>>site>>w>>d>>n>>records>>pictures) && site<36 && n>0 && n<=256,"fixture header");
    const auto& spec=vc::detail::fields26[site];
    bool strong=spec.schema!=vc::detail::BattleSchema::Tables;
    auto stem=line26();
    check(stem==spec.stem,"campaign order or filename");
    auto data=large26(line26());
    auto expected=bytes(line26()),elev=bytes(line26());
    auto strategic=bytes(line26()),save=bytes(line26()),alias=bytes(line26()),invalid=bytes(line26());
    const auto cp=mapOnly(strategic);
    auto match=[&](vc::Bytes sampleData){
        check(vc::matchesKauravaBattle(cp,vc::inspect(sampleData,vc::Campaign::KauravaV)),"wrong battle");
    };
    match(save);match(alias);
    rejected([&]{vc::inspect(invalid,vc::Campaign::KauravaV);});
    rejected([&]{vc::inspect(save,vc::Campaign::Soulstorm);});
    auto lower=stem;
    for(char& c:lower) if(c>='A' && c<='Z') c=char(c+32);
    Terrain20 grid(lower,data);
    check(grid.territory()==site && grid.halfX()==w && grid.halfZ()==d && grid.span()==std::max(w,d)-2,
          "field extent");
    rejected([&]{Terrain20 bad(stem+".sgb",data);});
    rejected([&]{Terrain20 bad("../"+stem,data);});
    for(const auto& otherMap:vc::detail::fields26) {
        if(w==otherMap.halfX && d==otherMap.halfZ && stem!=otherMap.stem) {
            rejected([&]{Terrain20 bad(otherMap.stem,data);});
            break;
        }
    }
    for(Str tag:{"DATAHMAP","DATAPRMP"}) {
        auto damaged=data;
        auto at=data.find(tag);
        check(at!=Str::npos && at+100<data.size(),"missing SGB grid");
        damaged.at(at+100)^=1;
        rejected([&]{Terrain20 bad(stem,damaged);});
    }
    for(unsigned i=0;i<1089;++i) check(grid.elevation()[i]==uint8_t(elev.at(i)),"terrain contour");
    Relief25 relief(grid);
    std::vector<uint8_t> blocked(65025);
    for(auto r:relief.walls()) {
        check(r.w>0 && r.h>0 && r.x>=38 && r.y>=78 && r.x+r.w<=548 && r.y+r.h<=588 &&
              !((r.x|r.y|r.w|r.h)&1),"strip range");
        for(int i=r.x;i<r.x+r.w;i+=2) for(int j=r.y;j<r.y+r.h;j+=2) {
            auto index=(i-38)/2+255*(254-(j-78)/2);
            check(!blocked.at(index),"duplicate terrain strip");
            blocked[index]=1;
        }
    }
    std::vector<Cell25> roads;
    Cell25 barrier{},outside{};
    bool wall=false;
    for(unsigned z=0;z<255;++z) for(unsigned x=0;x<255;++x) {
        auto k=z*255+x;
        const int c=expected.at(k);
        check(grid.inside(x,z)==(c!=2),"margin");
        check(grid.open(x,z)==(c==1) && (blocked[k]==0)==(c==1),"grid");
        if(c==1) roads.push_back({x,z});
        if(c==0) {barrier={x,z};wall=true;}
        if(c==2) outside={x,z};
    }
    check(roads.size()>=4 && wall && !grid.inside(255,0) && !grid.open(0,UINT32_MAX),"map diversity");
    Link link{1000+site,a,b,build,"tyranids_race"};
    Leader leader(link,strategic);
    Partner peer(link);
    const auto ack=peer.receive(a,leader.receive(b,peer.join(),{}));
    peer.receive(a,leader.receive(b,ack,{}));
    SimWorld world(leader);
    world.run("Test26_Setup",int(site),int(strong));
    world.run("Test26_Shape",int(w),int(d));
    struct Point {unsigned cell,kind;};
    std::vector<Point> flags;
    for(unsigned i=0;i<n;++i) {
        std::istringstream next(line26());
        unsigned key,kind;
        double x,z;
        check(bool(next>>key>>kind>>x>>z),"marker fixture");
        flags.push_back({key,kind});
        coordinates26(world,"Test26_Point",int(kind),x,z);
    }
    for(unsigned i=0;i<records;++i) {
        auto line=line26();
        auto archived=large26(vc::Bytes(line).substr(1));
        if(line[0]=='Y') {
            match(archived);
            save=std::move(archived);
        } else {
            check(line[0]=='N',"bad expectation");
            rejected([&]{vc::inspect(archived,vc::Campaign::KauravaV);});
        }
    }
    const double m=double(std::max(w,d)-2)/127;
    auto metres=[&](unsigned q){return (int(q)-127)*m;};
    // Keep unit markers readable. These are mock units, never game positions.
    std::vector<Pixel25> placed;
    for(int i=1;i<=7;++i) {
        int closest=INT32_MAX;
        Pixel25 best{};
        for(auto cell:roads) {
            int x=int(cell.x),z=int(cell.z);
            int dx=x-(i%2?78:172),dz=z-(i*21+38);
            int cost=dx*dx+dz*dz;
            if(cost>=closest || x<12 || x>242 || z<12 || z>242 ||
               !grid.inside(x-10,z-10) || !grid.inside(x+10,z+10)) continue;
            bool free=true;
            auto overlaps=[&](int otherX,int otherZ){int u=otherX-x,v=otherZ-z;return u*u+v*v<15*15;};
            for(auto q:placed) if(overlaps(q.x,q.y)) free=false;
            for(auto q:flags) if(overlaps(q.cell%255,q.cell/255)) free=false;
            if(free) {best={x,z};closest=cost;}
        }
        check(closest!=INT32_MAX,"squad display positions");
        placed.push_back(best);
        coordinates26(world,"Test26_Soldier",i,metres(best.x),metres(best.y));
    }
    world.run("Test26_Area",1);
    check(world.battle.beginMapped(save,4,grid),"bind mapped campaign data");
    check(leader.view().rows.empty(),"cutscene actor granted");
    const auto submit=world.battle.receiver();
    peer.receive(a,leader.publish());
    auto sample=[&](bool locked){
        auto scene=world.battle.sample();
        check(bool(scene),"invalid SCAR sample");
        peer.receive(a,leader.observe(*scene));
        check(locked==peer.cinematic(),"incorrect cutscene state");
        if(locked) {
            check(peer.army().empty() && peer.points().empty() && !peer.tyrant().visible(),
                  "cinematic exposed units");
            return;
        }
        check(peer.army().size()==7 && peer.points().size()==n && peer.tyrant().hp==4275,
              "missing field sample");
        for(unsigned i=0;i<7;++i) {
            const auto& r=peer.army()[i];
            check(r.x==uint32_t(placed[i].x) && r.z==uint32_t(placed[i].y),"squad projection");
        }
        for(unsigned i=0;i<n;++i) {
            check(peer.points()[i].cell()==flags[i].cell && peer.points()[i].kind==flags[i].kind,
                  "point projection");
        }
    };
    sample(true);
    world.run("Test26_Area",0);
    check(world.battle.refresh() && leader.view().rows.size()==7,"returned control");
    peer.receive(a,leader.publish());
    sample(false);
    for(int i=1;i<=6;++i) {
        world.run("Test26_BadPosition",i);
        check(!world.battle.sample(),i<=3?"corrupt unit coordinates":"corrupt marker coordinates");
    }
    world.run("Test26_BadPosition",7);
    sample(false);
    Selection25 selection;
    Driver25 driver{peer,selection,{}};
    Board25 board;
    Panel25 panel;
    check(panel.open(lower,data),"field panel");
    const Viewport25 vp(1920,1080);
    auto pick=[&]{
        selection.clear();
        check(board.display(driver.combat()) &&
              board.select(driver,board.token(),vp,vp.cell(placed[0].x,placed[0].y)),
              "guest selection");
        check(board.display(driver.combat()) && board.view().chosen==Ids25{1},"guest roster");
    };
    pick();
    const auto first=roads.front();
    auto denied=[&](Str order) {
        auto result=leader.receive(b,order,submit);
        peer.receive(a,result);
        check(peer.takeRefusal()==1 && !peer.waiting(1) && leader.view().applied==0,"forbidden order");
    };
    for(int lock=1;lock<=(strong?7:2);++lock) {
        // The guest clicked on the last gameplay frame, before the host's NIS.
        auto order=peer.move(1,first.x,first.z);
        world.run("Test26_Area",lock);
        denied(order);
        check(world.battle.refresh(),"cinematic refresh");
        sample(true);
        check(driver.combat().chosen.empty(),"stale selection in cutscene");
        world.run("Test26_Area",0);
        sample(false);
        pick();
    }
    // A click can stay in flight for the entire cutscene. Commands are tied
    // to the last observed control epoch, not just the current open state.
    auto delayed=peer.move(1,first.x,first.z);
    const auto epoch=peer.gateNumber();
    world.run("Test26_Area",2);
    sample(true);
    rejected([&]{peer.move(1,first.x,first.z);});
    check(!leader.localMove(2,first.x,first.z,[](const Move&){return true;}),"host input in cutscene");
    Svg25 frozen;
    const auto frozenImage=panel.draw(driver,frozen,vp);
    const auto origin=vp.cell(placed[0].x,placed[0].y);
    check(frozenImage && driver.combat().held && frozen.out.find("Сюжетная сцена")!=Str::npos &&
          frozen.out.find("Пока нет своих отрядов")==Str::npos,"cutscene panel");
    check(!panel.down(driver,frozenImage,origin) && !panel.up(driver,frozenImage,origin) &&
          !panel.direct(driver,frozenImage,origin).sent && driver.messages.empty(),"cutscene gesture");
    if(pictures && site==34) {
        const auto pauseFile="field26-scene.svg";
        check(!std::filesystem::exists(pauseFile),"cutscene diagram already exists");
        std::ofstream out(pauseFile,std::ios::binary);
        out<<frozen.image();
        out.flush();
        check(out.good(),"failed to write cutscene diagram");
    }
    world.run("Test26_Area",0);
    sample(false);
    check(peer.gateNumber()>epoch,"guest input epoch");
    denied(delayed);
    pick();
    // Drag begun before a cutscene, with its intermediate frame lost.
    Svg25 start;
    const auto startImage=panel.draw(driver,start,vp);
    check(startImage && panel.down(driver,startImage,origin),"start field gesture");
    // Drop the intermediate locked observation completely.
    world.run("Test26_Area",1);
    auto hidden=world.battle.sample();
    check(bool(hidden) && hidden->held,"lost lock sample");
    const auto skipped=leader.observe(*hidden);
    world.run("Test26_Area",0);
    sample(false);
    rejected([&]{peer.receive(a,skipped);});
    check(driver.combat().chosen.empty(),"missed cutscene selection");
    Svg25 resumed;
    const auto returnImage=panel.draw(driver,resumed,vp);
    check(returnImage && returnImage!=startImage && !panel.up(driver,returnImage,origin) &&
          !panel.down(driver,startImage,origin),"drag over cutscene");
    pick();
    world.run("Test26_Area",8); // a radio call alone must not block input
    sample(false);
    check(board.target(vp,vp.cell(barrier.x,barrier.z),true,&grid).intent==Intent25::Blocked,
          "obstacle indicated as road");
    denied(peer.move(1,barrier.x,barrier.z,Action::AttackMove));
    if(w!=d) {
        check(board.target(vp,vp.cell(outside.x,outside.z),false,&grid).intent==Intent25::None,
              "margin action");
        denied(peer.move(1,outside.x,outside.z));
        const auto edge=vp.cell(outside.x,outside.z);
        Svg25 wide;
        const auto wideImage=panel.draw(driver,wide,vp);
        check(wideImage && !panel.down(driver,wideImage,edge),"margin gesture");
        check(panel.down(driver,wideImage,origin) && !panel.outline(wideImage,edge) &&
              !panel.up(driver,wideImage,edge) && !panel.direct(driver,wideImage,edge).sent &&
              driver.messages.empty(),"margin accepts drag");
    }
    unsigned moves=0;
    for(auto at:{roads[0],roads[roads.size()/3],roads[roads.size()/2],roads.back()}) {
        auto cmd=peer.move(1,at.x,at.z,Action::AttackMove);
        peer.receive(a,leader.receive(b,cmd,submit));
        check(peer.view().applied==++moves,"move did not reach SCAR");
        coordinates26(world,"Test26_Move",0,metres(at.x),metres(at.z));
    }
    // If execution preceded the NIS but the ACK was lost, retry must return
    // the applied sequence. No false rejection and no duplicate in SCAR.
    const auto retry=peer.move(1,first.x,first.z,Action::AttackMove);
    const auto receipt=leader.receive(b,retry,submit);
    check(leader.view().applied==++moves && peer.waiting(1),"missing unacknowledged movement");
    world.run("Test26_Area",1);
    sample(true);
    world.run("Test26_Area",0);
    sample(false);
    check(peer.move(1,first.x,first.z,Action::AttackMove)==retry,"retry lost issue time");
    auto replay=leader.receive(b,retry,submit);
    check(receipt==replay && leader.view().applied==moves,"late confirmed retry");
    peer.receive(a,replay);
    check(!peer.takeRefusal() && !peer.waiting(1) && peer.view().applied==moves,"retry acknowledgement");
    coordinates26(world,"Test26_Move",0,metres(first.x),metres(first.z));
    pick();
    if(pictures) {
        Svg25 snapshot;
        check(panel.draw(driver,snapshot,vp)!=0,"draw campaign field");
        auto target=Str("field26-")+std::to_string(site)+".svg";
        check(!std::filesystem::exists(target),"diagram already exists");
        std::ofstream out(target,std::ios::binary);
        out<<snapshot.image();
        out.flush();
        check(out.good(),"failed to write local diagram");
    }
    for(unsigned i=0;i<n;++i) {
        auto point=peer.points()[i];
        check(point.owner==0 && peer.canCapture(1,point.x,point.z),"neutral flag target");
        auto pixel=vp.cell(point.x,point.z);
        check(board.display(driver.combat()) && board.target(vp,pixel,false,&grid).intent==Intent25::Capture,
              "UI capture");
        auto result=board.direct(driver,board.token(),vp,pixel,false,&grid);
        check(result.sent==1 && driver.messages.size()==1,"flag order");
        auto packet=driver.messages.front();
        driver.messages.clear();
        auto reply=leader.receive(b,packet,submit);
        check(reply==leader.receive(b,packet,submit) && leader.view().applied==moves+1+i,"duplicate flag order");
        peer.receive(a,reply);
        check(peer.points()[i].owner==0,"premature ownership");
        world.run("Test26_Capture",int(i+1));
        sample(false);
        check(peer.points()[i].owner==1 && !peer.canCapture(1,point.x,point.z),"flag confirmation");
    }
    check(world.battle.release(),"SCAR cleanup");
    world.run("Test26_Finished",int(n),int(moves));
    std::cout<<"FIELD26 OK "<<site<<" "<<n<<" "<<records<<std::endl;
}
