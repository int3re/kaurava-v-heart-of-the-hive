// Standalone, offline QA only. Binary scene on stdin, one PNG on stdout.
// Neither the scene nor a model or texture path can be supplied by a peer.
#define NOMINMAX
#include <windows.h>
#include <objidl.h>
#include <gdiplus.h>
#include <io.h>
#include <fcntl.h>
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <memory>
#include <stdexcept>
#include <string>
#include <vector>

namespace {
using U = uint32_t;
constexpr int width = 1600, height = 960, field = 1180, aa = 2;
constexpr int tw = field * aa, th = height * aa, shadowWidth = 1536;
constexpr double pi = 3.141592653589793, extent = 256.;
void check(bool valid) {
    if (!valid) throw std::runtime_error("Invalid render stream or failed local render");
}
struct Input {
    size_t left = 128u << 20;
    void read(void* output, size_t n) {
        check(n <= left && std::fread(output, 1, n, stdin) == n);
        left -= n;
    }
    U integer(U min = 0, U max = UINT32_MAX) {
        U t;
        read(&t, sizeof t);
        check(min <= t && t <= max);
        return t;
    }
    double real(double min = -256., double max = 256.) {
        float t;
        read(&t, sizeof t);
        check(std::isfinite(t) && min <= t && t <= max);
        return t;
    }
};
struct V {
    double x,y,z;
    V operator+(V v) const { return {x+v.x,y+v.y,z+v.z}; }
    V operator-(V v) const { return {x-v.x,y-v.y,z-v.z}; }
    V operator*(double k) const { return {x*k,y*k,z*k}; }
    V tint(V v) const { return {x*v.x,y*v.y,z*v.z}; }
    double dot(V v) const { return x*v.x+y*v.y+z*v.z; }
    V unit() const { return *this*(1./std::sqrt(std::max(dot(*this),1e-14))); }
    V turn(double c, double s) const { return {x*c+z*s,y,z*c-x*s}; }
};
V rgb(U c) { return {double((c>>16)&255),double((c>>8)&255),double(c&255)}; }
U channel(double t) { return static_cast<U>(std::clamp(t+.5,0.,255.)); }
U packed(V c) { return 0xff000000u|(channel(c.x)<<16)|(channel(c.y)<<8)|channel(c.z); }
double sat(double t) { return std::clamp(t,0.,1.); }
struct Texture {
    int w;
    std::vector<U> pixels;
    U texel(int x,int y) const { return pixels[(y&(w-1))*w+(x&(w-1))]; }
    V sample(double u,double v,double* alpha = nullptr) const {
        const double tx=u*w-.5, ty=v*w-.5;
        const int x=static_cast<int>(std::floor(tx)), y=static_cast<int>(std::floor(ty));
        const double a=tx-x, b=ty-y;
        const U l=texel(x,y), r=texel(x+1,y), f=texel(x,y+1), g=texel(x+1,y+1);
        if (alpha)
            *alpha=(((l>>24)*(1-a)+(r>>24)*a)*(1-b)+((f>>24)*(1-a)+(g>>24)*a)*b)/255.;
        return (rgb(l)*(1-a)+rgb(r)*a)*(1-b)+(rgb(f)*(1-a)+rgb(g)*a)*b;
    }
};
struct Layer { U texture; double x,z,scale,c,s; };
struct Node { V p,n; double u,v; };
struct Group { U texture; std::vector<Node> nodes; std::vector<uint16_t> indices; };
struct Actor {
    U id,kind,hp,total;
    bool mine;
    V at;
    std::vector<Group> groups;
    double top=height;
};
struct Scene {
    U hp,total;
    std::vector<Texture> textures;
    std::vector<double> terrain;
    std::vector<Layer> layers;
    std::vector<Actor> units;
    void parse() {
        Input in;
        char magic[4];
        in.read(magic,4);
        check(std::memcmp(magic,"K5V3",4)==0 && in.integer()==34);
        hp=in.integer();
        total=in.integer(std::max(1u,hp));
        textures.resize(in.integer(2,64));
        for(auto& t:textures) {
            t.w=static_cast<int>(in.integer(4,2048));
            check((t.w&(t.w-1))==0);
            t.pixels.resize(t.w*t.w);
            in.read(t.pixels.data(),t.pixels.size()*sizeof(U));
        }
        terrain.resize(257*257);
        for(auto& h:terrain) h=in.real(-1024.,1024.);
        const auto limit=static_cast<U>(textures.size()-1);
        layers.resize(in.integer(0,512));
        for(auto& l:layers) {
            l.texture=in.integer(1,limit);
            l.x=in.real(); l.z=in.real(); l.scale=1./in.real(.01,512.);
            const double a=in.real(-8*pi,8*pi);
            l.c=std::cos(a); l.s=std::sin(a);
        }
        // Fixed seven-slot QA formation in the city, never live frame sizes.
        units.resize(in.integer(7,7));
        U mine=0, faces=0;
        for(auto& actor:units) {
            actor.id=in.integer(1,7);
            actor.kind=in.integer(1,17);
            actor.hp=in.integer();
            actor.total=in.integer(std::max(1u,actor.hp));
            actor.mine=in.integer(0,1)!=0;
            if(actor.mine) ++mine;
            actor.at={in.real(-20,20),in.real(-1024,1024),in.real(-20,20)};
            const double yaw=in.real(-2*pi,2*pi), c=std::cos(yaw), s=std::sin(yaw);
            actor.groups.resize(in.integer(1,128));
            for(auto& g:actor.groups) {
                g.texture=in.integer(1,limit);
                g.nodes.resize(in.integer(3,65535));
                const U n=in.integer(1,250000);
                faces+=n;
                check(faces<=750000);
                g.indices.resize(3*n);
                for(auto& vertex:g.nodes) {
                    const V p{in.real(-64,64),in.real(-64,64),in.real(-64,64)};
                    const V normal{in.real(-2,2),in.real(-2,2),in.real(-2,2)};
                    vertex={p.turn(c,s)+actor.at+V{0,.06,0},normal.turn(c,s),in.real(),in.real()};
                }
                in.read(g.indices.data(),g.indices.size()*sizeof(uint16_t));
                for(auto index:g.indices) check(index<g.nodes.size());
            }
        }
        for(const auto& actor:units)
            check(std::count_if(units.begin(),units.end(),[&](const Actor& b){return b.id==actor.id;})==1);
        check(mine==4 && std::fgetc(stdin)==EOF && !std::ferror(stdin));
    }
    double h(int x,int z) const { return terrain[(128+z)*257+128+x]; }
    Node surface(int x,int z) const {
        V n{h(x-1,z)-h(x+1,z),4.,h(x,z-1)-h(x,z+1)};
        return {{x*2.,h(x,z),z*2.},n.unit(),.5+x/extent,.5+z/extent};
    }
};

constexpr double azimuth=-.24, elevation=.77;
const V camera{std::sin(azimuth)*std::cos(elevation),std::sin(elevation),std::cos(azimuth)*std::cos(elevation)};
const V right{std::cos(azimuth),0,-std::sin(azimuth)};
const V up{-std::sin(azimuth)*std::sin(elevation),std::cos(elevation),-std::cos(azimuth)*std::sin(elevation)};
const V sun=V{-.77,1,.48}.unit();
const V cool=V{.83,.38,-.58}.unit();
V project(V p) {
    p=p-V{0,18.55,0};
    return {(field*.5+p.dot(right)*52)*aa,(height*.535-p.dot(up)*52)*aa,p.dot(camera)};
}
V shadow(V p) {
    const V q=p-sun*((p.y-17.)/sun.y);
    return {(.5+q.x/44.)*shadowWidth,(.5+q.z/44.)*shadowWidth,p.y};
}
// Each fragment is evaluated with barycentric coordinates in one of two
// orthographic views. The light pass stores height, the eye pass stores depth.
template<class Fragment>
void triangle(V a,V b,V c,int w,int h,Fragment apply) {
    const V ab=b-a, ac=c-a;
    const double area=ab.x*ac.y-ab.y*ac.x;
    if(std::abs(area)<1e-7) return;
    const double inv=1./area;
    const int x0=std::max(0,static_cast<int>(std::floor(std::min({a.x,b.x,c.x}))));
    const int y0=std::max(0,static_cast<int>(std::floor(std::min({a.y,b.y,c.y}))));
    const int x1=std::min(w-1,static_cast<int>(std::ceil(std::max({a.x,b.x,c.x}))));
    const int y1=std::min(h-1,static_cast<int>(std::ceil(std::max({a.y,b.y,c.y}))));
    for(int y=y0;y<=y1;++y) for(int x=x0;x<=x1;++x) {
        const double j=((x+.5-a.x)*ac.y-(y+.5-a.y)*ac.x)*inv;
        const double k=((y+.5-a.y)*ab.x-(x+.5-a.x)*ab.y)*inv;
        if(j>=-1e-9 && k>=-1e-9 && j+k<=1.000000001)
            apply(x+y*w,a.z+ab.z*j+ac.z*k,1-j-k,j,k);
    }
}
struct Board {
    Scene scene;
    std::vector<double> light=std::vector<double>(shadowWidth*shadowWidth,-1e5);
    std::vector<double> depth=std::vector<double>(tw*th,-1e5);
    std::vector<U> samples=std::vector<U>(tw*th,0xff16161a);
    std::vector<uint8_t> owner=std::vector<uint8_t>(tw*th,0);
    std::vector<U> pixels=std::vector<U>(width*height,0xff151319);
    double visibility(V p) const {
        const V at=shadow(p);
        const int x=static_cast<int>(at.x), y=static_cast<int>(at.y);
        if(x<2 || x>=shadowWidth-2 || y<2 || y>=shadowWidth-2) return 1.;
        double exposed=0.;
        for(int j=-1;j<=1;++j) for(int i=-1;i<=1;++i)
            exposed+=sat((p.y+.09-light[(y+j)*shadowWidth+x+i])*13.);
        return exposed/9.;
    }
    V floorColor(V p,V n,double u,double v) const {
        V ground=scene.textures[0].sample(u,v);
        for(const auto& l:scene.layers) {
            const double x=(p.x-l.x)*l.scale,z=(p.z-l.z)*l.scale;
            if(std::abs(x)>.708 || std::abs(z)>.708) continue;
            const double a=.5+x*l.c+z*l.s, b=.5+z*l.c-x*l.s;
            if(a<=0 || a>=1 || b<=0 || b>=1) continue;
            double alpha;
            const V layer=scene.textures[l.texture].sample(a,b,&alpha);
            ground=ground*(1.-alpha)+layer*alpha;
        }
        double contact=1.;
        for(const auto& unit:scene.units) {
            const V d=p-unit.at;
            const double r=unit.kind==8 ? 2.45 : 1.05;
            const double q=(d.x*d.x+d.z*d.z)/(r*r);
            contact*=.54+.46*sat(q*.65);
        }
        // Fine mineral variation on top of the original low-density colour map.
        const U a=static_cast<U>(int((p.x+100)*23)), b=static_cast<U>(int((p.z+100)*23));
        U seed=a*0x85ebca6bu+b*0x9e3779b9u;
        seed^=seed>>16;
        seed*=0x7feb352du;
        const double grain=double((seed>>13)&255)/255.-.5;
        const double lit=sat(n.dot(sun))*visibility(p);
        const double basic=.58+lit*.84;
        const V amethyst{.82,.81,.94}, gold{1.07,.95,.8};
        const V tone=amethyst*(1-lit)+gold*lit;
        return (ground+V{10,12,16}).tint(tone)*(contact*basic*(1.+grain*.115));
    }
    V chitin(U material,V p,V n,double u,double v) const {
        const double lit=sat(n.dot(sun))*visibility(p);
        const double rim=sat(1.-std::abs(n.dot(camera)));
        const double edge=sat(n.dot(cool))*rim;
        const double reflection=std::pow(sat(n.dot((camera+sun).unit())),18.)*lit;
        const V pigment=scene.textures[material].sample(u,v);
        const V tone=V{.73,.69,.79}+V{1.21,1.03,.86}*lit+V{.41,.56,.67}*edge;
        return pigment.tint(tone)+V{10,7,10}+V{132,195,230}*(edge*edge*.73)+
               V{210,170,135}*(reflection*.43+rim*rim*lit*.55);
    }
    void face(const Node& a,const Node& b,const Node& c,U texture,U actor=0) {
        triangle(project(a.p),project(b.p),project(c.p),tw,th,
            [&](int index,double z,double i,double j,double k) {
                if(z<=depth[index]) return;
                owner[index]=static_cast<uint8_t>(actor);
                depth[index]=z;
                const V p=a.p*i+b.p*j+c.p*k, n=(a.n*i+b.n*j+c.n*k).unit();
                const double u=a.u*i+b.u*j+c.u*k, v=a.v*i+b.v*j+c.v*k;
                samples[index]=packed(texture ? chitin(texture,p,n,u,v) : floorColor(p,n,u,v));
            });
    }
    template<class F>
    void models(F submit) {
        for(auto& actor:scene.units) for(const auto& g:actor.groups) {
            for(size_t p=0;p<g.indices.size();p+=3) {
                const auto& a=g.nodes[g.indices[p]], &b=g.nodes[g.indices[p+1]], &c=g.nodes[g.indices[p+2]];
                submit(a,b,c,g.texture,actor.id);
                actor.top=std::min({actor.top,project(a.p).y/aa,project(b.p).y/aa,project(c.p).y/aa});
            }
        }
    }
    void render() {
        scene.parse();
        models([&](const Node& a,const Node& b,const Node& c,U,U) {
            triangle(shadow(a.p),shadow(b.p),shadow(c.p),shadowWidth,shadowWidth,
                [&](int index,double z,double,double,double) { light[index]=std::max(light[index],z); });
        });
        for(int z=-18;z<18;++z) for(int x=-18;x<18;++x) {
            const auto a=scene.surface(x,z), b=scene.surface(x+1,z),
                     c=scene.surface(x,z+1), d=scene.surface(x+1,z+1);
            face(a,c,b,0); face(c,d,b,0);
        }
        models([&](const Node& a,const Node& b,const Node& c,U m,U id) {face(a,b,c,m,id);});
        // Check the final depth result. Drawing triangles that end up buried
        // under terrain or another actor must not count as a visible model.
        std::array<size_t,8> visible{};
        for(auto id:owner) ++visible[id];
        for(const auto& actor:scene.units) check(visible[actor.id]>500);
        for(int y=0;y<height;++y) for(int x=0;x<field;++x) {
            V color{};
            for(int j=0;j<aa;++j) for(int i=0;i<aa;++i)
                color=color+rgb(samples[(y*aa+j)*tw+x*aa+i]);
            color=color*(1./(aa*aa));
            const double dx=2.*x/field-1, dy=2.*y/height-1;
            const double haze=.14*(dx*dx+dy*dy);
            const double title=sat(1.-y/227.), footer=sat((y-height+134.)/134.);
            const double fade=sat(haze+.85*title*title+.75*footer);
            pixels[y*width+x]=packed(color*(1-fade)+V{18,13,20}*fade);
        }
    }
};
namespace g=Gdiplus;
constexpr U ivory=0xffffefdc, gold=0xffe6b278, subtle=0xffbaa99d, teal=0xff7ddbd8, ruby=0xffed6974;
const wchar_t* name(U kind) {
    constexpr const wchar_t* roster[]={L"",L"Термаганты",L"Гормоганты",L"Генокрады",L"Воины",
        L"Пожиратели недр",L"Ликтор",L"Зоантропы",L"Карнифекс",L"Гаргульи",L"Страж улья",
        L"Биоворы",L"Бесчисленные гаунты",L"Тригон",L"Рой пожирателей",L"Адский карнифекс",
        L"Крикун-убийца",L"Старый Одноглаз"};
    return roster[kind];
}
struct Overlay {
    g::Graphics draw;
    g::FontFamily normal{L"Segoe UI"}, display{L"Cambria"};
    explicit Overlay(g::Bitmap& target):draw(&target) {
        check(draw.SetSmoothingMode(g::SmoothingModeAntiAlias)==g::Ok &&
              draw.SetTextRenderingHint(g::TextRenderingHintAntiAliasGridFit)==g::Ok);
    }
    void text(int x,int y,int size,U color,const std::wstring& label,
              bool bold=false,bool heading=false,bool centre=false) {
        g::Font font(heading ? &display : &normal,float(size),bold ? g::FontStyleBold : g::FontStyleRegular,g::UnitPixel);
        g::SolidBrush ink(color);
        g::StringFormat fmt;
        if(centre) {
            fmt.SetAlignment(g::StringAlignmentCenter);
            fmt.SetLineAlignment(g::StringAlignmentCenter);
        }
        check(draw.DrawString(label.c_str(),-1,&font,g::PointF(float(x),float(y)),&fmt,&ink)==g::Ok);
    }
    void block(int x,int y,int w,int h,U c) {
        g::SolidBrush ink(c); draw.FillRectangle(&ink,x,y,w,h);
    }
    void tag(int x,int y,const Actor& actor) {
        const U border=actor.mine ? ruby : teal;
        g::SolidBrush fill(actor.mine ? 0xff611d2e : 0xff133738);
        g::Pen edge(border,2.f),outline(0xca100b11,5.f);
        if(actor.mine) {
            draw.FillEllipse(&fill,x-15,y-15,30,30);
            draw.DrawEllipse(&outline,x-15,y-15,30,30);
            draw.DrawEllipse(&edge,x-15,y-15,30,30);
        } else {
            draw.FillRectangle(&fill,x-14,y-14,28,28);
            draw.DrawRectangle(&outline,x-14,y-14,28,28);
            draw.DrawRectangle(&edge,x-14,y-14,28,28);
        }
        text(x,y-1,18,ivory,std::to_wstring(actor.id),true,false,true);
    }
    void section(const Scene& scene,int y,bool mine) {
        const U accent=mine ? ruby : teal;
        text(1212,y,18,accent,mine ? L"МОИ ОТРЯДЫ" : L"У ВЕДУЩЕГО",true);
        block(1216,y+34,344,1,0xff46363d);
        y+=70;
        for(const auto& actor:scene.units) if(actor.mine==mine) {
            tag(1235,y,actor);
            text(1268,y-21,22,ivory,name(actor.kind));
            block(1272,y+14,280,4,0xff43333c);
            block(1272,y+14,int(280.*actor.hp/actor.total),4,accent);
            y+=70;
        }
    }
    void paint(const Scene& scene) {
        block(0,0,width,6,0xff9a293d);
        block(field-1,6,1,height-6,0xff855241);
        text(42,35,19,gold,L"КАУРАВА V     /     ФЛОТ-УЛЕЙ «МОЛОХ»",true);
        text(38,59,54,ivory,L"Мёртвый город",false,true);
        text(42,891,22,ivory,L"Локальный предпросмотр    /    Наблюдение");
        for(const auto& actor:scene.units) {
            const V at=project(actor.at);
            const int x=std::clamp(int(at.x/aa),30,field-30), y=std::clamp(int(actor.top)-31,140,854);
            tag(x,y,actor);
        }
        text(1212,39,18,gold,L"КОМАНДИР",true);
        text(1210,70,37,ivory,L"Тиран Улья",false,true);
        text(1212,128,22,ivory,std::to_wstring(scene.hp)+L"  /  "+std::to_wstring(scene.total));
        block(1216,171,344,8,0xff45353b);
        block(1216,171,int(344.*scene.hp/scene.total),8,0xff90c691);
        section(scene,225,true); section(scene,584,false);
        block(1216,876,344,1,0xff46363d);
        text(1212,894,17,subtle,L"Стенд 0.30    /    Без управления");
    }
};
void png(g::Bitmap& target) {
    IStream* stream=nullptr;
    check(SUCCEEDED(CreateStreamOnHGlobal(nullptr,TRUE,&stream)));
    const auto release=[](IStream* s){ s->Release(); };
    std::unique_ptr<IStream,decltype(release)> hold(stream,release);
    constexpr CLSID id{0x557cf406,0x1a04,0x11d3,{0x9a,0x73,0x00,0x00,0xf8,0x1e,0xf3,0x2e}};
    check(target.Save(stream,&id,nullptr)==g::Ok);
    STATSTG stat{};
    HGLOBAL memory=nullptr;
    check(SUCCEEDED(stream->Stat(&stat,STATFLAG_NONAME)) && SUCCEEDED(GetHGlobalFromStream(stream,&memory)));
    const auto count=static_cast<size_t>(stat.cbSize.QuadPart);
    check(count && count<=GlobalSize(memory));
    const auto ptr=GlobalLock(memory);
    check(ptr!=nullptr);
    const auto n=std::fwrite(ptr,1,count,stdout);
    GlobalUnlock(memory);
    check(n==count && std::fflush(stdout)==0);
}
} // namespace
int main() {
    ULONG_PTR token{};
    try {
        check(_setmode(_fileno(stdin),_O_BINARY)>=0 && _setmode(_fileno(stdout),_O_BINARY)>=0);
        Board board;
        board.render();
        g::GdiplusStartupInput config;
        check(g::GdiplusStartup(&token,&config,nullptr)==g::Ok);
        {
            g::Bitmap target(width,height,width*4,PixelFormat32bppARGB,reinterpret_cast<BYTE*>(board.pixels.data()));
            check(target.GetLastStatus()==g::Ok);
            Overlay(target).paint(board.scene);
            png(target);
        }
        g::GdiplusShutdown(token);
        return 0;
    } catch (const std::exception& e) {
        if(token) g::GdiplusShutdown(token);
        std::fprintf(stderr,"%s\n",e.what());
        return 2;
    }
}
