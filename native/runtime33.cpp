#include "steam33.hpp"
#include <array>
#include <thread>

namespace vc::steam33 {
namespace {
constexpr Bytes external="+k5join33 ";
constexpr Bytes internal="+k5join26 ";
static_assert(external.size()==internal.size());
constexpr Bytes beat="K5BEAT33 ";
constexpr Bytes stop="K5END33 ";
bool starts(Bytes data,Bytes prefix) { return data.substr(0,prefix.size())==prefix; }
Str mark(Bytes head,uint64_t session,uint64_t connection,bool host) {
    return Str(head)+std::to_string(session)+" "+std::to_string(connection)+(host?" 0":" 1");
}
struct Scope {
    bool& busy;
    explicit Scope(bool& flag):busy(flag) { busy=true; }
    ~Scope() { busy=false; }
};
} // namespace

Channel::Channel(Client& c,Peer id,Str fingerprint):client(c),self(id),build(std::move(fingerprint)) {}
bool Channel::free(Peer id) const {
    // SteamNetworkingMessages shares an underlying session across channels.
    // Do not appropriate an existing transport or close somebody else's.
    if(!id || id==self || (remote && !stopped) || !client.online() ||
       client.local().ConvertToUint64()!=self || !net::isFriend(client,id) || !client.available(CSteamID(id))) return false;
    return client.messages().GetSessionConnectionInfo(net::identity(id),nullptr,nullptr)
           ==k_ESteamNetworkingConnectionState_None;
}
void Channel::clear() {
    stopped=true;
    watching=sendError=owned=false;
    remote=session=connection=serial=sent=received=echo=0;
}
void Channel::bind(const net::Link& pair,bool lead) {
    clear();
    host=lead;
    session=pair.session;
    remote=host?pair.guest:pair.host;
    stopped=false;
}
bool Channel::InviteUserToGame(CSteamID who,const char* data) {
    auto other=who.ConvertToUint64();
    if(!data || !free(other)) return false;
    try {
        Str wire(data);
        auto pair=net::accepted(self,other,build,wire);
        wire.replace(0,internal.size(),external);
        if(wire.size()>=k_cchMaxRichPresenceValueLength || !client.InviteUserToGame(who,wire.c_str())) return false;
        bind(pair,true);
        return true;
    } catch(const std::invalid_argument&) { return false; }
}
bool Channel::beginGuest(Invite& event) {
    const auto id=event.m_steamIDFriend.ConvertToUint64();
    char* first=event.m_rgchConnect;
    const auto limit=first+sizeof(event.m_rgchConnect);
    const auto end=std::find(first,limit,'\0');
    if(end==limit || !starts(Bytes(first,size_t(end-first)),external)) return false;
    // Translate only our exact accepted invitation. Do not consume command
    // lines, launch arguments, arbitrary text, lobbies or other game invites.
    std::copy(internal.begin(),internal.end(),first);
    try {
        auto pair=net::accepted(id,self,build,Str(first,end));
        if(!free(id)) return false;
        bind(pair,false);
        return true;
    } catch(const std::invalid_argument&) { return false; }
}
bool Channel::AcceptSessionWithUser(const SteamNetworkingIdentity& peer) {
    if(stopped || !remote || peer.GetSteamID64()!=remote || !client.online() ||
       !net::isFriend(client,remote) || !client.messages().AcceptSessionWithUser(peer)) return false;
    owned=true;
    return true;
}
bool Channel::CloseChannelWithUser(const SteamNetworkingIdentity& peer,int channel) {
    if(channel!=net::Channel || !remote || peer.GetSteamID64()!=remote || stopped) return false;
    stopped=true;
    watching=sendError=false;
    if(!std::exchange(owned,false)) return true;
    return client.local().ConvertToUint64()==self && client.messages().CloseChannelWithUser(peer,channel);
}
void Channel::record(Bytes data) {
    // INV17 and ACK17 are generated locally by Session19 only. Track a new
    // connection after its first successful send, never from a remote claim.
    if(!starts(data,host?"INV17 ":"ACK17 ")) return;
    net::Fields fields{Str(data.substr(0,320))};
    fields.word();
    if(fields.wide()!=session) return;
    if(host) {
        if(fields.wide()!=self || fields.wide()!=remote) return;
        fields.token("1"); fields.token("tyranids_race");
        if(fields.word()!=build) return;
    }
    const auto generation=fields.wide();
    if(host) { fields.wide(); fields.wide(); }
    serial=fields.wide();
    if(generation!=connection) {
        connection=generation;
        watching=false;
        sent=received=echo=0;
    }
}
EResult Channel::SendMessageToUser(const SteamNetworkingIdentity& peer,const void* bytes,uint32 length,
                                   int flags,int channel) {
    if(!remote || peer.GetSteamID64()!=remote || channel!=net::Channel || flags!=k_nSteamNetworkingSend_Reliable ||
       !bytes || !length || length>net::MaxPacket || !client.online() ||
       client.local().ConvertToUint64()!=self) return k_EResultNoConnection;
    Bytes data(static_cast<const char*>(bytes),length);
    if(stopped) {
        // Only a player-initiated retry may restart this pair. Do not call
        // CloseSessionWithUser: other systems can own channels to this peer.
        if(host?!starts(data,"INV17 "):!(starts(data,"RESUME26 ") || starts(data,"JOIN26 ")))
            return k_EResultNoConnection;
        flags|=k_nSteamNetworkingSend_AutoRestartBrokenSession;
    }
    auto result=client.messages().SendMessageToUser(peer,bytes,length,flags,channel);
    if(result!=k_EResultOK) { sendError=true; return result; }
    owned=true;
    sendError=stopped=false;
    try { record(data); }
    catch(const std::invalid_argument&) { sendError=true; return k_EResultFail; }
    return result;
}
bool Channel::raw(Bytes data) {
    if(stopped || !owned || !remote || !client.online() || client.local().ConvertToUint64()!=self) return false;
    return client.messages().SendMessageToUser(net::identity(remote),data.data(),static_cast<uint32>(data.size()),
                                               k_nSteamNetworkingSend_Reliable,net::Channel)==k_EResultOK;
}
bool Channel::pulse(Bytes data) {
    if(!connection || data.size()>140) return false;
    try {
        net::Fields fields{Str(data)};
        fields.token("K5BEAT33");
        if(fields.wide()!=session || fields.wide()!=connection || fields.wide()!=(host?1u:0u)) return false;
        const auto n=fields.wide(),ack=fields.wide();
        fields.end();
        if(n<=received || ack>sent || ack<echo) return false;
        received=n;
        if(ack>echo) { echo=ack; lastReply=now; }
        return true;
    } catch(const std::invalid_argument&) { return false; }
}
int Channel::ReceiveMessagesOnChannel(int channel,SteamNetworkingMessage_t** out,int count) {
    if(stopped || !remote || channel!=net::Channel || count!=1 || !out) return -1;
    // Limit the number of control frames consumed in a single engine call.
    for(unsigned i=0;i<8;++i) {
        int n=client.messages().ReceiveMessagesOnChannel(channel,out,1);
        if(n!=1 || !*out) return n;
        auto& m=**out;
        if(m.m_nChannel!=channel || m.m_identityPeer.GetSteamID64()!=remote ||
           !m.m_pData || m.m_cbSize<1 || m.m_cbSize>160) return 1;
        Bytes data(static_cast<const char*>(m.m_pData),size_t(m.m_cbSize));
        const bool ended=starts(data,stop);
        if(!ended && !starts(data,beat)) return 1;
        const bool quit=ended && data==mark(stop,session,connection,!host);
        if(!ended) pulse(data);
        m.Release();
        *out=nullptr;
        if(quit) return -1;
    }
    return 0;
}
bool Channel::step(bool linked) {
    if(sendError) return false;
    if(!linked) return true;
    if(stopped || !remote || !connection) return false;
    if(!watching) {
        watching=true;
        lastSent=lastReply=now;
        return true;
    }
    if(now-lastReply>=timeout) return false;
    if(now-lastSent<interval) return true;
    if(sent==UINT64_MAX) return false;
    auto packet=mark(beat,session,connection,host)+" "+std::to_string(++sent)+" "+std::to_string(received);
    lastSent=now;
    return raw(packet);
}
void Channel::bye(bool map) {
    if(stopped || !remote) return;
    if(map && connection && serial) {
        raw("LEAVE28 "+std::to_string(session)+" "+std::to_string(connection)+" "+
            std::to_string(serial)+(host?" 0":" 1"));
    } else raw(mark(stop,session,connection,host));
}

// Callback memory belongs to Steam and may become invalid immediately.
// Copy only bounded, relevant messages and the exact local screen/session
// tags at dispatch. The game loop drains them after SteamAPI_RunCallbacks.
struct Runtime::Inbox final : Listener {
    const std::thread::id thread=std::this_thread::get_id();
    Runtime* owner;
    std::atomic<bool> wrongThread{false};
    struct Pending {
        std::optional<ui::Frame28> screen;
        std::optional<Invite> join;
        std::optional<ui::Network28> requestFor,failureFor;
        SendRequest incoming{};
        Failure broken{};
        bool offline=false,shutdown=false;
    } events;
    explicit Inbox(Runtime& runtime):owner(&runtime) {}
    bool local() const { return thread==std::this_thread::get_id(); }
    bool live() {
        if(!local()) { wrongThread=true; return false; }
        return owner && owner->running();
    }
    void invited(const Invite& event) override {
        if(!live() || events.join || owner->controller.network() ||
           owner->controller.campaign().menu().page!=ui::Page::Closed) return;
        auto frame=owner->controller.frame();
        const auto first=event.m_rgchConnect,limit=first+sizeof(event.m_rgchConnect);
        auto end=std::find(first,limit,'\0');
        if(!frame || end==limit || !starts(Bytes(first,size_t(end-first)),external)) return;
        events.screen=frame;
        events.join=event;
    }
    void request(const SendRequest& event) override {
        if(!live() || !owner->link.remote || event.m_identityRemote.GetSteamID64()!=owner->link.remote) return;
        events.requestFor=owner->controller.network();
        events.incoming=event;
    }
    void failed(const Failure& event) override {
        if(!live() || !owner->link.remote || event.m_info.m_identityRemote.GetSteamID64()!=owner->link.remote) return;
        events.failureFor=owner->controller.network();
        events.broken=event;
    }
    void offline() override { if(live()) events.offline=true; }
    void shutdown() override { if(live()) events.shutdown=true; }
};

Runtime::Runtime(Client& api,CSteamID me,Str id,ui::Services hooks,ui::Data27 data)
    :link(api,me.ConvertToUint64(),id),
     controller(Campaign::KauravaV,link,link,me,std::move(id),std::move(hooks),std::move(data)),
     incoming(std::make_shared<Inbox>(*this)) {}
std::unique_ptr<Runtime> start(Client& api,Campaign campaign,Str build,ui::Services services,ui::Data27 data) {
    if(campaign!=Campaign::KauravaV || !services.complete() || !data || !api.online() ||
       build.size()!=64 || build.find_first_not_of("0123456789abcdef")!=Str::npos) return {};
    CSteamID me=api.local();
    if(!me.IsValid() || !me.BIndividualAccount()) return {};
    auto run=std::unique_ptr<Runtime>(new Runtime(api,me,std::move(build),std::move(services),std::move(data)));
    if(!api.subscribe(run->incoming)) return {};
    run->active=true;
    return run;
}
void Runtime::retire() {
    incoming->owner=nullptr;
    if(!active) return;
    active=false;
    link.client.unsubscribe();
    if(!link.stopped && link.remote) link.CloseChannelWithUser(net::identity(link.remote),net::Channel);
    link.clear();
}
Runtime::~Runtime() { retire(); }
bool Runtime::disconnect() {
    const auto ticket=controller.network();
    if(!ticket || !link.remote) return false;
    Failure event{};
    event.m_info.m_identityRemote=net::identity(link.remote);
    return controller.onFailure(*ticket,event);
}
bool Runtime::tick(uint64_t ms,const net::Battle20::Requester& requester) {
    if(busy || !running() || !incoming->local() || ms<time) return false;
    auto queued=std::exchange(incoming->events,Inbox::Pending{});
    if(queued.shutdown || incoming->wrongThread || link.client.local().ConvertToUint64()!=link.self) {
        close();
        return false;
    }
    Scope guard(busy);
    link.now=time=ms;
    if(queued.offline || !link.client.online()) {
        disconnect();
    } else {
        if(queued.join && queued.screen==controller.frame() && !controller.network() &&
           controller.campaign().menu().page==ui::Page::Closed && link.beginGuest(*queued.join)) {
            if(!controller.onInvite(*queued.screen,*queued.join,ms)) {
                if(!link.stopped && link.sendError)
                    link.CloseChannelWithUser(net::identity(link.remote),net::Channel);
                link.clear();
            }
        }
        if(queued.failureFor && queued.failureFor==controller.network()) {
            auto state=link.client.messages().GetSessionConnectionInfo(queued.broken.m_info.m_identityRemote,
                                                                      nullptr,nullptr);
            // A delayed callback can outlive a re-established connection.
            if(state!=k_ESteamNetworkingConnectionState_Connected)
                controller.onFailure(*queued.failureFor,queued.broken);
        }
        if(queued.requestFor) controller.onRequest(*queued.requestFor,queued.incoming);
    }
    if(!controller.tick(ms,requester)) return false;
    const auto page=controller.campaign().menu().page;
    if(controller.network()) {
        if(!link.step(page==ui::Page::Linked)) disconnect();
    } else if(page!=ui::Page::Lost) link.clear();
    return true;
}
bool Runtime::close() {
    if(!active) return true;
    if(busy || !incoming->local()) return false;
    Scope guard(busy);
    if(!closing) {
        closing=true;
        link.bye(controller.campaign().status()==ui::Status27::Map &&
                 controller.campaign().menu().page==ui::Page::Linked);
    }
    if(!controller.close()) return false;
    retire();
    return true;
}
} // namespace vc::steam33
