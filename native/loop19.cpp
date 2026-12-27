// Network integration checks. No SDK runtime, account, Steam calls or game.
// Two separate processes, a loopback-only socket and synthetic friend IDs.
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <winsock2.h>
#include <ws2tcpip.h>
#include "steam19.hpp"
#include <iostream>
#include <fstream>
#include <thread>
#include <chrono>
#include <filesystem>
#include <functional>

using namespace vc::session19;
using vc::Phase;
namespace {
void check(bool ok,const char* why) { if(!ok) throw std::runtime_error(why); }
template<class Action>
void rejected(Action action) {
    try { action(); } catch(const std::invalid_argument&) { return; }
    throw std::runtime_error("expected rejection");
}
Str readFile(const std::filesystem::path& path) {
    std::ifstream input(path,std::ios::binary);
    check(input.good(),"missing fixture");
    return {std::istreambuf_iterator<char>(input),std::istreambuf_iterator<char>()};
}
CSteamID user(uint32_t n) { return CSteamID(n,k_EUniversePublic,k_EAccountTypeIndividual); }
const Peer a=user(101).ConvertToUint64(), b=user(202).ConvertToUint64(), other=user(303).ConvertToUint64();

struct Socket {
    SOCKET handle=INVALID_SOCKET;
    Socket()=default;
    Socket(const Socket&)=delete;
    void close() {
        if(handle!=INVALID_SOCKET) closesocket(handle);
        handle=INVALID_SOCKET;
    }
    ~Socket() { close(); }
    void open() {
        close();
        handle=socket(AF_INET,SOCK_STREAM,IPPROTO_TCP);
        check(handle!=INVALID_SOCKET,"socket");
    }
    static sockaddr_in local(unsigned short port) {
        sockaddr_in addr{};
        addr.sin_family=AF_INET;
        addr.sin_addr.s_addr=htonl(INADDR_LOOPBACK);
        addr.sin_port=htons(port);
        return addr;
    }
    unsigned short listenLocal() {
        open();
        auto addr=local(0);
        check(::bind(handle,reinterpret_cast<sockaddr*>(&addr),sizeof(addr))==0,"bind");
        int len=sizeof(addr);
        check(::getsockname(handle,reinterpret_cast<sockaddr*>(&addr),&len)==0 &&
              ::listen(handle,1)==0,"listen");
        return ntohs(addr.sin_port);
    }
    void limits() {
        DWORD t=12000;
        for(int opt:{SO_RCVTIMEO,SO_SNDTIMEO})
            check(setsockopt(handle,SOL_SOCKET,opt,reinterpret_cast<const char*>(&t),sizeof(t))==0,"timeout");
        BOOL enabled=TRUE;
        check(setsockopt(handle,IPPROTO_TCP,TCP_NODELAY,reinterpret_cast<const char*>(&enabled),
              sizeof(enabled))==0,"latency");
    }
    void acceptLocal(Socket& listener) {
        close();
        sockaddr_in addr{};
        int size=sizeof(addr);
        handle=::accept(listener.handle,reinterpret_cast<sockaddr*>(&addr),&size);
        check(handle!=INVALID_SOCKET && ntohl(addr.sin_addr.s_addr)==INADDR_LOOPBACK,"accept");
        limits();
    }
    void dial(unsigned short port) {
        open();
        auto addr=local(port);
        check(::connect(handle,reinterpret_cast<sockaddr*>(&addr),sizeof(addr))==0,"connect");
        limits();
    }
    void transfer(char* buffer,size_t size,bool writing) {
        while(size) {
            // Fragment headers and bodies to exercise short writes and reads.
            int cap=static_cast<int>(std::min<size_t>(size,writing?197:107));
            int n=writing ? ::send(handle,buffer,cap,0) : ::recv(handle,buffer,cap,0);
            check(n>0,"peer disconnected or timed out");
            size-=n; buffer+=n;
        }
    }
    void put(Str payload) {
        check(!payload.empty() && payload.size()<=MaxPacket,"send length");
        uint32_t length=htonl(uint32_t(payload.size()));
        transfer(reinterpret_cast<char*>(&length),4,true);
        transfer(payload.data(),payload.size(),true);
    }
    Str get() {
        uint32_t header=0;
        transfer(reinterpret_cast<char*>(&header),4,false);
        size_t length=ntohl(header);
        check(length>0 && length<=MaxPacket,"receive length");
        Str payload(length,'\0');
        transfer(payload.data(),length,false);
        return payload;
    }
};

struct Friends {
    Peer remote;
    Socket& socket;
    bool allow=true;
    EFriendRelationship GetFriendRelationship(CSteamID who) const {
        return allow && who.ConvertToUint64()==remote?k_EFriendRelationshipFriend:k_EFriendRelationshipNone;
    }
    bool InviteUserToGame(CSteamID who,const char* code) {
        check(who.ConvertToUint64()==remote && remote==b,"wrong invitation target");
        socket.put(code);
        return true;
    }
};

struct Message {
    Str text;
    int m_nChannel=Channel;
    SteamNetworkingIdentity m_identityPeer;
    int m_cbSize;
    const void* m_pData;
    int& count;
    Message(Str s,Peer sender,int& total):text(std::move(s)),m_identityPeer(identity(sender)),
            m_cbSize(int(text.size())),m_pData(text.data()),count(total) { ++count; }
    void Release() { --count; delete this; }
};
struct Messages {
    Peer remote;
    Socket socket;
    int outstanding=0;
    bool armed=false,drop=false,duplicate=false;
    Str buffered;
    Peer sender;
    size_t maps=0,maxCompact=0;
    int delay=0;
    explicit Messages(Peer id):remote(id),sender(id) {}
    bool AcceptSessionWithUser(const SteamNetworkingIdentity& id) { return id.GetSteamID64()==remote; }
    bool CloseChannelWithUser(const SteamNetworkingIdentity& id,int channel) {
        check(channel==Channel && id.GetSteamID64()==remote,"wrong session closed");
        socket.close(); return true;
    }
    EResult SendMessageToUser(const SteamNetworkingIdentity& id,const void* bytes,uint32 length,int flags,int channel) {
        check(channel==Channel && flags==k_nSteamNetworkingSend_Reliable &&
              id.GetSteamID64()==remote,"unsupported transport mode");
        Str s(static_cast<const char*>(bytes),length);
        if(s.rfind("INV17 ",0)==0) {
            ++maps;
            check(s.find(hex("DATASGFI"))==Str::npos,"save metadata sent");
        }
        if(s.rfind("STATE17 ",0)==0) {
            check(s.find(hex("Relic Chunky"))==Str::npos,"resent map");
            maxCompact=std::max(maxCompact,s.size());
        }
        if(drop) { drop=false; return k_EResultOK; }
        if(delay) std::this_thread::sleep_for(std::chrono::milliseconds(delay));
        socket.put(s);
        if(duplicate) { duplicate=false; socket.put(s); }
        return k_EResultOK;
    }
    int ReceiveMessagesOnChannel(int channel,Message** out,int count) {
        check(channel==Channel && count==1,"wrong receive channel");
        if(!armed) return 0;
        armed=false;
        auto s=buffered.empty()?socket.get():std::exchange(buffered,{});
        *out=new Message(std::move(s),sender,outstanding);
        return 1;
    }
};
using Endpoint=SteamEndpoint<Messages,Friends,Message>;

void pumpOne(Endpoint& link,Messages& net,std::vector<Move>& events) {
    net.armed=true;
    check(link.tick([&](const Move& move){ events.push_back(move); }),"tick failed");
    check(net.outstanding==0 && !net.armed,"message lifetime");
}
void paired(Endpoint& peer,Messages& pipe,std::vector<Move>& moves) {
    pumpOne(peer,pipe,moves); pumpOne(peer,pipe,moves);
    check(peer.ready(),"unpaired");
}

void host(const Str& build,const std::filesystem::path& fixtures,int rounds) {
    Socket listener;
    std::cout<<listener.listenLocal()<<std::endl;
    Messages pipe(b);
    pipe.socket.acceptLocal(listener);
    Friends friends{b,pipe.socket};
    Endpoint ep(pipe,friends,user(101));
    auto map=readFile(fixtures/"first.cmp");
    auto battle=readFile(fixtures/"city.sav");
    auto next=readFile(fixtures/"second.cmp");
    auto masts=readFile(fixtures/"masts.sav");
    check(!ep.inviteFriend(other,100,build,map),"unexpected friend");
    check(ep.inviteFriend(b,100,build,map),"invitation failed");
    check(!ep.inviteFriend(b,101,build,map),"second guest");
    SteamNetworkingMessagesSessionRequest_t request{};
    request.m_identityRemote=identity(other);
    check(!ep.request(request),"accepted stranger");
    request.m_identityRemote=identity(b);
    check(ep.request(request),"expected guest");
    std::vector<Move> moves;
    auto& leader=*ep.leader();
    auto tick=[&]{ pumpOne(ep,pipe,moves); };
    auto publish=[&]{ check(ep.publish(),"publish"); };
    pipe.buffered="JOIN19 "+invite(leader.parties());
    pipe.sender=other; tick(); pipe.sender=b;
    check(!ep.ready() && pipe.maps==0,"map disclosure");
    paired(ep,pipe,moves);
    auto summary=[&]{ return leader.view().serial; };
    auto serial=summary();
    pipe.buffered="START"; tick();
    check(summary()==serial && !leader.begin(masts,4,{{10,4},{11,4}}),"unauthorised start");
    check(leader.begin(battle,4,{{14,4},{90,7},{11,4},{13,4},{12,4}}),"city");
    check(!leader.localMove(12,1,1) && leader.localMove(11,2,9).has_value(),"local authority");
    check(leader.spawn({15,4},1) && leader.retire({14,4}),"new units");
    publish();
    // Drop a state reply. Two deliveries of the same order must emit one event.
    pipe.drop=true;
    tick(); tick();
    check(moves.size()==1 && moves[0].squad==15 && moves[0].x==123 && moves[0].z==77,"duplicate move");
    pipe.delay=1;
    for(int i=0;i<rounds;++i) {
        tick();
        check(moves.size()==size_t(i)+2 && moves.back().sequence==uint64_t(i+1) &&
              moves.back().squad==12 && moves.back().x==uint32_t(i%255),"ordered moves");
    }
    pipe.delay=0;
    check(pipe.socket.get()=="reconnect","rejoin requested");
    uint64_t before=leader.view().applied;
    auto obsolete=encode(Order{100,leader.view().connection,leader.view().revision,leader.view().fingerprint,
                            1,15,4,leader.view().rows.at(15).epoch,2,goal(4,4)});
    ep.disconnected();
    pipe.socket.acceptLocal(listener);
    check(ep.retry(),"host retry");
    paired(ep,pipe,moves);
    pipe.buffered=obsolete; tick();
    check(leader.view().applied==before && leader.view().starts==1,"replayed after reconnect");
    tick();
    check(moves.back().sequence==2 && moves.back().squad==15,"continued sequence");
    check(leader.finish(),"finish"); publish();
    check(!leader.advance(map) && leader.advance(next),"advance"); publish();
    tick();
    check(ep.ready() && leader.begin(masts,4,{{11,4},{12,4}}),"masts"); publish();
    tick();
    check(moves.back().sequence==1 && moves.back().squad==12 && moves.back().z==254,"new battle order");
    check(leader.view().starts==2 && moves.size()==size_t(rounds)+3 && pipe.maps==3,"unexpected final state");
    check(pipe.socket.get()=="done","guest completion");
    std::cout<<"HOST OK starts=2 moves="<<moves.size()<<" maps="<<pipe.maps
             <<" largestState="<<pipe.maxCompact<<" connection="<<leader.view().connection<<std::endl;
    ep.leave();
}

void guest(const Str& build,unsigned short port,int rounds) {
    Messages pipe(a);
    pipe.socket.dial(port);
    Friends friends{a,pipe.socket};
    Endpoint ep(pipe,friends,user(202));
    Str text=pipe.socket.get();
    GameRichPresenceJoinRequested_t event{};
    check(text.size()<sizeof(event.m_rgchConnect),"oversized invitation");
    std::copy(text.begin(),text.end(),event.m_rgchConnect);
    event.m_steamIDFriend=user(303);
    check(!ep.acceptedInvite(event,build),"wrong host");
    event.m_steamIDFriend=user(101);
    check(!ep.acceptedInvite(event,Str(64,'f')),"wrong content");
    check(ep.acceptedInvite(event,build),"acceptance");
    auto& p=*ep.partner();
    std::vector<Move> moves;
    auto tick=[&]{ pumpOne(ep,pipe,moves); };
    paired(ep,pipe,moves);
    check(p.view().phase==Phase::Map && mapOnly(p.view().raw).target==34,"wrong strategy");
    tick();
    check(p.view().phase==Phase::Fight && p.view().rows.size()==5 && !p.view().rows.count(90),
         "missing roster or enemy included");
    check(!ep.order(90,1,1) && !ep.order(11,1,1) && !ep.order(14,1,1) &&
          !ep.order(12,255,1),"control over other units");
    pipe.duplicate=true;
    check(ep.order(15,123,77),"spawned squad");
    tick();
    check(p.view().rows.at(15).sequence==1,"lost ack");
    for(int i=0;i<rounds;++i) {
        check(ep.order(12,i%255,12),"march"); tick();
        check(p.view().rows.at(12).sequence==uint64_t(i+1),"unexpected confirmation");
    }
    Str previous=p.view().line(p.parties(),true);
    pipe.socket.put("reconnect");
    ep.disconnected();
    check(!ep.order(15,4,4),"order offline");
    pipe.socket.dial(port);
    check(ep.retry(),"retry");
    paired(ep,pipe,moves);
    pipe.buffered=previous; tick();
    check(p.view().connection==2 && p.view().starts==1,"wrong generation");
    check(ep.order(15,120,36),"after resume"); tick();
    check(p.view().rows.at(15).sequence==2,"lost progress");
    tick(); check(p.view().phase==Phase::AwaitingGame && !ep.order(12,1,1),"unconfirmed map");
    paired(ep,pipe,moves);
    check(p.view().phase==Phase::Map && mapOnly(p.view().raw).target==35 &&
          p.view().connection==3 && p.view().rows.empty(),"wrong second territory");
    tick();
    check(ep.order(12,0,254),"second fight"); tick();
    check(p.view().starts==2 && p.view().rows.at(12).sequence==1 && moves.empty(),"client state diverged");
    pipe.socket.put("done");
    std::cout<<"GUEST OK starts=2 connection=3 last=1"<<std::endl;
    ep.leave();
}

void audit(const Str& build) {
    Str encoded;
    size_t count=0;
    Link link{100,a,b,build,"tyranids_race"};
    while(std::getline(std::cin,encoded)) {
        auto map=bytes(encoded);
        Leader leader(link,map);
        Partner p(accepted(a,b,build,invite(link)));
        std::optional<Move> move;
        auto raw=leader.receive(b,p.join(),move);
        rejected([&]{ p.receive(other,raw); });
        rejected([&]{ p.receive(a,raw+"xx"); });
        auto ack=p.receive(a,raw);
        auto state=leader.receive(b,ack,move);
        p.receive(a,state);
        check(p.ready() && leader.ready() && p.view().fingerprint==mapOnly(map).digest &&
              p.view().raw.find("DATASGFI")==Str::npos,"bad sanitization");
        ++count;
    }
    check(count>0,"empty corpus");
    std::cout<<"MAPS OK "<<count<<std::endl;
}
}
int main(int argc,char** argv) {
    try {
        check(argc>=3,"mode required");
        Str mode=argv[1],build=argv[2];
        if(mode=="audit") { audit(build); return 0; }
        check(argc==5,"arguments");
        int rounds=std::stoi(argv[4]);
        check(rounds>=1 && rounds<=1000,"rounds");
        WSADATA wsa{};
        check(WSAStartup(MAKEWORD(2,2),&wsa)==0,"Winsock");
        if(mode=="host") host(build,std::filesystem::u8path(argv[3]),rounds);
        else if(mode=="guest") guest(build,static_cast<unsigned short>(std::stoi(argv[3])),rounds);
        else throw std::invalid_argument("bad mode");
        WSACleanup();
        return 0;
    } catch(const std::exception& e) {
        std::cerr<<e.what()<<std::endl;
        return 1;
    }
}
