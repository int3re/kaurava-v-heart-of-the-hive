// Screen geometry is tested with actual integer pixels, never a float-only
// inverse. These checks cover a windowed DE client, ultrawide and 4:3.
void board25Test() {
    size_t cells=0;
    for(auto bounds:std::vector<std::pair<int,int>>{
            {640,480},{1024,768},{1280,720},{1366,768},{1920,1061},{1920,1080},
            {2560,1440},{3440,1440},{3840,1080},{3840,2160}}) {
        Viewport25 vp(bounds.first,bounds.second);
        check(!vp.hit({-1,-1}) && !vp.hit({bounds.first-1,bounds.second-1}),"margin hit");
        for(unsigned x=0;x<255;++x) for(unsigned z=0;z<255;++z) {
            auto projected=vp.cell(x,z);
            auto back=vp.hit(projected);
            check(back && back->x==x && back->z==z,"pixel rounding");
            ++cells;
        }
        check(vp.cell(0,0).y>vp.cell(254,254).y &&
              vp.cell(0,0).x<vp.cell(254,254).x,"mirrored terrain");
        Frame25 f; f.token=100; f.battle=21; f.province=34;
        for(uint32_t id=1;id<=10;++id) {
            f.squads.push_back({id,id,id*18,44,700,765});
            if(id!=2) f.mine.insert(id);
        }
        f.chosen={1,5};
        f.points={{20,80,3,0,0},{105,90,3,3,0},{127,147,1,1,0},{137,180,2,0,1}};
        Board25 board;
        auto initial=board.display(f);
        check(board.squad(vp,vp.cell(18,44))==1 && !board.squad(vp,vp.cell(36,44)),"host hit");
        auto aim=[&](uint32_t x,uint32_t z,bool attack=false){
            return board.target(vp,vp.cell(x,z),attack).intent;
        };
        check(aim(20,80)==Intent25::Capture && aim(105,90)==Intent25::Capture &&
              aim(127,147)==Intent25::Occupied && aim(137,180)==Intent25::Blocked &&
              aim(20,80,true)==Intent25::AttackMove && aim(111,4)==Intent25::Move,
              "point command confused with movement");
        auto offset=board.target(vp,vp.cell(23,78));
        check(offset.intent==Intent25::Capture && offset.cell.x==20 && offset.cell.z==80,"missed snap");
        check(board.page(initial,true) && board.roster().size()==3 && !board.page(initial,false) &&
              board.squad(vp,vp.project(633,184))==8 && board.page(board.token(),false),"page cursor");
        // Use the same entry points as a client. Only the recorded input
        // changes, never the expected state of a real game or mouse.
        struct Recorder {
            uint64_t stamp=0;
            uint32_t picked=0,x=0,z=0,u=0,v=0;
            bool extra=false;
            bool pick(uint64_t s,uint32_t id,bool add) {
                stamp=s; picked=id; extra=add; return true;
            }
            bool box(uint64_t s,uint32_t x1,uint32_t z1,uint32_t x2,uint32_t z2,bool add) {
                stamp=s;x=x1;z=z1;u=x2;v=z2;extra=add;return true;
            }
            Dispatch25 orders(uint64_t s,uint32_t,uint32_t,Action action) {
                check(action==Action::Stop,"unexpected gesture order");
                stamp=s;
                return {1,0,0};
            }
        } input;
        Gesture25 drag;
        auto at=vp.cell(18,44),end=vp.cell(228,237);
        auto down=[&](Pixel25 p,bool add=false){return drag.down(board,input,board.token(),vp,p,add);};
        auto up=[&](Pixel25 p){return drag.up(board,input,board.token(),vp,p);};
        check(down(at,true) && drag.held() && !drag.outline(board,vp,at),"click to drag");
        ++f.token; f.squads[0].hp=400;
        board.display(f);
        check(drag.outline(board,vp,end) && up(end) && input.stamp==f.token &&
              input.extra && input.x==18 && input.z==44 && input.u==228 && input.v==237 &&
              !up(end) && !drag.held(),"live rectangle");
        check(down(at) && up({at.x+1,at.y}) && input.picked==1 && !input.extra,"click jitter");
        check(down(at),"click anchor");
        ++f.token;
        std::swap(f.squads[0].x,f.squads[2].x);
        board.display(f);
        check(!up(at) && !drag.held() && input.picked==1,"redirected moving click");
        std::swap(f.squads[0].x,f.squads[2].x);
        ++f.token;
        board.display(f);
        check(down(at),"battle anchor");
        ++f.battle; ++f.token;
        board.display(f);
        check(!up(end) && !drag.held(),"drag changed battle");
        check(down(at) && !drag.up(board,input,board.token(),Viewport25(bounds.first+70,bounds.second+70),end),
              "drag crossed resize");
        auto obsolete=board.token();
        check(down(at),"obsolete anchor");
        ++f.token;
        board.display(f);
        check(!drag.up(board,input,obsolete,vp,end) && !up(end),"stale release");
        check(down(at) && !up({INT32_MAX,INT32_MIN}) && !drag.held(),"off-board release");
        check(down(at),"lost focus anchor");
        drag.cancel();
        check(!up(end) && down(vp.project(690,528)) && !drag.held() &&
              !input.x && !input.z && input.u==254 && input.v==254,"select-all button");
        check(down(vp.project(867,525)) && input.stamp==f.token && !drag.held(),"stop button");
        check(down(vp.project(600,180),true) && input.picked==1 && input.extra && !drag.held(),
              "roster button");
        f.chosen={6};
        f.token++;
        board.display(f);
        check(aim(20,80)==Intent25::Unavailable && aim(105,90)==Intent25::Neutralize,"lictor click");
        f.pending={6};
        f.token++;
        board.display(f);
        check(aim(105,90)==Intent25::Busy && aim(66,14)==Intent25::Busy &&
              !board.target(vp,vp.cell(105,90)).action(),"busy neutralizer");
        f.token++;
        f.points={{90,90,3,0,0},{90,90,1,0,0}};
        f.squads[1].x=f.squads[0].x;
        board.display(f);
        check(!board.squad(vp,vp.cell(18,44)) && aim(90,90)==Intent25::Blocked,"ambiguous click");
        check(!board.display({}) && board.roster().empty() && !board.target(vp,vp.cell(20,80)).action(),
              "input survived disconnect");
    }
    std::cout<<"BOARD OK viewports=10 cells="<<cells<<" hard-locks=10"<<std::endl;
}
