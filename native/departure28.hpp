#pragma once
#include "steam19.hpp"

// Observe our own outbound, validated invitation and receipt headers only.
// A 0.27 peer ignores an unknown short command. Its map and battle packet
// formats and its Steam channel do not change.
namespace vc::party21 {
using namespace session19;

template<class Messages,class Message>
class Departure28 {
    Messages& bus;
    Peer local,remote=0;
    Str outgoing,incoming;
    bool arrived=false;

    void clear() {
        remote=0; outgoing.clear(); incoming.clear(); arrived=false;
    }
    void record(Peer who,Bytes bytes) {
        const bool host=bytes.substr(0,6)=="INV17 ";
        if(!host && bytes.substr(0,6)!="ACK17 ") return;
        // Parse just the fixed-size header. Never retain the map or any
        // text supplied by an incoming invitation or another player.
        clear();
        try {
            Fields fields{Str(bytes.substr(0,320))};
            fields.token(host?"INV17":"ACK17");
            const auto session=fields.wide();
            if(host) {
                if(fields.wide()!=local || fields.wide()!=who) return;
                fields.token("1"); fields.token("tyranids_race");
                fields.word(); // build label
            }
            const auto connection=fields.wide();
            if(host) { fields.wide(); fields.wide(); } // revision, map
            const auto serial=fields.wide();
            if(!session || !connection || !serial || !who || local==who) return;
            Str prefix="LEAVE28 "+std::to_string(session)+" "+std::to_string(connection)+
                       " "+std::to_string(serial)+" ";
            remote=who;
            outgoing=prefix+(host?"0":"1");
            incoming=prefix+(host?"1":"0");
        } catch(const std::invalid_argument&) {
            // Unknown future headers leave the regular channel operational.
        }
    }
public:
    Departure28(Messages& messages,Peer self):bus(messages),local(self) {}
    Departure28(const Departure28&)=delete;
    Departure28& operator=(const Departure28&)=delete;
    bool pending() const { return arrived; }
    void dismiss() { arrived=false; }

    // Only on a confirmed map exit. Do not retry an obsolete departure.
    // A transport failure never prevents the local user from leaving.
    bool notify() {
        if(arrived || outgoing.empty() || !remote) return false;
        Str payload=std::move(outgoing);
        outgoing.clear();
        return bus.SendMessageToUser(identity(remote),payload.data(),static_cast<uint32>(payload.size()),
                                     k_nSteamNetworkingSend_Reliable,Channel)==k_EResultOK;
    }
    bool AcceptSessionWithUser(const SteamNetworkingIdentity& peer) {
        return bus.AcceptSessionWithUser(peer);
    }
    bool CloseChannelWithUser(const SteamNetworkingIdentity& peer,int channel) {
        if(channel==Channel && peer.GetSteamID64()==remote) clear();
        return bus.CloseChannelWithUser(peer,channel);
    }
    EResult SendMessageToUser(const SteamNetworkingIdentity& peer,const void* bytes,
                              uint32 length,int flags,int channel) {
        auto result=bus.SendMessageToUser(peer,bytes,length,flags,channel);
        if(result==k_EResultOK && channel==Channel && bytes && length>6)
            record(peer.GetSteamID64(),Bytes(static_cast<const char*>(bytes),length));
        return result;
    }
    int ReceiveMessagesOnChannel(int channel,Message** out,int count) {
        const int n=bus.ReceiveMessagesOnChannel(channel,out,count);
        if(n==1 && count==1 && out && *out && channel==Channel && !incoming.empty()) {
            auto* p=*out;
            if(p->m_nChannel==Channel && p->m_identityPeer.GetSteamID64()==remote &&
               p->m_pData && p->m_cbSize==static_cast<int>(incoming.size()) &&
               Bytes(static_cast<const char*>(p->m_pData),incoming.size())==incoming) {
                p->Release(); *out=nullptr;
                arrived=true;
                return 0;
            }
        }
        // The existing endpoint owns release and validation of all other
        // messages, including malformed, stale and foreign exit notices.
        return n;
    }
};
} // namespace vc::party21
