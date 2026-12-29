#pragma once
#include "controls25.hpp"
#include "terrain20.hpp"
#include <cmath>

namespace vc::session19 {
// A rendered map and its input handlers use the same transform. Coordinates are
// the game's client pixels, with (0,0) at top left. +z points up on the chart.
struct Pixel25 { int x,y; };
struct Cell25 { uint32_t x,z; };
struct Rect25 {
    int x,y,w,h;
    bool contains(Pixel25 p) const { return p.x>=x && p.x<x+w && p.y>=y && p.y<y+h; }
};
class Viewport25 {
    double scale;
    int x0,y0;
public:
    Viewport25(int width,int height) {
        expect(width>=640 && width<=16384 && height>=480 && height<=16384,"unsupported viewport");
        scale=std::min(width/1000.,height/680.);
        x0=int((width-1000*scale)/2);
        y0=int((height-680*scale)/2);
    }
    bool same(const Viewport25& rhs) const {
        return x0==rhs.x0 && y0==rhs.y0 && scale==rhs.scale;
    }
    Pixel25 project(double x,double y) const {
        return {x0+int(std::lround(scale*x)),y0+int(std::lround(scale*y))};
    }
    Rect25 rect(int x,int y,int w,int h) const {
        auto a=project(x,y),b=project(x+w,y+h);
        return {a.x,a.y,b.x-a.x,b.y-a.y};
    }
    int length(int n) const {return int(std::lround(scale*n));}
    static Pixel25 logical(uint32_t x,uint32_t z) {
        expect(x<255 && z<255,"outside field");
        return {39+2*int(x),79+2*(254-int(z))};
    }
    Pixel25 cell(uint32_t x,uint32_t z) const {
        auto p=logical(x,z);
        return project(p.x,p.y);
    }
    std::optional<Cell25> hit(Pixel25 pixel) const {
        // At fractional scales an outer edge and the last cell centre may
        // round to the same pixel. Check the continuous bounds before casting.
        const auto x=(double(pixel.x)-x0)/scale-38;
        const auto y=(double(pixel.y)-y0)/scale-78;
        if(x<0 || y<0 || x>=510 || y>=510) return {};
        return Cell25{uint32_t(x/2),254-uint32_t(y/2)};
    }
};

enum class Intent25 { None,Move,AttackMove,Capture,Neutralize,Blocked,Occupied,Unavailable,Busy };
struct Target25 {
    Intent25 intent=Intent25::None;
    Cell25 cell{};
    std::optional<Action> action() const {
        switch(intent) {
        case Intent25::Move:return Action::Move;
        case Intent25::AttackMove:return Action::AttackMove;
        case Intent25::Capture:return Action::Capture;
        case Intent25::Neutralize:return Action::Neutralize;
        default:return {};
        }
    }
};

// Enemy observations carry no world handles. A large glyph may span several
// cells, but it never attracts a click aimed at the neighbouring terrain.
inline uint32_t contactKind35(const Frame25& frame,Cell25 cell) {
    if(!frame.token || frame.held || cell.x>=255 || cell.z>=255) return 0;
    const auto index=cell.x+255*cell.z;
    const auto& contacts=frame.contacts;
    auto it=std::lower_bound(contacts.begin(),contacts.end(),index,
        [](const Contact35& c,uint32_t key){return c.cell()<key;});
    return it!=contacts.end() && it->cell()==index?it->kind:0;
}

// The UI never initiates a session or updates a capture marker on its own.
// Give each local guest surface its own Board25 and discard it on teardown.
class Board25 {
    Frame25 frame;
    size_t first=0;
    uint64_t paint=0;
    void change() {
        expect(paint<UINT64_MAX,"board generation exhausted");
        ++paint;
    }
    static int64_t squared(Pixel25 a,Pixel25 b) {
        auto x=int64_t(a.x)-b.x,y=int64_t(a.y)-b.y;
        return x*x+y*y;
    }
    static bool validContacts(const Frame25& f) {
        if(f.contacts.empty()) return true;
        if(!f.token || f.held || f.contacts.size()>MaxContacts35 ||
           f.province>=detail::fields26.size()) return false;
        const auto& shape=detail::fields26[f.province];
        const auto span=std::max(shape.halfX,shape.halfZ)-2;
        auto inside=[&](uint32_t at,uint32_t half) {
            return (at>127?at-127:127-at)*span<=(half-2)*127;
        };
        const Contact35* previous=nullptr;
        try {
            for(const auto& item:f.contacts) {
                validateContact35(item,previous);
                if(!inside(item.x,shape.halfX) || !inside(item.z,shape.halfZ)) return false;
                previous=&item;
            }
        } catch(const std::invalid_argument&) { return false; }
        return true;
    }
public:
    static constexpr int pageSize=6;
    static constexpr Rect25 line(int i) {return {580,161+i*54,380,49};}
    static constexpr Rect25 prev{858,118,46,34},next{914,118,46,34};
    static constexpr Rect25 all{580,507,183,43},stop{777,507,183,43};
    uint64_t display(Frame25 now) {
        // A malformed list must not leave the previous enemy positions on
        // screen. The regular allied roster and capture commands stay usable.
        if(!validContacts(now)) now.contacts.clear();
        if(!now.token || now.battle!=frame.battle) first=0;
        if(first>=now.mine.size()) first=now.mine.empty()?0:((now.mine.size()-1)/pageSize)*pageSize;
        if(now.token!=frame.token || now.battle!=frame.battle || now.province!=frame.province ||
           now.held!=frame.held ||
           !std::equal(now.contacts.begin(),now.contacts.end(),frame.contacts.begin(),frame.contacts.end(),
                 [](const Contact35& a,const Contact35& b){return a.cell()==b.cell() && a.kind==b.kind;}))
            change();
        frame=std::move(now);
        return frame.token?paint:0;
    }
    uint64_t token() const { return frame.token?paint:0; }
    const Frame25& view() const {return frame;}
    size_t offset() const {return first;}
    std::vector<Reading> roster() const {
        std::vector<Reading> out;
        size_t count=0;
        for(const auto& r:frame.squads) if(frame.mine.count(r.id)) {
            if(count++>=first) out.push_back(r);
            if(out.size()==pageSize) break;
        }
        return out;
    }
    bool page(uint64_t drawn,bool forward) {
        if(!drawn || drawn!=token()) return false;
        if(forward && first+pageSize<frame.mine.size()) first+=pageSize;
        else if(!forward && first) first-=pageSize;
        else return false;
        change();
        return true;
    }
    std::optional<uint32_t> squad(const Viewport25& vp,Pixel25 pt) const {
        auto rows=roster();
        for(size_t i=0;i<rows.size();++i) {
            const auto r=line(int(i));
            if(vp.rect(r.x,r.y,r.w,r.h).contains(pt)) return rows[i].id;
        }
        if(!vp.hit(pt)) return {};
        int64_t limit=vp.length(11); limit*=limit;
        std::optional<uint32_t> found;
        for(const auto& unit:frame.squads) {
            auto d=squared(vp.cell(unit.x,unit.z),pt);
            if(d>limit) continue;
            // Do not click through a host unit or guess at a stack.
            if(d==limit && found) found=0;
            else found=frame.mine.count(unit.id)?unit.id:0;
            limit=d;
        }
        return found && *found ? found : std::nullopt;
    }
    Target25 target(const Viewport25& vp,Pixel25 pt,bool attack=false,const Terrain20* grid=nullptr) const {
        const auto dest=vp.hit(pt);
        if(!dest || !frame.token || frame.held || frame.chosen.empty() ||
           (grid && (grid->territory()!=frame.province || !grid->inside(dest->x,dest->z)))) return {};
        const bool busy=std::all_of(frame.chosen.begin(),frame.chosen.end(),
                                   [&](auto id){return frame.pending.count(id)!=0;});
        // An explicit attack-move can be aimed at terrain next to a point.
        if(!attack) {
            int64_t distance=vp.length(12);distance*=distance;
            const Point23* best=nullptr;
            bool ambiguous=false;
            for(const auto& p:frame.points) {
                auto d=squared(pt,vp.cell(p.x,p.z));
                if(d>distance) continue;
                ambiguous=best && d==distance;
                best=&p;
                distance=d;
            }
            if(best) {
                Cell25 exact{best->x,best->z};
                if(ambiguous || best->locked) return {Intent25::Blocked,exact};
                if(!best->available()) return {Intent25::Occupied,exact};
                if(busy) return {Intent25::Busy,exact};
                bool neutralize=false;
                for(const auto& r:frame.squads) if(frame.chosen.count(r.id) && !frame.pending.count(r.id)) {
                    if(captureKind23(r.kind)) return {Intent25::Capture,exact};
                    if(best->owner==3 && neutralizeKind23(r.kind)) neutralize=true;
                }
                return {neutralize?Intent25::Neutralize:Intent25::Unavailable,exact};
            }
        }
        if(grid && !grid->open(dest->x,dest->z)) return {Intent25::Blocked,*dest};
        if(busy) return {Intent25::Busy,*dest};
        // Same order as explicit A + right click. The snapshot affects the
        // verb only. No snap to a moving unit, retargeting or target ID.
        return {(attack || contactKind35(frame,*dest))?Intent25::AttackMove:Intent25::Move,*dest};
    }
    template<class Endpoint>
    bool select(Endpoint& ep,uint64_t drawn,const Viewport25& vp,Pixel25 pt,bool extend=false) {
        if(!drawn || drawn!=token()) return false;
        auto id=squad(vp,pt);
        return id && ep.pick(frame.token,*id,extend);
    }
    // Primary button. The caller repaints after each input. A consumed page
    // change invalidates both previously painted row positions immediately.
    template<class Endpoint>
    bool press(Endpoint& ep,uint64_t drawn,const Viewport25& vp,Pixel25 pt,bool extend=false) {
        if(!drawn || drawn!=token()) return false;
        auto hit=[&](Rect25 r){return vp.rect(r.x,r.y,r.w,r.h).contains(pt);};
        if(hit(prev)) return page(drawn,false);
        if(hit(next)) return page(drawn,true);
        if(hit(all)) return !frame.mine.empty() && ep.box(frame.token,0,0,254,254,extend);
        if(hit(stop)) return ep.orders(frame.token,0,0,Action::Stop).sent!=0;
        return select(ep,drawn,vp,pt,extend);
    }
    template<class Endpoint>
    bool drag(Endpoint& ep,uint64_t drawn,const Viewport25& vp,Pixel25 a,Pixel25 b,bool extend=false) {
        if(!drawn || drawn!=token()) return false;
        auto start=vp.hit(a),end=vp.hit(b);
        return start && end && ep.box(frame.token,start->x,start->z,end->x,end->z,extend);
    }
    template<class Endpoint>
    Dispatch25 direct(Endpoint& ep,uint64_t drawn,const Viewport25& vp,Pixel25 at,bool attack=false,
                      const Terrain20* grid=nullptr) {
        if(!drawn || drawn!=token()) return {};
        auto dest=target(vp,at,attack,grid);
        auto action=dest.action();
        if(!action) return {};
        return ep.orders(frame.token,dest.cell.x,dest.cell.z,*action);
    }
};

// Input is supplied by the embedding client. No OS polling, global mouse
// capture or synthetic input. A held drag may span several host observations.
// The final rectangle is resolved against the last *drawn* positions only.
class Gesture25 {
    struct Anchor {
        Viewport25 viewport;
        Pixel25 pixel;
        uint64_t battle;
        std::optional<uint32_t> squad;
        bool extend;
    };
    std::optional<Anchor> anchor;
    bool sameField(const Board25& board,const Viewport25& vp) const {
        return anchor && board.token() && anchor->battle==board.view().battle &&
               anchor->viewport.same(vp);
    }
    bool moved(const Viewport25& vp,Pixel25 end) const {
        auto a=anchor->pixel;
        auto jitter=vp.length(4);
        return std::abs(int64_t(a.x)-end.x)>jitter || std::abs(int64_t(a.y)-end.y)>jitter;
    }
public:
    void cancel() {anchor.reset();}
    bool held() const {return anchor.has_value();}
    // Buttons and list items activate on down. Only the map allows dragging.
    template<class Endpoint>
    bool down(Board25& board,Endpoint& ep,uint64_t drawn,const Viewport25& vp,
              Pixel25 at,bool extend=false) {
        cancel();
        if(!drawn || drawn!=board.token()) return false;
        if(!vp.hit(at)) return board.press(ep,drawn,vp,at,extend);
        anchor.emplace(Anchor{vp,at,board.view().battle,board.squad(vp,at),extend});
        return true;
    }
    std::optional<Rect25> outline(const Board25& board,const Viewport25& vp,Pixel25 end) const {
        if(!sameField(board,vp) || !vp.hit(end) || !moved(vp,end)) return {};
        auto a=anchor->pixel;
        return Rect25{std::min(a.x,end.x),std::min(a.y,end.y),
                      std::abs(a.x-end.x)+1,std::abs(a.y-end.y)+1};
    }
    template<class Endpoint>
    bool up(Board25& board,Endpoint& ep,uint64_t drawn,const Viewport25& vp,Pixel25 end) {
        if(!sameField(board,vp) || drawn!=board.token() || !vp.hit(end)) {
            cancel();
            return false;
        }
        auto start=*anchor;
        const bool dragged=moved(vp,end);
        cancel();
        if(dragged) return board.drag(ep,drawn,vp,start.pixel,end,start.extend);
        // Never redirect a click to a different unit that walked under it.
        if(!start.squad || board.squad(vp,end)!=start.squad) return false;
        return board.select(ep,drawn,vp,end,start.extend);
    }
};
} // namespace vc::session19
