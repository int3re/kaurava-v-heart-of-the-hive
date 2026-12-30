#pragma once
#include "campaign27.hpp"
#include "departure28.hpp"
#include "movie21.hpp"
#include <atomic>

// An explicit bridge for a game-owned campaign movie. The game supplies typed
// movie setters and a replaceable subscriber, all on the campaign thread.
// No global event hook, window, networking runtime, file lookup or worker.
namespace vc::party21 {
enum class Route28 { Pass, Handled, Rejected };
using Input28=std::function<Route28(Bytes,Bytes,uint64_t)>;
using ReadMap38=std::function<std::pair<Bytes,Bytes>()>;
struct Screen28 {
    Binding fields;
    // Replace the previous listener. An empty function removes this listener.
    // Copy it when queuing a command, not when eventually processing the queue.
    std::function<bool(Input28)> listen;
};

// A movie replacement, another choice of friend, a checkpoint read and a
// Steam connection have separate lifetimes. None of these tags is put on the
// wire or kept in a saved game. Only local event producers ever handle them.
template<class Domain>
struct Tag28 {
    uint64_t value=0;
    bool operator==(Tag28 t) const { return t.value==value; }
};
using Movie28=Tag28<struct MovieDomain28>;
using Frame28=Tag28<struct FrameDomain28>;
using Load28=Tag28<struct LoadDomain28>;
using Network28=Tag28<struct NetworkDomain28>;

namespace detail28 {
inline uint64_t next() {
    // Includes newly constructed controllers at reused memory addresses.
    static std::atomic<uint64_t> serial{0};
    return ++serial;
}
inline bool same(const Presentation& a,const Presentation& b) {
    return a.page==b.page && a.title==b.title && a.subtitle==b.subtitle && a.enabled==b.enabled;
}
inline bool online(Page p) {
    return p==Page::Waiting || p==Page::Joining || p==Page::Linked;
}
} // namespace detail28

template<class Messages=ISteamNetworkingMessages,class Friends=ISteamFriends,class Message=SteamNetworkingMessage_t>
class Menu28 {
    using Transport=Departure28<Messages,Message>;
    using Run=Campaign27<Transport,Friends,Message>;
    enum class Call { Idle, Dispatch, Stock, Busy };
    struct Scope {
        Call& flag;
        Call old;
        Scope(Call& target,Call next):flag(target),old(target) { flag=next; }
        ~Scope() { flag=old; }
    };
    struct Receiver { Menu28* target; };
    std::shared_ptr<Receiver> receiver=std::make_shared<Receiver>(Receiver{this});
    const vc::Campaign route;
    Call call=Call::Idle;
    Transport transport;
    Run run;
    std::unique_ptr<Movie> screen;
    Screen28 driver;
    ReadMap38 liveMap;
    // Outlives the movie. A replacement must not silently downgrade an
    // invitation to the original load-only contract while a list is open.
    bool needsReader=false;
    Surface surface=Surface::Main;
    std::optional<Movie28> movie;
    std::optional<Frame28> shown;
    std::optional<Load28> pending,journey;
    std::optional<Network28> channel;
    std::set<Str> joined;
    Presentation painted;
    uint64_t clock=0;
    bool host=false,asking=false,allowExit=false,paintedAsk=false,cleanup=false;
    enum class Departed { Nobody, Host, Guest } departed=Departed::Nobody;

    Presentation view() const {
        if(departed==Departed::Guest)
            return {Page::Notice,"Напарник вышел","Продолжайте поход в одиночку.",true};
        if(departed==Departed::Host)
            return {Page::Notice,"Ведущий вышел","Карта похода осталась у ведущего.",true};
        return run.menu();
    }

    Services wrap(Services hooks) {
        hooks.movie=hooks.movie && route==vc::Campaign::KauravaV;
        if(hooks.stock) {
            hooks.stock=[this,stock=std::move(hooks.stock)](Bytes launcher) {
                if(call!=Call::Dispatch) return false;
                // The stock handler may now report the new movie and map
                // synchronously, in either order. Never accept nested clicks.
                Scope block(call,Call::Stock);
                try { return stock(launcher); }
                catch(const std::runtime_error&) { return false; }
            };
        }
        return hooks;
    }
    bool canLoad() const { return !cleanup && (call==Call::Idle || call==Call::Stock); }
    bool canLeave(const Presentation& p) const {
        return p.page==Page::Linked && run.status()==Status27::Map &&
               (!host || run.controlsMap());
    }
    bool active(Frame28 frame) const {
        return !cleanup && shown && *shown==frame && screen && screen->ready() &&
               painted.page!=Page::Loading && detail28::same(painted,view()) &&
               canLeave(painted)==allowExit;
    }
    bool extra(bool exitButton,bool prompt) {
        if(!driver.fields.flag) return false;
        bool ok=driver.fields.flag("_root.K5Exit._visible",exitButton);
        return driver.fields.flag("_root.K5Confirm._visible",prompt) && ok;
    }
    bool offer(bool enabled) {
        return !liveMap || driver.fields.flag("_root.K5InviteHere._visible",enabled);
    }
    bool removeMovie() {
        shown.reset();
        movie.reset();
        asking=false;
        if(!screen) return true;
        // Invalidate queued commands before the renderer receives a callback.
        bool ok=offer(false);
        liveMap={};
        ok=screen->detach() && ok;
        ok=extra(false,false) && ok;
        if(driver.listen) ok=driver.listen({}) && ok;
        screen.reset(); driver={}; painted={}; allowExit=false; paintedAsk=false;
        return ok;
    }
    bool endSession() {
        channel.reset(); pending.reset(); journey.reset(); asking=false;
        needsReader=false;
        departed=Departed::Nobody;
        cleanup=!run.close();
        if(!cleanup) host=false;
        return !cleanup;
    }
    bool disarm() {
        removeMovie();
        endSession();
        return false;
    }
    bool listen(Frame28 frame) {
        auto weak=std::weak_ptr<Receiver>(receiver);
        return driver.listen([weak,frame](Bytes name,Bytes arg,uint64_t now) {
            if(name!="K5Party") return Route28::Pass;
            const auto listener=weak.lock();
            if(!listener || !listener->target) return Route28::Rejected;
            return listener->target->command(frame,name,arg,now);
        });
    }
    bool render(bool force=false) {
        if(transport.pending()) {
            if(run.status()!=Status27::Map || run.menu().page!=Page::Linked) transport.dismiss();
            else if(canLeave(run.menu())) {
                // A host may still be writing a snapshot. Let the original
                // save finish before returning control to the solo campaign.
                const bool wasHost=host;
                if(!endSession()) return false;
                if(screen) departed=wasHost?Departed::Guest:Departed::Host;
            }
        }
        const auto p=view();
        if(p.page!=Page::Loading) pending.reset();
        if(p.page==Page::Closed || p.page==Page::Mode) { host=false; journey.reset(); needsReader=false; }
        if(!detail28::online(p.page)) channel.reset();
        else if(!channel) channel=Network28{detail28::next()};
        const bool available=canLeave(p);
        if(!available) asking=false;
        if(!screen) return !cleanup;
        // The asynchronous snapshot can arrive before the strategic movie.
        // Never paint a friend's name into a dismissed main-menu overlay.
        if(host && surface==Surface::Main && p.page!=Page::Loading) {
            if(!removeMovie()) return disarm();
            return true;
        }
        const bool first=!shown;
        if(!first && !force && available==allowExit && asking==paintedAsk &&
           detail28::same(p,painted)) return true;
        shown.reset();
        Frame28 frame{detail28::next()};
        // Probe both new fields and register a receiver BEFORE K5Ready can
        // become true. A 0.21 movie therefore keeps its stock solo route.
        if(!offer(false) || !extra(false,false) || !driver.listen || !listen(frame)) return disarm();
        if(first ? !screen->bind(p) : !screen->paint(p)) return disarm();
        if(available && !extra(!asking,asking)) return disarm();
        if(p.page==Page::Closed && !offer(true)) return disarm();
        painted=p; allowExit=available; paintedAsk=asking; shown=frame;
        return true;
    }
    bool valid(Network28 token) const {
        return call==Call::Idle && !cleanup && channel && *channel==token &&
               detail28::online(run.menu().page);
    }
public:
    Menu28(vc::Campaign selected,Messages& bus,Friends& friends,CSteamID me,Str build,
           Services hooks,Data27 source)
        :route(selected),transport(bus,me.ConvertToUint64()),
         run(transport,friends,me,std::move(build),wrap(std::move(hooks)),std::move(source)) {}
    Menu28(const Menu28&)=delete;
    Menu28& operator=(const Menu28&)=delete;
    // close() and detach() must run before the actual game resources disappear.
    // Destruction never invokes an already-destroyed game object.
    ~Menu28() { receiver->target=nullptr; }

    // Only use this for existing save, battle, map and draw calls. Drive
    // input, Steam callbacks, tick and close through this owner.
    Run& campaign() { return run; }
    std::optional<Frame28> frame() const { return shown; }
    std::optional<Network28> network() const { return channel; }
    // Read this inside Services.stock when associating the checkpoint request
    // with an async callback. An ordinary solo operation has no load ticket.
    std::optional<Load28> loading() const { return pending; }
    bool blocksTurns() const {
        return cleanup || asking || departed!=Departed::Nobody || transport.pending() ||
               run.blocksTurns() || (host && !screen);
    }
    bool controlsMap() const { return !blocksTurns(); }

    // Called after the initial frame has created all its named controls.
    // Stock DXP2 / DXP3 movies must never receive a K5 listener or any writes.
    std::optional<Movie28> attach(Surface kind,Screen28 target,std::optional<Load28> load={},
                                  ReadMap38 snapshot={}) {
        if(!canLoad() || route!=vc::Campaign::KauravaV) return {};
        Scope block(call,Call::Busy);
        const auto state=view();
        if(kind==Surface::Map) {
            if(needsReader && !snapshot) return {};
            if(!load && snapshot) {
                if(host || state.page!=Page::Closed || channel || journey ||
                   run.status()!=Status27::Menu || !controlsMap()) return {};
            } else if(!host || !load || !journey || !(*load==*journey)) return {};
            if(load && snapshot && run.hasHostMap()) {
                auto [save,race]=snapshot();
                if(!run.matchesHere(save,race)) return {};
            }
        } else if(host || load || snapshot) return {};
        if(!removeMovie()) { disarm(); return {}; }
        surface=kind; driver=std::move(target); liveMap=std::move(snapshot);
        if(liveMap && journey) needsReader=true;
        screen=std::make_unique<Movie>(surface,driver.fields);
        movie=Movie28{detail28::next()};
        if(!state.enabled) { disarm(); return {}; }
        if(!render(true)) return {};
        return movie;
    }
    bool detach(Movie28 id) {
        if(!canLoad() || !movie || !(*movie==id)) return false;
        Scope block(call,Call::Busy);
        if(!removeMovie()) return disarm();
        departed=Departed::Nobody;
        return true;
    }
    Route28 command(Frame28 frameId,Bytes name,Bytes arg,uint64_t now) {
        // Leave the original ButtonClicked, PlaySound and tooltip dispatch
        // untouched. Only the exact K5Party command belongs to this layer.
        if(name!="K5Party") return Route28::Pass;
        if(call!=Call::Idle || now<clock || !active(frameId)) return Route28::Rejected;
        Scope block(call,Call::Dispatch);
        auto page=painted.page;
        bool ok=false;
        if(departed!=Departed::Nobody) {
            if(arg!="Cancel") return Route28::Rejected;
            departed=Departed::Nobody; ok=true;
        } else if(asking) {
            if(arg=="Keep") { asking=false; ok=true; }
            else if(arg=="Leave" && allowExit) {
                transport.notify();
                ok=endSession();
            }
            else return Route28::Rejected;
        } else if(arg=="InviteHere" && liveMap && page==Page::Closed && controlsMap()) {
            auto [save,race]=liveMap();
            ok=run.hostHere(save,race,now);
            host=ok;
            if(ok) {
                journey=Load28{movie->value}; // stable through map movie replacement
                needsReader=true;
            }
        } else if(arg=="Invite" && liveMap && page==Page::Roster) {
            // Detect a late autosave or a different campaign before sending.
            auto [save,race]=liveMap();
            ok=!run.confirmHere(save,race) || run.command(surface,name,arg,now);
        } else if(arg=="AskLeave" && allowExit) {
            asking=true; ok=true;
        } else {
            if(page==Page::Mode && arg=="Host") {
                host=true;
                journey=pending=Load28{detail28::next()};
            }
            ok=run.command(surface,name,arg,now);
        }
        if(ok) clock=now;
        if(cleanup || !render(ok || arg=="Invite")) return Route28::Rejected;
        return ok?Route28::Handled:Route28::Rejected;
    }
    bool mapLoaded(Load28 token,Bytes stock,Bytes race) {
        if(!canLoad() || !pending || !(*pending==token) || run.menu().page!=Page::Loading) return false;
        const bool immediate=call==Call::Stock;
        Scope block(call,Call::Busy);
        pending.reset();
        // An invalid map also changes the screen to the stock-solo notice.
        const bool usable=run.mapLoaded(stock,race);
        return (immediate || render(true)) && usable;
    }
    bool loadCancelled(Load28 token) {
        if(!canLoad() || !pending || !(*pending==token)) return false;
        const bool immediate=call==Call::Stock;
        Scope block(call,Call::Busy);
        return endSession() && (immediate || render(true));
    }
    bool onInvite(Frame28 frameId,const GameRichPresenceJoinRequested_t& event,uint64_t now) {
        if(call!=Call::Idle || now<clock || !active(frameId) || surface!=Surface::Main ||
           painted.page!=Page::Closed) return false;
        Scope block(call,Call::Busy);
        const char* text=event.m_rgchConnect;
        const auto limit=text+sizeof(event.m_rgchConnect);
        const auto end=std::find(text,limit,'\0');
        if(end==limit || end==text) return false;
        Str code(text,end);
        if(joined.count(code) || !run.onInvite(surface,event,now)) return false;
        joined.insert(std::move(code));
        clock=now;
        return render(true);
    }
    bool onRequest(Network28 token,const SteamNetworkingMessagesSessionRequest_t& event) {
        if(!valid(token)) return false;
        Scope block(call,Call::Busy);
        return run.onRequest(event);
    }
    bool onFailure(Network28 token,const SteamNetworkingMessagesSessionFailed_t& event) {
        if(!valid(token)) return false;
        Scope block(call,Call::Busy);
        run.onFailure(event);
        return render() && run.menu().page==Page::Lost;
    }
    // Refresh immediately after a local save or simulation transition.
    bool refresh() {
        if(call!=Call::Idle || run.status()==Status27::Cleanup) return false;
        Scope block(call,Call::Busy);
        cleanup=false;
        return render();
    }
    bool tick(uint64_t ms,const Battle20::Requester& requester={}) {
        if(call!=Call::Idle || cleanup || ms<clock) return false;
        Scope block(call,Call::Busy);
        clock=ms;
        const bool advanced=run.tick(ms,requester);
        if(run.status()==Status27::Cleanup) {
            shown.reset(); channel.reset(); cleanup=true;
            if(screen) { extra(false,false); screen->detach(); }
            return false;
        }
        return render() && advanced;
    }
    bool close() {
        if(call!=Call::Idle) return false;
        Scope block(call,Call::Busy);
        const bool removed=removeMovie();
        return endSession() && removed;
    }
};
} // namespace vc::party21
