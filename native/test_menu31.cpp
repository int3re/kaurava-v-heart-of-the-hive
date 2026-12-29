#include "menu31.hpp"
#include <deque>
#include <iostream>
#include <sstream>

// Instantiate the production signatures as well as the offline test doubles.
template class vc::kronus31::Menu<>;
namespace {
using namespace vc::kronus31;
using vc::Bytes;
using vc::Campaign;
using vc::expect;
Str hex(Bytes data) {
    constexpr char digits[]="0123456789abcdef";
    Str out;
    out.reserve(2*data.size());
    for(unsigned char c:data) { out+=digits[c>>4]; out+=digits[c&15]; }
    return out;
}
Str unhex(Bytes data) {
    auto number=[](char c) {
        if(c>='0' && c<='9') return c-'0';
        expect(c>='a' && c<='f',"hex digit");
        return c-'a'+10;
    };
    expect(!(data.size()%2),"hex length");
    Str out;
    out.reserve(data.size()/2);
    for(size_t i=0;i<data.size();i+=2) out+=static_cast<char>(number(data[i])*16+number(data[i+1]));
    return out;
}
Str fetch(const Str& path) {
    std::cout<<"GET "<<path<<std::endl;
    Str line;
    expect(bool(std::getline(std::cin,line)),"missing local asset");
    return unhex(line);
}
template<class T> T get(std::istream& line) {
    T value;
    expect(bool(line>>value),"missing field");
    return value;
}
CSteamID user(uint32_t n) { return CSteamID(n,k_EUniversePublic,k_EAccountTypeIndividual); }
struct Friends {
    CSteamID peer;
    Str code;
    bool valid=true,online=true,invite=true;
    explicit Friends(CSteamID who):peer(who) {}
    int GetFriendCount(int) const { return 1; }
    CSteamID GetFriendByIndex(int,int) const { return peer; }
    EFriendRelationship GetFriendRelationship(CSteamID who) const {
        return valid && who==peer?k_EFriendRelationshipFriend:k_EFriendRelationshipNone;
    }
    EPersonaState GetFriendPersonaState(CSteamID) const { return online?k_EPersonaStateOnline:k_EPersonaStateOffline; }
    const char* GetFriendPersonaName(CSteamID) const { return "$<Игрок>  один"; }
    bool InviteUserToGame(CSteamID who,const char* data) {
        if(!valid || !invite || who!=peer) return false;
        code=data;
        return true;
    }
};
struct Packet {
    Str body;
    SteamNetworkingIdentity m_identityPeer;
    int m_nChannel,m_cbSize;
    const void* m_pData;
    int& count;
    Packet(Str data,Peer id,int channel,int& n):body(std::move(data)),m_identityPeer(vc::session19::identity(id)),
        m_nChannel(channel),m_cbSize(int(body.size())),m_pData(body.data()),count(n) { ++count; }
    void Release() { --count; delete this; }
};
struct Bus {
    Peer remote;
    int live=0;
    bool fail=false;
    std::deque<Str> out;
    Str inbound;
    int source=0;
    explicit Bus(CSteamID who):remote(who.ConvertToUint64()) {}
    bool AcceptSessionWithUser(const SteamNetworkingIdentity& id) { return id.GetSteamID64()==remote; }
    bool CloseChannelWithUser(const SteamNetworkingIdentity& id,int n) {
        expect(id.GetSteamID64()==remote && n==channel31,"close");
        inbound.clear();
        return true;
    }
    EResult SendMessageToUser(const SteamNetworkingIdentity& id,const void* bytes,uint32 length,int flags,int n) {
        expect(id.GetSteamID64()==remote && n==channel31 && flags==k_nSteamNetworkingSend_Reliable,"wire");
        if(fail) { fail=false; return k_EResultFail; }
        out.emplace_back(static_cast<const char*>(bytes),length);
        return k_EResultOK;
    }
    int ReceiveMessagesOnChannel(int n,Packet** message,int size) {
        expect(n==channel31 && size==1,"read");
        if(inbound.empty()) return 0;
        *message=new Packet(std::exchange(inbound,{}),source==1?user(303).ConvertToUint64():remote,
                            source==2?vc::session19::Channel:channel31,live);
        return 1;
    }
};
using Controller=Menu<Bus,Friends,Packet>;
using Surface=ui::Surface;
using Page=ui::Page;
Str result(bool ok) { return ok?"OK":"REJECT"; }
struct Harness {
    k::Catalog db{fetch};
    Friends contacts;
    Bus bus;
    CSteamID self;
    ui::Input28 clicks,old;
    ui::Movie28 movie{};
    ui::Load28 ticket{};
    ui::Network28 link{},stale{};
    uint64_t serial=990,time=0;
    std::map<Str,Str> fields;
    Str launch,fail,sync,race;
    unsigned submitted=0;
    bool actual=true,allow=true;
    Controller menu;
    k::Submit orders=[this](const k::Move& cmd){
        if(!std::exchange(allow,true)) return false;
        submitted=cmd.squad;
        return true;
    };
    ui::Services services() {
        return {true,true,true,true,[this](Bytes name){
            launch=name;
            auto id=menu.loading();
            if(id) ticket=*id;
            if(id && !sync.empty()) {
                auto body=std::exchange(sync,{});
                expect(attach(Surface::Map) && menu.mapLoaded(ticket,body,race),"synchronous");
            }
            return actual;
        },[this](){return ++serial;}};
    }
    ui::Screen28 screen() {
        return {{
            [this](const Str& name,bool value){
                expect(name.find("_root.DC")==0,"K5 write");
                fields[name]=value?"1":"0";
                return fail!=name;
            },
            [this](const Str& name,const Str& value){
                expect(name.find("_root.DC")==0,"K5 label");
                fields[name]=value;
                return name!=fail;
            }},
            [this](ui::Input28 handler) {
                clicks=std::move(handler);
                return fail!="listen";
            }};
    }
    bool attach(Surface surface) {
        auto id=menu.attach(surface,screen(),surface==Surface::Map?std::optional<ui::Load28>{ticket}:std::nullopt);
        if(id) movie=*id;
        return id.has_value();
    }
    explicit Harness(bool lead):contacts(user(lead?202:101)),bus(contacts.peer),self(user(lead?101:202)),
        menu(Campaign::DarkCrusade,bus,contacts,self,Str(64,'c'),services(),db) {
        for(auto route:{Campaign::KauravaV,Campaign::Soulstorm,Campaign::Tartarus,Campaign::WinterAssault}) {
            Controller wrong(route,bus,contacts,self,Str(64,'c'),services(),db);
            expect(!wrong.attach(Surface::Main,screen()) && !clicks && fields.empty(),"other campaign");
        }
        auto partial=services();
        partial.guestView=false;
        Controller fallback(Campaign::DarkCrusade,bus,contacts,self,Str(64,'c'),partial,db);
        expect(!fallback.attach(Surface::Main,screen()) && !clicks && fields.empty(),"missing guest");
        std::cout<<"READY "<<db.stamp()<<std::endl;
    }
    bool tick(uint64_t ms) {
        bool ok=menu.tick(ms,orders);
        if(bus.live) throw std::runtime_error("unreleased message");
        return ok;
    }
    Str execute(std::istream& line) {
        auto read=[&](){return get<Str>(line);};
        auto word=[&](){return get<uint32_t>(line);};
        auto op=read();
        if(auto token=menu.network()) link=*token;
        const auto id=menu.frame().value_or(ui::Frame28{});
        const auto phase=menu.state();
        if(op=="CLOSE") {
            bus.out.clear();
            bool ok=menu.close();
            bus.out.clear(); contacts.code.clear(); submitted=0; launch.clear();
            return result(ok);
        }
        if(op=="ATTACH") return result(attach(read()=="main"?Surface::Main:Surface::Map));
        if(op=="DETACH") return result(menu.detach(movie));
        if(op=="FAIL") { fail=read(); return "OK"; }
        if(op=="SYNC") { race=read(); sync=unhex(read()); return "OK"; }
        if(op=="STOCK") return launch.empty()?"NONE":launch;
        if(op=="RECORD") { old=clicks; stale=link; return "OK"; }
        if(op=="TRIGGER" || op=="STALE") {
            auto sender=op=="STALE"?old:clicks;
            if(!sender) return "REJECT";
            const auto name=read(),arg=read();
            auto out=sender(name,arg,time);
            if(out==ui::Route28::Pass) return "PASS";
            return result(out==ui::Route28::Handled);
        }
        if(op=="PAGE") {
            constexpr const char* pages[]={"Closed","Mode","Loading","Roster","Empty","Waiting",
                                           "Joining","Linked","Lost","Notice"};
            return Str(pages[static_cast<unsigned>(menu.menu().page)])+(menu.controlsMap()?" 1":" 0");
        }
        if(op=="VALUE") {
            auto it=fields.find("_root.DC"+read());
            return it==fields.end()?"-":it->second.empty()?"EMPTY":hex(it->second);
        }
        if(op=="SELECT") return result(menu.selectedRace(ticket,read()));
        if(op=="LOAD" || op=="LATE") {
            auto army=read();
            return result(menu.mapLoaded(op=="LATE"?ui::Load28{}:ticket,unhex(read()),army));
        }
        if(op=="ABORT") return result(menu.loadCancelled(ticket));
        if(op=="CODE") return contacts.code.empty()?"NONE":contacts.code;
        if(op=="JOIN" || op=="SPOOF") {
            GameRichPresenceJoinRequested_t event{};
            event.m_steamIDFriend=op=="JOIN"?contacts.peer:user(404);
            Str code=read();
            expect(code.size()<sizeof(event.m_rgchConnect),"invite length");
            std::copy(code.begin(),code.end(),event.m_rgchConnect);
            return result(menu.onInvite(id,event,time));
        }
        if(op=="PULL") {
            if(bus.out.empty()) return "NONE";
            auto text=hex(bus.out.front());
            bus.out.pop_front();
            return text;
        }
        if(op=="GIVE") { bus.source=int(word()); bus.inbound=unhex(read()); return result(tick(time)); }
        if(op=="TICK") { time+=word(); return result(tick(time)); }
        if(op=="BEFORE") return result(tick(time-1));
        if(op=="FAILSEND") { bus.fail=true; return "OK"; }
        if(op=="FRIEND") { contacts.valid=word()!=0; return "OK"; }
        if(op=="ONLINE") { contacts.online=word()!=0; return "OK"; }
        if(op=="INVITE") { contacts.invite=word()!=0; return "OK"; }
        if(op=="REQUEST") {
            SteamNetworkingMessagesSessionRequest_t event{};
            event.m_identityRemote=vc::session19::identity(word()?bus.remote:user(303).ConvertToUint64());
            return result(menu.onRequest(link,event));
        }
        if(op=="LOST" || op=="EXPIRED") {
            SteamNetworkingMessagesSessionFailed_t event{};
            event.m_info.m_identityRemote=vc::session19::identity(word()?bus.remote:user(303).ConvertToUint64());
            return result(menu.onFailure(op=="LOST"?link:stale,event));
        }
        if(op=="STATE") {
            if(!phase) return "WAIT";
            std::ostringstream data;
            data<<phase->serial<<' '<<phase->token<<' '<<phase->map;
            data<<(phase->phase==vc::Phase::Map?" MAP":" FIGHT");
            data<<' '<<phase->cinematic;
            for(auto& row:phase->grants) data<<' '<<row.first<<'/'<<row.second.owner<<'/'<<row.second.epoch;
            return data.str();
        }
        if(op=="BATTLE") {
            auto province=read();
            auto route=static_cast<k::Route>(word());
            auto army=read(),commander=db.race(army).commander;
            return result(menu.battle(link,province,route,unhex(read()),army,4,{{10,4,commander},{11,4,"troops"},
                {12,4,"troops"},{13,2,"enemy"}},true));
        }
        if(op=="PLAY") return result(menu.units(link,false,{},{{{14,4,"troops"},1}}));
        if(op=="KILL") return result(menu.units(link,false,{11},{}));
        if(op=="REFUSE") { allow=false; return "OK"; }
        if(op=="NEXT") {
            auto squad=word();
            return std::to_string(menu.nextOrder(squad,word()));
        }
        if(op=="ORDER") {
            k::Move command{word(),0,0,k::Action::Stop};
            auto epoch=word();
            return result(menu.order(link,command,epoch,word(),orders));
        }
        if(op=="SEEN") return std::to_string(submitted);
        if(op=="RESTORE") return result(menu.restored(link,unhex(read())));
        return "REJECT";
    }
};
} // namespace
int main(int argc,char** argv) {
    std::ios::sync_with_stdio(false);
    if(argc!=2) return 2;
    try {
        Harness test(Str(argv[1])=="host");
        Str line;
        while(std::getline(std::cin,line)) {
            if(line=="QUIT") return test.menu.close()?0:1;
            std::istringstream input(line);
            try { std::cout<<test.execute(input)<<std::endl; }
            catch(const std::invalid_argument&) { std::cout<<"REJECT"<<std::endl; }
        }
    } catch(const std::exception& e) { std::cerr<<e.what()<<std::endl; return 3; }
    return 4;
}
