#pragma once
#include "link31.hpp"
#include "menu28.hpp"

// All methods run on the game thread. The engine owns its catalogue, screen,
// Steam callbacks and live orders. No menu file, socket or process is opened.
namespace vc::kronus31 {
template<class Messages=ISteamNetworkingMessages,class Friends=ISteamFriends,class Message=SteamNetworkingMessage_t>
class Menu {
    using Net=Endpoint<Messages,Friends,Message>;
    using Flow=ui::Front<Net,Friends,Campaign::DarkCrusade>;
    using Page=ui::Page;
    using Surface=ui::Surface;
    using Result=ui::Route28;
    struct Receiver { Menu* target; };
    struct Lock {
        bool& active;
        bool old;
        explicit Lock(bool& b):active(b),old(b) { active=true; }
        ~Lock() { active=old; }
    };
    const k::Catalog& db;
    Net link;
    bool enabled=false,busy=false,stock=false,ask=false,exitButton=false;
    uint64_t time=0,cycle=0;
    Flow uiFlow;
    std::shared_ptr<Receiver> receiver=std::make_shared<Receiver>(Receiver{this});
    ui::Screen28 screen;
    Surface surface=Surface::Main;
    std::unique_ptr<ui::Movie> movie;
    std::optional<ui::Movie28> current;
    std::optional<ui::Load28> journey,pending;
    std::optional<ui::Network28> connection;
    std::optional<ui::Frame28> shown;
    ui::Presentation last;
    Str selected;
    bool choosing=false;
    ui::Services services(ui::Services hooks) {
        enabled=enabled && hooks.complete();
        hooks.movie=enabled;
        if(enabled) {
            hooks.stock=[this,dispatch=std::move(hooks.stock)](Bytes name) {
                Lock scope(stock);
                choosing=name=="NewCampaign" && pending.has_value();
                try { return dispatch(name); }
                catch(const std::runtime_error&) { return false; }
            };
        }
        return hooks;
    }
    static Str path(Str key) {
        expect(key.compare(0,8,"_root.K5")==0,"unexpected movie path");
        key.replace(6,2,"DC");
        return key;
    }
    ui::Binding fields() {
        return {
            [this](const Str& name,bool value){return screen.fields.flag(path(name),value);},
            [this](const Str& name,const Str& value){return screen.fields.text(path(name),value);}
        };
    }
    bool extra(bool exitVisible,bool confirm) {
        bool ok=screen.fields.flag("_root.DCExit._visible",exitVisible);
        return screen.fields.flag("_root.DCConfirm._visible",confirm) && ok;
    }
    bool clear() {
        ask=false;
        shown.reset();
        current.reset();
        if(!movie) return true;
        bool ok=screen.listen({});
        ok=extra(false,false) && ok;
        ok=movie->detach() && ok;
        movie.reset();
        screen={};
        return ok;
    }
    void end() {
        uiFlow.leave();
        connection.reset(); pending.reset(); journey.reset();
        selected.clear(); ask=choosing=false;
    }
    bool disarm() { clear(); end(); return false; }
    bool setting() const { return !busy || stock; }
    bool pulse(uint64_t ms) {
        if(ms<time) return false;
        link.time(time=ms);
        return true;
    }
    bool valid(ui::Network28 token) const {
        return !busy && connection && *connection==token && link.connected();
    }
    bool present(bool force=false) {
        const auto next=uiFlow.view();
        if(next.page!=Page::Loading) { pending.reset(); selected.clear(); choosing=false; }
        if(next.page==Page::Closed || next.page==Page::Mode) journey.reset();
        if(!ui::detail28::online(next.page)) connection.reset();
        else if(!connection || cycle!=link.cycle()) {
            connection=ui::Network28{ui::detail28::next()};
            cycle=link.cycle();
        }
        if(!movie) return true;
        if(journey && surface==Surface::Main && !pending) return clear() || disarm();
        bool available=next.page==Page::Linked && link.ready() && link.view()->phase==Phase::Map;
        if(!available) ask=false;
        if(shown && !force && available==exitButton && ui::detail28::same(last,next)) return true;
        bool first=!shown;
        shown.reset();
        ui::Frame28 frame{ui::detail28::next()};
        auto weak=std::weak_ptr<Receiver>(receiver);
        ui::Input28 listen=[weak,frame](Bytes name,Bytes arg,uint64_t ms) {
            if(name!="DCParty") return Result::Pass;
            const auto listener=weak.lock();
            if(!listener || !listener->target) return Result::Rejected;
            return listener->target->command(frame,name,arg,ms);
        };
        if(!extra(false,false) || !screen.listen(std::move(listen))) return disarm();
        if(first?!movie->bind(next):!movie->paint(next)) return disarm();
        if(available && !extra(!ask,ask)) return disarm();
        shown=frame; last=next; exitButton=available;
        return true;
    }
    template<class Change>
    bool advance(ui::Network28 token,Change&& change) {
        // The game can destroy its strategic movie before reporting a battle.
        // The network ticket, not the lifetime of that movie, owns the sortie.
        if(!valid(token) || ask || !link.leader() || !link.ready()) return false;
        Lock guard(busy);
        const bool ok=link.publish(std::forward<Change>(change));
        uiFlow.update(time);
        return present() && ok;
    }
public:
    Menu(Campaign route,Messages& bus,Friends& contacts,CSteamID me,Str build,ui::Services hooks,const k::Catalog& data)
        :db(data),link(data,bus,contacts,me),enabled(route==Campaign::DarkCrusade),
         uiFlow(link,contacts,me,std::move(build),services(std::move(hooks))) {}
    Menu(Campaign,Messages&,Friends&,CSteamID,Str,ui::Services,k::Catalog&&)=delete;
    Menu(const Menu&)=delete;
    Menu& operator=(const Menu&)=delete;
    ~Menu() { receiver->target=nullptr; }

    std::optional<ui::Movie28> attach(Surface kind,ui::Screen28 target,std::optional<ui::Load28> load={}) {
        if(!enabled || !setting() || !target.listen || !target.fields.flag || !target.fields.text) return {};
        if(kind==Surface::Map) {
            if(!load || !journey || !(*load==*journey)) return {};
        } else if(journey || load) return {};
        Lock guard(busy);
        if(!clear()) { end(); return {}; }
        surface=kind;
        screen=std::move(target);
        movie=std::make_unique<ui::Movie>(surface,fields());
        current=ui::Movie28{ui::detail28::next()};
        if(!present(true)) return {};
        return current;
    }
    bool detach(ui::Movie28 id) {
        if(!setting() || !current || !(*current==id)) return false;
        Lock guard(busy);
        return clear() || disarm();
    }
    bool close() {
        if(busy) return false;
        Lock guard(busy);
        bool ok=clear();
        end();
        return ok;
    }
    std::optional<ui::Frame28> frame() const { return shown; }
    std::optional<ui::Network28> network() const { return connection; }
    std::optional<ui::Load28> loading() const { return pending; }
    ui::Presentation menu() const { return uiFlow.view(); }
    const k::View* state() const { return link.ready()?link.view():nullptr; }
    bool controlsMap() const { return !ask && uiFlow.controlsMap() && (!journey || movie); }
    bool blocksTurns() const { return !controlsMap(); }

    Result command(ui::Frame28 frameId,Bytes name,Bytes arg,uint64_t ms) {
        if(name!="DCParty") return Result::Pass;
        if(busy || !shown || !(*shown==frameId) || last.page==Page::Loading ||
           !ui::detail28::same(last,uiFlow.view()) || !pulse(ms)) return Result::Rejected;
        Lock guard(busy);
        bool ok=false;
        if(ask) {
            if(arg=="Keep") { ask=false; ok=true; }
            else if(arg=="Leave" && exitButton) { end(); ok=true; }
        } else if(arg=="AskLeave" && exitButton) {
            ask=true; ok=true;
        } else {
            if(last.page==Page::Mode && arg=="Host") journey=pending=ui::Load28{ui::detail28::next()};
            ok=uiFlow.command(surface,name,arg,time);
        }
        return present(ok || arg=="Invite") && ok?Result::Handled:Result::Rejected;
    }
    // Observe the stock SelectRace result for a new campaign. Never guess a
    // loaded army from the ordering of the buttons or the v2002 province table.
    bool selectedRace(ui::Load28 token,Bytes race) {
        if(!setting() || !choosing || !pending || !(*pending==token)) return false;
        try { selected=db.race(race).name; return true; }
        catch(const std::invalid_argument&) { return false; }
    }
    bool mapLoaded(ui::Load28 token,Bytes save,Bytes army) {
        if(!setting() || !pending || !(*pending==token)) return false;
        Lock guard(busy);
        pending.reset();
        bool ok=uiFlow.mapLoaded(save,selected.empty() || selected==army?army:Bytes{});
        return (stock || present(true)) && ok;
    }
    bool loadCancelled(ui::Load28 token) {
        if(!setting() || !pending || !(*pending==token)) return false;
        Lock guard(busy);
        end();
        return stock || present(true);
    }
    bool onInvite(ui::Frame28 frameId,const GameRichPresenceJoinRequested_t& event,uint64_t ms) {
        if(busy || !shown || !(*shown==frameId) || surface!=Surface::Main ||
           last.page!=Page::Closed || !pulse(ms)) return false;
        Lock guard(busy);
        if(!uiFlow.acceptedInvite(surface,event,time)) return false;
        return present(true);
    }
    bool onRequest(ui::Network28 token,const SteamNetworkingMessagesSessionRequest_t& event) {
        return valid(token) && link.request(event);
    }
    bool onFailure(ui::Network28 token,const SteamNetworkingMessagesSessionFailed_t& event) {
        if(!valid(token) || !link.failed(event)) return false;
        Lock guard(busy);
        uiFlow.connectionLost();
        return present();
    }
    bool tick(uint64_t ms,const k::Submit& orders) {
        if(busy || !pulse(ms)) return false;
        Lock guard(busy);
        if(connection) link.pump(orders);
        uiFlow.update(ms);
        return present();
    }
    bool battle(ui::Network28 token,const Str& province,k::Route use,Bytes save,Bytes army,
                uint32_t slot,std::vector<k::Actor> units,bool scene=false) {
        return advance(token,[&](k::Leader& h){return h.battle(province,use,save,army,slot,std::move(units),scene);});
    }
    bool units(ui::Network28 token,bool scene,const std::vector<uint32_t>& lost,const std::vector<k::Recruit>& added) {
        return advance(token,[&](k::Leader& h){return h.update(scene,lost,added);});
    }
    bool restored(ui::Network28 token,Bytes save) {
        return advance(token,[&](k::Leader& h){return h.strategy(save);});
    }
    uint64_t nextOrder(uint32_t squad,uint32_t epoch) const {
        return ask?0:link.nextOrder(squad,epoch);
    }
    bool order(ui::Network28 token,k::Move move,uint32_t epoch,uint64_t serial,const k::Submit& orders) {
        if(!valid(token) || ask || !link.ready()) return false;
        Lock guard(busy);
        bool ok=link.move(move,epoch,serial,orders);
        uiFlow.update(time);
        return present() && ok;
    }
};
} // namespace vc::kronus31
