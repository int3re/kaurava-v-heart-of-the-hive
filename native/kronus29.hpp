#pragma once
#include "checkpoint.hpp"
#include <array>
#include <cmath>
#include <cstring>
#include <functional>
#include <set>

// Load from the caller's local DXP2 mount. No directory path, scenario name
// or script body is ever accepted from a remote player.
namespace vc::kronus29 {
using Str=std::string;
using Fetch=std::function<Str(const Str&)>; // Paths relative to DATA, lower case. Missing -> empty.
enum class Route : uint32_t { Attack, Reconquer, Defend };
inline uint32_t index(Route use) {
    auto n=static_cast<uint32_t>(use);
    expect(n<3,"unknown battle role");
    return n;
}
struct Race {
    Str name,commander,title;
};
struct Province {
    Str name,title,primary,secondary;
    uint32_t strength=0,requisition=0;
    bool stronghold=false,scripted=false;
    std::set<uint32_t> neighbours;
    std::array<Str,3> missions;
};
namespace local {
inline Str lower(Bytes text) {
    Str result(text);
    for(char& c:result) if(c>='A' && c<='Z') c=static_cast<char>(c+'a'-'A');
    return result;
}
inline bool identifier(Bytes text) {
    return text.size()>0 && text.size()<=80 &&
           std::all_of(text.begin(),text.end(),[](char c) {
               return (c>='a' && c<='z') || (c>='A' && c<='Z') || (c>='0' && c<='9') || c=='_';
           });
}
// Read the literal top-level fields emitted in DXP2. Indented assignments
// (e.g. a second Name inside KeyLocationAbility) are deliberately excluded.
// Never evaluate a .map, .ter, .race or .scar file as code.
class Definition {
    Bytes text;
    Bytes value(Bytes key) const {
        Bytes answer;
        bool found=false;
        for(Bytes tail=text; !tail.empty();) {
            auto end=tail.find('\n');
            Bytes line=tail.substr(0,end);
            if(line.substr(0,key.size())==key) {
                auto rest=detail::trimmed(line.substr(key.size()));
                if(!rest.empty() && rest.front()=='=') {
                    expect(!found,"duplicate assignment");
                    found=true;
                    answer=tail.substr(static_cast<size_t>(rest.data()-tail.data())+1);
                }
            }
            if(end==Bytes::npos) break;
            tail.remove_prefix(end+1);
        }
        expect(found,"missing assignment");
        return answer;
    }
    Bytes scalar(Bytes key) const {
        Bytes v=value(key);
        return detail::trimmed(v.substr(0,v.find('\n')));
    }
    static Bytes quoted(Bytes v) {
        expect(v.size()>=3 && v.front()=='"' && v.back()=='"',"invalid quoted string");
        return v.substr(1,v.size()-2);
    }
public:
    explicit Definition(const Str& raw):text(raw) {
        expect(!text.empty() && text.size()<=128*1024 && text.find('\0')==Bytes::npos,"bad definition");
    }
    Definition(Str&&)=delete;
    Str key(Bytes field) const {
        auto result=quoted(scalar(field));
        expect(identifier(result),"bad local identifier");
        return Str(result);
    }
    Str title(Bytes field) const {
        auto result=quoted(scalar(field));
        expect(result.size()>=2 && result.size()<=11 && result.front()=='$' &&
            result.find_first_not_of("0123456789",1)==Bytes::npos,"bad string table reference");
        return Str(result);
    }
    uint32_t number(Bytes field,uint32_t maximum) const {
        auto v=scalar(field);
        expect(!v.empty() && v.size()<=6 && v.find_first_not_of("0123456789")==Bytes::npos,
               "bad decimal field");
        uint32_t n=0;
        for(char c:v) n=10*n+(c-'0');
        expect(n<=maximum,"field out of range");
        return n;
    }
    bool flag(Bytes field) const {
        auto v=scalar(field);
        expect(v=="true" || v=="false","bad boolean field");
        return v=="true";
    }
    std::vector<Str> list(Bytes field) const {
        Bytes s=detail::trimmed(value(field));
        expect(!s.empty() && s.front()=='{',"missing opening brace");
        s.remove_prefix(1);
        std::set<Str> keys;
        std::vector<Str> result;
        for(;;) {
            s=detail::trimmed(s);
            expect(!s.empty(),"incomplete list");
            if(s.front()=='}') {
                expect(detail::trimmed(s.substr(0,s.find('\n'))) == "}","bad list suffix");
                return result;
            }
            expect(s.front()=='"' && result.size()<64,"bad list element");
            auto end=s.find('"',1);
            expect(end!=Bytes::npos,"unclosed name");
            auto id=s.substr(1,end-1);
            expect(identifier(id) && keys.insert(lower(id)).second,"duplicate or invalid name");
            result.emplace_back(id);
            s=detail::trimmed(s.substr(end+1));
            expect(!s.empty() && (s.front()==',' || s.front()=='}'),"bad list separator");
            if(s.front()==',') s.remove_prefix(1);
        }
    }
};
inline Reader block(Reader parent, Bytes tag, uint32_t version) {
    auto item=parent.find(tag);
    expect(item.version==version,"unexpected map chunk version");
    return {item.data};
}
inline float coordinate(Reader& in) {
    auto n=in.number();
    float result;
    static_assert(sizeof(n)==sizeof(result));
    std::memcpy(&result,&n,sizeof(result));
    expect(std::isfinite(result),"invalid map coordinate");
    return result;
}
inline Str ucs(Reader& header) {
    const auto n=header.number();
    expect(n==8,"unsupported DXP2 map title");
    Str result;
    for(uint32_t i=0;i<n;++i) {
        auto pair=header.take(2);
        expect(pair[1]==0 && (i==0?pair[0]=='$':(pair[0]>='0' && pair[0]<='9')),"invalid DXP2 map title");
        result.push_back(pair[0]);
    }
    return result;
}
inline uint64_t stamp(uint64_t seed,Bytes name,Bytes content) {
    auto h=coop::hash64(name.data(),name.size(),seed);
    Str size=std::to_string(content.size())+"|";
    h=coop::hash64(size.data(),size.size(),h);
    return coop::hash64(content.data(),content.size(),h);
}
} // namespace local

struct Point {
    uint32_t kind; // 1 strategic point, 2 critical location, 3 relic
    float x,z;
};
class Field {
    Str paths,heights;
    std::map<uint32_t,size_t> addresses;
    static uint32_t cell(uint32_t q,uint32_t extent,uint32_t span) {
        return (extent*127+q*span-127*span)/254;
    }
    void readPoints(Reader scene) {
        using local::block;
        auto map=block(scene,"FOLDSMEG",2002);
        auto types=block(map,"DATAEBPT",2000);
        const uint32_t count=types.number();
        expect(count>0 && count<=4096,"bad blueprint count");
        std::vector<uint32_t> kinds(count);
        for(auto& kind:kinds) {
            auto path=types.text();
            expect(path.size()<=512 && path.find('\0')==Bytes::npos,"invalid local blueprint");
            auto name=local::lower(path.substr(path.find_last_of("\\/")+1));
            if(name=="strategic_point_flag.rgd") kind=1;
            else if(name=="strategic_objective_struct.rgd") kind=2;
            else if(name=="relic_struct.rgd") kind=3;
        }
        expect(types.tail.empty(),"unknown blueprint suffix");
        auto entities=block(map,"FOLDENTL",2000);
        while(!entities.tail.empty()) {
            auto entity=entities.next();
            expect(entity.tag=="FOLDENTY" && entity.version==2000,"bad map entity");
            auto info=block({entity.data},"DATAENTI",2001);
            expect(info.tail.size()==56,"unsupported map entity body");
            info.take(4);
            auto i=info.number();
            expect(i<count,"bad map entity reference");
            if(!kinds[i]) continue;
            info.take(36);
            auto x=local::coordinate(info);
            info.take(4);
            auto z=local::coordinate(info);
            expect(std::abs(x)<=float(halfX-2) && std::abs(z)<=float(halfZ-2) && points.size()<256,
                   "point outside playable area");
            auto address=[&](double metre) {
                return static_cast<uint32_t>(std::floor(127.5+127.0*metre/span()));
            };
            expect(addresses.emplace(address(x)+255*address(z),points.size()).second,
                   "ambiguous strategic point");
            points.push_back({kinds[i],x,z});
        }
        expect(!points.empty(),"missing strategic points");
    }
public:
    Str title;
    uint32_t halfX=0,halfZ=0,slots=0;
    bool scar=false,nis=false;
    uint64_t signature=0;
    std::vector<Point> points;
    Field(Bytes stem,Bytes raw,Bytes script,Bytes sceneFile) {
        using local::block;
        expect(raw.size()<=8*1024*1024 && script.size()<=1024*1024 && sceneFile.size()<=1024*1024,
               "oversized local scenario");
        Reader file{raw};
        expect(file.take(16)==Bytes("Relic Chunky\r\n\x1a\0",16) && file.number()==1 && file.number()==1,
               "bad scenario file");
        auto scene=block(file,"FOLDSCEN",2004);
        file.next();
        expect(file.tail.empty(),"additional scenario root");
        auto header=block(scene,"DATAWMHD",2001);
        slots=header.number();
        auto stride=header.number();
        expect(slots>=2 && slots<=8 && header.text()=="DXP2","not a DXP2 field");
        title=local::ucs(header);
        auto world=block(scene,"FOLDWSTC",2001);
        auto map=block(block(block(world,"FOLDMSTC",2000),"FOLDPFDR",2001),"DATAPRMP",2000);
        halfX=map.number();
        halfZ=map.number();
        expect((halfX==128 || halfX==256) && (halfZ==128 || halfZ==256) &&
               map.number()==0x40000000 && map.number()==1 && map.number()==7 && map.tail.size()==halfX*halfZ,
               "bad DXP2 clearance grid");
        for(char c:map.tail) expect(c==0 || c==1 || c==3 || c==5 || c==7,"unsupported DXP2 clearance");
        paths=Str(map.tail);
        auto terrain=block(block(world,"FOLDTERR",2000),"FOLDTFAC",2000);
        auto elevation=block(block(terrain,"FOLDCHAN",2001),"DATAHMAP",2000);
        expect(stride==2*halfX+1 && elevation.number()==stride && elevation.number()==2*halfZ+1 &&
               elevation.tail.size()==stride*(2*halfZ+1),"bad DXP2 heightfield");
        heights=Str(elevation.tail);
        readPoints(scene);
        scar=!script.empty();
        nis=!sceneFile.empty();
        signature=local::stamp(digest(stem),"sgb",raw);
        signature=local::stamp(signature,"scar",script);
        signature=local::stamp(signature,"nis",sceneFile);
    }
    // Same 255 x 255 address space as the other boards. The engine is still
    // authoritative for movement, obstacles, unit radius and visibility.
    uint32_t span() const { return std::max(halfX,halfZ)-2; }
    bool inside(uint32_t x,uint32_t z) const {
        auto valid=[&](uint32_t q,uint32_t e) {
            return q<255 && (q>127?q-127:127-q)*span()<=(e-2)*127;
        };
        return valid(x,halfX) && valid(z,halfZ);
    }
    bool open(uint32_t x,uint32_t z) const {
        return inside(x,z) && paths[cell(z,halfZ,span())*halfX+cell(x,halfX,span())]!=0;
    }
    const Point* point(uint32_t x,uint32_t z) const {
        if(x>=255 || z>=255) return nullptr;
        auto it=addresses.find(x+255*z);
        return it==addresses.end()?nullptr:&points[it->second];
    }
    uint8_t elevation(uint32_t x,uint32_t z) const {
        expect(x<33 && z<33,"invalid elevation sample");
        return uint8_t(heights[(halfZ/2+z*halfZ/32)*(2*halfX+1)+halfX/2+x*halfX/32]);
    }
};

class Catalog {
    std::vector<Race> armies;
    std::vector<Province> places;
    std::map<Str,Field> fields;
    std::map<Str,uint32_t> positions;
    uint64_t signature=digest("DXP2.Kronus.29");
public:
    explicit Catalog(const Fetch& fetch) {
        using local::Definition;
        auto read=[&](Str name) {
            auto key="scenarios/sp/"+local::lower(name);
            auto body=fetch(key);
            expect(!body.empty() && body.size()<=1024*1024,"missing or oversized local campaign resource");
            signature=local::stamp(signature,key,body);
            return body;
        };
        auto moduleBody=read("kronus.mmcamp");
        expect(Definition(moduleBody).key("MapFile")=="Kronus","wrong DXP2 campaign");
        auto mapBody=read("kronus.map");
        Definition map(mapBody);
        // All 25 entries name a shared cinematic. Include its data in the
        // local comparison, but never offer its SGB as a selectable battle.
        auto intro=read("cinematic.sgb");
        Reader movie{intro};
        expect(movie.take(16)==Bytes("Relic Chunky\r\n\x1a\0",16) && movie.number()==1 && movie.number()==1,
               "bad common scene");
        auto info=local::block(local::block(movie,"FOLDSCEN",2004),"DATAWMHD",2001);
        info.take(8);
        expect(info.text()=="DXP2","foreign common scene");
        read("cinematic.scar");
        read("cinematic.nis");
        auto races=map.list("Races");
        auto names=map.list("Territories");
        expect(races.size()==7 && names.size()==25,"wrong Kronus edition");
        std::set<Str> commanders,bases;
        for(const auto& name:races) {
            auto raceBody=read("races/"+name+".race");
            Definition race(raceBody);
            auto commander=race.key("CommanderName");
            expect(commanders.insert(commander).second,"duplicate campaign commander");
            armies.push_back({name,commander,race.title("ForceName")});
        }
        for(const auto& name:names) positions.emplace(name,static_cast<uint32_t>(positions.size()));
        std::map<Str,Str> fieldOwner;
        std::set<Str> titles;
        uint32_t scripted=0,edges=0;
        for(const auto& name:names) {
            auto body=read(name+".ter");
            Definition ter(body);
            expect(ter.key("CinematicIntro")=="cinematic","unexpected common scene");
            Province site;
            site.name=name;
            site.title=ter.title("Name");
            expect(titles.insert(site.title).second,"duplicate province title");
            site.primary=ter.key("OwnerPrimary");
            site.secondary=ter.key("OwnerSecondary");
            race(site.primary);
            race(site.secondary);
            site.strength=ter.number("StartingMilitaryStrength",15);
            site.requisition=ter.number("PlanetaryRequisition",999999);
            site.stronghold=ter.flag("Stronghold");
            site.scripted=ter.flag("ScriptedMission");
            if(site.stronghold) expect(site.scripted && bases.insert(site.primary).second,"bad stronghold");
            scripted+=site.scripted?1u:0u;
            for(const auto& other:ter.list("NeighborTerritories")) {
                expect(other!=name && site.neighbours.insert(id(other)).second,"invalid province edge");
                ++edges;
            }
            site.missions={ter.key("MissionFileAttacking"),ter.key("MissionFileAttackingConquered"),
                           ter.key("MissionFileDefending")};
            for(const auto& stem:site.missions) {
                const auto base="scenarios/sp/"+local::lower(stem);
                auto owner=fieldOwner.emplace(base,name);
                expect(owner.first->second==name,"ambiguous province for battlefield");
                if(!fields.count(stem)) {
                    auto sgb=fetch(base+".sgb");
                    auto script=fetch(base+".scar");
                    auto scene=fetch(base+".nis");
                    auto entry=fields.try_emplace(stem,stem,sgb,script,scene);
                    auto& field=entry.first->second;
                    // Vanilla Stronghold_Necron has its own string key.
                    bool special=name=="Thurabis_Plateau" && stem=="Stronghold_Necron" &&
                                 site.title=="$2850400" && field.title=="$2652000";
                    expect(special || field.title==site.title,"map title does not match territory");
                    signature=local::stamp(signature,stem,std::to_string(field.signature));
                }
            }
            if(site.scripted) expect(fields.at(site.missions[0]).scar,"missing scripted attack");
            places.push_back(std::move(site));
        }
        expect(fields.size()==42 && bases.size()==7 && scripted==11 && edges==84,"incomplete Kronus catalog");
        for(uint32_t i=0;i<places.size();++i)
            for(auto j:places[i].neighbours) expect(places[j].neighbours.count(i)==1,"one-way province link");
        std::set<uint32_t> reached{0};
        std::vector<uint32_t> stack{0};
        while(!stack.empty()) {
            auto i=stack.back();
            stack.pop_back();
            for(auto j:places[i].neighbours) if(reached.insert(j).second) stack.push_back(j);
        }
        expect(reached.size()==places.size(),"disconnected Kronus graph");
    }
    uint64_t stamp() const { return signature; }
    const auto& races() const { return armies; }
    const auto& provinces() const { return places; }
    const auto& maps() const { return fields; }
    const Race& race(Bytes name) const {
        for(const auto& entry:armies) if(entry.name==name) return entry;
        throw std::invalid_argument("unknown Kronus race");
    }
    uint32_t id(const Str& name) const {
        auto i=positions.find(name);
        expect(i!=positions.end(),"unknown Kronus province");
        return i->second;
    }
    const Str& stem(uint32_t site,Route use) const {
        expect(site<places.size(),"unknown Kronus site");
        return places[site].missions[index(use)];
    }
    const Field& field(uint32_t site,Route use) const { return fields.at(stem(site,use)); }
};
} // namespace vc::kronus29
