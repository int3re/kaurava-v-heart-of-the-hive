#pragma once
#include "controls25.hpp"
#include "terrain20.hpp"
#include <array>

// One guest presentation on the simulation thread. There is deliberately no
// interface for producing orders, inspecting engine handles or creating EBPs.
namespace vc::session19 {
struct Rig30 {
    // All asset and clip names are local literals. The wire carries kind only.
    Bytes stem,rest,walk;
    uint32_t restFrames,walkFrames; // WHM clocks, 30 Hz
    Bytes layerA,layerB,layerC;     // representative kit, not an upgrade report
};
const Rig30& rig30(uint32_t kind);

class Ground30 {
    Terrain20 grid;
    Str heights; // validated full HMAP, 2 m spacing, quarter-metre elevations
public:
    Ground30(Bytes localStem,Bytes sgb);
    const Terrain20& field() const { return grid; }
    double metres(uint32_t address) const;
    double height(double x,double z) const;
};

struct Spot30 { double x=0,y=0,z=0; };
struct Actor30 {
    uint64_t instance; // presentation lifetime, never a game handle
    uint32_t id,kind,hp,maximum;
    Spot30 position;
    double yaw; // radians clockwise from local +Z, estimated from travel
    double restPhase,walkPhase,walking; // normalized phases and crossfade
    bool mine,selected,pending;
};
struct Mark30 { Point23 point; Spot30 position; };
struct Echo35 { uint32_t kind; Spot30 position; };
struct View30 {
    uint64_t stream,battle,token;
    uint32_t province;
    Vitality24 tyrant; // no commander position is transmitted
    std::vector<Actor30> actors;
    std::vector<Mark30> points;
    std::vector<Echo35> contacts;
};
struct Surface30 {
    // Synchronous replace, not append. Drop every absent instance immediately.
    // Copy any data retained past this call. Returning false clears the surface.
    virtual bool replace(const Ground30& ground,const View30& view)=0;
    virtual void clear() noexcept=0;
    virtual ~Surface30()=default;
};
struct Stream30 { uint64_t id=0; };
enum class Draw30 { Hidden, Visible, Invalid, Ignored };
using LocalMap30=std::function<Str(uint32_t site)>;

class Scene30 {
    struct Path {
        uint64_t instance=0,start=0,stride=0;
        uint32_t kind=0,ms=0;
        double x0=0,z0=0,a0=0,x=0,z=0,a=0;
        void at(uint64_t now,double& px,double& pz,double& angle) const;
        void move(uint64_t now,double nx,double nz,bool fresh);
        Actor30 sample(uint64_t now,const Ground30& floor,const Frame25& frame,const Reading& row) const;
    };
    Surface30& surface;
    LocalMap30 load;
    std::optional<Ground30> terrain;
    std::map<uint32_t,Path> paths;
    Frame25 frame;
    uint64_t stream=0,clock=0,received=0,lastToken=0,lastBattle=0;
    uint32_t lastSite=UINT32_MAX;
    bool busy=false;
    void hide();
    bool field(uint32_t site);
    Draw30 update(Frame25 next,uint64_t now);
public:
    // The local renderer outlives this adapter. Map provider handles only an
    // allow-listed numeric site. In a campaign, resolve it via mapKey27(site).
    Scene30(Surface30& target,LocalMap30 source):surface(target),load(std::move(source)) {}
    Scene30(const Scene30&)=delete;
    Scene30& operator=(const Scene30&)=delete;
    ~Scene30() { if(stream) surface.clear(); }
    Stream30 connect();
    bool disconnect(Stream30 key);
    // Always pull a fresh value from Campaign27. Do not retain a frame in an
    // event or pair it with the key of a later connection. No detached threads.
    template<class Campaign>
    Draw30 draw(Stream30 key,Campaign& source,uint64_t now) {
        if(busy || !stream || key.id!=stream || now<clock) return Draw30::Ignored;
        busy=true;
        struct Guard { bool& active; ~Guard(){ active=false; } } guard{busy};
        clock=now;
        try {
            return update(source.observe30(),now);
        } catch(const std::exception&) {
            hide();
            return Draw30::Invalid;
        }
    }
};
} // namespace vc::session19
