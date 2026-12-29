#include "scene30.hpp"
#include <atomic>
#include <cmath>

namespace vc::session19 {
namespace {
// Verified by following each of the 31 whitelisted squad aliases through
// squad_loadout_ext/trooper_base/type to the EBP animator and its WHM tracks.
constexpr std::array<Rig30,17> roster{{
    {"rangedgaunt",      "idle_1",    "move_1",     61,15,"vis_vis_fleshborer","",""},
    {"hormagaunt",       "idle_1",    "move_1",     91,19,"","",""},
    {"genestealer",      "idle_1",    "run_1",      61,19,"vis_rendingclaws","",""},
    {"warrior",          "idle_all_1","move_all_1",151,31,"vis_devourer","vis_crest_1",""},
    {"ravener",          "idle1",     "move1",      61,121,"","",""},
    {"lictor",           "idle_1",    "move_1",    101,19,"","",""},
    {"zoanthrope",       "idle_1",    "move_1",    101,31,"","",""},
    {"carnifex",         "idle_all_1","move_all_1",201,88,"vis_stfr","vis_stbk",""},
    {"gargoyle",         "idle1",     "move1",      16,16,"","",""},
    {"spinegaunt",       "idle_1",    "move_1",     61,15,"","",""}, // hive_guard EBP
    {"biovore",          "idle1",     "move1",      61,61,"","",""},
    {"spinegaunt",       "idle_1",    "move_1",     61,15,"","",""},
    {"trygon",           "idle_1",    "move_1_1",  151,61,"","",""},
    {"ripper",           "idle_1",    "run_1",     161,21,"","",""},
    {"carnifex_khazi",   "idle_all_1","move_all_1",201,88,"vis_dvfr","vis_dvbk",""},
    {"carnifex_skiller", "idle_all_1","move_all_1",201,88,"vis_stfr","vis_stbk",""},
    {"oldoneeye",        "idle_all_1","move_all_1",201,88,"vis_cc","vis_stbk","vis_oldeye"}
}};
uint64_t nextId() {
    // Includes new Scene30 instances constructed at a reused address.
    static std::atomic<uint64_t> counter{0};
    return ++counter;
}
double phase(uint64_t ms,uint32_t frames,uint32_t id) {
    // Independent deterministic pose offsets, including at UINT64_MAX.
    auto period=1000ULL*frames;
    return double((ms%period*30+id*7919ULL)%period)/double(period);
}
double smooth(double t) {
    t=std::clamp(t,0.,1.);
    return t*t*(3.-2.*t);
}
void validate(const Frame25& f) {
    expect(f.battle && f.battle<=f.token && f.province<detail::fields26.size() &&
           f.tyrant.header() && f.squads.size()<=4096 && f.points.size()<=256,"bad view");
    expect(!f.held || (f.squads.empty() && f.points.empty() && !f.tyrant.visible()),"scene leaked actors");
    Ids25 observed;
    uint32_t previous=0;
    for(const auto& r:f.squads) {
        expect(r.id>previous && r.id<=4096 && r.kind && r.kind<=roster.size() &&
               r.x<255 && r.z<255 && Vitality24{r.hp,r.maximum}.valid(),"bad actor");
        observed.emplace(r.id);
        previous=r.id;
    }
    const auto contains=[](const Ids25& a,const Ids25& b){
        return std::includes(a.begin(),a.end(),b.begin(),b.end());
    };
    expect(contains(observed,f.mine) && contains(f.mine,f.chosen) &&
           contains(observed,f.pending),"unobserved actor");
    const Point23* last=nullptr;
    expect(f.contacts.size()<=MaxContacts35 && (!f.held || f.contacts.empty()),"invalid contacts");
    const Contact35* previousContact=nullptr;
    for(const auto& item:f.contacts) {
        validateContact35(item,previousContact);
        previousContact=&item;
    }
    for(const auto& p:f.points) { validatePoint23(p,last); last=&p; }
}
} // namespace

const Rig30& rig30(uint32_t kind) {
    expect(kind && kind<=roster.size(),"unknown local actor");
    return roster[kind-1];
}

Ground30::Ground30(Bytes localStem,Bytes sgb):grid(localStem,sgb) {
    // Terrain20 already checked the complete HMAP/PFDR fingerprint, all
    // versions and dimensions. Retrieve full heights instead of the 33x33 UI.
    Reader in{sgb};
    in.take(24);
    for(auto name:{"FOLDSCEN","FOLDWSTC","FOLDTERR","FOLDTFAC","FOLDCHAN","DATAHMAP"})
        in.tail=in.find(name).data;
    in.take(8);
    heights=Str(in.tail);
}
double Ground30::metres(uint32_t address) const {
    expect(address<255,"outside field address");
    return (double(address)-127.)*grid.span()/127.;
}
double Ground30::height(double x,double z) const {
    const auto w=grid.halfX(),d=grid.halfZ();
    expect(std::abs(x)<=w && std::abs(z)<=d,"outside local terrain");
    const double u=w+x*.5,v=d+z*.5;
    const auto i=uint32_t(u),j=uint32_t(v);
    const auto stride=2*w+1;
    auto row=[&](uint32_t n) {
        const auto start=n*stride+i;
        const double left=uint8_t(heights[start]),right=uint8_t(heights[start+1]);
        return left+(right-left)*(u-i);
    };
    return .25*(row(j)*(1.-(v-j))+row(j+1)*(v-j));
}

void Scene30::Path::at(uint64_t now,double& px,double& pz,double& angle) const {
    const auto t=ms?std::min(1.,double(now-start)/ms):1.;
    px=x0+(x-x0)*t; pz=z0+(z-z0)*t;
    constexpr double turn=6.283185307179586;
    angle=std::remainder(a0+std::remainder(a-a0,turn)*smooth(t),turn);
}
void Scene30::Path::move(uint64_t now,double nx,double nz,bool fresh) {
    if(nx==x && nz==z) return; // picking a unit must not restart a stride
    const auto gap=now-start;
    double px,pz,angle;
    at(now,px,pz,angle);
    const auto dx=nx-px,dz=nz-pz;
    const auto distance=std::hypot(dx,dz);
    // Never invent a run across the battlefield after a teleport or a long
    // gap in a moving sample. No extrapolation beyond the last observation.
    if(!ms || gap>=ms+80) stride=now;
    ms=distance<.001 || distance>18. || !fresh?0:100;
    start=now;
    x0=px; z0=pz; a0=angle;
    x=nx; z=nz;
    if(distance>=.001) a=std::atan2(dx,dz);
}
Actor30 Scene30::Path::sample(uint64_t now,const Ground30& floor,const Frame25& f,const Reading& r) const {
    double px,pz,angle;
    at(now,px,pz,angle);
    const auto& rig=rig30(kind);
    const double blend=ms?smooth(double(now-stride)/80.)*smooth((ms+80.-double(now-start))/80.):0.;
    return {instance,r.id,kind,r.hp,r.maximum,{px,floor.height(px,pz),pz},angle,
            phase(now,rig.restFrames,r.id),phase(now,rig.walkFrames,r.id),blend,
            f.mine.count(r.id)!=0,f.chosen.count(r.id)!=0,f.pending.count(r.id)!=0};
}

void Scene30::hide() {
    frame={}; paths.clear();
    surface.clear();
}
Stream30 Scene30::connect() {
    if(busy) return {};
    busy=true;
    hide();terrain.reset();
    stream=nextId(); clock=received=lastToken=lastBattle=0; lastSite=UINT32_MAX;
    busy=false;
    return {stream};
}
bool Scene30::disconnect(Stream30 key) {
    if(busy || !stream || stream!=key.id) return false;
    busy=true;
    stream=0; hide(); terrain.reset();
    busy=false;
    return true;
}
bool Scene30::field(uint32_t site) {
    if(terrain && terrain->field().territory()==site) return true;
    terrain.reset();
    if(!load) return false;
    const auto data=load(site);
    if(data.empty()) return false;
    terrain.emplace(detail::fields26[site].stem,data);
    return true;
}
Draw30 Scene30::update(Frame25 next,uint64_t now) {
    if(!next.token) {
        if(frame.token) hide();
        return Draw30::Hidden;
    }
    if(next.token<lastToken || next.battle<lastBattle) {
        if(frame.token && now-received>=3000) { hide(); return Draw30::Hidden; }
        return Draw30::Ignored;
    }
    if(next.token==lastToken) {
        // A redraw or duplicate must never bring back an expired picture.
        if(!frame.token) return Draw30::Ignored;
        if(now-received>=3000) { hide(); return Draw30::Hidden; }
    } else {
        validate(next);
        expect(next.battle!=lastBattle || next.province==lastSite,"wrong battle province");
        if(next.battle!=lastBattle) hide();
        const bool fresh=now-received<=500;
        lastToken=next.token; lastBattle=next.battle; lastSite=next.province; received=now;
        if(next.held) { hide(); return Draw30::Hidden; }
        if(!field(next.province)) { hide(); return Draw30::Invalid; }
        std::map<uint32_t,Path> visible;
        for(const auto& r:next.squads) {
            // Inert margins of rectangular maps are not positions. Do not
            // clamp a hidden squad onto the nearest visible border.
            if(!terrain->field().inside(r.x,r.z)) continue;
            const auto x=terrain->metres(r.x),z=terrain->metres(r.z);
            auto it=paths.find(r.id);
            auto& path=visible[r.id];
            if(it!=paths.end() && it->second.kind==r.kind) {
                path=it->second;
                path.move(now,x,z,fresh);
            } else {
                path.instance=nextId(); path.kind=r.kind; path.start=now;
                path.x=x; path.z=z;
            }
        }
        paths.swap(visible);
        frame=std::move(next);
    }
    View30 view{stream,frame.battle,frame.token,frame.province,frame.tyrant,{},{},{}};
    view.actors.reserve(paths.size());
    for(const auto& row:frame.squads) {
        auto path=paths.find(row.id);
        if(path!=paths.end()) view.actors.push_back(path->second.sample(now,*terrain,frame,row));
    }
    view.points.reserve(frame.points.size());
    for(const auto& p:frame.points) {
        if(!terrain->field().inside(p.x,p.z)) continue;
        const auto x=terrain->metres(p.x),z=terrain->metres(p.z);
        view.points.push_back({p,{x,terrain->height(x,z),z}});
    }
    // Replace every frame. No interpolation or stable ids for hostile units.
    for(const auto& p:frame.contacts) {
        if(!terrain->field().inside(p.x,p.z)) continue;
        const auto x=terrain->metres(p.x),z=terrain->metres(p.z);
        view.contacts.push_back({p.kind,{x,terrain->height(x,z),z}});
    }
    if(!surface.replace(*terrain,view)) { hide(); return Draw30::Invalid; }
    return Draw30::Visible;
}
} // namespace vc::session19
