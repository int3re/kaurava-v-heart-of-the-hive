#pragma once
#include "session19.hpp"

// Host-only transaction. Stock campaign code owns the native save dialog,
// writes and paths. This class never creates, edits or installs a save file.
// Complete only from the host's own successful save callback with its bytes.
namespace vc::save22 {
using namespace session19;
struct Mark {
    uint64_t session,connection,serial,request;
    bool operator==(const Mark& other) const {
        return session==other.session && connection==other.connection &&
               serial==other.serial && request==other.request;
    }
};
enum class Status { Confirmed, Unknown, Stale, Invalid, Different };
struct Result {
    Status status;
    uint64_t revision=0;
};

// Compare every version and payload byte, ignoring only outer save metadata,
// chunk labels stripped by strategy(), and the ordering of sibling sections.
inline auto sections(Bytes raw) {
    auto clean=strategy(raw);
    Reader file{clean};
    file.take(24);
    auto top=file.next();
    Reader folder{top.data};
    auto mm=folder.find("FOLDMMCS");
    Reader children{mm.data};
    std::map<Str,std::pair<uint32_t,Str>> result;
    while(!children.tail.empty()) {
        auto part=children.next();
        expect(result.emplace(Str(part.tag),std::make_pair(part.version,Str(part.data))).second,
               "duplicate portable section");
    }
    expect(result.size()==10,"incomplete campaign save");
    return result;
}

class StockSave {
    std::optional<Mark> pending;
    uint64_t sequence=0;
    static bool eligible(const Leader& host) {
        const auto& s=host.view();
        return host.ready() && s.phase==Phase::Map && !s.fight &&
               s.rows.empty() && s.slot==UINT32_MAX && mapOnly(s.raw).sites.at(31).owner==10;
    }
public:
    StockSave()=default;
    StockSave(const StockSave&)=delete;
    StockSave& operator=(const StockSave&)=delete;
    bool busy() const { return bool(pending); }
    std::optional<Mark> begin(const Leader& host) {
        if(pending || !eligible(host) || sequence==UINT64_MAX) return {};
        const auto& s=host.view();
        return pending=Mark{host.parties().session,s.connection,s.serial,++sequence};
    }
    bool cancel(const Mark& request) {
        if(!pending || !(*pending==request)) return false;
        pending.reset();
        return true;
    }
    Result complete(const Leader& host,const Mark& request,Bytes saved) {
        if(!cancel(request)) return {Status::Unknown};
        const auto& s=host.view();
        if(!eligible(host) || host.parties().session!=request.session ||
           s.connection!=request.connection || s.serial!=request.serial) return {Status::Stale};
        try {
            if(sections(s.raw)!=sections(saved)) return {Status::Different};
        } catch(const std::invalid_argument&) {
            return {Status::Invalid};
        }
        return {Status::Confirmed,s.revision};
    }
};
} // namespace vc::save22
