#include "session29.hpp"
#include <iostream>
#include <sstream>

// Offline only. GET asks this process's own fixture for local DXP2 bytes.
// Only packets explicitly relayed by test_kronus29.py cross to the other peer.
namespace {
using namespace vc::kronus29;
using vc::expect;
using vc::Bytes;
using vc::Phase;
Str hex(Bytes data) {
    constexpr char alphabet[]="0123456789abcdef";
    Str result;
    result.reserve(data.size()*2);
    for(auto byte:data) {
        auto n=uint8_t(byte);
        result+=alphabet[n>>4];
        result+=alphabet[n&15];
    }
    return result;
}
Str unhex(Bytes s) {
    auto number=[](char c) {
        if(c>='0' && c<='9') return c-'0';
        expect(c>='a' && c<='f',"hex digit");
        return c-'a'+10;
    };
    expect(s.size()%2==0,"hex length");
    Str out;
    out.reserve(s.size()/2);
    for(size_t i=0;i<s.size();i+=2) out+=static_cast<char>(number(s[i])*16+number(s[i+1]));
    return out;
}
Str fetch(const Str& path) {
    std::cout<<"GET "<<path<<std::endl;
    Str line;
    expect(bool(std::getline(std::cin,line)),"missing local data");
    return unhex(line);
}
template<class T> T get(std::istream& line) {
    T value;
    expect(bool(line>>value),"missing field");
    return value;
}
Str readPacket(std::istream& line) { return unhex(get<Str>(line)); }
Str summary(const Catalog& db) {
    size_t links=0,scripted=0,hq=0,scar=0,nis=0;
    std::array<size_t,4> count{};
    for(const auto& site:db.provinces()) {
        links+=site.neighbours.size();
        if(site.stronghold) ++hq;
        if(site.scripted) ++scripted;
    }
    for(const auto& row:db.maps()) {
        if(row.second.scar) ++scar;
        if(row.second.nis) ++nis;
        for(auto& p:row.second.points) ++count.at(p.kind);
    }
    std::ostringstream s;
    s<<"READY "<<db.stamp()<<' '<<db.provinces().size()<<' '<<db.maps().size()<<' '<<links/2
     <<' '<<hq<<' '<<scripted<<' '<<scar<<' '<<nis<<' '<<count[1]<<' '<<count[2]<<' '<<count[3];
    for(auto& race:db.races()) s<<' '<<race.name<<'/'<<race.commander<<'/'<<race.title;
    return s.str();
}
Str metadata(const Catalog& db,uint32_t site) {
    const auto& row=db.provinces().at(site);
    std::ostringstream s;
    s<<row.name<<' '<<row.title<<' '<<row.primary<<' '<<row.secondary<<' '<<row.strength
     <<' '<<row.requisition<<' '<<row.stronghold<<' '<<row.scripted;
    for(unsigned i=0;i<3;++i) s<<' '<<db.stem(site,static_cast<Route>(i));
    for(auto id:row.neighbours) s<<' '<<id;
    return s.str();
}
Str geometry(const Field& f) {
    Str out;
    wire::word(out,f.halfX);
    wire::word(out,f.halfZ);
    for(uint32_t z=0;z<255;++z) for(uint32_t x=0;x<255;++x)
        out+=static_cast<char>(f.inside(x,z)?(f.open(x,z)?1:0):2);
    for(uint32_t z=0;z<33;++z) for(uint32_t x=0;x<33;++x)
        out+=static_cast<char>(f.elevation(x,z));
    for(uint32_t z=0;z<255;++z) for(uint32_t x=0;x<255;++x) if(auto point=f.point(x,z)) {
        wire::word(out,x+z*255);
        wire::word(out,point->kind);
        for(float v:{point->x,point->z}) {
            uint32_t bits;
            std::memcpy(&bits,&v,sizeof(bits));
            wire::word(out,bits);
        }
    }
    return hex(out);
}
Str describe(const View& v) {
    std::ostringstream s;
    s<<v.serial<<' '<<v.token<<' '<<v.map<<' '<<vc::digest(v.strategy)<<' ';
    if(v.phase==Phase::Waiting) s<<"WAIT";
    if(v.phase==Phase::Map) s<<"MAP";
    if(v.phase==Phase::Fight) {
        s<<(v.cinematic?"PAUSED ":"FIGHT ")<<v.site<<' '<<index(v.route)<<' '<<v.slot;
        for(auto& grant:v.grants) s<<' '<<grant.first<<'/'<<grant.second.owner<<'/'<<grant.second.epoch;
    }
    return s.str();
}
Move order(std::istream& in) {
    return {get<uint32_t>(in),get<uint32_t>(in),get<uint32_t>(in),static_cast<Action>(get<uint32_t>(in))};
}
class Harness {
    Catalog db{fetch};
    bool first;
    Link pair{91,107,0,2901,{}};
    std::optional<Leader> leader;
    std::optional<Partner> partner;
    uint32_t applied=0;
public:
    explicit Harness(bool host):first(host) { std::cout<<summary(db)<<std::endl; }
    Str execute(std::istream& line) {
        auto op=get<Str>(line);
        if(op=="ARMY") {
            Link chosen=pair;
            chosen.army=get<Str>(line);
            chosen.session=get<uint64_t>(line);
            chosen.validate(db);
            pair=chosen;
            if(first) leader.emplace(db,pair);
            else partner.emplace(db,pair);
            applied=0;
            return "OK";
        }
        if(op=="PROVINCE") return metadata(db,get<uint32_t>(line));
        if(op=="FIELD") {
            auto site=get<uint32_t>(line);
            return geometry(db.field(site,static_cast<Route>(get<uint32_t>(line))));
        }
        expect(leader || partner,"missing local session");
        if(op=="VIEW") return describe(first?leader->view():partner->view());
        if(first) {
            if(op=="STRATEGY") return hex(leader->strategy(readPacket(line)));
            if(op=="BATTLE" || op=="DUPLICATE" || op=="WRONG_RACE") {
                auto province=get<Str>(line);
                auto use=static_cast<Route>(get<uint32_t>(line));
                auto save=readPacket(line);
                // Shared slot 2. A mirrored enemy commander on slot 4 must be ignored.
                const auto& commander=db.race(pair.army).commander;
                std::vector<Actor> units={{30,2,commander},{91,4,commander},{45,2,"scout"},
                                          {11,2,"line_a"},{15,2,"line_b"}};
                if(op=="DUPLICATE") units.push_back({30,2,"double"});
                auto race=pair.army;
                if(op=="WRONG_RACE") race=db.races()[race==db.races().front().name?1:0].name;
                return hex(leader->battle(province,use,save,race,2,std::move(units)));
            }
            if(op=="SCENE") {
                const auto& commander=db.race(pair.army).commander;
                return hex(leader->update(true,{30,45},
                    {{{50,2,commander},1},{{56,2,"new_squad"},1},{{66,2,"new_squad"},0}}));
            }
            if(op=="RESUME") return hex(leader->update(false,{},{}));
            if(op=="PURCHASE") {
                Actor unit{get<uint32_t>(line),get<uint32_t>(line),"recruit"};
                return hex(leader->update(false,{},{{unit,get<uint32_t>(line)}}));
            }
            if(op=="RETIRE") return hex(leader->update(false,{get<uint32_t>(line)},{}));
            if(op=="ACK") {
                auto id=get<Peer>(line);
                return hex(leader->acknowledge(id,readPacket(line)));
            }
            if(op=="COMPLETE") {
                auto id=get<Peer>(line);
                leader->complete(id,readPacket(line));
                return "OK";
            }
            if(op=="RETRY") return hex(leader->retry());
            if(op=="USE" || op=="LOCAL") {
                auto permit=get<uint32_t>(line);
                auto submit=[&](const Move&) {
                    if(!permit) return false;
                    ++applied;
                    return true;
                };
                if(op=="USE") {
                    auto id=get<Peer>(line);
                    expect(leader->remoteMove(id,readPacket(line),submit),"rejected guest order");
                } else {
                    auto cmd=order(line);
                    auto epoch=get<uint32_t>(line);
                    auto seq=get<uint64_t>(line);
                    expect(leader->localMove(cmd,epoch,seq,submit),"rejected host order");
                }
                return "DONE "+std::to_string(applied);
            }
        } else {
            if(op=="PREPARE") {
                auto id=get<Peer>(line);
                return hex(partner->prepare(id,readPacket(line)));
            }
            if(op=="COMMIT") {
                auto id=get<Peer>(line);
                return hex(partner->commit(id,readPacket(line)));
            }
            if(op=="ORDER") {
                auto cmd=order(line);
                return hex(partner->move(cmd,get<uint64_t>(line)));
            }
        }
        throw std::invalid_argument("unsupported operation");
    }
};
}
int main(int argc,char** argv) {
    std::ios::sync_with_stdio(false);
    if(argc!=2 || (Str(argv[1])!="host" && Str(argv[1])!="partner")) return 2;
    try {
        Harness test(Str(argv[1])=="host");
        Str line;
        while(std::getline(std::cin,line)) {
            if(line=="QUIT") return 0;
            std::istringstream in(line);
            try { std::cout<<test.execute(in)<<std::endl; }
            catch(const std::invalid_argument&) { std::cout<<"REJECT"<<std::endl; }
        }
    } catch(const std::invalid_argument& e) {
        std::cerr<<e.what()<<std::endl;
        return 3;
    }
    return 4;
}
