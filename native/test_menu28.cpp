// Diagnostic binary only. Message queues and typed event structures stand in
// for Steam. No client, sockets, OS input or access to live profiles.
#include "menu28.hpp"
#include <algorithm>
#include <deque>
#include <iostream>
#include <sstream>
#include <stdexcept>

namespace {
using namespace vc::party21;
using vc::Campaign;
using vc::Bytes;
void require(bool ok,const char* why) { if(!ok) throw std::runtime_error(why); }
CSteamID user(uint32_t n) { return CSteamID(n,k_EUniversePublic,k_EAccountTypeIndividual); }
const Peer a=user(101).ConvertToUint64(),b=user(202).ConvertToUint64(),other=user(303).ConvertToUint64();
const Str buildLabel(64,'f');
constexpr auto Main=Surface::Main,Map=Surface::Map;
constexpr auto Yes=Route28::Handled,No=Route28::Rejected;
Str hexLine() {
    Str text,result;
    require(bool(std::getline(std::cin,text)) && text.size()%2==0 && text.size()<2097152,"fixture");
    for(size_t i=0;i<text.size();i+=2)
        result.push_back(static_cast<char>(std::stoi(text.substr(i,2),nullptr,16)));
    return result;
}
struct Controls {
    std::map<Str,Str> names;
    Controls() {
        Str line,key;
        require(bool(std::getline(std::cin,line)),"missing AVM1 actions");
        std::istringstream input(line);
        while(input>>key) {
            auto split=key.find('/');
            require(split!=Str::npos && names.emplace(key.substr(split+1),key.substr(0,split)).second,
                    "invalid AVM1 command");
        }
    }
};

struct Directory {
    struct Person { Peer id; Str name; bool online=true; };
    std::vector<Person> people;
    bool send=true;
    Peer to=0;
    unsigned attempts=0;
    Str invitation;
    const Person* find(CSteamID who) const {
        for(auto& row:people) if(row.id==who.ConvertToUint64()) return &row;
        return nullptr;
    }
    int GetFriendCount(int flags) const {
        require(flags==k_EFriendFlagImmediate,"unsupported friends filter");
        return int(people.size());
    }
    CSteamID GetFriendByIndex(int i,int flags) const {
        require(i>=0 && i<GetFriendCount(flags),"bad friend index");
        return CSteamID(people.at(i).id);
    }
    EFriendRelationship GetFriendRelationship(CSteamID who) const {
        return find(who)?k_EFriendRelationshipFriend:k_EFriendRelationshipNone;
    }
    EPersonaState GetFriendPersonaState(CSteamID who) const {
        auto row=find(who);
        return row && row->online?k_EPersonaStateOnline:k_EPersonaStateOffline;
    }
    const char* GetFriendPersonaName(CSteamID who) const {
        auto row=find(who);
        return row?row->name.c_str():"";
    }
    bool InviteUserToGame(CSteamID who,const char* code) {
        ++attempts;
        to=who.ConvertToUint64(); invitation=code;
        return send;
    }
};
struct Packet {
    Str wire;
    SteamNetworkingIdentity m_identityPeer;
    int m_nChannel=Channel,m_cbSize;
    const void* m_pData;
    int& count;
    Packet(Str data,Peer from,int& live)
        :wire(std::move(data)),m_identityPeer(identity(from)),m_cbSize(int(wire.size())),
         m_pData(wire.data()),count(live) { ++count; }
    void Release() { --count; delete this; }
};
struct Mail {
    Peer remote;
    Mail* otherEnd=nullptr;
    unsigned dropped=0,accepted=0,departures=0;
    Str lastExit;
    Peer spoof=0;
    bool drop=false;
    int outstanding=0;
    std::deque<Str> waiting;
    explicit Mail(Peer id):remote(id) {}
    bool AcceptSessionWithUser(const SteamNetworkingIdentity& id) {
        if(id.GetSteamID64()!=remote) return false;
        ++accepted;
        return true;
    }
    bool CloseChannelWithUser(const SteamNetworkingIdentity& id,int channel) {
        require(id.GetSteamID64()==remote && channel==Channel,"wrong peer closed");
        waiting.clear(); return true;
    }
    EResult SendMessageToUser(const SteamNetworkingIdentity& id,const void* bytes,uint32 length,int flags,int channel) {
        require(id.GetSteamID64()==remote && flags==k_nSteamNetworkingSend_Reliable &&
                channel==Channel && otherEnd && length,"bad send");
        if(Bytes(static_cast<const char*>(bytes),length).substr(0,8)=="LEAVE28 ") {
            ++departures;
            lastExit.assign(static_cast<const char*>(bytes),length);
        }
        if(drop) { drop=false; ++dropped; }
        else otherEnd->waiting.emplace_back(static_cast<const char*>(bytes),length);
        return k_EResultOK;
    }
    int ReceiveMessagesOnChannel(int channel,Packet** out,int count) {
        require(channel==Channel && count==1,"wrong channel");
        if(waiting.empty()) return 0;
        *out=new Packet(std::move(waiting.front()),spoof?spoof:remote,outstanding);
        spoof=0;
        waiting.pop_front();
        return 1;
    }
};

using Client=Menu28<Mail,Directory,Packet>;
struct Film {
    const Controls& actions;
    std::map<Str,bool> flags;
    std::map<Str,Str> text;
    Str failOn;
    Input28 slot;
    unsigned writes=0,registrations=0;
    bool online=true;
    explicit Film(const Controls& controls):actions(controls) {}
    Screen28 driver() {
        return {{
            [this](const Str& name,bool value){
                ++writes;
                if(name==failOn) return false;
                if(name=="_root.K5Ready" && value) require(bool(slot),"armed before registration");
                flags[name]=value; return true;
            },
            [this](const Str& name,const Str& value){
                ++writes;
                if(name==failOn) return false;
                text[name]=value; return true;
            }},
            [this](Input28 handler){
                ++registrations;
                if(!online && handler) return false;
                slot=std::move(handler); return true;
            }};
    }
    Route28 press(const Str& key,uint64_t when) const {
        auto listener=slot;
        require(bool(listener) && actions.names.count(key),"command missing in GFX");
        return listener(actions.names.at(key),key,when);
    }
    void visible(Str screen) const {
        bool linked=screen=="Linked" || screen=="Confirm";
        auto expected="_root.K5"+screen+"._visible";
        unsigned n=0;
        for(auto& kv:flags) if(kv.first!="_root.K5Ready" && kv.second) {
            ++n;
            require(kv.first==expected || (linked && kv.first=="_root.K5Linked._visible") ||
                    (screen=="Linked" && kv.first=="_root.K5Exit._visible"),"wrong layer");
        }
        require(n==(linked?2u:screen.empty()?0u:1u),"overlay count");
    }
    void empty() const {
        require(!slot,"listener remained on a retired movie");
        for(auto& entry:flags) require(!entry.second,"visible retired field");
        for(auto& entry:text) require(entry.second.empty(),"retained player name");
    }
};

enum class Loading { Later, FirstMovie, FirstMap, Cancel, Reject, Throw };
struct Seat {
    const Str& checkpoint;
    Film main,map;
    Directory friends;
    Mail bus;
    std::unique_ptr<Client> client;
    std::optional<Movie28> mainId,mapId;
    std::optional<Load28> mark;
    Loading way=Loading::Later;
    uint64_t sessions=97;
    unsigned launches=0;
    Str path;
    bool nested=false;
    Seat(const Controls& first,const Controls& second,const Str& stock,bool guest=false,
         Campaign selected=Campaign::KauravaV,int missing=0)
        :checkpoint(stock),main(first),map(second),bus(guest?a:b) {
        friends.people={{bus.remote,guest?"Ведущий":"Север"}};
        Services services{missing!=1,missing!=2,missing!=3,missing!=4,
                          [this](Bytes arg){return launch(arg);},[this]{return ++sessions;}};
        if(missing==5) services.stock={};
        if(missing==6) services.freshSession={};
        Data27 source=[](Bytes){return Str{};};
        if(missing==7) source={};
        client=std::make_unique<Client>(selected,bus,friends,guest?user(202):user(101),
                                        buildLabel,std::move(services),std::move(source));
    }
    bool launch(Bytes arg) {
        ++launches; path=Str(arg); mark=client->loading();
        auto listener=main.slot;
        nested=listener && listener("K5Party","Solo",10000)==No;
        if(!mark) return way!=Loading::Reject;
        if(way==Loading::Throw) throw std::runtime_error("engine refusal");
        if(way==Loading::Reject) return false;
        if(way==Loading::Cancel) return client->loadCancelled(*mark);
        if(way==Loading::FirstMovie) return attachMap() && fill();
        if(way==Loading::FirstMap) return fill() && attachMap();
        return true;
    }
    void start() {
        mainId=client->attach(Main,main.driver());
        require(mainId && main.flags["_root.K5Ready"],"main registration");
    }
    bool attachMap() {
        mapId=client->attach(Map,map.driver(),mark);
        return mapId.has_value();
    }
    bool fill() { return client->mapLoaded(mark.value(),checkpoint,"tyranids_race"); }
    void host(uint64_t ms=1) {
        start();
        require(main.press("NewCampaign",ms)==Yes && main.press("Host",ms+1)==Yes && mark,
                "host campaign launch");
        if(way==Loading::Later) require(attachMap() && fill(),"map delivery");
    }
    void close() {
        require(client->close(),"session cleanup");
        main.empty(); map.empty();
        require(!client->frame() && !client->network() && client->controlsMap(),"stock not released");
    }
};

void launchers(const Controls& first,const Controls& second,const Str& stock,const Str& kronus) {
    for(auto route:{Campaign::DarkCrusade,Campaign::Soulstorm,Campaign::WinterAssault,Campaign::Tartarus}) {
        Seat off(first,second,stock,false,route);
        require(!off.client->attach(Main,off.main.driver()) && !off.main.writes && !off.main.registrations &&
                off.client->controlsMap(),"stock module intercepted");
        require(off.client->command({},"ButtonClicked","ContinueCampaign",1)==Route28::Pass,
                "stock command swallowed");
    }
    auto dc=vc::inspect(kronus,Campaign::DarkCrusade);
    require(dc.place==vc::Place::Strategy && dc.territories==25,"Kronus strategy");
    try { (void)vc::inspect(kronus,Campaign::KauravaV); require(false,"Kronus entered K5"); }
    catch(const std::invalid_argument&) {}
    for(int missing=1;missing<=7;++missing) {
        Seat absent(first,second,stock,false,Campaign::KauravaV,missing);
        require(!absent.client->attach(Main,absent.main.driver()) && absent.client->controlsMap(),
                "incomplete setup armed");
        absent.main.empty();
    }
    for(auto name:{"NewCampaign","ContinueCampaign","LoadCampaign"}) {
        Seat h(first,second,stock);
        h.start();
        auto old=h.main.slot;
        auto stale=h.client->frame().value();
        require(old("PlaySound","MetaMap/FE_MMSFX_button_click",3)==Route28::Pass &&
                old("ButtonClicked",name,3)==Route28::Pass &&
                old("K5Party","not-a-button",3)==No && !h.launches,"unrelated command");
        require(h.main.press(name,4)==Yes && h.client->blocksTurns(),"mode selection");
        h.main.visible("Mode");
        require(h.client->command(stale,"K5Party","Host",5)==No &&
                old("K5Party","Solo",5)==No && !h.launches,"stale mode click");
        require(h.main.press("Cancel",5)==Yes && !h.launches,"mode cancellation");
        require(h.main.press(name,7)==Yes && h.main.press("Solo",6)==No &&
                h.main.press("Solo",8)==Yes && h.launches==1 && h.path==name &&
                h.nested && !h.mark && !h.friends.attempts && h.client->controlsMap(),"solo route");
        h.main.visible("");
        h.close();
        h.client.reset();
        require(old("K5Party",name,99)==No,"callback after destruction");
    }
    for(auto mode:{Loading::FirstMap,Loading::FirstMovie,Loading::Later}) {
        Seat h(first,second,stock);
        h.way=mode; h.host();
        h.main.empty(); h.map.visible("Roster");
        require(h.launches==1 && h.nested && !h.client->loading() && !h.fill() &&
                !h.client->loadCancelled(h.mark.value()) && !h.friends.attempts,"loading replay");
        const auto old=*h.mapId;
        auto obsolete=h.map.slot;
        require(h.attachMap() && !h.client->detach(old) &&
                obsolete("K5Party","Invite",10)==No,"old movie accepted");
        require(h.map.press("Cancel",11)==Yes && !h.friends.attempts &&
                h.client->controlsMap(),"roster solo fallback");
        h.close();
    }
    for(auto mode:{Loading::Reject,Loading::Cancel,Loading::Throw}) {
        Seat h(first,second,stock);
        h.start();h.way=mode;
        require(h.main.press("LoadCampaign",1)==Yes,"mode page");
        require(h.main.press("Host",2)==(mode==Loading::Cancel?Yes:No) &&
                !h.client->loading() && h.client->controlsMap(),"stock refusal");
        h.main.visible(""); h.close();
    }
    Seat h(first,second,stock);
    h.start();
    require(h.main.press("NewCampaign",1)==Yes && h.main.press("Host",2)==Yes,"loading");
    auto old=*h.mark;
    require(h.client->loadCancelled(old) && h.main.press("ContinueCampaign",3)==Yes &&
            h.main.press("Host",4)==Yes,"second load");
    require(!h.client->mapLoaded(old,stock,"tyranids_race") && !h.client->loadCancelled(old) &&
            !h.client->attach(Map,h.map.driver(),old) && !h.map.writes,"old map delivered");
    require(h.fill() && h.attachMap(),"map before film");
    h.map.visible("Roster"); h.close();
    for(int caseId=0;caseId<3;++caseId) {
        Seat bad(first,second,stock);
        bad.start();
        require(bad.main.press("ContinueCampaign",1)==Yes && bad.main.press("Host",2)==Yes &&
                bad.attachMap(),"notice setup");
        require(!bad.client->mapLoaded(*bad.mark,caseId==0?kronus:caseId==1?"truncated":stock,
                                     caseId==2?"ork_race":"tyranids_race"),"invalid save invited");
        bad.map.visible("Notice");
        require(!bad.friends.attempts && bad.map.press("Cancel",3)==Yes &&
                bad.client->controlsMap(),"notice fallback");
        bad.close();
    }
}


void roster(const Controls& first,const Controls& second,const Str& checkpoint) {
    for(auto field:{"_root.K5Confirm._visible","_root.K5Exit._visible",
                    "_root.K5Joining.Title.text","_root.K5Ready","subscription"}) {
        Seat h(first,second,checkpoint);
        h.main.failOn=field;
        if(h.main.failOn=="subscription") h.main.online=false;
        require(!h.client->attach(Main,h.main.driver()) && h.client->controlsMap(),"incomplete movie");
        h.main.empty();
    }
    Seat h(first,second,checkpoint);
    h.friends.people.clear();
    h.host();
    h.map.visible("Empty");
    h.friends.people={{other,"<Пост>    2"},{b,"Пост 1"},{a,"Self"},{b,"Duplicate"},
                      {user(400).ConvertToUint64(),"Offline",false}};
    require(h.map.press("Refresh",3)==Yes,"refresh roster");
    const auto title="_root.K5Roster.Title.text",detail="_root.K5Roster.Detail.text";
    require(h.map.text[title]=="Пост 1" && h.map.text[detail].find("1 / 2")!=Str::npos,"wrong roster");
    auto earlier=h.map.slot;
    require(h.map.press("Next",4)==Yes && h.map.text[title]=="Пост 2" &&
            earlier("K5Party","Invite",5)==No && !h.friends.attempts,"stale friend");
    require(h.map.press("Prev",5)==Yes && h.map.text[title]=="Пост 1","previous choice");
    h.friends.people[1].online=false;
    require(h.map.press("Invite",6)==No && !h.friends.attempts &&
            h.map.text[title]=="Пост 2","offline contact");
    h.friends.people[0].name="Смена";
    require(h.map.press("Invite",7)==No && !h.friends.attempts &&
            h.map.text[title]=="Смена","renamed contact");
    h.friends.people={{b,"Смена"}};
    earlier=h.map.slot;
    require(h.map.press("Refresh",8)==Yes && earlier("K5Party","Invite",9)==No &&
            !h.friends.attempts,"same label changed recipient");
    h.friends.send=false;
    require(h.map.press("Invite",10)==No && !h.client->network() && h.friends.attempts==1,
            "delivery failure");
    h.friends.send=true;
    earlier=h.map.slot;
    require(h.map.press("Invite",11)==Yes && earlier("K5Party","Invite",12)==No &&
            h.friends.attempts==2 && h.friends.to==b && h.map.text[title].empty(),"duplicate invite");
    h.map.visible("Waiting");
    const auto writes=h.map.writes;
    require(h.client->tick(90010) && h.map.writes==writes && h.client->tick(90011) &&
            !h.client->network() && !h.client->tick(90010),"expiry or stale tick");
    h.map.visible("Notice");
    require(h.map.press("Cancel",90012)==Yes && h.client->controlsMap(),"timeout solo");
    h.close();
    Seat broken(first,second,checkpoint);
    broken.host();
    auto stale=broken.map.slot;
    broken.map.failOn="_root.K5Waiting.Detail.text";
    require(broken.map.press("Invite",3)==No && !broken.client->network() &&
            !broken.client->frame() && broken.client->controlsMap() &&
            stale("K5Party","Invite",4)==No && broken.friends.attempts==1,"failed repaint kept party");
    broken.map.empty();
}

void pair(const Controls& first,const Controls& second,const Str& stock,const Str& target,bool drop,bool guestLeaves) {
    Seat h(first,second,stock),g(first,second,stock,true);
    h.bus.otherEnd=&g.bus;g.bus.otherEnd=&h.bus;
    h.host();g.start();
    require(h.map.press("Invite",3)==Yes && h.friends.attempts==1 &&
            h.friends.to==b && h.client->network(),"expected one invitation");
    GameRichPresenceJoinRequested_t welcome{};
    welcome.m_steamIDFriend=CSteamID(a);
    require(h.friends.invitation.size()<sizeof(welcome.m_rgchConnect),"bad invitation");
    std::copy(h.friends.invitation.begin(),h.friends.invitation.end(),welcome.m_rgchConnect);
    auto previous=g.client->frame().value();
    require(g.main.press("LoadCampaign",1)==Yes && g.main.press("Cancel",2)==Yes &&
            !g.client->onInvite(previous,welcome,3),"stale guest acceptance");
    auto guestMenu=g.client->frame().value();
    auto forged=welcome;
    forged.m_steamIDFriend=CSteamID(other);
    require(!g.client->onInvite(guestMenu,forged,3),"unknown host");
    forged=welcome;
    std::fill(std::begin(forged.m_rgchConnect),std::end(forged.m_rgchConnect),'X');
    require(!g.client->onInvite(guestMenu,forged,3),"unterminated invite");
    g.bus.drop=drop;
    require(g.client->onInvite(guestMenu,welcome,4) && !g.client->onInvite(guestMenu,welcome,5) &&
            g.client->network() && g.client->blocksTurns(),"acceptance");
    auto request=[](Client& side,Network28 tag,Peer peer) {
        SteamNetworkingMessagesSessionRequest_t event{};
        event.m_identityRemote=identity(peer);
        return side.onRequest(tag,event);
    };
    auto fail=[](Client& side,Network28 tag,Peer peer) {
        SteamNetworkingMessagesSessionFailed_t event{};
        event.m_info.m_identityRemote=identity(peer);
        return side.onFailure(tag,event);
    };
    auto hostNet=*h.client->network(),guestNet=*g.client->network();
    require(!request(*h.client,guestNet,b) && !request(*h.client,hostNet,other) &&
            request(*h.client,hostNet,b) && request(*g.client,guestNet,a) &&
            !fail(*h.client,hostNet,other) && h.bus.accepted==1,"network origin");
    uint64_t now=100;
    auto pump=[&] {
        now+=55;
        require(h.client->tick(now) && g.client->tick(now),"tick");
        require(!h.bus.outstanding && !g.bus.outstanding,"packet leak");
    };
    if(drop) {
        for(int i=0;i<12;++i) pump();
        require(g.bus.dropped==1 && h.client->blocksTurns() && g.client->blocksTurns() &&
                !h.client->campaign().overview(),"lost join advanced");
        require(fail(*g.client,guestNet,a) && !g.client->network() &&
                g.main.press("Retry",++now)==Yes,"retry dropped request");
        require(!request(*g.client,guestNet,a) && !fail(*g.client,guestNet,a),
                "old link after retry");
        guestNet=*g.client->network();
    }
    auto agree=[&] {
        for(int i=0;i<6;++i) pump();
        auto left=h.client->campaign().overview(),right=g.client->campaign().overview();
        require(left && right && left->digest==right->digest &&
                left->digest==vc::inspect(stock,Campaign::KauravaV).digest,"strategic state");
        require(h.client->controlsMap() && !g.client->controlsMap() &&
                !g.client->campaign().save() && !g.client->campaign().ticket() &&
                h.client->campaign().ticket() && h.friends.attempts==1 && !g.friends.attempts,
                "ownership at map");
        h.map.visible("Linked"); g.main.visible("Linked");
    };
    agree();
    const auto tag=h.client->campaign().ticket().value();
    auto packet=[](Turn27 turn,bool fromGuest) {
        // The confirmation publishes a new serial AFTER both endpoints
        // have seen the matching INV17 / ACK17 handshake.
        return "LEAVE28 "+std::to_string(turn.session)+" "+std::to_string(turn.connection)+
               " "+std::to_string(turn.serial-1)+(fromGuest?" 1":" 0");
    };
    h.bus.waiting.push_back(packet(tag,false));
    g.bus.waiting.push_back(packet(tag,true));
    h.bus.waiting.push_back(packet(tag,true)+" ");
    g.bus.waiting.push_back(packet(tag,false)+"x");
    auto otherSerial=tag; ++otherSerial.serial;
    h.bus.waiting.push_back(packet(otherSerial,true));
    g.bus.waiting.push_back(packet(otherSerial,false));
    pump();
    h.bus.spoof=other; g.bus.spoof=other;
    h.bus.waiting.push_back(packet(tag,true));
    g.bus.waiting.push_back(packet(tag,false));
    pump();
    require(h.client->controlsMap() && g.client->campaign().overview() &&
            !h.bus.departures && !g.bus.departures,"wrong departure sender");
    auto committed=h.client->campaign().save();
    require(committed && h.client->refresh() && h.client->blocksTurns() &&
            h.map.press("AskLeave",++now)==No && !h.map.flags["_root.K5Exit._visible"] &&
            h.client->campaign().saveCancelled(*committed) && h.client->refresh(),"save barrier");
    require(h.map.press("AskLeave",++now)==Yes && h.client->blocksTurns(),"confirm leave");
    h.map.visible("Confirm");
    auto leaving=h.map.slot;
    require(h.map.press("Keep",++now)==Yes && leaving("K5Party","Leave",++now)==No &&
            h.client->controlsMap(),"stale confirmation");
    require(g.main.press("AskLeave",++now)==Yes && g.main.press("Cancel",++now)==No,
            "guest confirmation");
    auto oldExit=g.main.slot;
    require(fail(*h.client,hostNet,b) && fail(*g.client,guestNet,a),"failure callbacks");
    h.map.visible("Lost");g.main.visible("Lost");
    require(oldExit("K5Party","Leave",++now)==No && !h.client->network() &&
            !g.client->network(),"confirmation survived disconnect");
    require(h.map.press("Retry",++now)==Yes && g.main.press("Retry",++now)==Yes &&
            !request(*h.client,hostNet,b) && !fail(*g.client,guestNet,a) &&
            !fail(*h.client,hostNet,b),"old failure ended new link");
    hostNet=*h.client->network();guestNet=*g.client->network();
    agree();
    const auto back=h.client->campaign().ticket().value();
    require(back.connection>tag.connection,"missing new generation");
    h.bus.waiting.push_back(packet(tag,true));
    g.bus.waiting.push_back(packet(tag,false));
    pump();
    require(h.client->controlsMap() && g.client->campaign().overview(),"stale reconnect departure");
    auto oldButton=h.map.slot;
    require(h.client->campaign().prepare(back,target) && h.client->refresh() &&
            oldButton("K5Party","AskLeave",++now)==No && h.client->blocksTurns(),"old map command");
    for(int i=0;i<5;++i) pump();
    const auto resumed=h.client->campaign().ticket().value();
    require(resumed.connection>back.connection && g.client->campaign().overview()->target==32,
            "new checkpoint not agreed");
    h.bus.waiting.push_back(packet(back,true));
    g.bus.waiting.push_back(packet(back,false));
    pump();
    require(h.client->controlsMap() && g.client->campaign().overview(),"stale previous map departure");
    auto& owner=guestLeaves?g:h;
    auto& exit=guestLeaves?g.main:h.map;
    if(drop && guestLeaves) {
        committed=h.client->campaign().save();
        require(committed && h.client->refresh(),"start concurrent save");
    }
    require(exit.press("AskLeave",++now)==Yes && exit.press("Leave",++now)==Yes &&
            !owner.client->network() && owner.client->controlsMap() &&
            !owner.client->campaign().overview(),"explicit departure");
    exit.visible("");
    auto& remaining=guestLeaves?h:g;
    require(owner.bus.departures==1 && !remaining.bus.departures &&
            owner.bus.lastExit==packet(resumed,guestLeaves),"wrong departure stamp");
    pump();
    if(drop && guestLeaves) {
        require(h.client->network() && h.client->blocksTurns() &&
                h.client->campaign().saveCancelled(*committed) && h.client->refresh(),
                "departure interrupted strategic save");
    }
    auto& notice=guestLeaves?h.map:g.main;
    notice.visible("Notice");
    require(remaining.client->blocksTurns() && !remaining.client->network() &&
            !remaining.client->campaign().overview() &&
            !fail(*remaining.client,guestLeaves?hostNet:guestNet,guestLeaves?b:a),
            "remote leave notification");
    require(notice.press("Cancel",++now)==Yes && remaining.client->controlsMap(),
            "remaining player stuck");
    require(!g.client->onInvite(*g.client->frame(),welcome,++now),"accepted invite replay");
    require(h.friends.attempts==1 && g.launches==0 && h.launches==1,
            "unexpected send or campaign dispatch");
    const Str oldExitPacket=owner.bus.lastExit;
    h.close();g.close();
    h.host(++now); ++now;
    g.start();
    require(h.map.press("Invite",++now)==Yes && h.friends.attempts==2 &&
            h.friends.invitation.size()<sizeof(welcome.m_rgchConnect),"second invite");
    welcome={}; welcome.m_steamIDFriend=CSteamID(a);
    std::copy(h.friends.invitation.begin(),h.friends.invitation.end(),welcome.m_rgchConnect);
    require(g.client->onInvite(*g.client->frame(),welcome,++now),"second acceptance");
    for(int i=0;i<6;++i) pump();
    const auto fresh=h.client->campaign().ticket().value();
    require(fresh.session!=resumed.session,"session reused");
    remaining.bus.waiting.push_back(oldExitPacket);
    auto stale=fresh;stale.session=resumed.session;
    remaining.bus.waiting.push_back(packet(stale,guestLeaves));
    pump();
    require(h.client->controlsMap() && g.client->campaign().overview(),"stale prior session departure");
    owner.bus.drop=true;
    require(exit.press("AskLeave",++now)==Yes && exit.press("Leave",++now)==Yes &&
            owner.client->controlsMap(),"lost leave kept local player");
    require(fail(*remaining.client,*remaining.client->network(),guestLeaves?b:a) &&
            notice.press("Cancel",++now)==Yes,"fallback to platform disconnect");
    h.close();g.close();
}

void legacy(const Controls& first,const Controls& second,const Str& stock,bool oldHost) {
    // The unmodified 0.27 endpoint must continue to parse its own packets
    // and ignore the optional exit message until notified by the platform.
    Seat modern(first,second,stock,oldHost);
    Directory friends;
    friends.people={{oldHost?b:a,"Peer"}};
    Mail mail(oldHost?b:a);
    mail.otherEnd=&modern.bus; modern.bus.otherEnd=&mail;
    Services hooks{true,true,true,true,[](Bytes){return true;},[]{return uint64_t(811);}};
    Campaign27<Mail,Directory,Packet> old(mail,friends,CSteamID(oldHost?a:b),buildLabel,hooks,
                                         [](Bytes){return Str{};});
    if(oldHost) {
        modern.start();
        require(old.command(Main,"K5Party","NewCampaign",1) && old.command(Main,"K5Party","Host",2) &&
                old.mapLoaded(stock,"tyranids_race") && old.command(Map,"K5Party","Invite",3),"host 27");
    } else {
        modern.host();
        require(modern.map.press("Invite",3)==Yes,"host 28");
    }
    const auto& code=oldHost?friends.invitation:modern.friends.invitation;
    GameRichPresenceJoinRequested_t accepted{};
    accepted.m_steamIDFriend=CSteamID(a);
    require(code.size()<sizeof(accepted.m_rgchConnect),"legacy invitation");
    std::copy(code.begin(),code.end(),accepted.m_rgchConnect);
    require(oldHost?modern.client->onInvite(*modern.client->frame(),accepted,4):
                    old.onInvite(Main,accepted,4),"legacy join");
    for(unsigned i=5;i<14;++i)
        require(old.tick(i) && modern.client->tick(i),"legacy exchange");
    require(old.overview() && modern.client->campaign().overview(),"different client versions");
    Film& source=oldHost?modern.main:modern.map;
    require(source.press("AskLeave",15)==Yes && source.press("Leave",16)==Yes &&
            modern.bus.departures==1 && old.tick(17) && old.overview() &&
            !mail.outstanding && mail.waiting.empty(),"legacy leave handling");
    SteamNetworkingMessagesSessionFailed_t fail{};
    fail.m_info.m_identityRemote=identity(oldHost?b:a);
    old.onFailure(fail);
    require(old.menu().page==Page::Lost && old.command(oldHost?Map:Main,"K5Party","Cancel",18) &&
            old.controlsMap() && old.close(),"legacy fallback");
    modern.close();
}
} // namespace

int main() {
    try {
        Controls first,second;
        auto map=hexLine(),kronus=hexLine(),target=hexLine();
        launchers(first,second,map,kronus);
        roster(first,second,map);
        for(bool drop:{false,true}) for(bool guest:{false,true}) pair(first,second,map,target,drop,guest);
        for(bool oldHost:{false,true}) legacy(first,second,map,oldHost);
        std::cout<<"MENU28 OK sessions=10 launchers=3 exits=10 retries=10 loss=6 legacy=2 kronus=25"<<std::endl;
        return 0;
    } catch(const std::exception& e) {
        std::cerr<<e.what()<<std::endl;
        return 1;
    }
}
