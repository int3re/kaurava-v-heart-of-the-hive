#pragma once
// Offline backend only. No desktop, engine, SDK, external resources or scripts.
// The drawing itself is produced by paint25.hpp, using real local K5 geometry.
struct Svg25 {
    Str out;
    static Str n(int v){return std::to_string(v);}
    static Str rgb(uint32_t c) {
        if(c==ink25::none) return "none";
        check(c<0x1000000,"invalid color");
        Str s="#000000";
        for(int i=6;i>0;--i,c>>=4) s[i]="0123456789abcdef"[c&15];
        return s;
    }
    static Str stroke(uint32_t c,int width) {
        return " stroke=\""+rgb(c)+"\" stroke-width=\""+n(width)+"\"";
    }
    Svg25() {
        out=R"(<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="680" viewBox="0 0 1000 680" font-family="Segoe UI,Arial,sans-serif"><defs><clipPath id="field"><rect x="38" y="78" width="510" height="510"/></clipPath></defs>)";
    }
    void beginField() {out+="<g clip-path=\"url(#field)\">";}
    void endField() {out+="</g>";}
    void rect(Rect25 r,uint32_t fill,uint32_t edge=ink25::none,int width=0) {
        out+="<rect x=\""+n(r.x)+"\" y=\""+n(r.y)+"\" width=\""+n(r.w)+"\" height=\""+n(r.h)+
            "\" fill=\""+rgb(fill)+"\""+stroke(edge,width)+"/>";
    }
    void line(int x,int y,int u,int v,uint32_t color,int width) {
        out+="<path d=\"M"+n(x)+" "+n(y)+"L"+n(u)+" "+n(v)+"\""+stroke(color,width)+"/>";
    }
    void ring(int x,int y,int r,uint32_t color,uint32_t edge=ink25::none,int width=0) {
        out+="<circle cx=\""+n(x)+"\" cy=\""+n(y)+"\" r=\""+n(r)+"\" fill=\""+
              rgb(color)+"\""+stroke(edge,width)+"/>";
    }
    void lozenge(int x,int y,int r,uint32_t color) {
        out+="<path d=\"M"+n(x)+" "+n(y-r)+"l"+n(r)+" "+n(r)+"l"+n(-r)+" "+n(r)+"l"+
             n(-r)+" "+n(-r)+"Z\" fill=\""+rgb(color)+"\"/>";
    }
    void label(int x,int y,const Str& text,int size,uint32_t color,
               ink25::Align align=ink25::left,bool bold=false) {
        check(text.find_first_of("<>&")==Str::npos && !text.empty(),"unexpected label");
        auto anchor=align==ink25::left?"start":align==ink25::centre?"middle":"end";
        out+="<text x=\""+n(x)+"\" y=\""+n(y)+"\" font-size=\""+n(size)+"\" fill=\""+rgb(color)+
             "\" font-weight=\""+(bold?"700":"400")+"\" text-anchor=\""+anchor+"\">"+text+"</text>";
    }
    Str image() const { return out+"</svg>"; }
};

// Drives the same panel callbacks as SteamEndpoint. These packets are then
// delivered to Leader and the Lua double by the five-map integration test.
struct Driver25 {
    Partner& peer;
    Selection25& selection;
    std::vector<Str> messages;
    Frame25 combat() {return selection.frame(&peer);}
    bool pick(uint64_t t,uint32_t id,bool shift) {return selection.pick(&peer,t,id,shift);}
    bool box(uint64_t t,uint32_t x,uint32_t z,uint32_t u,uint32_t v,bool shift) {
        return selection.box(&peer,t,x,z,u,v,shift);
    }
    Dispatch25 orders(uint64_t t,uint32_t x,uint32_t z,Action action) {
        return selection.issue(&peer,t,x,z,action,[&](const Str& s){messages.push_back(s);return true;});
    }
};

void arrange25(SimWorld& world,const Terrain20& map,const Points23& markers) {
    // Simulated positions only. Give all seven units enough room to select.
    std::vector<std::pair<int,int>> placed;
    int id=0;
    for(auto here:std::vector<std::pair<int,int>>{{-67,65},{-59,32},{-26,15},{10,25},
                                                 {-77,-17},{34,75},{-40,-8}}) {
        int distance=INT32_MAX;
        std::pair<int,int> best{};
        for(int z=-111;z<=111;++z) for(int x=-111;x<=111;++x) {
            int dx=x-here.first,dz=z-here.second;
            if(dx*dx+dz*dz>=distance) continue;
            int u=127+int(std::lround(x*127./126)),v=127+int(std::lround(z*127./126));
            bool ok=true;
            for(int i:{-3,0,3}) for(int j:{-3,0,3}) if(!map.open(u+i,v+j)) ok=false;
            for(auto& p:markers) {
                int px=u-int(p.x),pz=v-int(p.z);
                if(px*px+pz*pz<16*16) ok=false;
            }
            for(auto& p:placed) {
                int px=x-p.first,pz=z-p.second;
                if(px*px+pz*pz<21*21) ok=false;
            }
            if(ok) { distance=dx*dx+dz*dz;best={x,z}; }
        }
        check(distance!=INT32_MAX,"cannot deploy mock brood");
        placed.push_back(best);
        world.run("Test25_Place",++id,best.first+127+255*(best.second+127));
    }
}

void render25(const Board25& board,const Terrain20& grid,const std::filesystem::path& fixtures,
              const Svg25& screen,Target25 aim) {
    Relief25 relief(grid);
    check(!relief.slopes().empty(),"no contours");
    std::vector<unsigned char> blocked(255*255);
    for(auto r:relief.walls()) {
        check(r.w>0 && r.h>0 && r.x>=38 && r.y>=78 && r.x+r.w<=548 && r.y+r.h<=588 &&
              !((r.x|r.y|r.w|r.h)&1),"render outside map");
        for(int i=r.x;i<r.x+r.w;i+=2) for(int j=r.y;j<r.y+r.h;j+=2) {
            auto index=(i-38)/2+255*(254-(j-78)/2);
            check(!blocked.at(index),"duplicate terrain strip");
            blocked[index]=1;
        }
    }
    for(int z=0;z<255;++z) for(int x=0;x<255;++x)
        check(bool(blocked[x+z*255])!=grid.open(x,z),"cursor/terrain mismatch");
    auto f=board.view();
    check(f.tyrant.hp==4275 && f.tyrant.maximum==5000 && f.mine==Ids25{1,3,5,7} &&
          f.chosen==Ids25{1,5} && f.points.size()==17 && f.squads.size()==7,"render fixture");
    for(auto& unit:f.squads) {
        Viewport25 vp(1920,1080);
        auto id=board.squad(vp,vp.cell(unit.x,unit.z));
        check(grid.open(unit.x,unit.z) && (unit.id%2?id==unit.id:!id),"bad marker hit");
    }
    Svg25 preview;
    check(paint25(board,preview,&relief,aim) && preview.out==screen.out &&
          preview.out.find("4275 / 5000")!=Str::npos &&
          preview.out.find("Генокрады")!=Str::npos && preview.out.find("Ликтор")!=Str::npos &&
          preview.out.find("Воины")==Str::npos && preview.out.find("У ведущего")!=Str::npos,
          "incorrect tactical list");
    auto save=[&](const Str& suffix,const Svg25& svg) {
        std::ofstream file(fixtures/("board"+std::to_string(f.province)+suffix+".svg"),std::ios::binary);
        file<<svg.image();
        file.close();
        check(bool(file),"cannot write diagram");
    };
    save("",screen);
    Board25 alternate;
    auto many=f;
    many.mine={1,2,3,4,5,6,7}; many.pending={5};
    many.squads.at(0)={4096,12,10,10,99999999,100000000};
    many.mine.erase(1);many.mine.insert(4096);
    many.chosen={4096,5};
    std::rotate(many.squads.begin(),many.squads.begin()+1,many.squads.end());
    alternate.display(many);
    Svg25 full;
    check(paint25(alternate,full,&relief) && full.out.find("ОТПРАВЛЕНО")!=Str::npos &&
          alternate.page(alternate.token(),true),"missing pending label");
    Svg25 last;
    check(paint25(alternate,last,&relief) && last.out.find("99999999 / 100000000")!=Str::npos &&
          last.out.find("Бесчисленные гаунты")!=Str::npos &&
          last.out.find(">4096</text>")!=Str::npos && last.out.find(">·</text>")==Str::npos,"missing last page");
    if(f.province==34) {save("-full",full);save("-last",last);}
    ++f.token; f.mine.clear(); f.squads.clear(); f.chosen.clear(); f.tyrant={};
    alternate.display(f);
    Svg25 empty;
    check(paint25(alternate,empty,&relief) && empty.out.find("Пока нет своих отрядов")!=Str::npos &&
          empty.out.find("Нет данных о здоровье")!=Str::npos,"empty battlefield");
    if(f.province==34) save("-empty",empty);
    Svg25 invalid;
    auto clean=invalid.out;
    ++f.province; ++f.token;
    alternate.display(f);
    check(!paint25(alternate,invalid,&relief) && !alternate.display({}) &&
          !paint25(alternate,invalid) && clean==invalid.out,"leaked previous board");
}
