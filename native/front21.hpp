#pragma once
#include "steam19.hpp"
#include "save22.hpp"
#include <utility>
#include <algorithm>

// Host integration contract. The embedding campaign supplies a movie binding,
// stock menu dispatch and a read-only checkpoint on its own simulation thread.
namespace vc::party21 {
using namespace session19;
enum class Surface { Main, Map };
// Stock saves may reorder sibling sections or change their outer labels.
// Compare all ten validated strategic payloads, including section versions.
inline bool sameMap38(Bytes committed,Bytes checkpoint,Bytes race) {
    if(race!="tyranids_race" || committed.empty() || checkpoint.empty()) return false;
    try { return save22::sections(committed)==save22::sections(checkpoint); }
    catch(const std::invalid_argument&) { return false; }
}
enum class Page { Closed, Mode, Loading, Roster, Empty, Waiting, Joining, Linked, Lost, Notice };
struct Services {
    bool movie=false,steam=false,simulation=false,guestView=false;
    std::function<bool(Bytes)> stock;
    std::function<uint64_t()> freshSession;
    bool complete() const {
        return movie && steam && simulation && guestView && stock && freshSession;
    }
};
struct Presentation {
    Page page=Page::Closed;
    Str title,subtitle;
    bool enabled=false;
};

// Steam persona names are data, never a command, HTML or a localisation key.
// Keep code points intact and discard controls, bidi overrides and zero-widths.
inline Str label(const char* raw) {
    if(!raw) return {};
    Str result;
    size_t i=0;
    unsigned chars=0;
    while(i<size_t(k_cchPersonaNameMax) && raw[i]) {
        size_t start=i;
        unsigned c=static_cast<unsigned char>(raw[i++]);
        unsigned more=c<128?0:c>=0xc2 && c<=0xdf?1:c>=0xe0 && c<=0xef?2:c>=0xf0 && c<=0xf4?3:4;
        if(more>3) return {};
        if(more) c&=0x7f>>(more+1);
        for(unsigned j=0;j<more;++j) {
            if(i>=size_t(k_cchPersonaNameMax)) return {};
            auto part=static_cast<unsigned char>(raw[i++]);
            if((part&0xc0)!=0x80) return {};
            c=(c<<6)|(part&63);
        }
        if((more==2 && c<0x800) || (more==3 && c<0x10000) || c>0x10ffff ||
           (c>=0xd800 && c<=0xdfff)) return {};
        if(c<=31 || (c>=127 && c<=160) || c==0x061c || c==0x00ad || c==0xfeff ||
           (c>=0x200b && c<=0x200f) || (c>=0x2028 && c<=0x202e) ||
           (c>=0x2060 && c<=0x206f) || c=='<' || c=='>' || c=='$') continue;
        if(c==' ' && (result.empty() || result.back()==' ')) continue;
        if(chars++==20) { result+="…"; break; }
        result.append(raw+start,i-start);
    }
    while(!result.empty() && result.back()==' ') result.pop_back();
    return result;
}

template<class Endpoint=SteamLink,class Friends=ISteamFriends,Campaign World=Campaign::KauravaV>
class Front {
    static_assert(World==Campaign::KauravaV || World==Campaign::DarkCrusade);
    Endpoint& ep;
    Friends& friends;
    Peer local;
    Str build;
    Services services;
    struct Contact { Peer id; Str name; };
    std::vector<Contact> list;
    size_t index=0;
    uint64_t since=0;
    Page page=Page::Closed;
    Str path,summary,detail,save;
    bool hostPath=false;
    std::set<uint64_t> sessions;
    std::optional<Contact> contact(CSteamID who) const {
        Peer id=who.ConvertToUint64();
        if(id==local || !isFriend(friends,id)) return {};
        auto state=friends.GetFriendPersonaState(who);
        if(state<=k_EPersonaStateOffline || state>=k_EPersonaStateInvisible) return {};
        Str name=label(friends.GetFriendPersonaName(who));
        if(name.empty()) return {};
        return Contact{id,std::move(name)};
    }
    void roster() {
        Peer previous=list.empty()?0:list[index].id;
        index=0;
        list.clear();
        const int flags=k_EFriendFlagImmediate;
        int n=friends.GetFriendCount(flags);
        std::set<Peer> seen;
        for(int i=0;i<n && i<4096;++i) {
            auto who=contact(friends.GetFriendByIndex(i,flags));
            if(who && seen.insert(who->id).second) list.push_back(*who);
        }
        std::sort(list.begin(),list.end(),[](const Contact& x,const Contact& y){
            return x.name==y.name?x.id<y.id:x.name<y.name;
        });
        for(size_t i=0;i<list.size();++i) if(list[i].id==previous) index=i;
        page=list.empty()?Page::Empty:Page::Roster;
        summary.clear();
        detail.clear();
    }
    void notice(Str line,Str hint) {
        page=Page::Notice; summary=std::move(line); detail=std::move(hint);
        list.clear(); save.clear(); index=0;
    }
    void reset() {
        page=Page::Closed;
        path.clear(); save.clear(); summary.clear(); detail.clear();
        since=0; index=0; list.clear(); hostPath=false;
    }
    bool inviteSelected(uint64_t now) {
        if(page!=Page::Roster || list.empty() || save.empty() || !hostPath) return false;
        const auto chosen=list.at(index);
        auto current=contact(CSteamID(chosen.id));
        if(!current || current->name!=chosen.name) {
            roster();
            detail="Список изменился. Проверьте выбор.";
            return false;
        }
        uint64_t key=services.freshSession();
        if(!key || !sessions.insert(key).second || !ep.inviteFriend(chosen.id,key,build,save)) {
            detail="Приглашение не отправлено.";
            return false;
        }
        page=Page::Waiting; since=now; summary=chosen.name; detail.clear();
        list.clear(); save.clear(); index=0;
        return true;
    }
public:
    Front(Endpoint& link,Friends& api,CSteamID me,Str version,Services hooks)
        :ep(link),friends(api),local(me.ConvertToUint64()),build(std::move(version)),services(std::move(hooks)) {
        expect(me.IsValid() && me.BIndividualAccount(),"local Steam identity");
        expect(build.size()==64 && build.find_first_not_of("0123456789abcdef")==Str::npos,"bad build label");
    }
    Front(const Front&)=delete;
    Front& operator=(const Front&)=delete;

    Presentation view() const {
        Presentation p{page,summary,detail,services.complete()};
        if(page==Page::Roster) {
            p.title=list.at(index).name;
            if(p.subtitle.empty()) p.subtitle="В сети    "+std::to_string(index+1)+" / "+std::to_string(list.size());
        }
        return p;
    }
    bool blocksTurns() const {
        return page!=Page::Closed && (page!=Page::Linked || !ep.ready());
    }
    bool controlsMap() const {
        if(page==Page::Closed) return !ep.partner() && !ep.leader();
        return page==Page::Linked && ep.ready() && ep.leader() && ep.leader()->view().phase==Phase::Map;
    }
    // Must run again on cancellation, loading a different campaign, or exit.
    void leave() {
        ep.leave();
        reset();
    }
    bool mapLoaded(Bytes checkpoint,Bytes playerRace) {
        if(page!=Page::Loading || !hostPath) return false;
        try {
            if constexpr(World==Campaign::DarkCrusade) {
                save=ep.checkpoint(checkpoint,playerRace);
            } else {
                if(playerRace!="tyranids_race") {
                    notice("Нужны Тираниды","Кампания продолжится в одиночку.");
                    return false;
                }
                save=strategy(checkpoint);
                auto cp=mapOnly(save);
                if(cp.sites.at(31).owner!=10) {
                    notice("Улей потерян","Нет действующей базы Тиранидов.");
                    return false;
                }
            }
        } catch(const std::invalid_argument&) {
            notice("Карта недоступна","Проверьте версию кампании.");
            return false;
        }
        roster();
        return true;
    }
    // A strategic screen can also be opened from an ordinary solo save.
    // The provider supplies the current committed state, never a path.
    bool hostHere(Bytes checkpoint,Bytes race) {
        if(World!=Campaign::KauravaV || page!=Page::Closed || !services.complete() ||
           ep.leader() || ep.partner()) return false;
        hostPath=true;
        page=Page::Loading;
        if(checkpoint.empty()) notice("Карта пока недоступна","Дождитесь завершения загрузки или сохранения.");
        else mapLoaded(checkpoint,race);
        return true;
    }
    bool confirmHere(Bytes checkpoint,Bytes race) {
        if(!hostPath || page!=Page::Roster) return false;
        if(sameMap38(save,checkpoint,race)) return true;
        notice("Состояние карты изменилось","Откройте список друзей ещё раз.");
        return false;
    }
    // Only the three stock launchers are routable. Resolve names in code,
    // never evaluate a path, player name, URL or untrusted console input.
    static bool launcher(Bytes name) {
        return name=="NewCampaign" || name=="ContinueCampaign" || name=="LoadCampaign";
    }
    bool command(Surface surface,Bytes name,Bytes arg,uint64_t now) {
        if(name!=(World==Campaign::DarkCrusade?"DCParty":"K5Party") || !services.complete()) return false;
        if(page==Page::Closed && surface==Surface::Main && launcher(arg)) {
            if(ep.leader() || ep.partner()) return false;
            path=Str(arg); page=Page::Mode;
            return true;
        }
        if(page==Page::Mode) {
            if(surface!=Surface::Main) return false;
            if(arg=="Cancel") { reset(); return true; }
            if(arg!="Host" && arg!="Solo") return false;
            auto next=path;
            reset();
            if(arg=="Host") { page=Page::Loading; hostPath=true; }
            // Set the state first. Stock dispatch may load a map synchronously.
            if(services.stock(next)) return true;
            reset();
            return false;
        }
        if(surface!=(hostPath?Surface::Map:Surface::Main)) return false;
        if(arg=="Cancel" && (page==Page::Roster || page==Page::Empty ||
            page==Page::Waiting || page==Page::Joining || page==Page::Notice ||
            page==Page::Lost)) {
            leave();
            return true;
        }
        if(arg=="Refresh" && (page==Page::Roster || page==Page::Empty)) {
            roster();
            return true;
        }
        if(page==Page::Roster) {
            if(arg=="Invite") return inviteSelected(now);
            if(arg!="Prev" && arg!="Next") return false;
            if(arg=="Next") index=(index+1)%list.size();
            else index=index?index-1:list.size()-1;
            detail.clear();
            return true;
        }
        if(page==Page::Lost && arg=="Retry") {
            if(!ep.retry()) {
                detail="Повторите попытку позже.";
                return false;
            }
            page=hostPath?Page::Waiting:Page::Joining;
            detail.clear(); since=now;
            return true;
        }
        return false;
    }
    // Called ONLY for an event delivered by Steam after the player accepts.
    // The guest must be in the campaign menu, never in another live save.
    bool acceptedInvite(Surface surface,const GameRichPresenceJoinRequested_t& event,uint64_t now) {
        if(!services.complete() || surface!=Surface::Main || page!=Page::Closed ||
           ep.leader() || ep.partner() || !ep.acceptedInvite(event,build)) return false;
        page=Page::Joining; since=now;
        summary=label(friends.GetFriendPersonaName(event.m_steamIDFriend));
        if(summary.empty()) summary="Ведущий";
        return true;
    }
    static constexpr uint64_t timeoutMs=90000;
    void connectionLost() {
        if(page!=Page::Waiting && page!=Page::Joining && page!=Page::Linked) return;
        ep.disconnected();
        page=Page::Lost;
        detail="Связь прервалась";
    }
    // Run after the endpoint pump, also on a tick with no packets.
    void update(uint64_t now) {
        if(page!=Page::Waiting && page!=Page::Joining && page!=Page::Linked) return;
        if(!ep.leader() && !ep.partner()) {
            notice("Соединение закрыто","Проверьте список друзей.");
        } else if(ep.ready()) {
            page=Page::Linked; detail.clear();
        } else if(!ep.connected()) {
            connectionLost();
        } else if(page==Page::Linked) {
            // Advancing the strategic map requires a fresh acknowledgement.
            // The channel is alive. Never dismantle it during this exchange.
            page=hostPath?Page::Waiting:Page::Joining;
            detail="Согласование карты"; since=now;
        } else if(now>=since && now-since>=timeoutMs) {
            ep.leave();
            notice("Нет ответа","Время подключения истекло.");
        }
    }
    template<class Sink>
    void tick(uint64_t now,Sink&& orders) {
        if(page!=Page::Waiting && page!=Page::Joining && page!=Page::Linked) return;
        if((!ep.tick(std::forward<Sink>(orders)) || !ep.receipts(now)) &&
           (ep.leader() || ep.partner())) connectionLost();
        update(now);
    }
};
} // namespace vc::party21
