#pragma once
#include "menu28.hpp"
#include <memory>

// This bridge is linked by the game. It does not initialize Steam, run its
// callback loop, create a lobby, load a module or own the engine's Lua state.
namespace vc::steam33 {
namespace ui=party21;
namespace net=session19;
using net::Peer;
using net::Str;
using SendRequest=SteamNetworkingMessagesSessionRequest_t;
using Failure=SteamNetworkingMessagesSessionFailed_t;
using Invite=GameRichPresenceJoinRequested_t;

// The SDK owns the source memory only until the callback returns.
struct Listener {
    virtual ~Listener()=default;
    virtual void invited(const Invite&)=0;
    virtual void request(const SendRequest&)=0;
    virtual void failed(const Failure&)=0;
    virtual void offline()=0;
    virtual void shutdown()=0;
};

namespace detail {
// The same typed SDK callbacks are exercised by the offline event source.
// The source only registers/unregisters them. The callbacks own no API data.
struct Callback : CCallbackBase {
    const int type;
    explicit Callback(int id):type(id) {}
    bool registered() const { return (m_nCallbackFlags&k_ECallbackFlagsRegistered)!=0; }
};
class Subscriptions {
    struct Slots;
    std::unique_ptr<Slots> slots;
public:
    using Add=std::function<bool(Callback&)>;
    using Remove=std::function<void(Callback&)>;
    Subscriptions();
    ~Subscriptions();
    bool bind(std::shared_ptr<Listener>,const Add&,Remove);
    bool unbind();
};
} // namespace detail

// This narrow boundary keeps the production Menu28, transport and callback
// queue identical for the offline test and the Steam-backed game client.
struct Client {
    virtual ~Client()=default;
    virtual CSteamID local()=0;
    virtual bool online()=0;
    virtual bool available(CSteamID)=0;
    virtual ISteamNetworkingMessages& messages()=0;
    virtual bool subscribe(std::shared_ptr<Listener>)=0;
    virtual void unsubscribe()=0;
    virtual int GetFriendCount(int)=0;
    virtual CSteamID GetFriendByIndex(int,int)=0;
    virtual EFriendRelationship GetFriendRelationship(CSteamID)=0;
    virtual EPersonaState GetFriendPersonaState(CSteamID)=0;
    virtual const char* GetFriendPersonaName(CSteamID)=0;
    virtual bool InviteUserToGame(CSteamID,const char*)=0;
};

// All three interfaces must be from the same initialized game client.
// The caller owns them, and releases the returned client before Steam shutdown.
using Occupied=std::function<bool()>;
std::unique_ptr<Client> steamClient(ISteamUser&,ISteamFriends&,ISteamNetworkingMessages&,Occupied busy={});
std::unique_ptr<Client> currentSteamClient(Occupied busy={});
// For preflight checks with a read-only list of the host's public exports.
bool compatible(const std::function<bool(const char*)>& exported);

class Channel {
    Client& client;
    const Peer self;
    const Str build;
    Peer remote=0;
    uint64_t session=0,connection=0,serial=0;
    uint64_t now=0,sent=0,received=0,echo=0,lastSent=0,lastReply=0;
    bool host=false,stopped=true,watching=false,sendError=false,owned=false;
    void bind(const net::Link&,bool);
    bool free(Peer) const;
    void record(Bytes);
    bool raw(Bytes);
    bool pulse(Bytes);
    bool beginGuest(Invite&);
    bool step(bool linked);
    void bye(bool map);
    void clear();
    friend class Runtime;
public:
    static constexpr uint64_t interval=3000,timeout=15000;
    Channel(Client&,Peer,Str);
    Channel(const Channel&)=delete;
    Channel& operator=(const Channel&)=delete;
    bool AcceptSessionWithUser(const SteamNetworkingIdentity&);
    bool CloseChannelWithUser(const SteamNetworkingIdentity&,int);
    EResult SendMessageToUser(const SteamNetworkingIdentity&,const void*,uint32,int,int);
    int ReceiveMessagesOnChannel(int,SteamNetworkingMessage_t**,int);
    int GetFriendCount(int flags) { return client.GetFriendCount(flags); }
    CSteamID GetFriendByIndex(int i,int flags) { return client.GetFriendByIndex(i,flags); }
    EFriendRelationship GetFriendRelationship(CSteamID id) { return client.GetFriendRelationship(id); }
    EPersonaState GetFriendPersonaState(CSteamID id) { return client.GetFriendPersonaState(id); }
    const char* GetFriendPersonaName(CSteamID id) { return client.GetFriendPersonaName(id); }
    bool InviteUserToGame(CSteamID,const char*);
};
using Menu=ui::Menu28<Channel,Channel,SteamNetworkingMessage_t>;

class Runtime {
    struct Inbox;
    Channel link;
    Menu controller;
    std::shared_ptr<Inbox> incoming;
    uint64_t time=0;
    bool active=false,busy=false,closing=false;
    Runtime(Client&,CSteamID,Str,ui::Services,ui::Data27);
    friend std::unique_ptr<Runtime> start(Client&,Campaign,Str,ui::Services,ui::Data27);
    bool disconnect();
    void retire();
public:
    Runtime(const Runtime&)=delete;
    Runtime& operator=(const Runtime&)=delete;
    ~Runtime();
    Menu& menu() { return controller; }
    bool running() const { return active && !closing; }
    // Call once per campaign step AFTER the game's existing Steam callback
    // pump. Use the same monotonic clock as screen events, excluding suspend.
    bool tick(uint64_t ms,const net::Battle20::Requester& requester={});
    // Before releasing the screen, Lua VM or Steam interfaces. If cleanup
    // reports a transient failure keep the VM alive and retry close().
    bool close();
};

std::unique_ptr<Runtime> start(Client&,Campaign,Str build,ui::Services,ui::Data27);
} // namespace vc::steam33
