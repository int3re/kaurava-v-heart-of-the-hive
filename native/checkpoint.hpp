#pragma once
#include <cstdint>
#include <string>
#include <string_view>
#include <stdexcept>
#include <map>
#include <vector>
#include <algorithm>
#include <utility>
#include "coop/types.h"

namespace vc {
enum class Campaign { Tartarus, WinterAssault, DarkCrusade, Soulstorm, KauravaV };
enum class Place { NewGame, Strategy, Battle, Complete };
inline bool strategic(Campaign game) {
    return game==Campaign::DarkCrusade || game==Campaign::Soulstorm || game==Campaign::KauravaV;
}
struct Territory {
    uint32_t owner=0, strength=0;
    std::vector<std::string> buildings, garrison;
};
struct Checkpoint {
    Campaign game;
    Place place;
    uint64_t digest;
    std::string scenario;
    uint32_t territories=0;
    std::vector<uint32_t> wargear;
    std::map<std::string,uint64_t> sections;
    uint32_t factions=0;
    std::vector<Territory> sites{};
    uint32_t selected=UINT32_MAX, target=UINT32_MAX;
};
inline void expect(bool ok, const char* message) {
    if (!ok) throw std::invalid_argument(message);
}
using Bytes = std::string_view;
inline uint64_t digest(Bytes raw) {
    return coop::hash64(raw.data(),raw.size());
}
inline Campaign module(Bytes tag) {
    if(tag=="KauravaNative") return Campaign::KauravaV;
    if(tag=="W40k") return Campaign::Tartarus;
    if(tag=="WXP") return Campaign::WinterAssault;
    if(tag=="DXP2") return Campaign::DarkCrusade;
    if(tag=="DXP3") return Campaign::Soulstorm;
    throw std::invalid_argument("unsupported module");
}
struct Reader {
    Bytes tail;
    Bytes take(size_t n) {
        expect(n<=tail.size(),"truncated save");
        auto result=tail.substr(0,n);
        tail.remove_prefix(n);
        return result;
    }
    uint32_t number() {
        auto b=take(4);
        uint32_t n=0;
        for(int i=3;i>=0;--i) n=(n<<8)|static_cast<unsigned char>(b[i]);
        return n;
    }
    Bytes text() { return take(number()); }
    struct Chunk { Bytes tag; uint32_t version; Bytes data; };
    Chunk next() {
        auto name=take(8);
        auto version=number();
        auto size=number();
        text();
        return {name,version,take(size)};
    }
    // Search immediate children only. A second copy makes the state ambiguous.
    Chunk find(Bytes tag, bool required=true) const {
        Chunk result{};
        Reader copy{tail};
        while(!copy.tail.empty()) {
            auto c=copy.next();
            if(c.tag==tag) {
                expect(result.tag.empty(),"duplicate section");
                result=c;
            }
        }
        expect(!required || !result.tag.empty(),"missing section");
        return result;
    }
};

namespace detail {
// Preview 0.15 has 36 sites and 11 faction rows, including the neutral slot.
// Keep the two variable lists separate. Empty tables are common on turn one.
inline std::vector<std::string> blueprints(Reader& fields) {
    const auto count=fields.number();
    expect(count<=fields.tail.size()/5 && count<=4096,"bad garrison/building count");
    std::vector<std::string> result;
    while(result.size()<count) {
        auto id=fields.text();
        expect(!id.empty() && id.size()<=256 && id.find('\0')==Bytes::npos,"bad blueprint");
        result.emplace_back(id);
    }
    return result;
}
inline void readK5Sites(Reader fields,Checkpoint& result) {
    expect(result.territories==36,"unexpected Kaurava territory count");
    for(uint32_t n=0;n<result.territories;++n) {
        Territory site;
        site.owner=fields.number();
        site.strength=fields.number();
        expect(site.owner<11,"invalid territory owner");
        site.buildings=blueprints(fields);
        site.garrison=blueprints(fields);
        fields.take(13); // Three other fields and a flag. Their meaning is not assumed.
        result.sites.push_back(std::move(site));
    }
    result.selected=fields.number();
    result.target=fields.number();
    for(auto id:{result.selected,result.target})
        expect(id==UINT32_MAX || id<result.territories,"invalid territory reference");
    fields.take(14);
    expect(fields.tail.empty(),"unknown territory suffix");
}
inline void readK5Factions(Reader fields,Checkpoint& result) {
    result.factions=fields.number();
    expect(result.factions==11,"unexpected Kaurava faction count");
    fields.take(result.factions*36);
    fields.take(24);
    const auto count=fields.number();
    expect(count<=result.factions && fields.tail.size()==count*4,"bad faction suffix");
    while(!fields.tail.empty()) expect(fields.number()<result.factions,"bad faction reference");
}
// A display name, file path and DATASGFI are not a strategic transition.
// Frame each payload with its name, version and length, in stable tag order.
// hash64 is an equality check, not an authenticated proof of game progress.
inline uint64_t strategyDigest(const std::map<Bytes,Reader::Chunk>& blocks) {
    std::string stable;
    auto word=[&](uint32_t n) {
        for(int i=0;i<4;++i) {
            stable.push_back(static_cast<char>(n&255));
            n>>=8;
        }
    };
    for(const auto& item:blocks) {
        const auto& c=item.second;
        stable.append(c.tag);
        word(c.version);
        word(static_cast<uint32_t>(c.data.size()));
        stable.append(c.data);
    }
    return digest(stable);
}
inline void readStrategy(Reader body,Checkpoint& result) {
    auto game=result.game;
    expect(strategic(game),"strategic save requires a map campaign");
    const auto root=body.find("FOLDMMCS");
    const bool k5=game==Campaign::KauravaV;
    if(k5) expect(root.version==2002,"unknown Kaurava state format");
    Reader state{root.data};
    std::map<Bytes,Reader::Chunk> blocks;
    while(!state.tail.empty()) {
        auto c=state.next();
        expect(blocks.emplace(c.tag,c).second,"duplicate state section");
        result.sections.emplace(std::string(c.tag),digest(c.data));
        Reader fields{c.data};
        if(c.tag=="DATAMMTR") {
            const auto schema=k5 ? 2004u : game==Campaign::DarkCrusade ? 2002u : 2003u;
            expect(c.version==schema,"wrong territory schema");
            result.territories=fields.number();
            expect(result.territories>0 && result.territories<=fields.tail.size()/4,"bad territory table");
            if(k5) readK5Sites(fields,result);
        } else if(c.tag=="DATAMMRA" && k5) {
            expect(c.version==2008,"unknown Kaurava faction format");
            readK5Factions(fields,result);
        } else if(c.tag=="DATAMMPL" && k5) {
            expect(c.version==2004,"unknown Kaurava player format");
        } else if(c.tag=="DATAMMWG") {
            uint32_t n=fields.number();
            expect(c.version==2001 && uint64_t(n)*4==fields.tail.size(),"bad wargear table");
            while(n--) result.wargear.push_back(fields.number());
        }
    }
    for(auto tag : {"DATAMMCD","DATAMMPL","DATAMMRA","DATAMMTR","DATAMMWG","DATAMMHG","DATAMMPE","DATAMMSP"})
        expect(blocks.count(tag)!=0,"missing campaign data");
    if(k5) expect(blocks.count("DATAMMGR") && blocks.count("DATAMMPR"),"missing Kaurava state");
    result.digest=strategyDigest(blocks);
}

inline bool space(char c) { return c==' ' || c=='\t' || c=='\r' || c=='\n'; }
// DATALCFG is serialized text, never execute it. Require a whole table
// assignment, not a quoted filename, function name or longer identifier.
inline bool hasTable(Bytes cfg, Bytes key) {
    for(size_t p=0; (p=cfg.find(key,p))!=Bytes::npos; ++p) {
        if(p!=0 && cfg[p-1]!='\n') continue;
        size_t end=p+key.size();
        while(end<cfg.size() && space(cfg[end])) ++end;
        if(end==cfg.size() || cfg[end]!='=') continue;
        ++end;
        while(end<cfg.size() && space(cfg[end])) ++end;
        if(end<cfg.size() && cfg[end]=='{') return true;
    }
    return false;
}
struct Mission {
    Bytes rule;
    uint32_t target=UINT32_MAX;
};
inline Mission k5Mission(Bytes id) {
    constexpr Bytes prefix="DATA:Scenarios\\SP\\";
    if(id.substr(0,prefix.size())!=prefix) return {};
    id.remove_prefix(prefix.size());
    if(id=="4p_k5_cistern") return {"K5Hive",31};
    if(id=="4p_k5_terraces") return {"K5Delta",32};
    if(id=="4p_k5_glasshouse") return {"K5Delta",33};
    if(id=="4p_k5_breakwater") return {"K5Port",34};
    if(id=="4p_k5_masts") return {"K5Masts",35};
    // These are also ordinary Soulstorm maps. Accept only the two .ter
    // names and their uppercase save spellings, and require K5Landing below.
    if(id=="8P_Morholt_Range" || id=="8P_MORHOLT_RANGE") return {"K5Landing",23};
    if(id=="8P_Jalaganda_Lowlands" || id=="8P_JALAGANDA_LOWLANDS") return {"K5Landing",3};
    return {};
}
inline uint32_t verifyDXP3(Reader body,Reader::Chunk desc,Bytes id,bool k5) {
    constexpr Bytes prefix="DATA:Scenarios\\SP\\4p_k5_";
    bool reserved=id.substr(0,prefix.size())==prefix;
    const auto mission=k5Mission(id);
    expect(k5 ? !mission.rule.empty() : !reserved,"campaign and scenario disagree");
    if(k5) {
        auto reference=Reader{body.find("FOLDSREF").data}.find("DATASDSC");
        expect(reference.version==desc.version && reference.data==desc.data,"conflicting mission descriptors");
    }
    Reader node=body;
    for(auto tag:{"FOLDSMEG","FOLDSCAR","FOLDSCAR","DATALCFG"}) {
        const auto part=node.find(tag,k5);
        if(part.tag.empty()) return UINT32_MAX; // Stock DXP3 may omit serialized SCAR.
        node.tail=part.data;
        if(k5 && part.tag=="DATALCFG") expect(part.version==1,"unsupported SCAR config");
    }
    const bool brood=hasTable(node.tail,"K5Brood");
    if(k5) {
        expect(brood && hasTable(node.tail,mission.rule),"wrong campaign rule set");
        return mission.target;
    }
    expect(!brood && !hasTable(node.tail,"K5Landing"),"unexpected Kaurava campaign data");
    return UINT32_MAX;
}
} // namespace detail

// The caller supplies the campaign selected in DE. Never infer it from a filename.
inline Checkpoint inspect(Bytes raw, Campaign game) {
    Reader in{raw};
    expect(in.take(16)==Bytes("Relic Chunky\r\n\x1a\0",16),"unknown file signature");
    expect(in.number()==1 && in.number()==1,"unsupported format");
    auto top=in.next();
    expect(in.tail.empty(),"unexpected extra data");
    Checkpoint result{game,Place::Strategy,0,{},0,{},{}};
    Reader body{top.data};
    if(top.tag=="FOLDSGMM") {
        detail::readStrategy(body,result);
    } else {
        expect(top.tag=="FOLDSVGM","not a saved game");
        const auto engine=game==Campaign::KauravaV ? Campaign::Soulstorm : game;
        Reader header{body.find("DATAWMHD").data};
        header.take(8);
        expect(module(header.text())==engine,"wrong battle module");
        Reader app{body.find("FOLDAPPD").data};
        Reader info{app.find("FOLDGINF").data};
        Reader world{info.find("FOLDWMAN").data};
        auto desc=world.find("DATASDSC");
        expect(desc.version==2,"unsupported scenario data");
        Reader scenario{desc.data};
        scenario.take(16);
        expect(module(scenario.text())==engine,"mismatched module");
        scenario.take(uint64_t(scenario.number())*2);
        auto id=scenario.text();
        expect(id.size()>15 && id.size()<=256 && id.substr(0,15)=="DATA:Scenarios\\" && id.find('\0')==Bytes::npos,"bad scenario id");
        if(engine==Campaign::Soulstorm) result.target=detail::verifyDXP3(body,desc,id,game==Campaign::KauravaV);
        result.scenario=std::string(id);
        result.place=Place::Battle;
        result.digest=digest(raw);
    }
    return result;
}
// A matching destination is necessary but does not prove a shared session.
// A map without a pending target cannot be paired with a combat checkpoint.
inline bool matchesKauravaBattle(const Checkpoint& map,const Checkpoint& battle) {
    return map.game==Campaign::KauravaV && map.place==Place::Strategy &&
           battle.game==Campaign::KauravaV && battle.place==Place::Battle &&
           map.target<map.territories && map.target==battle.target &&
           detail::k5Mission(battle.scenario).target==battle.target;
}
} // namespace vc
