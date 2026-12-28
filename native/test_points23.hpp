#pragma once
// Test-only reader of the locally staged SGB. Nothing from a save or a
// terrain file is accepted as evidence that the game transferred ownership.
struct Layout23 {
    unsigned flags=0,objectives=0,relics=0,retries=0;
    struct Marker {
        int x,z,kind;
        int encoded() const { return (x+127)+(z+127)*255; }
        static unsigned cell(int t) { return unsigned(127+std::lround(t*127./126)); }
        unsigned key() const { return cell(x)+cell(z)*255; }
    };
    static int coordinate(vc::Reader& data) {
        uint32_t bits=data.number();
        float number;
        static_assert(sizeof(number)==sizeof(bits));
        std::memcpy(&number,&bits,sizeof(number));
        check(number>=-126 && number<=126 && number==int(number),"unexpected point position");
        return int(number);
    }
    static std::vector<Marker> markers(vc::Bytes bytes) {
        vc::Reader data{bytes};
        data.take(24);
        data.tail=data.find("FOLDSCEN").data;
        data.tail=data.find("FOLDSMEG").data;
        vc::Reader names{data.find("DATAEBPT").data};
        const auto count=names.number();
        check(count && count<=8192,"unknown blueprint table");
        std::vector<int> types;
        for(uint32_t i=0;i<count;++i) {
            auto path=names.text();
            auto stem=path.substr(path.find_last_of("\\/")+1);
            types.push_back(stem=="strategic_point_flag.rgd"?1:stem=="strategic_objective_struct.rgd"?2:
                            stem=="relic_struct.rgd"?3:0);
        }
        check(names.tail.empty(),"unknown blueprint data");
        vc::Reader list{data.find("FOLDENTL").data};
        std::vector<Marker> result;
        while(!list.tail.empty()) {
            auto child=list.next();
            if(child.tag!="FOLDENTY") continue;
            auto entity=vc::Reader{child.data}.find("DATAENTI");
            check(entity.version==2001,"unexpected entity schema");
            vc::Reader fields{entity.data};
            fields.take(4);
            auto type=types.at(fields.number());
            if(!type) continue;
            fields.take(36);
            auto x=coordinate(fields);
            fields.take(4);
            auto z=coordinate(fields);
            result.push_back({x,z,type});
        }
        std::sort(result.begin(),result.end(),[](auto& lhs,auto& rhs){return lhs.key()<rhs.key();});
        check(result.size()==17,"unexpected strategic point count");
        return result;
    }
    void test(const Str& build,const std::filesystem::path& fixtures,const Terrain20& grid,vc::Bytes data,const Str& stem) {
        const auto site=grid.territory();
        const auto prefix=std::to_string(site);
        const auto layout=markers(data);
        Link link{400+site,a,b,build,"tyranids_race"};
        Leader leader(link,readFile(fixtures/(prefix+".cmp")));
        Partner peer(link);
        auto ack=peer.receive(a,leader.receive(b,peer.join(),{}));
        peer.receive(a,leader.receive(b,ack,{}));
        SimWorld world(leader);
        world.run("Test23_Layout",int(site));
        for(auto point:layout) world.run("Test23_Marker",point.encoded(),point.kind);
        check(world.battle.beginMapped(readFile(fixtures/(prefix+".sav")),4,grid),"capture layout");
        const auto submit=world.battle.receiver();
        peer.receive(a,leader.publish());
        Selection25 cursor;
        Board25 board;
        Viewport25 vp(1920,1061);
        auto redraw=[&]{ return board.display(cursor.frame(&peer)); };
        Panel25 panel;
        Driver25 input{peer,cursor,{}};
        check(!panel.open(stem,data.substr(0,20)) && panel.open(stem,data),"load local diagram");
        auto pointCommand=[&](uint32_t id,uint32_t x,uint32_t z,Intent25 expected) {
            Svg25 rows,preview;
            const auto select=panel.draw(input,rows,vp);
            check(panel.down(input,select,vp.project(690,182+54*((id-1)/2))) &&
                  !panel.down(input,select,vp.project(690,182)),"point squad pick");
            redraw();
            auto pt=vp.cell(x,z);
            auto aim=board.target(vp,pt,false,&grid);
            check(aim.intent==expected && aim.cell.x==x && aim.cell.z==z && aim.action(),
                  "point missing from cursor");
            const auto image=panel.draw(input,preview,vp,pt);
            auto label=expected==Intent25::Neutralize?"Снять вражеский флаг":"Захватить";
            check(image && preview.out.find(label)!=Str::npos,"point hint");
            auto batch=panel.direct(input,image,pt);
            check(batch.sent==1 && peer.waiting(id) && input.messages.size()==1 &&
                  !panel.direct(input,image,pt).sent,"missing tactical point command");
            auto wire=std::move(input.messages.front());
            input.messages.clear();
            return wire;
        };
        auto sample=[&]{
            auto scene=world.battle.sample();
            check(scene && scene->units.size()==7 && scene->points.size()==layout.size(),"incomplete map");
            peer.receive(a,leader.observe(*scene));
        };
        // A lictor can remove a hostile flag. Another unit has to claim it.
        const auto x=Marker::cell(layout.front().x), z=Marker::cell(layout.front().z);
        world.run("Test23_Occupy",1); sample();
        arrange25(world,grid,peer.points());
        sample();
        auto relic=std::find_if(peer.points().begin(),peer.points().end(),[](const auto& p) {
            return p.kind==3 && !p.owner;
        });
        check(relic!=peer.points().end(),"missing neutral relic");
        auto targetPixel=vp.cell(relic->x,relic->z);
        Svg25 initial,changed,blocked,selectAll,lastImage,diagram;
        auto oldSize=panel.draw(input,initial,Viewport25(1024,768));
        auto active=panel.draw(input,changed,vp);
        check(active && oldSize!=active && !panel.down(input,oldSize,vp.project(690,236)) &&
              panel.down(input,active,vp.project(690,236)),"panel resize");
        active=panel.draw(input,blocked,vp,targetPixel);
        check(blocked.out.find("Нужен другой отряд")!=Str::npos &&
              !panel.direct(input,active,targetPixel).sent && input.messages.empty(),"invalid capture moved brood");
        check(panel.down(input,active,vp.cell(0,254)) &&
              panel.outline(active,vp.cell(254,0)) && panel.up(input,active,vp.cell(254,0)) &&
              input.combat().chosen==Ids25{1,3,5,7},"panel rectangle");
        active=panel.draw(input,selectAll,vp);
        check(panel.down(input,active,vp.cell(0,254)),"focus anchor");
        panel.blur();
        check(!panel.up(input,active,vp.cell(254,0)) &&
              !panel.direct(input,active,targetPixel).sent,"input after losing focus");
        auto pos=[&](int i){auto unit=peer.army().at(i);return vp.cell(unit.x,unit.z);};
        auto one=pos(0),five=pos(4);
        active=panel.draw(input,lastImage,vp);
        check(panel.down(input,active,one) && panel.up(input,active,one),"select a squad");
        Svg25 add;
        active=panel.draw(input,add,vp);
        check(panel.down(input,active,five,true) && panel.up(input,active,five) && redraw(),
              "extend diagram selection");
        active=panel.draw(input,diagram,vp,targetPixel);
        check(active && diagram.out.find("Захватить реликт")!=Str::npos,"relic cursor");
        render25(board,grid,fixtures,diagram,board.target(vp,targetPixel,false,&grid));
        check(peer.canNeutralize(5,x,z) && peer.canNeutralize(7,x,z) && !peer.canNeutralize(1,x,z)
              && !peer.canCapture(5,x,z) && !peer.canCapture(7,x,z),"neutralisation capability mismatch");
        auto stale=peer.move(5,x,z,Action::Neutralize);
        world.run("Test23_Occupy",0);
        peer.receive(a,leader.receive(b,stale,submit));
        check(peer.takeRefusal()==5 && peer.view().applied==0,"neutral target accepted");
        world.run("Test23_Occupy",1); sample();
        auto order=pointCommand(5,x,z,Intent25::Neutralize);
        peer.receive(a,leader.receive(b,order,submit));
        check(peer.view().applied==1 && peer.points().front().owner==3,"forced neutral flag");
        world.run("Test23_Neutralized"); sample();
        check(!peer.canNeutralize(5,x,z) && !peer.canCapture(5,x,z) && peer.canCapture(1,x,z),
              "neutral point needs capture brood");
        for(size_t i=0;i<layout.size();++i) {
            const Marker point=layout[i];
            const Point23 target=peer.points().at(i);
            check(target.cell()==point.key() && target.kind==uint32_t(point.kind) && target.owner==0 &&
                  peer.canCapture(1,target.x,target.z) && !peer.canCapture(2,target.x,target.z) &&
                  !peer.canCapture(3,target.x,target.z),"target mismatch or wrong squad");
            const auto code=[&]{return peer.move(1,target.x,target.z,Action::Capture);};
            if(!i) {
                for(int fault:{1,2}) {
                    world.run("Test23_Engine",fault);
                    auto refused=code();
                    peer.receive(a,leader.receive(b,refused,submit));
                    check(peer.takeRefusal()==1 && peer.view().applied==1,"false capture receipt");
                    world.run("Test23_Engine",0);
                    peer.receive(a,leader.receive(b,refused,submit));
                    check(!peer.takeRefusal() && leader.view().applied==1,"late refusal ran twice");
                }
            }
            auto packet=pointCommand(1,target.x,target.z,Intent25::Capture);
            auto first=leader.receive(b,packet,submit);
            auto duplicate=leader.receive(b,packet,submit);
            check(first==duplicate && leader.view().applied==i+2,"duplicate capture");
            peer.receive(a,duplicate);
            ++retries;
            check(peer.view().applied==i+2 && peer.points()[i].owner==0,"premature ownership");
            world.run("Test23_Confirm",point.encoded(),point.kind);
            sample();
            check(!peer.canCapture(1,target.x,target.z) && peer.points()[i].owner==1,"unconfirmed capture");
            redraw();
            check(board.target(vp,vp.cell(target.x,target.z),false,&grid).intent==Intent25::Occupied,
                  "captured point still clickable");
            rejected([&]{code();});
            if(point.kind==1) ++flags;
            else if(point.kind==2) ++objectives;
            else ++relics;
        }
        check(world.battle.release(),"capture cleanup");
        world.run("Test23_LayoutDone");
    }
};
