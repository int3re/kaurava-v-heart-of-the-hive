#include "campaign.hpp"
#include <iostream>
#include <fstream>
#include <filesystem>
#include <cassert>
#ifdef NDEBUG
#error Tests require assertions
#endif
namespace fs=std::filesystem;
using namespace vc;

static void checkHost(Campaign game,const Checkpoint* before,const Checkpoint& after) {
    CampaignHost solo(Mode::Solo,game,0,before);
    assert(solo.phase()==Phase::Stock && !solo.ready(solo.ticket()));
    CampaignHost host(Mode::Host,game,197,before);
    auto ticket=host.ticket(),bad=ticket;
    bad.checkpoint^=1;
    assert(!host.ready(bad) && host.ready(ticket));
    if(host.phase()==Phase::Map || host.phase()==Phase::ChooseCampaignStart) {
        assert(!host.start(1,ticket,0));
        assert(host.start(0,ticket,0));
        assert(!host.start(0,ticket,0));
    }
    assert(host.phase()==Phase::Fight);
    ticket=host.ticket();
    coop::OwnershipView a(0),b(1);
    std::vector<Unit> start={{92,3},{95,7}};
    for(uint32_t i=16;i>0;i--) start.push_back({i,5});
    auto grants=host.deploy(5,start);
    assert(grants.size()==16);
    try {host.produced({96,7},1);assert(false);} catch(const std::invalid_argument&) {}
    grants.push_back(host.produced({17,5},1));
    grants.push_back(host.produced({18,5},0));
    for(uint32_t i=1;i<=18;i++) {
        uint8_t owner=uint8_t(i<=16?(i-1)%2:i%2);
        auto grant=grants[i-1];
        assert(grant.owner==owner && grant.netId==i);
        Unit unit{i,5};
        a.apply(grant); b.apply(grant); b.apply(grant);
        assert(a.digest()==b.digest());
        uint32_t epoch=0;
        assert((owner==0?a:b).mayPublish(i,epoch));
        assert(!(owner==0?b:a).mayPublish(i,epoch));
        assert(!host.command(ticket,owner^1,unit,epoch,1));
        assert(!host.command(ticket,owner,unit,epoch+1,1));
        assert(!host.command(bad,owner,unit,epoch,1));
        assert(!host.command(ticket,owner,{i,7},epoch,1));
        assert(host.command(ticket,owner,unit,epoch,1));
        assert(!host.command(ticket,owner,unit,epoch,1));
    }
    assert(!host.endBattle(ticket,1));
    assert(host.endBattle(ticket,0));
    assert(!host.command(ticket,0,{1,5},1,2));
    assert(!host.resume(ticket,after,1));
    if(before) assert(!host.resume(ticket,*before,0));
    assert(host.resume(ticket,after,0));
    assert(!host.resume(ticket,after,0) && !host.ready(ticket));
    if(after.place==Place::Complete) assert(host.phase()==Phase::Finished);
    else {
        assert(host.ready(host.ticket()));
        assert(host.phase()==(after.place==Place::Battle ? Phase::Fight : Phase::Map));
    }
}
static void reject(Bytes data, Campaign game) {
    try { inspect(data,game); } catch(const std::invalid_argument&) { return; }
    throw std::runtime_error("invalid input was accepted");
}
// Generated from simple schema values. No engine files or player strings.
namespace fixture {
using S=std::string;
static S word(uint32_t v) {
    S bytes;
    for(int i=0;i<4;++i) {
        bytes.push_back(static_cast<char>(v&255));
        v>>=8;
    }
    return bytes;
}
static S text(const S& s) { return word(static_cast<uint32_t>(s.size()))+s; }
static S block(const S& tag,uint32_t ver,const S& bytes,const S& label={}) {
    assert(tag.size()==8);
    return tag+word(ver)+word(static_cast<uint32_t>(bytes.size()))+text(label)+bytes;
}
static S root(const S& body) { return S("Relic Chunky\r\n\x1a\0",16)+word(1)+word(1)+body; }
struct Map {
    uint32_t version=2004, count=36, factions=11, supply=500;
    S name="first", post=word(0), squad=word(0);
    S tail=word(32)+word(UINT32_MAX)+S(14,'\0');
    uint32_t owner=10;
    bool reverse=false, duplicate=false;
    S make() const {
        S sites=word(count);
        for(uint32_t i=0;i<count;++i) {
            sites+=word(i==31?owner:3)+word(1);
            sites+=(i==32?post+squad:word(0)+word(0));
            sites+=S(12,'\0')+S(1,'\1');
        }
        if(version==2004) sites+=tail;
        S races=word(factions)+S(factions*36+28,'\0');
        std::vector<S> records={
            block("DATAMMCD",2001,word(1)+word(0)),
            block("DATAMMPL",2004,word(supply)),
            block("DATAMMRA",2008,races),
            block("DATAMMTR",version,sites),
            block("DATAMMPR",2000,word(0)),
            block("DATAMMWG",2001,word(2)+word(100)+word(101)),
            block("DATAMMGR",2002,word(0)),
            block("DATAMMPE",2000,word(0)),
            block("DATAMMSP",2000,word(0)),
            block("DATAMMHG",2000,word(0))
        };
        if(reverse) std::reverse(records.begin(),records.end());
        if(duplicate) records.push_back(records.front());
        S payload;
        for(const auto& record:records) payload+=record;
        return root(block("FOLDSGMM",2000,block("DATASGFI",2000,text(name))+
            block("FOLDMMCS",2002,payload,name),name));
    }
};
static S battle(const S& moduleName,const S& map,const S& config={},
                bool conflict=false,bool outside=false) {
    const auto header=block("DATAWMHD",2001,S(8,'\0')+text(moduleName));
    const auto desc=block("DATASDSC",2,S(16,'\0')+text(moduleName)+word(0)+text("DATA:Scenarios\\SP\\"+map));
    const auto info=block("FOLDAPPD",2,block("FOLDGINF",2,block("FOLDWMAN",2,desc)));
    const auto reference=block("FOLDSREF",2,conflict?block("DATASDSC",2,"other"):desc);
    const auto cfg=block("DATALCFG",1,config);
    S script=outside ? cfg : block("FOLDSMEG",2002,block("FOLDSCAR",2,block("FOLDSCAR",2,cfg)));
    return root(block("FOLDSVGM",2005,header+info+reference+(config.empty()?S{}:script)));
}
static void checkReplay(const Checkpoint& before,const Checkpoint& changed,const Checkpoint& alias) {
    assert(before.digest==alias.digest && changed.digest!=before.digest);
    CampaignHost host(Mode::Host,before.game,1,&before);
    assert(host.ready(host.ticket()) && host.start(0,host.ticket(),0));
    assert(host.endBattle(host.ticket(),0));
    assert(!host.resume(host.ticket(),alias,0));
    assert(host.resume(host.ticket(),changed,0));
    assert(host.ready(host.ticket()) && host.start(0,host.ticket(),0));
    assert(host.endBattle(host.ticket(),0));
    assert(!host.resume(host.ticket(),alias,0)); // Older than the last map.
    assert(host.phase()==Phase::AwaitingGame);
}
static void checkMaps() {
    constexpr auto k5=Campaign::KauravaV;
    for(auto g:{Campaign::DarkCrusade,Campaign::Soulstorm,k5}) {
        Map value;
        if(g==Campaign::DarkCrusade) {value.version=2002;value.count=25;value.factions=8;}
        if(g==Campaign::Soulstorm) {value.version=2003;value.count=31;value.factions=10;}
        auto raw=value.make();
        auto first=inspect(raw,g);
        assert(first.territories==value.count && first.wargear.size()==2 && first.wargear[1]==101);
        for(auto other:{Campaign::DarkCrusade,Campaign::Soulstorm,k5})
            if(g!=other) reject(raw,other);
        reject(raw,Campaign::Tartarus);
        reject(Bytes(raw).substr(0,raw.size()-1),g);
        value.name="a much longer display name";
        auto alias=inspect(value.make(),g);
        assert(alias.digest==first.digest);
        value.reverse=true;
        assert(inspect(value.make(),g).digest==first.digest);
        ++value.supply;
        auto second=inspect(value.make(),g);
        checkReplay(first,second,alias);
        checkHost(g,&first,second);
        value.duplicate=true;
        reject(value.make(),g);
    }
    Map k;
    auto original=inspect(k.make(),k5);
    k.post=word(2)+text("test_pump")+text("test_hive");
    k.squad=word(1)+text("test_squad");
    auto garrison=inspect(k.make(),k5);
    assert(garrison.digest!=original.digest && garrison.factions==11 && garrison.sites.size()==36);
    assert(garrison.sites[31].owner==10 && garrison.sites[32].buildings.at(1)=="test_hive");
    assert(garrison.sites[32].garrison.at(0)=="test_squad" && garrison.sites[35].owner==3);
    assert(garrison.selected==32 && garrison.target==UINT32_MAX);
    k.squad=word(1)+text("test_other");
    assert(inspect(k.make(),k5).digest!=garrison.digest);
    k.squad=word(UINT32_MAX);
    reject(k.make(),k5);
    k=Map{}; k.post=word(1)+word(UINT32_MAX);
    reject(k.make(),k5);
    k=Map{}; k.tail.pop_back();
    reject(k.make(),k5);
    k=Map{}; k.tail+=word(0);
    reject(k.make(),k5);
    k=Map{}; k.owner=11;
    reject(k.make(),k5);
    k=Map{}; k.count=35;
    reject(k.make(),k5);
    k=Map{}; k.factions=10;
    reject(k.make(),k5);
    k=Map{}; k.tail=word(36)+word(UINT32_MAX)+S(14,'\0');
    reject(k.make(),k5);
    std::cout<<"PASS: synthetic DC/SS/K5 maps, renamed and reordered saves, replay history, variable garrisons\n";
}
static void checkBattles() {
    constexpr auto k5=Campaign::KauravaV;
    assert(module("KauravaNative")==k5 && module("DXP3")==Campaign::Soulstorm);
    for(auto name:{"DXP2","DXP3","WXP","W40k"}) {
        auto stock=battle(name,"test_stock");
        assert(inspect(stock,module(name)).place==Place::Battle);
        reject(stock,k5);
    }
    const S brood="K5Brood =  \r\n{\r\n}\r\n";
    const std::map<S,S> markers={{"cistern","K5Hive"},{"terraces","K5Delta"},
        {"glasshouse","K5Delta"},{"breakwater","K5Port"},{"masts","K5Masts"}};
    for(const auto& item:markers) {
        S map=S("4p_k5_")+item.first;
        S rule=item.second+" = {}\n";
        S data=battle("DXP3",map,brood+rule);
        auto combat=inspect(data,k5);
        assert(combat.place==Place::Battle && combat.scenario=="DATA:Scenarios\\SP\\"+map);
        reject(data,Campaign::Soulstorm);
        reject(data,Campaign::DarkCrusade);
        reject(battle("DXP3",map),k5);
        reject(battle("DXP3",map,brood),k5);
        reject(battle("DXP3",map,rule),k5);
        reject(battle("DXP3",map,"Fake"+brood+rule),k5);
        reject(battle("DXP3",map,"K5BroodStatus = {}\n"+rule),k5);
        reject(battle("DXP3",map,brood+rule,true),k5);
        reject(battle("DXP3",map,brood+rule,false,true),k5);
        reject(battle("DXP2",map,brood+rule),k5);
        reject(battle("DXP3",map+"_copy",brood+rule),k5);
    }
    const S landing="K5Landing =  \r\n{\r\nroutes = {}\r\n}\r\n";
    const std::map<S,uint32_t> gates={{"8P_MORHOLT_RANGE",23},{"8P_Morholt_Range",23},
        {"8P_JALAGANDA_LOWLANDS",3},{"8P_Jalaganda_Lowlands",3}};
    for(const auto& item:gates) {
        const auto& id=item.first;
        const auto target=item.second;
        auto raw=battle("DXP3",id,landing+brood);
        auto combat=inspect(raw,k5);
        assert(combat.target==target && combat.scenario=="DATA:Scenarios\\SP\\"+id);
        reject(raw,Campaign::Soulstorm);
        reject(raw,Campaign::DarkCrusade);
        reject(battle("DXP3",id),k5);
        reject(battle("DXP3",id,brood),k5);
        reject(battle("DXP3",id,landing),k5);
        reject(battle("DXP3",id,brood+"K5LandingFake = {}\n"),k5);
        reject(battle("DXP3",id,brood+landing,true),k5);
        reject(battle("DXP3",id,brood+landing,false,true),k5);
        reject(battle("DXP2",id,brood+landing),k5);
        reject(battle("DXP3",id+"_extra",brood+landing),k5);
        auto ordinary=inspect(battle("DXP3",id),Campaign::Soulstorm);
        assert(ordinary.place==Place::Battle && ordinary.target==UINT32_MAX);
        Map pending;
        assert(!matchesKauravaBattle(inspect(pending.make(),k5),combat));
        pending.tail=word(target)+word(target)+S(14,'\0');
        auto strategy=inspect(pending.make(),k5);
        assert(matchesKauravaBattle(strategy,combat));
        assert(!matchesKauravaBattle(strategy,ordinary));
        assert(!matchesKauravaBattle(combat,strategy));
        assert(!matchesKauravaBattle(strategy,strategy));
        // Selected is not necessarily the province being fought over.
        pending.tail=word(target)+word(target==3?23:3)+S(14,'\0');
        assert(!matchesKauravaBattle(inspect(pending.make(),k5),combat));
        checkHost(k5,&strategy,combat);
    }
    for(auto invalid:{"8P_UNKNOWN","8P_JALAGANDA","8P_MORHOLT_RANGE.sgb",
                      "4p_k5_MORHOLT_RANGE","8P_JALAGANDA_LOWLANDS\\extra","8p_morholt_range"}) {
        reject(battle("DXP3",invalid,brood+landing),k5);
    }
    reject(battle("DXP3","test_stock",brood),k5);
    reject(battle("DXP3","test_stock",brood),Campaign::Soulstorm);
    Map value;
    auto first=inspect(value.make(),k5);
    value.name="copy";
    CampaignHost transition(Mode::Host,k5,17,&first);
    assert(transition.ready(transition.ticket()));
    assert(transition.start(0,transition.ticket(),0));
    assert(transition.endBattle(transition.ticket(),0));
    auto combat=inspect(battle("DXP3","4p_k5_cistern",brood+"K5Hive = {}\n"),k5);
    assert(transition.resume(transition.ticket(),combat,0));
    assert(transition.ready(transition.ticket()));
    assert(transition.phase()==Phase::Fight && transition.endBattle(transition.ticket(),0));
    assert(!transition.resume(transition.ticket(),inspect(value.make(),k5),0));
    value.owner=3;
    assert(transition.resume(transition.ticket(),inspect(value.make(),k5),0));
    std::cout<<"PASS: four stock battle headers, five K5 scenarios and two shared gate destinations, marker checks, map-battle-map replay\n";
}
} // namespace fixture

static int run(int argc,wchar_t** argv) {
    for(auto g:{Campaign::Tartarus,Campaign::WinterAssault,Campaign::DarkCrusade,Campaign::Soulstorm,Campaign::KauravaV}) {
        Checkpoint battle{g,Place::Battle,11,"fixture",0,{},{}};
        Checkpoint finalState{g,Place::Complete,12,{},0,{},{}};
        checkHost(g,nullptr,battle);
        checkHost(g,&battle,finalState);
    }
    std::cout<<"PASS: 5 synthetic campaigns, stock bypass, two views, ownership, replay and stale order rejection\n";
    fixture::checkMaps();
    fixture::checkBattles();
    std::map<uint64_t,Checkpoint> uniqueMaps;
    std::map<uint64_t,uint64_t> files;
    size_t maps=0,battles=0,renamed=0,withGarrison=0,matched=0,gates=0;
    std::map<fs::path,Checkpoint> strategies,combats;
    for(int k=1;k+1<argc;k+=2) {
        auto game=module(fs::path(argv[k]).string());
        fs::path file(argv[k+1]);
        expect(fs::file_size(file)<256*1024*1024,"oversized file");
        std::ifstream input(file,std::ios::binary);
        expect(input.good(),"unreadable file");
        std::string bytes((std::istreambuf_iterator<char>(input)),{});
        auto state=inspect(bytes,game);
        reject(Bytes(bytes).substr(0,bytes.size()-1),game);
        reject(bytes,game==Campaign::DarkCrusade?Campaign::Soulstorm:Campaign::DarkCrusade);
        if(game==Campaign::KauravaV) {
            reject(bytes,Campaign::Soulstorm);
            if(state.place==Place::Strategy) {
                ++maps;
                strategies.emplace(file,state);
                assert(state.territories==36 && state.factions==11 && state.sites.size()==36);
                auto prev=uniqueMaps.find(state.digest);
                if(prev!=uniqueMaps.end()) {
                    assert(prev->second.sections==state.sections);
                    if(files.at(state.digest)!=digest(bytes)) ++renamed;
                    CampaignHost h(Mode::Host,game,9,&prev->second);
                    assert(h.ready(h.ticket()) && h.start(0,h.ticket(),0));
                    assert(h.endBattle(h.ticket(),0));
                    assert(!h.resume(h.ticket(),state,0));
                } else {
                    uniqueMaps.emplace(state.digest,state);
                    files.emplace(state.digest,digest(bytes));
                }
                if(state.sites[32].buildings.size()==4 && state.sites[32].garrison.size()==2)
                    ++withGarrison;
            } else {
                ++battles;
                combats.emplace(file,state);
            }
        }
        checkHost(game,nullptr,state);
        checkHost(game,&state,Checkpoint{game,Place::Complete,45,{},0,{},{}});
    }
    // Match only the files supplied by the offline runner. Do not open
    // any other saves. The basename groups fixtures, the actual test is
    // against the parsed destination and game-specific scenario markers.
    for(const auto& sample:combats) {
        auto path=sample.first;
        const auto map=strategies.find(path.replace_extension(".cmp"));
        if(map==strategies.end()) continue;
        expect(matchesKauravaBattle(map->second,sample.second),"wrong paired battle target");
        ++matched;
        if(sample.second.target==3 || sample.second.target==23) ++gates;
    }
    if(maps+battles) {
        std::cout<<"PASS: KauravaNative "<<maps<<" strategic files, "<<uniqueMaps.size()
            <<" distinct states, "<<renamed<<" distinct-file aliases, "<<withGarrison
            <<" samples with 4 buildings + 2 squads, "<<battles<<" DXP3 battles, "
            <<matched<<" matched battle / map pairs ("<<gates<<" beyond the gates)\n";
    }
    return 0;
}
int wmain(int argc,wchar_t** argv) {
    try {expect(argc%2==1,"expected pairs: module and file");return run(argc,argv);}
    catch(const std::exception& e){ std::cerr<<e.what()<<"\n";return 1; }
}
