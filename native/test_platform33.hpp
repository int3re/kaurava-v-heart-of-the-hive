#pragma once
#include "steam33.hpp"
#include <deque>
#include <iostream>
#include <sstream>
#include <thread>

// Real Runtime, Menu28, Campaign27 and protocol. The only doubles are the
// externally supplied platform interfaces, movie and game callbacks.
namespace offline33 {
using namespace vc::steam33;
using vc::Campaign;
using vc::Bytes;
inline void check(bool v,const char* why) { if(!v) throw std::runtime_error(why); }
inline CSteamID user(uint32_t n) { return CSteamID(n,k_EUniversePublic,k_EAccountTypeIndividual); }
inline const Str buildTag(64,'f');
struct Parcel final : SteamNetworkingMessage_t {
    Str data;
    int& outstanding;
    Parcel(Str body,CSteamID id,int& live):SteamNetworkingMessage_t{},data(std::move(body)),outstanding(live) {
        m_pData=data.data();
        m_cbSize=int(data.size());
        m_nChannel=net::Channel;
        m_identityPeer.SetSteamID(id);
        m_pfnRelease=[](SteamNetworkingMessage_t* ptr){delete static_cast<Parcel*>(ptr);};
        ++outstanding;
    }
    ~Parcel() { --outstanding; }
};
struct Platform final : Client,ISteamNetworkingMessages {
    CSteamID me,peer;
    Platform* mate=nullptr;
    std::shared_ptr<Listener> events;
    std::map<int,CCallbackBase*> handlers;
    detail::Subscriptions hooks;
    size_t refuse=5;
    Str invitation,previous;
    std::deque<std::pair<CSteamID,Str>> packets;
    std::function<void(Str)> output;
    ESteamNetworkingConnectionState state=k_ESteamNetworkingConnectionState_None;
    int live=0;
    unsigned subscriptions=0,drops=0,invites=0,requests=0,closes=0,restarts=0,pings=0,sent=0;
    bool logged=true,availableGame=true,friendly=true,fail=false,accepted=false,silent=false;
    bool two=false,reverse=false;
    Str display="Напарник";
    explicit Platform(bool host):me(user(host?111:222)),peer(user(host?222:111)) {}
    CSteamID local() override { return me; }
    bool online() override { return logged; }
    bool known(CSteamID who) const { return who==peer || (two && who==user(333)); }
    bool available(CSteamID who) override { return known(who) && availableGame; }
    ISteamNetworkingMessages& messages() override { return *this; }
    bool subscribe(std::shared_ptr<Listener> sink) override {
        if(events || !sink) return false;
        if(!hooks.bind(sink,[this](detail::Callback& event){
                if(handlers.size()==refuse) return false;
                return handlers.emplace(event.type,&event).second;
            },[this](detail::Callback& event){
                check(handlers.erase(event.type)==1,"lost callback registration");
            })) return false;
        ++subscriptions; events=std::move(sink); return true;
    }
    void unsubscribe() override {
        check(events && hooks.unbind() && handlers.empty(),"unregister");
        events.reset(); ++drops;
    }
    template<class Event> void emit(Event value) {
        CCallbackBase* target=handlers.at(Event::k_iCallback);
        check(target->GetCallbackSizeBytes()==int(sizeof(value)),"callback ABI");
        target->Run(&value);
    }
    int GetFriendCount(int) override { return two?2:1; }
    CSteamID GetFriendByIndex(int i,int flags) override {
        check(i>=0 && i<GetFriendCount(flags),"other friend");
        return two && (i==1)!=reverse?user(333):peer;
    }
    EFriendRelationship GetFriendRelationship(CSteamID who) override {
        return friendly && known(who)?k_EFriendRelationshipFriend:k_EFriendRelationshipNone;
    }
    EPersonaState GetFriendPersonaState(CSteamID who) override {
        return known(who)?k_EPersonaStateOnline:k_EPersonaStateOffline;
    }
    const char* GetFriendPersonaName(CSteamID who) override { return who==peer?display.c_str():"Другой"; }
    bool InviteUserToGame(CSteamID who,const char* code) override {
        check(who==peer && availableGame && logged,"unapproved invite");
        invitation=code; ++invites;
        return true;
    }
    Invite join() const {
        Invite event{};
        event.m_steamIDFriend=me;
        check(invitation.size()<sizeof(event.m_rgchConnect),"invite length");
        std::copy(invitation.begin(),invitation.end(),event.m_rgchConnect);
        return event;
    }
    void request(CSteamID who) {
        SendRequest r{};
        r.m_identityRemote.SetSteamID(who);
        emit(r);
    }
    void broken(CSteamID who) {
        Failure f{};
        f.m_info.m_identityRemote.SetSteamID(who);
        emit(f);
    }
    void lost() {
        state=k_ESteamNetworkingConnectionState_ProblemDetectedLocally;
        broken(peer);
    }
    EResult SendMessageToUser(const SteamNetworkingIdentity& id,const void* data,uint32 length,
                              int flags,int channel) override {
        const int restart=k_nSteamNetworkingSend_AutoRestartBrokenSession;
        check(id.GetSteamID()==peer && channel==net::Channel && data && length &&
              (flags & ~restart)==k_nSteamNetworkingSend_Reliable,"foreign message");
        if(flags&restart) ++restarts;
        if(std::exchange(fail,false)) return k_EResultNoConnection;
        Str payload(static_cast<const char*>(data),length);
        if(payload.find("K5BEAT33 ")==0) { previous=payload; ++pings; }
        accepted=true;
        state=k_ESteamNetworkingConnectionState_Connected;
        ++sent;
        if(!silent && output) output(std::move(payload));
        else if(!silent && mate && mate->events) {
            if(!mate->accepted) mate->request(me);
            mate->packets.emplace_back(me,std::move(payload));
        }
        return k_EResultOK;
    }
    int ReceiveMessagesOnChannel(int channel,SteamNetworkingMessage_t** out,int count) override {
        check(channel==net::Channel && count==1 && out,"foreign receive");
        if(!accepted || packets.empty()) return 0;
        auto& payload=packets.front();
        *out=new Parcel(std::move(payload.second),payload.first,live);
        packets.pop_front();
        return 1;
    }
    bool AcceptSessionWithUser(const SteamNetworkingIdentity& id) override {
        check(id.GetSteamID()==peer,"foreign request");
        state=k_ESteamNetworkingConnectionState_Connected;
        accepted=true; ++requests; return true;
    }
    bool CloseSessionWithUser(const SteamNetworkingIdentity&) override {
        throw std::runtime_error("entire Steam session closed");
    }
    bool CloseChannelWithUser(const SteamNetworkingIdentity& id,int n) override {
        check(n==net::Channel && id.GetSteamID()==peer,"foreign close");
        ++closes; accepted=false; state=k_ESteamNetworkingConnectionState_None;
        packets.clear(); return true;
    }
    ESteamNetworkingConnectionState GetSessionConnectionInfo(const SteamNetworkingIdentity& id,
                    SteamNetConnectionInfo_t*,SteamNetConnectionRealTimeStatus_t*) override {
        check(known(id.GetSteamID()),"foreign status");
        return state;
    }
};
struct Film {
    ui::Input28 slot;
    std::map<Str,bool> flags;
    ui::Screen28 bind() {
        return {{
            [this](const Str& key,bool value){flags[key]=value;return true;},
            [](const Str&,const Str&){return true;}},
            [this](ui::Input28 handler){slot=std::move(handler);return true;}};
    }
    bool press(Bytes key,uint64_t time) {
        auto send=slot;
        return send && send("K5Party",key,time)==ui::Route28::Handled;
    }
    bool visible(const Str& name) { return flags["_root.K5"+name+"._visible"]; }
};
struct Seat {
    Platform client;
    Film main,map;
    Str stock;
    uint64_t session=98;
    std::unique_ptr<Runtime> run;
    ui::Services hooks() {
        return {true,true,true,true,[this](Bytes key){stock=Str(key);return true;},[this]{return ++session;}};
    }
    ui::Data27 files=[](Bytes){return Str{};};
    explicit Seat(bool host,ui::Data27 source={}):client(host) {
        if(source) files=std::move(source);
        check(!start(client,Campaign::DarkCrusade,buildTag,hooks(),files) &&
              !start(client,Campaign::Soulstorm,buildTag,hooks(),files) &&
              !start(client,Campaign::KauravaV,buildTag,{},files) &&
              !start(client,Campaign::KauravaV,buildTag,hooks(),{}) &&
              !start(client,Campaign::KauravaV,"bad",hooks(),files),"wrong activation");
        client.logged=false;
        check(!start(client,Campaign::KauravaV,buildTag,hooks(),files),"offline start");
        client.logged=true;
        for(client.refuse=0;client.refuse<5;++client.refuse)
            check(!start(client,Campaign::KauravaV,buildTag,hooks(),files) && client.handlers.empty(),
                  "partial subscription leaked");
        run=start(client,Campaign::KauravaV,buildTag,hooks(),files);
        check(run && run->running() && !start(client,Campaign::KauravaV,buildTag,hooks(),files) &&
              client.subscriptions==1 && client.events,"exclusive subscription");
        check(run->menu().attach(ui::Surface::Main,main.bind()).has_value(),"attach");
        check(main.press("ContinueCampaign",0) && main.press("Solo",0) && stock=="ContinueCampaign" &&
              !client.invites && run->menu().controlsMap(),"stock solo");
    }
    void host(const Str& raw) {
        check(main.press("LoadCampaign",1) && main.press("Host",2),"campaign");
        auto load=run->menu().loading();
        check(load && run->menu().attach(ui::Surface::Map,map.bind(),load) &&
              run->menu().mapLoaded(*load,raw,"tyranids_race"),"checkpoint");
    }
    void tick(uint64_t ms) { check(run->tick(ms) && !client.live,"tick / message leak"); }
    void finish() {
        auto stale=client.events;
        check(run->close() && run->close() && !run->running() && !client.events && client.drops==1 &&
              !main.slot && !map.slot && !client.live && !run->tick(0),"shutdown");
        run.reset();
        if(stale) { stale->offline(); stale->shutdown(); }
    }
};
} // namespace offline33
