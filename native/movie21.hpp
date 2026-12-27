#pragma once
#include "front21.hpp"

// Narrow adapter. The game must provide typed SetVariable calls on its movie
// thread. Names are compile-time constants. Persona text is plain UTF-8 data.
namespace vc::party21 {
struct Binding {
    std::function<bool(const Str&,bool)> flag;
    std::function<bool(const Str&,const Str&)> text;
};
class Movie {
    struct Overlay { Page page; const char* clip; bool title,details; };
    static constexpr Overlay entries[]={
        {Page::Mode,"K5Mode",false,false},
        {Page::Roster,"K5Roster",true,true},
        {Page::Empty,"K5Empty",false,false},
        {Page::Waiting,"K5Waiting",true,true},
        {Page::Joining,"K5Joining",true,true},
        {Page::Lost,"K5Lost",true,true},
        {Page::Notice,"K5Notice",true,true},
        {Page::Linked,"K5Linked",true,false}
    };
    Surface surface;
    Binding api;
    bool bound=false;
    Page visible=Page::Closed;
    Str title,subtitle;
    bool has(Page page) const {
        if(page==Page::Mode || page==Page::Joining) return surface==Surface::Main;
        if(page==Page::Roster || page==Page::Empty || page==Page::Waiting) return surface==Surface::Map;
        return true;
    }
    static Str path(const Overlay& o) { return Str("_root.")+o.clip; }
    bool clear() {
        bool ok=api.flag && api.text;
        if(api.flag) {
            if(surface==Surface::Main) ok=api.flag("_root.K5Ready",false) && ok;
            for(auto& o:entries)
                if(has(o.page)) ok=api.flag(path(o)+"._visible",false) && ok;
        }
        // Avoid keeping a friend's name in a hidden clip between sessions.
        if(api.text) {
            for(auto& o:entries) if(has(o.page) && o.title) {
                ok=api.text(path(o)+".Title.text","") && ok;
                if(o.details) ok=api.text(path(o)+".Detail.text","") && ok;
            }
        }
        bound=false;
        visible=Page::Closed;
        title.clear(); subtitle.clear();
        return ok;
    }
    bool fail() { clear(); return false; }
public:
    Movie(Surface s,Binding renderer):surface(s),api(std::move(renderer)) {}
    Movie(const Movie&)=delete;
    Movie& operator=(const Movie&)=delete;
    // Call once after the first frame and on every replacement of the movie.
    bool bind(const Presentation& view) {
        if(!clear() || !view.enabled || !has(view.page)) return false;
        bound=true;
        if(!paint(view)) return false;
        if(surface==Surface::Main && !api.flag("_root.K5Ready",true)) return fail();
        return true;
    }
    bool detach() { return clear(); }
    bool ready() const { return bound; }
    // A false result means UI/transport must be unwound by the host. A
    // missing field is a binding failure, not a reason to run a blind action.
    bool paint(const Presentation& view) {
        if(!bound) return false;
        if(!view.enabled || !has(view.page)) return fail();
        const Page next=view.page==Page::Loading?Page::Closed:view.page;
        Str headline=next==Page::Linked?Str("Связь установлена"):view.title;
        if(next==visible && title==headline && view.subtitle==subtitle) return true;
        bool found=next==Page::Closed;
        for(auto& o:entries) if(visible!=next && o.page==visible) {
            if(!api.flag(path(o)+"._visible",false)) return fail();
            if(o.title && !api.text(path(o)+".Title.text","")) return fail();
            if(o.details && !api.text(path(o)+".Detail.text","")) return fail();
        }
        for(auto& o:entries) if(o.page==next) {
            found=true;
            if(o.title && !api.text(path(o)+".Title.text",headline)) return fail();
            if(o.details && !api.text(path(o)+".Detail.text",view.subtitle)) return fail();
            if(next!=visible && !api.flag(path(o)+"._visible",true)) return fail();
        }
        if(!found) return fail();
        visible=next; title=std::move(headline); subtitle=view.subtitle;
        return true;
    }
};
} // namespace vc::party21
