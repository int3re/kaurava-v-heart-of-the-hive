#pragma once
#include "front21.hpp"
#include "session29.hpp"
#include <charconv>

// DXP2 alone. Steam owns the transport and authenticates senders. A checksum
// here matches local catalogues and invite fields, never a user's identity.
namespace vc::kronus31 {
namespace k=kronus29;
namespace ui=party21;
using k::Peer;
using k::Str;
inline constexpr int channel31=0x444331;
inline constexpr size_t packetLimit=k::wire::maxMap+256;
static_assert(packetLimit<k_cbMaxSteamNetworkingSocketsMessageSizeSend);

inline Str description(const k::Link& pair,const k::Catalog& db,Bytes build) {
    pair.validate(db);
    return "dc31|"+std::to_string(pair.session)+"|"+std::to_string(pair.host)+"|"+
           std::to_string(pair.guest)+"|"+std::to_string(db.stamp())+"|"+pair.army+"|"+Str(build);
}

template<class Messages=ISteamNetworkingMessages,class Friends=ISteamFriends,class Message=SteamNetworkingMessage_t>
class Endpoint {
    const k::Catalog& db;
    Messages& net;
    Friends& contacts;
    const Peer self;
    Peer remote=0;
    k::Link pair{};
    Str chosen;
    std::optional<k::Leader> h;
    std::optional<k::Partner> g;
    std::set<std::pair<Peer,uint64_t>> used;
    std::map<uint32_t,uint64_t> accepted;
    std::map<uint32_t,uint64_t> outstanding;
    uint64_t generation=0,stamp=0,now=0,last=0,beat=0;
    bool enabled=false,linked=false,arrived=false,preparing=false;
    struct Release { void operator()(Message* message) const { message->Release(); } };

    void begin(k::Link info,const Str& code) {
        pair=std::move(info);
        remote=self==pair.host?pair.guest:pair.host;
        stamp=digest(code);
        generation=1;
        last=beat=now;
        enabled=true;
        linked=arrived=preparing=false;
    }
    void reset() {
        disconnected();
        h.reset(); g.reset(); chosen.clear(); pair={};
        accepted.clear(); outstanding.clear();
        remote=0;
    }
    bool send(Bytes record) {
        if(!enabled || record.size()<4 || record.size()>packetLimit-28) return false;
        Str payload="D31P";
        for(auto n:{pair.session,generation,stamp}) k::wire::wide(payload,n);
        payload.append(record);
        if(net.SendMessageToUser(session19::identity(remote),payload.data(),static_cast<uint32>(payload.size()),
                                 k_nSteamNetworkingSend_Reliable,channel31)==k_EResultOK) return true;
        disconnected();
        return false;
    }
    Str mark(Bytes tag) const { return k::wire::mark(tag,pair,*view()); }
    // CampaignHost accepts strictly consecutive serials per squad. Keep only
    // orders that actually entered the simulation. Never replay a move to
    // discover whether it ran before a disconnection.
    uint64_t counter(uint32_t id) const {
        auto it=accepted.find(id);
        return it==accepted.end()?0:it->second;
    }
    Str snapshot() {
        for(auto it=accepted.begin();it!=accepted.end();) {
            if(view()->grants.count(it->first)) ++it;
            else it=accepted.erase(it);
        }
        Str out=mark("D31S");
        k::wire::word(out,accepted.size());
        for(const auto& entry:accepted) {
            k::wire::word(out,entry.first);
            k::wire::wide(out,entry.second);
        }
        return out;
    }
    bool restore(Bytes body) {
        if(preparing || !view()->serial || body.substr(0,28)!=mark("D31S")) return false;
        Reader input{body.substr(28)};
        const auto count=input.number();
        if(count>view()->grants.size() || input.tail.size()!=12*size_t(count)) return false;
        std::map<uint32_t,uint64_t> data;
        for(uint32_t i=0;i<count;++i) {
            auto unit=input.number();
            auto serial=k::wire::wide(input);
            if(!view()->grants.count(unit) || !serial || !data.emplace(unit,serial).second) return false;
        }
        if(!send(mark("D31A"))) return false;
        if(!linked) {
            accepted=std::move(data);
            outstanding.clear();
            linked=true;
        }
        return true;
    }
    bool submit(Bytes body,const k::Submit& orders) {
        if(!ready() || body.size()!=56 || body.substr(0,28)!=mark("D29M")) return false;
        Reader input{body.substr(28)};
        auto id=input.number();
        input.take(12);
        const auto epoch=input.number();
        const auto seq=k::wire::wide(input);
        auto it=view()->grants.find(id);
        if(it==view()->grants.end() || it->second.owner!=1 || it->second.epoch!=epoch ||
           !seq || seq!=counter(id)+1) return false;
        if(h->remoteMove(remote,body,orders)) accepted[id]=seq;
        Str out=mark("D31K");
        k::wire::word(out,id);
        k::wire::wide(out,seq);
        k::wire::wide(out,counter(id));
        return send(out);
    }
    bool receipt(Bytes body) {
        if(!ready() || body.size()!=48 || body.substr(0,28)!=mark("D31K")) return false;
        Reader input{body.substr(28)};
        auto id=input.number();
        auto attempted=k::wire::wide(input);
        auto committed=k::wire::wide(input);
        if(!outstanding.count(id) || attempted!=counter(id)+1 ||
           (committed!=attempted && committed!=counter(id))) return false;
        if(committed==attempted) accepted[id]=committed;
        outstanding.erase(id);
        return true;
    }
    bool receive(Bytes frame,const k::Submit& orders) {
        Reader in{frame};
        if(in.take(4)!="D31P" || k::wire::wide(in)!=pair.session) return false;
        const auto seq=k::wire::wide(in);
        if(k::wire::wide(in)!=stamp) return false;
        const auto body=in.tail,tag=body.substr(0,4);
        const bool hello=body==(h?"D31J":"D31H");
        if(seq!=generation) {
            if(seq<generation || !hello) return false;
            generation=seq;
            linked=false;
        }
        if(hello) {
            // A rejoin never starts the campaign over. If a proposal is
            // pending, repeat exactly that proposal or its commit.
            if(g) return send("D31J");
            return send(h->ready()?snapshot():h->retry());
        }
        if(!arrived && h) return false;
        if(body==mark("D31X") && ready() && view()->phase==Phase::Map) {
            reset();
            return true;
        }
        if(tag=="D31B") return linked && body==mark(tag);
        if(h) {
            if(tag=="D29M") return submit(body,orders);
            if(tag=="D29A") return send(h->acknowledge(remote,body));
            if(tag=="D29R") {
                if(!h->ready()) h->complete(remote,body);
                else if(body!=mark(tag)) return false;
                return send(snapshot());
            }
            if(tag=="D31A" && h->ready() && body==mark(tag)) {
                linked=true;
                return true;
            }
        } else {
            if(tag=="D29P") {
                const auto ack=g->prepare(remote,body);
                preparing=true;
                linked=false;
                return send(ack);
            }
            if(tag=="D29C") {
                const auto receipt=g->commit(remote,body);
                preparing=false;
                return send(receipt);
            }
            if(tag=="D31S") return restore(body);
            if(tag=="D31K") return receipt(body);
        }
        return false;
    }
public:
    Endpoint(const k::Catalog& data,Messages& messages,Friends& friends,CSteamID local)
        :db(data),net(messages),contacts(friends),self(local.ConvertToUint64()) {}
    Endpoint(k::Catalog&&,Messages&,Friends&,CSteamID)=delete;
    const k::Leader* leader() const { return h?&*h:nullptr; }
    const k::Partner* partner() const { return g?&*g:nullptr; }
    const k::View* view() const { return h?&h->view():g?&g->view():nullptr; }
    bool connected() const { return enabled; }
    uint64_t cycle() const { return generation; }
    bool ready() const { return enabled && linked && (h?h->ready():g.has_value()); }
    void time(uint64_t ms) { now=ms; }

    Str checkpoint(Bytes save,Bytes race) {
        const auto& army=db.race(race);
        Str stored=k::portable(save);
        chosen=army.name;
        return stored;
    }
    bool inviteFriend(Peer who,uint64_t id,const Str& build,Bytes save) {
        if(remote || self==who || !id || chosen.empty() || !session19::isFriend(contacts,who)) return false;
        k::Link info{self,who,id,digest(build),chosen};
        auto code=description(info,db,build);
        h.emplace(db,info);
        try { h->strategy(save); }
        catch(const std::invalid_argument&) { h.reset(); return false; }
        if(code.size()>=k_cchMaxRichPresenceValueLength || !contacts.InviteUserToGame(CSteamID(who),code.c_str())) {
            h.reset();
            return false;
        }
        begin(std::move(info),code);
        return true;
    }
    bool acceptedInvite(const GameRichPresenceJoinRequested_t& event,const Str& build) {
        Peer id=event.m_steamIDFriend.ConvertToUint64();
        if(remote || self==id || !session19::isFriend(contacts,id)) return false;
        const auto first=event.m_rgchConnect,limit=first+sizeof(event.m_rgchConnect);
        const auto end=std::find(first,limit,'\0');
        if(end==limit || end-first<7 || end-first>=k_cchMaxRichPresenceValueLength) return false;
        const Str code(first,end);
        uint64_t serial=0;
        const auto n=std::from_chars(first+5,end,serial);
        if(n.ec!=std::errc{} || !serial || used.count({id,serial})) return false;
        for(const auto& race:db.races()) {
            k::Link info{id,self,serial,digest(build),race.name};
            if(code!=description(info,db,build)) continue;
            g.emplace(db,info);
            begin(std::move(info),code);
            if(!send("D31J")) { reset(); return false; }
            used.emplace(id,serial);
            return true;
        }
        return false;
    }
    void disconnected() {
        if(!enabled) return;
        enabled=linked=false;
        outstanding.clear();
        net.CloseChannelWithUser(session19::identity(remote),channel31);
    }
    void leave() {
        if(ready() && view()->phase==Phase::Map) send(mark("D31X"));
        reset();
    }
    bool retry() {
        if(enabled || !remote || generation==UINT64_MAX || !session19::isFriend(contacts,remote)) return false;
        ++generation;
        enabled=true;
        last=beat=now;
        return send(h?"D31H":"D31J");
    }
    bool request(const SteamNetworkingMessagesSessionRequest_t& event) {
        const auto& who=event.m_identityRemote;
        return enabled && who.GetSteamID64()==remote && session19::isFriend(contacts,remote)
               && net.AcceptSessionWithUser(who);
    }
    bool failed(const SteamNetworkingMessagesSessionFailed_t& event) const {
        return enabled && event.m_info.m_identityRemote.GetSteamID64()==remote;
    }
    bool pump(const k::Submit& orders) {
        if(!enabled || !session19::isFriend(contacts,remote)) { disconnected(); return false; }
        for(unsigned i=0;i<32 && enabled;++i) {
            Message* raw=nullptr;
            const auto count=net.ReceiveMessagesOnChannel(channel31,&raw,1);
            if(!count) break;
            if(count!=1 || !raw) { disconnected(); return false; }
            std::unique_ptr<Message,Release> release(raw);
            if(raw->m_identityPeer.GetSteamID64()!=remote || raw->m_nChannel!=channel31 ||
               !raw->m_pData || raw->m_cbSize<32 || size_t(raw->m_cbSize)>packetLimit) continue;
            try {
                if(receive(Bytes(static_cast<const char*>(raw->m_pData),size_t(raw->m_cbSize)),orders)) {
                    arrived=true;
                    last=now;
                }
            } catch(const std::invalid_argument&) {} // unrelated, stale or malformed
        }
        if(!enabled) return false;
        if(arrived && now-last>=15000) { disconnected(); return false; }
        for(const auto& item:outstanding)
            if(now-item.second>=15000) { disconnected(); return false; }
        if(ready() && now-beat>=3000) { beat=now; return send(mark("D31B")); }
        return true;
    }
    // A failed send keeps the staged local transition for Retry.
    template<class Next>
    bool publish(Next&& next) {
        if(!ready() || !h) return false;
        try {
            auto record=next(*h);
            linked=false;
            return send(record);
        } catch(const std::invalid_argument&) { return false; }
    }
    uint64_t nextOrder(uint32_t id,uint32_t epoch) const {
        if(!ready() || view()->cinematic || outstanding.count(id)) return 0;
        auto it=view()->grants.find(id);
        if(it==view()->grants.end() || it->second.epoch!=epoch ||
           it->second.owner!=(h?0u:1u)) return 0;
        return counter(id)+1;
    }
    bool move(const k::Move& cmd,uint32_t epoch,uint64_t serial,const k::Submit& orders) {
        if(!serial || serial!=nextOrder(cmd.squad,epoch)) return false;
        if(h) {
            if(!h->localMove(cmd,epoch,serial,orders)) return false;
            accepted[cmd.squad]=serial;
            return true;
        }
        try {
            if(!send(g->move(cmd,serial))) return false;
            outstanding.emplace(cmd.squad,now);
            return true;
        }
        catch(const std::invalid_argument&) { return false; }
    }
};
} // namespace vc::kronus31
