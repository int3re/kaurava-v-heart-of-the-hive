#pragma once
#include "battle20.hpp"
#include "front21.hpp"
#include "panel25.hpp"
#include "save22.hpp"

// One per campaign, driven by the embedding client's simulation thread.
// No startup code, OS callbacks, window creation, file search or thread.
// The game provides its own Steam interfaces, clock, Lua state and data stream.
namespace vc::party21 {
struct Turn27 {
    uint64_t session,connection,serial;
    bool operator==(const Turn27& other) const {
        return session==other.session && connection==other.connection && serial==other.serial;
    }
};
enum class Status27 { Menu, Waiting, Map, Loading, Fighting, Scene, Stale, Missing, Recovering, Result, Defeated, Lost, Cleanup };
using Data27=std::function<Str(Bytes)>;

// Whitelisted, lower-case game data key. Never open a path from a packet.
inline Str mapKey27(uint32_t site) {
    if(site>=detail::fields26.size()) return {};
    Str key="scenarios/sp/";
    for(auto c:detail::fields26[site].stem) key.push_back(c>='A' && c<='Z'?char(c+32):c);
    return key+".sgb";
}

template<class Messages=ISteamNetworkingMessages,class Friends=ISteamFriends,class Message=SteamNetworkingMessage_t>
class Campaign27 {
    using Endpoint=SteamEndpoint<Messages,Friends,Message>;
    using ReadingKey=std::tuple<uint64_t,uint64_t,uint64_t,uint64_t>;
    Endpoint ep;
    Front<Endpoint,Friends> ui;
    Data27 read;
    std::shared_ptr<Leader> parent;
    std::unique_ptr<Battle20> battle;
    Panel25 panel;
    save22::StockSave saves;
    std::optional<save22::Mark> outstanding;
    std::optional<Turn27> ending;
    uint64_t checkedMap=0;
    bool eliminated=false;
    Status27 mode=Status27::Menu;
    std::optional<ReadingKey> field;
    uint64_t sampled=0,lastSent=0,frameSeen=0,seenAt=0,clock=0;
    bool showing=false,paused=false,fresh=false,unreadable=false,inside=false;
    static Services limited(Services hooks,bool present) {
        hooks.guestView=hooks.guestView && present;
        return hooks;
    }
    void resetPanel() {
        panel.close(); ep.blur(); field.reset(); showing=false;
        frameSeen=0; seenAt=0;
    }
    void cancelSave() {
        if(outstanding) saves.cancel(*outstanding);
        outstanding.reset();
    }
    bool unbind() {
        fresh=false;
        if(battle && !battle->release()) { mode=Status27::Cleanup; return false; }
        battle.reset(); parent.reset(); ending.reset(); sampled=0; paused=false; unreadable=false;
        return true;
    }
    void lost() {
        resetPanel(); cancelSave(); fresh=false; sampled=0;
        ui.connectionLost();
        mode=Status27::Lost;
    }
    // A committed engine operation is never retried just because sending
    // failed. A rejoin obtains the already committed state.
    bool broadcast() {
        if(!ep.publish()) { lost(); return false; }
        return true;
    }
    bool matches(Turn27 t) {
        auto actual=ticket();
        return actual && *actual==t;
    }
    bool current() {
        return ep.ready() && ep.leader() && ep.leader()==parent.get() && battle &&
               parent->view().phase==Phase::Fight;
    }
    bool frameReady() const {
        return showing && (mode==Status27::Scene || mode==Status27::Fighting);
    }
    // A provider can report an unavailable local resource by an empty value
    // or an I/O failure. Neither is permission to display the previous map.
    Str resource(Bytes key) const {
        try { return read(key); }
        catch(const std::runtime_error&) { return {}; }
    }
    void guestStep(uint64_t ms) {
        auto& guest=*ep.partner();
        const auto& s=guest.view();
        ReadingKey key{guest.parties().session,s.connection,s.revision,s.fight};
        if(!field || *field!=key) {
            resetPanel();
            field=key;
            auto site=mapOnly(s.raw).target;
            const auto path=mapKey27(site);
            if(!path.empty()) {
                auto data=resource(path);
                showing=panel.open(detail::fields26[site].stem,data);
            }
        }
        if(!showing) { mode=Status27::Missing; return; }
        auto n=guest.sampleNumber();
        if(!n) { mode=Status27::Loading; return; }
        if(n!=frameSeen) { frameSeen=n; seenAt=ms; }
        if(ms-seenAt>=staleMs) {
            panel.blur(); ep.blur(); mode=Status27::Stale;
        } else mode=guest.cinematic()?Status27::Scene:Status27::Fighting;
    }
    // Check transitions even on ticks too close together for a full sample.
    // Send roster changes BEFORE observations that use the new grants.
    bool hostStep(uint64_t ms,const Battle20::Requester& requester) {
        fresh=false;
        const auto held=battle->held();
        if(!held) { unreadable=true; return false; }
        const auto& s=parent->view();
        // A production callback is a pulse, not a permanent timer. Never skip
        // a requester's grant when a brood appears between streamed frames.
        if(!requester && !unreadable && sampled==s.connection && paused==*held && ms-lastSent<periodMs) {
            fresh=true;
            return true;
        }
        unreadable=true;
        const auto serial=s.serial;
        if(!battle->refresh(requester)) return false;
        if(s.serial!=serial && !broadcast()) return false;
        auto scene=battle->sample();
        if(!scene || scene->held!=*held) return false;
        if(!ep.publishArmy(*scene)) { lost(); return false; }
        sampled=s.connection; paused=scene->held; lastSent=ms;
        unreadable=false; fresh=true;
        return true;
    }
public:
    // The local caller supplies monotonic simulation time, excluding suspends.
    static constexpr uint64_t periodMs=100,staleMs=3000;
    Campaign27(Messages& bus,Friends& friends,CSteamID me,Str build,Services hooks,Data27 source)
        :ep(bus,friends,me),ui(ep,friends,me,std::move(build),limited(std::move(hooks),bool(source))),
         read(std::move(source)) {}
    Campaign27(const Campaign27&)=delete;
    Campaign27& operator=(const Campaign27&)=delete;
    Status27 status() const { return mode; }
    Presentation menu() const { return ui.view(); }
    // A copy of the confirmed strategic view for either seat. No writable
    // save handle is handed to the renderer or exposed while in combat.
    std::optional<Checkpoint> overview() {
        if(inside || !ep.ready() || ui.view().page!=Page::Linked) return {};
        const auto& s=ep.leader()?ep.leader()->view():ep.partner()->view();
        if(s.phase!=Phase::Map) return {};
        return mapOnly(s.raw);
    }
    bool blocksTurns() const {
        return !ui.controlsMap() || ui.blocksTurns() || saves.busy() || bool(battle) || eliminated;
    }
    bool controlsMap() const { return !blocksTurns(); }
    bool command(Surface surface,Bytes name,Bytes arg,uint64_t ms) {
        if(inside || ms<clock) return false;
        if(battle && name=="K5Party" && arg=="Cancel" && surface==Surface::Map &&
           ui.view().page==Page::Lost && !unbind()) return false;
        const bool resuming=ui.view().page==Page::Lost && arg=="Retry" && ep.leader();
        if(!ui.command(surface,name,arg,ms)) return false;
        clock=ms;
        // A host-only disconnect leaves the guest waiting on the old link.
        // Offer the committed state immediately, without a second invitation.
        if(resuming && !broadcast()) return false;
        if(ui.view().page==Page::Closed) { cancelSave(); resetPanel(); checkedMap=0; eliminated=false; mode=Status27::Menu; }
        return true;
    }
    bool hostHere(Bytes stock,Bytes race,uint64_t ms) {
        if(inside || mode!=Status27::Menu || !controlsMap() || ms<clock ||
           !ui.hostHere(stock,race)) return false;
        clock=ms;
        return true;
    }
    bool confirmHere(Bytes stock,Bytes race) {
        return !inside && !battle && !saves.busy() && ui.confirmHere(stock,race);
    }
    // The movie can also be recreated between sending the invitation and
    // the guest accepting it, or during a reconnect. The leader already
    // owns the authoritative revision even while turns are still blocked.
    bool hasHostMap() {
        if(!ep.leader()) return false;
        auto phase=ep.leader()->view().phase;
        return phase==Phase::Waiting || phase==Phase::Map;
    }
    bool matchesHere(Bytes stock,Bytes race) {
        return !inside && !battle && !saves.busy() && hasHostMap() &&
               sameMap38(ep.leader()->view().raw,stock,race);
    }
    bool mapLoaded(Bytes stock,Bytes race) { return ui.mapLoaded(stock,race); }
    bool onInvite(Surface surface,const GameRichPresenceJoinRequested_t& event,uint64_t ms) {
        if(inside || battle || ms<clock || !ui.acceptedInvite(surface,event,ms)) return false;
        clock=ms; mode=Status27::Waiting;
        return true;
    }
    bool onRequest(const SteamNetworkingMessagesSessionRequest_t& event) { return ep.request(event); }
    void onFailure(const SteamNetworkingMessagesSessionFailed_t& event) {
        ep.failed(event);
        if(!ep.connected() && (ep.leader() || ep.partner())) lost();
    }
    // Keep the game-owned Lua state alive until close() or finish() succeeds.
    bool close() {
        if(inside || !unbind()) return false;
        cancelSave(); resetPanel(); ui.leave(); checkedMap=0; eliminated=false; mode=Status27::Menu;
        return true;
    }
    std::optional<Turn27> ticket() {
        auto p=ep.leader();
        if(!p || !ep.ready() || ui.view().page!=Page::Linked || mode==Status27::Cleanup || eliminated) return {};
        return Turn27{p->parties().session,p->view().connection,p->view().serial};
    }
    std::optional<save22::Mark> save() {
        if(inside || !controlsMap() || !ep.leader()) return {};
        return outstanding=saves.begin(*ep.leader());
    }
    save22::Result saved(save22::Mark mark,Bytes stock) {
        if(inside || !ep.leader() || !outstanding || !(*outstanding==mark)) return {save22::Status::Unknown};
        outstanding.reset();
        return saves.complete(*ep.leader(),mark,stock);
    }
    bool saveCancelled(save22::Mark mark) {
        if(inside || !saves.cancel(mark)) return false;
        outstanding.reset(); return true;
    }
    bool prepare(Turn27 mark,Bytes stock) {
        if(inside || !controlsMap() || !matches(mark) || !ep.leader()->prepare(mark.serial,stock)) return false;
        mode=Status27::Waiting;
        ui.update(clock);
        broadcast();
        return true;
    }
    bool begin(Turn27 mark,lua_State* vm,Bytes tactical,uint32_t slot) {
        if(inside || !vm || battle || !controlsMap() || !matches(mark)) return false;
        const auto site=mapOnly(ep.leader()->view().raw).target;
        const auto key=mapKey27(site);
        if(key.empty()) return false;
        auto owner=ep.lease();
        auto active=std::make_unique<Battle20>(vm,*owner);
        auto failed=[&] {
            if(active->bound()) {
                parent=std::move(owner); battle=std::move(active); mode=Status27::Cleanup;
            }
            return false;
        };
        try {
            if(!matchesKauravaBattle(mapOnly(owner->view().raw),inspect(tactical,vc::Campaign::KauravaV))) return false;
            auto bytes=resource(key);
            Terrain20 grid(detail::fields26[site].stem,bytes);
            if(!matches(mark) || !active->beginMapped(tactical,slot,std::move(grid))) return failed();
        } catch(const std::invalid_argument&) { return failed(); }
        parent=std::move(owner); battle=std::move(active);
        fresh=false; sampled=0; mode=Status27::Loading;
        broadcast();
        return true;
    }
    // Local control of host-owned squads goes through the same grant and SCAR
    // checks. The unassigned Tyrant stays on the game's normal command path.
    bool local(Turn27 mark,uint32_t id,uint32_t x,uint32_t z,Action action=Action::Move) {
        if(inside || !current() || !matches(mark) || !fresh || paused || sampled!=mark.connection) return false;
        if(!parent->localMove(id,x,z,battle->receiver(),action)) return false;
        broadcast();
        return true;
    }
    Battle20::Selection selected(Turn27 mark) {
        if(inside || !current() || !matches(mark) || !fresh || paused || sampled!=mark.connection)
            return Battle20::Selection::Unavailable;
        return battle->selected();
    }
    bool finish(Turn27 mark) {
        if(inside || !current()) return false;
        if(ending) {
            if(!(*ending==mark) || mark.connection!=parent->view().connection ||
               mark.serial!=parent->view().serial) return false;
        } else if(!matches(mark)) return false;
        if(!unbind()) { ending=mark; return false; }
        if(!ep.leader()->finish()) { close(); return false; }
        mode=Status27::Result;
        broadcast();
        return true;
    }
    bool advance(Turn27 mark,Bytes next) {
        if(inside || !matches(mark) || battle || ep.leader()->view().phase!=Phase::AwaitingGame) return false;
        try {
            if(!ep.leader()->advance(next)) return false;
        } catch(const std::invalid_argument&) { return false; }
        mode=Status27::Waiting;
        ui.update(clock);
        broadcast();
        return true;
    }
    // Pass requester on the step where a newly visible batch is assigned,
    // with an explicit seat for each known producer. Otherwise leave empty.
    // Observe the actual simulation first. Only the matching connection may
    // execute an order from this pump. Rejoining in the middle of a batch
    // requires a fresh observation before any new commands are accepted.
    bool tick(uint64_t ms,const Battle20::Requester& requester={}) {
        if(inside || ms<clock) return false;
        inside=true;
        struct Guard { bool& busy; ~Guard(){ busy=false; } } guard{inside};
        clock=ms;
        if(mode==Status27::Cleanup) return false;
        uint64_t permitted=0;
        if(current() && hostStep(ms,requester) && !paused) permitted=sampled;
        ui.tick(ms,[&](const Move& move) {
            return permitted && current() && parent->view().connection==permitted &&
                   battle->receiver()(move);
        });
        if(parent && parent.get()!=ep.leader() && !unbind()) return false;
        if(!ep.ready()) {
            cancelSave(); resetPanel(); fresh=false; sampled=0;
            if(ui.view().page==Page::Lost) mode=Status27::Lost;
            else mode=(ep.leader() || ep.partner())?Status27::Waiting:Status27::Menu;
            return true;
        }
        const auto& s=ep.leader()?ep.leader()->view():ep.partner()->view();
        if(outstanding && outstanding->connection!=s.connection) cancelSave();
        if(s.phase!=Phase::Fight) {
            resetPanel();
            if(s.phase==Phase::Map && s.fingerprint!=checkedMap) {
                eliminated=mapOnly(s.raw).sites.at(31).owner!=10;
                checkedMap=s.fingerprint;
            }
            mode=eliminated?Status27::Defeated:(s.phase==Phase::Map?Status27::Map:Status27::Result);
        } else if(ep.partner()) guestStep(ms);
        else if(!current() || sampled!=s.connection || !fresh) mode=Status27::Recovering;
        else mode=paused?Status27::Scene:Status27::Fighting;
        return true;
    }
    bool reloadPanel() {
        if(inside || mode!=Status27::Missing) return false;
        resetPanel(); mode=Status27::Loading;
        return true;
    }
    void blur() { panel.blur(); }
    // Same signed-off guest observation as Panel25. Never expose the endpoint,
    // a live Lua/Steam handle or an old sample while the panel is unavailable.
    Frame25 observe30() {
        return !inside && frameReady() && ep.partner() ? ep.combat() : Frame25{};
    }
    template<class Sink>
    uint64_t draw(Sink& sink,const Viewport25& vp,std::optional<Pixel25> pointer={},bool attack=false) {
        return !inside && frameReady()?panel.draw(ep,sink,vp,pointer,attack):0;
    }
    std::optional<Rect25> outline(uint64_t image,Pixel25 end) const {
        return !inside && frameReady()?panel.outline(image,end):std::nullopt;
    }
    bool down(uint64_t image,Pixel25 p,bool shift=false) {
        return !inside && frameReady() && panel.down(ep,image,p,shift);
    }
    bool up(uint64_t image,Pixel25 p) {
        return !inside && frameReady() && panel.up(ep,image,p);
    }
    Dispatch25 direct(uint64_t image,Pixel25 p,bool attack=false) {
        return !inside && frameReady()?panel.direct(ep,image,p,attack):Dispatch25{};
    }
};
} // namespace vc::party21
