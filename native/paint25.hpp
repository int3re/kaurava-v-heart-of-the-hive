#pragma once
#include "board25.hpp"

namespace vc::session19 {
// Renderer-independent commands in the same 1000 x 680 space as Board25.
// A client uses Viewport25::project for these primitives, clips the field to
// [38,548) x [78,588) and discards all commands when paint25 returns false.
// Labels are local strings or numbers. No names or markup come from a peer.
namespace ink25 {
constexpr uint32_t none=0x1000000, canvas=0x100e13, frame=0x251d25, field=0x241d24,
    grid=0x392c31, stone=0x5b4746, rule=0x514047, border=0x826550,
    dim=0x978c8d, muted=0xc6b6aa, white=0xfff1de, bone=0xf5c080, gold=0xffcd6f,
    red=0x9f2939, selected=0x491e29, coral=0xff7d74, cyan=0x77c8d7, hp=0x9ec8a5,
    amber=0xffac54;
enum Align { left, centre, right };
inline const char* place(uint32_t id) {
    return id<detail::fields26.size()?detail::fields26[id].title:"Боевой участок";
}
inline const char* brood(uint32_t kind) {
    constexpr const char* names[]={"Отряд","Термаганты","Гормоганты","Генокрады","Воины",
        "Пожиратели недр","Ликтор","Зоантропы","Карнифекс","Гаргульи","Страж улья",
        "Биоворы","Бесчисленные гаунты","Тригон","Рой пожирателей","Адский карнифекс",
        "Крикун-убийца","Старый Одноглаз"};
    return names[kind<=17?kind:0];
}
inline Str health(uint32_t now,uint32_t maximum) {
    return std::to_string(now)+" / "+std::to_string(maximum);
}
template<class G> void meter(G& g,Rect25 r,uint32_t now,uint32_t maximum) {
    g.rect(r,rule);
    if(now && maximum) {
        r.w=std::max(1,int(int64_t(r.w)*now/maximum));
        g.rect(r,now*4<maximum?coral:(now*2<maximum?gold:hp));
    }
}
// A flag or a numbered squad can hide a contact in close combat. Keep the
// actual centre for ordering and put the warning on either side of the stack.
inline int clearance35(const Frame25& f,const Contact35& c) {
    int space=0;
    auto reserve=[&](const auto& other,int radius) {
        int dx=2*std::abs(int(c.x)-int(other.x)),dy=2*std::abs(int(c.z)-int(other.z));
        if(dx*dx+dy*dy<=radius*radius) space=std::max(space,radius+dy);
    };
    for(const auto& p:f.points) reserve(p,p.kind==3?12:p.kind==2?8:6);
    // At most seven cells fit under the largest selection ring. Avoid a
    // selection-tree lookup for every distant squad on a crowded field.
    for(const auto& r:f.squads) {
        if(std::abs(int(c.x)-int(r.x))<=7 && std::abs(int(c.z)-int(r.z))<=7)
            reserve(r,f.chosen.count(r.id)?15:11);
    }
    return space;
}
// Two open chevrons for a mobile force, solid battlements for a building.
// The dark keyline keeps both silhouettes distinct on roads and contour lines.
template<class G> void contact(G& g,int x,int y,uint32_t kind,int space=0) {
    if(space) {
        for(int side:{-1,1}) {
            const int nearY=y+side*(space+2),farY=y+side*(space+6);
            if(kind==1) {
                for(int pass=0;pass<2;++pass) for(int dx:{-6,6})
                    g.line(x+dx,farY,x,nearY,pass?amber:canvas,pass?2:5);
            } else {
                g.rect({x-8,std::min(nearY,farY)-1,16,7},canvas);
                g.rect({x-6,nearY-1,12,2},amber);
                for(int dx:{-6,-1,4}) g.rect({x+dx,std::min(nearY,farY),2,4},amber);
            }
        }
        return;
    }
    if(kind==1) {
        for(int pass=0;pass<2;++pass) for(int row:{-5,0}) {
            for(int side:{-1,1})
                g.line(x+side*6,y+row,x,y+row+5,pass?amber:canvas,pass?3:6);
        }
    } else {
        g.rect({x-8,y-7,16,14},canvas);
        g.rect({x-6,y-2,12,7},amber);
        for(int dx:{-6,-1,4}) g.rect({x+dx,y-5,2,4},amber);
        g.rect({x-2,y+1,4,4},canvas);
    }
}
template<class G> void point(G& g,int x,int y,const Point23& p) {
    const auto color=p.locked?dim:p.owner==3?coral:p.owner==1?hp:p.owner==2?cyan:p.kind==3?gold:muted;
    if(p.kind==3) {
        g.ring(x,y,11,canvas,color,1);
        g.lozenge(x,y,7,color);
        g.lozenge(x,y,3,canvas);
    } else if(p.kind==2) {
        g.lozenge(x,y,8,color);
        g.lozenge(x,y,5,canvas);
        g.lozenge(x,y,2,color);
    } else {
        g.ring(x,y,5,canvas,color,2);
        if(p.owner) g.ring(x,y,2,color);
    }
    if(p.locked) g.line(x-6,y+6,x+6,y-6,coral,2);
}
template<class G> void button(G& g,Rect25 r,const Str& text,bool active,bool accent=false) {
    g.rect(r,active?(accent?0x732534:0x30252a):0x1e1b21,active?(accent?coral:border):rule,1);
    g.label(r.x+r.w/2,r.y+r.h/2+5,text,15,active?white:dim,centre,true);
}
inline Str hint(const Frame25& f,Target25 aim) {
    switch(aim.intent) {
    case Intent25::Move:return "Идти к указанному месту";
    case Intent25::AttackMove:
        switch(contactKind35(f,aim.cell)) {
        case 1:return "Идти с атакой к позиции врага";
        case 2:return "Идти с атакой к зданию";
        default:return "Идти с атакой";
        }
    case Intent25::Neutralize:return "Снять вражеский флаг";
    case Intent25::Occupied:return "Точка уже у союзников";
    case Intent25::Blocked:return "Цель недоступна";
    case Intent25::Busy:return "Ждём ответа ведущего";
    case Intent25::Unavailable:return "Нужен другой отряд";
    case Intent25::Capture:
        for(const auto& p:f.points) if(p.x==aim.cell.x && p.z==aim.cell.z) {
            if(p.kind==3) return "Захватить реликт";
            if(p.kind==2) return "Захватить ключевую позицию";
        }
        return "Захватить точку";
    default:return f.chosen.empty()?"Сначала выберите отряд":"Идти или захватить точку";
    }
}
} // namespace ink25

// Cache the 65,025 cell tests when the client loads a local map. A stale
// province is never drawn over the new battle. Cache holds no borrowed data.
class Relief25 {
    uint32_t site;
    std::vector<Rect25> areas;
    std::vector<std::pair<Pixel25,Pixel25>> lines;
    // Interpolate on the local grid. Tessellate each square around its own
    // average so saddle points always connect on the same side of the hill.
    void contours(const Terrain20& map) {
        const auto& h=map.elevation();
        const auto extent=std::minmax_element(h.begin(),h.end());
        int lo=*extent.first,hi=*extent.second;
        if(lo==hi) return;
        struct Vertex {double x,y,height;};
        auto vertex=[&](int i,int j) {
            const double scale=254./(16.*map.span());
            return Vertex{293.+(i-16)*scale*map.halfX(),333.-(j-16)*scale*map.halfZ(),
                          double(h[j*33+i])};
        };
        auto segment=[&](Vertex a,Vertex b,Vertex c,double cut) {
            Pixel25 cross[3];
            int hits=0;
            auto edge=[&](Vertex u,Vertex v) {
                if((u.height<cut)==(v.height<cut)) return;
                double t=(cut-u.height)/(v.height-u.height);
                cross[hits++]={int(std::lround(u.x+t*(v.x-u.x))),int(std::lround(u.y+t*(v.y-u.y)))};
            };
            edge(a,b);edge(b,c);edge(c,a);
            if(hits==2 && (cross[0].x!=cross[1].x || cross[0].y!=cross[1].y))
                lines.emplace_back(cross[0],cross[1]);
        };
        for(int j=0;j<32;++j) for(int i=0;i<32;++i) {
            auto a=vertex(i,j),b=vertex(i+1,j),c=vertex(i+1,j+1),d=vertex(i,j+1);
            Vertex mid{(a.x+c.x)/2,(a.y+c.y)/2,(a.height+b.height+c.height+d.height)/4};
            for(double f:{.15,.32,.54,.73,.89}) {
                double cut=lo+(hi-lo)*f;
                segment(a,b,mid,cut);segment(b,c,mid,cut);
                segment(c,d,mid,cut);segment(d,a,mid,cut);
            }
        }
    }
public:
    explicit Relief25(const Terrain20& map):site(map.territory()) {
        contours(map);
        for(int z=254;z>=0;--z) {
            for(int x=0;x<255;) {
                if(map.open(x,z)) { ++x; continue; }
                int first=x++;
                while(x<255 && !map.open(x,z)) ++x;
                Rect25 run{38+2*first,78+2*(254-z),2*(x-first),2};
                bool merged=false;
                for(auto it=areas.rbegin();it!=areas.rend();++it) {
                    if(it->y+it->h==run.y && it->x==run.x && it->w==run.w) {
                        it->h+=2;
                        merged=true;
                        break;
                    }
                }
                if(!merged) areas.push_back(run);
            }
        }
    }
    uint32_t province() const {return site;}
    const auto& slopes() const {return lines;}
    const std::vector<Rect25>& walls() const {return areas;}
};

template<class G>
bool paint25(const Board25& board,G& g,const Relief25* relief=nullptr,Target25 aim={}) {
    using namespace ink25;
    const auto& f=board.view();
    if(!board.token() || f.province>=detail::fields26.size() ||
       (relief && relief->province()!=f.province)) return false;
    const auto& shape=detail::fields26[f.province];
    g.rect({0,0,1000,680},canvas);
    g.rect({0,0,1000,4},red);
    g.rect({0,4,1000,1},border);
    g.label(38,25,"КАУРАВА V     /     ФЛОТ-УЛЕЙ «МОЛОХ»",12,bone,left,true);
    g.label(37,61,place(f.province),f.province>=31?28:25,white,left,true);
    auto scale=std::to_string(2*shape.halfX)+" × "+std::to_string(2*shape.halfZ)+" м";
    g.label(548,59,relief?(f.province>=31?Str("ТАКТИЧЕСКАЯ КАРТА"):scale):Str("СХЕМА БЕЗ РЕЛЬЕФА"),
            12,muted,right,true);
    g.rect({36,76,514,514},canvas,border,1);
    g.beginField();
    g.rect({38,78,510,510},field);
    if(relief) {
        for(auto& line:relief->slopes())
            g.line(line.first.x,line.first.y,line.second.x,line.second.y,0x443336,1);
        for(auto r:relief->walls()) {
            g.rect(r,stone);
            g.line(r.x,r.y+1,r.x+r.w-1,r.y+1,0x795b54,1);
            g.line(r.x,r.y+r.h-1,r.x+r.w-1,r.y+r.h-1,0x443335,1);
        }
    }
    for(int i=1;i<12;++i) {
        int d=(510*i)/12;
        auto gr=i==6?rule:grid;
        g.line(38+d,78,38+d,588,gr,1);
        g.line(38,78+d,548,78+d,gr,1);
    }
    // Mask the unused part of the 255x255 canvas after contours and grid.
    // The test for inside() and these edges use the same integer intervals.
    if(shape.halfX!=shape.halfZ) {
        const auto radius=std::max(shape.halfX,shape.halfZ)-2;
        const int edge=2*(127-int((std::min(shape.halfX,shape.halfZ)-2)*127/radius));
        if(shape.halfX>shape.halfZ) {
            g.rect({38,78,510,edge},canvas);g.rect({38,588-edge,510,edge},canvas);
            g.line(38,77+edge,548,77+edge,border,1);
            g.line(38,588-edge,548,588-edge,border,1);
        } else {
            g.rect({38,78,edge,510},canvas);g.rect({548-edge,78,edge,510},canvas);
            g.line(37+edge,78,37+edge,588,border,1);
            g.line(548-edge,78,548-edge,588,border,1);
        }
    }
    auto cell=[](const auto& unit) {return Viewport25::logical(unit.x,unit.z);};
    // Plot only this observation. No tracks survive fog, scene locks or a
    // reconnect. Capture markers, cursor and allied squads remain on top.
    for(const auto& item:f.contacts) {
        auto at=cell(item);
        contact(g,at.x,at.y,item.kind,clearance35(f,item));
    }
    for(const auto& p:f.points) {
        auto at=cell(p);
        point(g,at.x,at.y,p);
    }
    const auto hintColor=aim.intent==Intent25::None?white:aim.action()?gold:coral;
    if(aim.intent!=Intent25::None && aim.intent!=Intent25::Busy) {
        auto focus=cell(aim.cell);
        for(int i:{-1,1}) for(int j:{-1,1}) {
            int x=focus.x+i*16,y=focus.y+j*16;
            g.line(x,y,x-7*i,y,hintColor,2); g.line(x,y,x,y-7*j,hintColor,2);
        }
    }
    // Draw selection last, including the squad ID used on the matching row.
    for(int layer=0;layer<=2;++layer) for(const auto& unit:f.squads) {
        auto at=cell(unit);
        bool mine=f.mine.count(unit.id)!=0,chosen=f.chosen.count(unit.id)!=0;
        if(layer!=(chosen?2:mine?1:0)) continue;
        if(chosen) g.ring(at.x,at.y,14,canvas,bone,2);
        if(unit.id>=1000) g.rect({at.x-11,at.y-8,22,16},mine?red:0x164254,
                                mine?(chosen?white:coral):cyan,1);
        else if(mine) g.ring(at.x,at.y,10,red,chosen?white:coral,1);
        else g.rect({at.x-8,at.y-8,16,16},0x164254,cyan,2);
        auto number=std::to_string(unit.id);
        int size=number.size()==1?12:number.size()==2?11:8;
        g.label(at.x,at.y+size/3,number,size,white,centre,true);
    }
    if(f.held) {
        g.rect({177,305,232,56},canvas,border,1);
        for(int x:{201,211}) g.rect({x,324,5,18},bone);
        g.label(311,339,"Приказы на паузе",16,white,centre,true);
    }
    g.endField();
    for(int i:{-1,1}) for(int j:{-1,1}) {
        int x=293+i*257,y=333+j*257;
        g.line(x,y,x-13*i,y,bone,2); g.line(x,y,x,y-13*j,bone,2);
    }
    const int key=f.contacts.empty()?612:602;
    point(g,45,key,{0,0,1,0,0}); g.label(58,key+5,"Точка",13,muted);
    point(g,123,key,{0,0,2,0,0}); g.label(138,key+5,"Цель",13,muted);
    point(g,206,key,{0,0,3,0,0}); g.label(225,key+5,"Реликт",13,muted);
    g.ring(308,key,7,red,coral,1); g.label(323,key+5,"Мой отряд",13,white);
    g.rect({432,key-7,14,14},0x164254,cyan,1); g.label(456,key+5,"У ведущего",13,white);
    if(!f.contacts.empty()) {
        g.label(38,628,"ПРОТИВНИК",11,bone,left,true);
        contact(g,123,623,1); g.label(138,628,"Отряд",13,white);
        contact(g,206,623,2); g.label(225,628,"Строение",13,white);
        g.label(548,628,"Видимых позиций  "+std::to_string(f.contacts.size()),13,muted,right);
    }
    g.line(564,25,564,618,rule,1);
    g.rect({580,22,380,78},frame,rule,1);
    g.label(598,44,"ТИРАН УЛЬЯ",13,bone,left,true);
    g.label(941,44,"У ведущего",13,muted,right);
    if(f.tyrant.visible()) {
        auto life=health(f.tyrant.hp,f.tyrant.maximum);
        g.label(598,70,life,19,white,left,true);
        meter(g,{598,81,343,5},f.tyrant.hp,f.tyrant.maximum);
    } else g.label(598,75,f.held?"Статус скрыт на время сцены":"Нет данных о здоровье",15,dim);
    const auto count=f.mine.size();
    const auto end=std::min(count,board.offset()+Board25::pageSize);
    Str range=f.held?"—":std::to_string(count);
    if(count>Board25::pageSize) {
        range=std::to_string(board.offset()+1);
        if(end>board.offset()+1) range+="–"+std::to_string(end);
        range+=" из "+std::to_string(count);
    }
    g.label(580,141,"Мои отряды",18,white,left,true);
    g.label(845,140,range,14,muted,right);
    button(g,Board25::prev,"‹",board.offset()>0);
    button(g,Board25::next,"›",end<count);
    const auto rows=board.roster();
    if(rows.empty()) {
        g.rect({580,161,380,319},frame,rule,1);
        g.label(770,316,f.held?"Сюжетная сцена":"Пока нет своих отрядов",17,white,centre,true);
        g.label(770,346,f.held?"После сцены снова выберите отряды.":"Здесь появится первый доступный выводок.",14,muted,centre);
    }
    int row=0;
    for(const auto& unit:rows) {
        const auto r=Board25::line(row++);
        const bool chosen=f.chosen.count(unit.id)!=0;
        const bool pending=f.pending.count(unit.id)!=0;
        auto y=r.y;
        g.rect(r,chosen?selected:frame,chosen?0xb46a56:rule,1);
        if(chosen) g.rect({r.x,y,4,r.h},bone);
        g.label(610,y+30,std::to_string(unit.id),16,chosen?white:muted,centre,true);
        g.line(635,y+10,635,y+40,chosen?border:rule,1);
        auto life=health(unit.hp,unit.maximum);
        bool large=life.size()>=16;
        g.label(647,y+21,brood(unit.kind),large?13:15,white,left,true);
        g.label(946,y+21,life,large?11:13,muted,right);
        if(pending) g.label(946,y+39,"ОТПРАВЛЕНО",11,gold,right,true);
        meter(g,{647,y+33,pending?185:299,4},unit.hp,unit.maximum);
    }
    if(!f.held) g.label(580,499,"Выбрано отрядов  "+std::to_string(f.chosen.size()),14,bone,left,true);
    auto ready=f.chosen.size();
    for(auto id:f.chosen) if(f.pending.count(id)) --ready;
    if(!f.pending.empty()) g.label(960,499,"Ждут ответа  "+std::to_string(f.pending.size()),13,gold,right);
    button(g,Board25::all,"Выбрать всех",count>0);
    button(g,Board25::stop,"Остановить",ready>0,true);
    if(f.held) {
        g.line(37,636,961,636,rule,1);
        g.label(580,581,"Управление вернётся после сцены.",15,bone,left,true);
        g.label(580,606,"Приказы до начала сцены не повторятся.",14,muted);
        g.label(38,661,"Связь с ведущим сохраняется.",14,muted);
        return true;
    }
    g.label(580,579,"ПКМ",13,bone,left,true);
    g.label(653,579,hint(f,aim),14,hintColor,left,aim.intent!=Intent25::None);
    g.label(580,606,"A + ПКМ",13,bone,left,true);
    g.label(653,606,"Атаковать по пути",14,white);
    g.line(37,636,961,636,rule,1);
    g.label(38,661,"ЛКМ",13,bone,left,true);
    g.label(87,661,"Выбрать отряд или выделить рамкой",14,muted);
    g.label(482,661,"Shift + ЛКМ",13,bone,left,true);
    g.label(581,661,"Добавить отряд или снять выделение",14,muted);
    return true;
}
} // namespace vc::session19
