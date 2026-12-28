#pragma once
#include "paint25.hpp"

namespace vc::session19 {
// Embedding boundary. The owner calls draw after Front::tick and forwards
// only the client area's own events. The returned local ID must accompany
// input, and is invalidated on resize, focus loss or a consumed button.
// No window creation, input hooks, game state mutation or Steam startup.
class Panel25 {
    Board25 board;
    Gesture25 gesture;
    std::optional<Viewport25> area;
    std::optional<Terrain20> grid;
    std::optional<Relief25> relief;
    uint64_t counter=0,painted=0;
    bool valid(uint64_t image) const {return image && painted==image && area && grid;}
    bool margin(Pixel25 pt) const {
        const auto cell=area->hit(pt);
        return cell && !grid->inside(cell->x,cell->z);
    }
    bool interactive(uint64_t image,Pixel25 pt) const {
        return valid(image) && !board.view().held && !margin(pt);
    }
    uint64_t refresh() {
        expect(counter<UINT64_MAX,"panel generation exhausted");
        return painted=++counter;
    }
public:
    void blur() {gesture.cancel();area.reset();painted=0;}
    void close() {
        blur();
        board.display({});
        relief.reset();grid.reset();
    }
    bool open(Bytes localStem,Bytes localData) {
        close();
        try {
            grid.emplace(localStem,localData);
            relief.emplace(*grid);
            return true;
        } catch(const std::invalid_argument&) {
            close();
            return false;
        }
    }
    // Zero means the caller must clear the surface. Clicking the previous
    // image cannot send an order. This applies to mismatched maps as well.
    template<class Endpoint,class G>
    uint64_t draw(Endpoint& ep,G& sink,const Viewport25& vp,
                  std::optional<Pixel25> pointer={},bool attack=false) {
        auto frame=ep.combat();
        if(!frame.token || !grid || grid->territory()!=frame.province) {
            blur();board.display({});
            return 0;
        }
        if(!area || !vp.same(*area) || board.view().battle!=frame.battle) blur();
        auto previous=board.token();
        auto drawn=board.display(std::move(frame));
        area=vp;
        auto aim=pointer && !gesture.held()?board.target(vp,*pointer,attack,&*grid):Target25{};
        if(!paint25(board,sink,&*relief,aim)) { blur();return 0; }
        return !painted || previous!=drawn?refresh():painted;
    }
    std::optional<Rect25> outline(uint64_t image,Pixel25 end) const {
        return interactive(image,end)?gesture.outline(board,*area,end):std::nullopt;
    }
    template<class Endpoint>
    bool down(Endpoint& ep,uint64_t image,Pixel25 pt,bool shift=false) {
        if(!interactive(image,pt)) { gesture.cancel(); return false; }
        bool accepted=gesture.down(board,ep,board.token(),*area,pt,shift);
        if(accepted && !gesture.held()) painted=0;
        return accepted;
    }
    template<class Endpoint>
    bool up(Endpoint& ep,uint64_t image,Pixel25 pt) {
        if(!interactive(image,pt)) { gesture.cancel(); return false; }
        auto used=gesture.up(board,ep,board.token(),*area,pt);
        if(used) painted=0;
        return used;
    }
    template<class Endpoint>
    Dispatch25 direct(Endpoint& ep,uint64_t image,Pixel25 pt,bool attack=false) {
        if(!interactive(image,pt)) { gesture.cancel(); return {}; }
        gesture.cancel();
        auto sent=board.direct(ep,board.token(),*area,pt,attack,&*grid);
        if(sent.sent || sent.failed) painted=0;
        return sent;
    }
};
} // namespace vc::session19
