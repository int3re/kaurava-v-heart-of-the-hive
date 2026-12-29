#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include "steam33.hpp"
#include <steam/steam_api_flat.h>
#include <windows.h>
#include <atomic>
#include <cstring>

namespace vc::steam33 {
namespace {
constexpr AppId_t definitiveEdition=3556750;
std::atomic_flag subscribed=ATOMIC_FLAG_INIT;

// All required imports share a single list for both runtime and offline
// checks. Only the versioned public getters differ between DE and SDK 1.65.
#define K5_API33(X) X(RegisterCallback) X(UnregisterCallback) X(GetHSteamPipe) X(GetHSteamUser) \
    X(SteamUser_v023) X(SteamNetworkingMessages_SteamAPI_v002) X(ISteamUtils_GetAppID) \
    X(ISteamFriends_GetFriendCount) X(ISteamFriends_GetFriendByIndex) X(ISteamFriends_GetFriendRelationship) \
    X(ISteamFriends_GetFriendPersonaState) X(ISteamFriends_GetFriendPersonaName) \
    X(ISteamFriends_GetFriendGamePlayed) X(ISteamFriends_InviteUserToGame)
constexpr auto friends17="SteamAPI_SteamFriends_v017",friends18="SteamAPI_SteamFriends_v018";
constexpr auto utils10="SteamAPI_SteamUtils_v010",utils11="SteamAPI_SteamUtils_v011";

template<class Function> bool resolve(HMODULE module,const char* name,Function& result) {
    FARPROC pointer=GetProcAddress(module,name);
    static_assert(sizeof(pointer)==sizeof(result));
    if(!pointer) return false;
    std::memcpy(&result,&pointer,sizeof(result));
    return true;
}
struct Api {
#define FIELD33(name) decltype(&::SteamAPI_##name) name=nullptr;
    K5_API33(FIELD33)
#undef FIELD33
    decltype(&::SteamAPI_SteamFriends_v018) friends=nullptr;
    decltype(&::SteamAPI_SteamUtils_v011) utils=nullptr;

    bool attach() {
        static_assert(sizeof(void*)==8,"Windows x64 only");
        // The game owns this module. Never load, replace or release it.
        HMODULE module=GetModuleHandleW(L"steam_api64.dll");
        if(!module) return false;
#define RESOLVE33(name) if(!resolve(module,"SteamAPI_" #name,name)) return false;
        K5_API33(RESOLVE33)
#undef RESOLVE33
        if(!resolve(module,friends17,friends) && !resolve(module,friends18,friends)) return false;
        if(!resolve(module,utils10,utils) && !resolve(module,utils11,utils)) return false;
        if(!GetHSteamPipe() || !GetHSteamUser()) return false;
        auto* current=utils();
        return current && ISteamUtils_GetAppID(current)==definitiveEdition;
    }
};
} // namespace

bool compatible(const std::function<bool(const char*)>& exported) {
    if(!exported) return false;
#define CHECK33(name) if(!exported("SteamAPI_" #name)) return false;
    K5_API33(CHECK33)
#undef CHECK33
    return (exported(friends17) || exported(friends18)) && (exported(utils10) || exported(utils11));
}
#undef K5_API33

namespace detail {
// The SDK's CCallbackManual imports the registration functions at load time.
// Use the same typed CCallbackBase ABI with the two verified entry points so
// a missing platform library cannot prevent the host from starting solo.
template<class T>
class Event final : public Callback {
    using Handler=void(*)(Listener&,const T&);
    Handler deliver;
    std::shared_ptr<Listener>& target;
    void Run(void* data) override {
        if(data) {
            if(auto sink=std::atomic_load(&target)) deliver(*sink,*static_cast<T*>(data));
        }
    }
    void Run(void* data,bool failed,SteamAPICall_t) override { if(!failed) Run(data); }
    int GetCallbackSizeBytes() override { return int(sizeof(T)); }
public:
    Event(std::shared_ptr<Listener>& sink,Handler handler):Callback(T::k_iCallback),deliver(handler),target(sink) {}
};
struct Subscriptions::Slots {
    std::shared_ptr<Listener> target;
    Event<Invite> join{target,[](Listener& l,const Invite& e){ l.invited(e); }};
    Event<SendRequest> incoming{target,[](Listener& l,const SendRequest& e){ l.request(e); }};
    Event<Failure> failure{target,[](Listener& l,const Failure& e){ l.failed(e); }};
    Event<SteamServersDisconnected_t> disconnected{target,[](Listener& l,const SteamServersDisconnected_t&){ l.offline(); }};
    Event<SteamShutdown_t> shuttingDown{target,[](Listener& l,const SteamShutdown_t&){ l.shutdown(); }};
    std::array<Callback*,5> callbacks{&join,&incoming,&failure,&disconnected,&shuttingDown};
    Remove remove;
    size_t count=0;
};
Subscriptions::Subscriptions():slots(std::make_unique<Slots>()) {}
Subscriptions::~Subscriptions() { unbind(); }
bool Subscriptions::bind(std::shared_ptr<Listener> sink,const Add& add,Remove remove) {
    if(!sink || !add || !remove || slots->count) return false;
    slots->remove=std::move(remove);
    for(auto* callback:slots->callbacks) {
        if(!add(*callback)) { unbind(); return false; }
        ++slots->count;
    }
    std::atomic_store(&slots->target,std::move(sink));
    return true;
}
bool Subscriptions::unbind() {
    const bool active=slots->count!=0;
    std::atomic_store(&slots->target,std::shared_ptr<Listener>{});
    while(slots->count) slots->remove(*slots->callbacks[--slots->count]);
    slots->remove={};
    return active;
}
} // namespace detail
namespace {
class Valve final : public Client {
    Api api;
    ISteamUser& user;
    ISteamFriends* friends;
    ISteamNetworkingMessages& bus;
    Occupied busy;
    detail::Subscriptions events;
public:
    Valve(Api imports,ISteamUser& u,ISteamFriends* f,ISteamNetworkingMessages& m,Occupied occupied)
        :api(imports),user(u),friends(f),bus(m),busy(std::move(occupied)) {}
    ~Valve() override { unsubscribe(); }
    CSteamID local() override { return user.GetSteamID(); }
    bool online() override { return user.BLoggedOn() && (!busy || !busy()); }
    bool available(CSteamID id) override {
        FriendGameInfo_t info{};
        // A private activity status is not evidence that a different game
        // is running. An explicit, different AppID always vetoes the invite.
        return !api.ISteamFriends_GetFriendGamePlayed(friends,id.ConvertToUint64(),&info)
               || info.m_gameID.AppID()==definitiveEdition;
    }
    ISteamNetworkingMessages& messages() override { return bus; }
    bool subscribe(std::shared_ptr<Listener> sink) override {
        if(!sink || subscribed.test_and_set()) return false;
        if(events.bind(std::move(sink),[this](detail::Callback& event) {
            api.RegisterCallback(&event,event.type);
            return event.registered();
        },[this](detail::Callback& event){api.UnregisterCallback(&event);})) return true;
        subscribed.clear();
        return false;
    }
    void unsubscribe() override {
        if(events.unbind()) subscribed.clear();
    }
    // Never call a virtual SteamFriends018 method on a SteamFriends017
    // interface. Let the host's own flat API interpret its opaque pointer.
    int GetFriendCount(int flags) override { return api.ISteamFriends_GetFriendCount(friends,flags); }
    CSteamID GetFriendByIndex(int i,int flags) override {
        return CSteamID(api.ISteamFriends_GetFriendByIndex(friends,i,flags));
    }
    EFriendRelationship GetFriendRelationship(CSteamID who) override {
        return api.ISteamFriends_GetFriendRelationship(friends,who.ConvertToUint64());
    }
    EPersonaState GetFriendPersonaState(CSteamID who) override {
        return api.ISteamFriends_GetFriendPersonaState(friends,who.ConvertToUint64());
    }
    const char* GetFriendPersonaName(CSteamID who) override {
        return api.ISteamFriends_GetFriendPersonaName(friends,who.ConvertToUint64());
    }
    bool InviteUserToGame(CSteamID who,const char* data) override {
        return api.ISteamFriends_InviteUserToGame(friends,who.ConvertToUint64(),data);
    }
};
} // namespace
std::unique_ptr<Client> steamClient(ISteamUser& user,ISteamFriends& friends,ISteamNetworkingMessages& messages,
                                   Occupied busy) {
    Api api;
    if(!api.attach() || api.SteamUser_v023()!=&user || api.friends()!=&friends ||
       api.SteamNetworkingMessages_SteamAPI_v002()!=&messages) return {};
    return std::make_unique<Valve>(api,user,&friends,messages,std::move(busy));
}
std::unique_ptr<Client> currentSteamClient(Occupied busy) {
    Api api;
    if(!api.attach()) return {};
    auto* user=api.SteamUser_v023();
    auto* friends=api.friends();
    auto* messages=api.SteamNetworkingMessages_SteamAPI_v002();
    if(!user || !friends || !messages) return {};
    return std::make_unique<Valve>(api,*user,friends,*messages,std::move(busy));
}
} // namespace vc::steam33
