#pragma once
#include "controls25.hpp"
#include <steam/steam_api.h>

// Bridge for a future game-side adapter. The game owns the Steamworks
// lifecycle and dispatches callbacks. No Steam client initialization here.
namespace vc::session19 {
static_assert(MaxPacket<=k_cbMaxSteamNetworkingSocketsMessageSizeSend);

inline SteamNetworkingIdentity identity(Peer id) {
    SteamNetworkingIdentity peer{};
    peer.SetSteamID64(id);
    return peer;
}
template<class Friends>
inline bool isFriend(Friends& friends,Peer id) {
    CSteamID peer(id);
    return peer.IsValid() && peer.BIndividualAccount() &&
           friends.GetFriendRelationship(peer)==k_EFriendRelationshipFriend;
}

template<class Messages = ISteamNetworkingMessages, class Friends = ISteamFriends,
         class Message = SteamNetworkingMessage_t>
class SteamEndpoint {
    Messages& net;
    Friends& friends;
    Peer local,remote;
    SteamNetworkingIdentity target;
    // The local battle may still have Lua groups to release after Steam
    // removes the session. A lease keeps only the old state alive, never
    // its right to receive orders, and is dropped after release.
    std::shared_ptr<Leader> host;
    std::unique_ptr<Partner> guest;
    Selection25 selection;
    bool enabled=false;
    bool send(const Str& packet) {
        if(!enabled || packet.empty() || packet.size()>MaxPacket) return false;
        return net.SendMessageToUser(target,packet.data(),static_cast<uint32>(packet.size()),
                    k_nSteamNetworkingSend_Reliable,Channel)==k_EResultOK;
    }
    void reset() {
        selection.clear();
        host.reset(); guest.reset(); enabled=false; remote=0; target.Clear();
    }
    struct Release { void operator()(Message* m) const { m->Release(); } };
public:
    SteamEndpoint(Messages& n,Friends& f,CSteamID me)
        :net(n),friends(f),local(me.ConvertToUint64()),remote(0),target{} {
        expect(me.IsValid() && me.BIndividualAccount(),"own Steam identity required");
    }
    Leader* leader() { return host.get(); }
    std::shared_ptr<Leader> lease() const { return host; }
    void blur() { selection.clear(); }
    Partner* partner() { return guest.get(); }
    bool connected() const { return enabled; }
    bool ready() const { return enabled && (host?host->ready():guest && guest->ready()); }

    // One explicit UI action for one selected friend. Never broadcast.
    // The game supplies a new nonzero session identifier on every new campaign.
    bool inviteFriend(Peer who,uint64_t session,const Str& build,Bytes map) {
        if(host || guest || local==who || !isFriend(friends,who)) return false;
        Link l{session,local,who,build,"tyranids_race"};
        auto engine=std::make_shared<Leader>(l,map);
        Str code=invite(l);
        if(code.size()>=k_cchMaxRichPresenceValueLength ||
           !friends.InviteUserToGame(CSteamID(who),code.c_str())) return false;
        remote=who; target=identity(remote);
        host=std::move(engine); enabled=true;
        return true;
    }
    // Called only for an accepted in-game Steam invite. Do not interpret
    // raw command-line arguments as approval and do not consume other invites.
    bool acceptedInvite(const GameRichPresenceJoinRequested_t& event,const Str& build) {
        Peer id=event.m_steamIDFriend.ConvertToUint64();
        if(host || guest || id==local || !isFriend(friends,id)) return false;
        const char* text=event.m_rgchConnect;
        const auto limit=text+sizeof(event.m_rgchConnect);
        auto end=std::find(text,limit,'\0');
        if(end==limit) return false;
        try {
            auto l=accepted(id,local,build,Str(text,end));
            guest=std::make_unique<Partner>(l);
        } catch(const std::invalid_argument&) { return false; }
        remote=id; target=identity(remote); enabled=true;
        if(send(guest->join())) return true;
        reset();
        return false;
    }
    bool request(const SteamNetworkingMessagesSessionRequest_t& event) {
        const auto& who=event.m_identityRemote;
        return enabled && who.GetSteamID64()==remote && isFriend(friends,remote)
               && net.AcceptSessionWithUser(who);
    }
    void failed(const SteamNetworkingMessagesSessionFailed_t& event) {
        if(!enabled || event.m_info.m_identityRemote.GetSteamID64()!=remote) return;
        disconnected();
    }
    void disconnected() {
        if(!enabled) return;
        if(host) host->lost(remote,host->view().connection);
        if(guest) guest->lost();
        selection.clear();
        enabled=false;
        net.CloseChannelWithUser(target,Channel);
    }
    bool retry() {
        if(enabled || !remote || !isFriend(friends,remote)) return false;
        enabled=true;
        if(host || send(guest->join())) return true;
        enabled=false;
        return false;
    }
    void leave() { disconnected(); reset(); }
    // Call once after committed local engine changes. No per-frame map transfer.
    bool publish() { return enabled && host && send(host->publish()); }
    bool publishArmy(const Scene24& scene) {
        if(!enabled || !host) return false;
        try { return send(host->observe(scene)); }
        catch(const std::invalid_argument&) { return false; }
    }
    // Only the guest has a tactical cursor. Events carry the painted frame's
    // local token. The host still checks each individual command and target.
    Frame25 combat() { return selection.frame(ready()?guest.get():nullptr); }
    bool pick(uint64_t token,uint32_t squad,bool extend=false) {
        return selection.pick(ready()?guest.get():nullptr,token,squad,extend);
    }
    bool box(uint64_t token,uint32_t x,uint32_t z,uint32_t u,uint32_t v,bool extend=false) {
        return selection.box(ready()?guest.get():nullptr,token,x,z,u,v,extend);
    }
    Dispatch25 orders(uint64_t token,uint32_t x,uint32_t z,Action action) {
        return selection.issue(ready()?guest.get():nullptr,token,x,z,action,
            [this](const Str& msg){return send(msg);});
    }
    bool order(uint32_t squad,uint32_t x,uint32_t z,Action action=Action::Move) {
        if(!ready() || !guest) return false;
        try { return guest->enqueue(squad,x,z,action,[this](const Str& msg){return send(msg);}); }
        catch(const std::invalid_argument&) { return false; }
    }
    // Call on the same thread, after tick. No retry loop on the host.
    bool receipts(uint64_t now) {
        return !guest || !ready() ||
               guest->service(now,[this](const Str& msg){return send(msg);});
    }
    // Run on the simulation thread. Return false on rejection before enqueue.
    // The sink must enqueue synchronously, without re-entering this object.
    template<class Sink> bool tick(Sink&& onMove) {
        if(!enabled) return false;
        if(!isFriend(friends,remote)) { leave(); return false; }
        // STATE17 contains all grant counters. A dragged selection can fill
        // this entire tick, but needs just one serialized snapshot. Never
        // span a retry/handshake, a refusal, or a return to the simulation.
        bool pending=false;
        auto flush=[&]() {
            if(!pending) return true;
            pending=false;
            return publish();
        };
        for(int i=0;i<32;++i) {
            Message* message=nullptr;
            int n=net.ReceiveMessagesOnChannel(Channel,&message,1);
            if(!n) break;
            if(n!=1 || !message) return false;
            std::unique_ptr<Message,Release> release(message);
            const auto from=message->m_identityPeer.GetSteamID64();
            if(from!=remote || message->m_nChannel!=Channel || !message->m_pData ||
               message->m_cbSize<=0 || size_t(message->m_cbSize)>(host?320u:MaxPacket)) continue;
            Str wire(static_cast<const char*>(message->m_pData),size_t(message->m_cbSize));
            const bool orderFrame=host && wire.rfind("TRY26 ",0)==0;
            if(!orderFrame && !flush()) return false;
            Str answer;
            try {
                answer=host?host->receive(from,wire,onMove,orderFrame):guest->receive(from,wire);
                if(guest) selection.observe(guest.get());
            } catch(const std::invalid_argument&) { continue; }
            if(orderFrame && answer.empty()) pending=true;
            if(!answer.empty() && (!flush() || !send(answer))) return false;
        }
        return flush();
    }
};
using SteamLink = SteamEndpoint<>;
} // namespace vc::session19
