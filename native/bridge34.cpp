#include "bridge34.hpp"
#include "steam33.hpp"
#include "scene30.hpp"
#include <deque>
#include <thread>

namespace {
namespace st=vc::steam33;
namespace ui=vc::party21;
namespace net=vc::session19;
using vc::Bytes;
using net::Str;
constexpr uint32_t none=net::ink25::none;
static_assert(sizeof(void*)==8 && sizeof(lua_Number)==8,"Win64 and double Lua 5.0 required");

Bytes take(K5Bytes34 src,uint32_t cap) {
    if(!src.size) return {};
    vc::expect(src.data && src.size<=cap,"invalid host view");
    return Bytes(src.data,src.size);
}
K5Bytes34 borrow(Bytes s) {
    vc::expect(s.size()<=UINT32_MAX,"view too large");
    return {s.data(),uint32_t(s.size())};
}
ui::Turn27 turn(K5Turn34 id) { return {id.session,id.connection,id.serial}; }
bool valid(const K5Host34* p) {
    return p && p->size==sizeof(*p) && p->version==K5ABIVersion34 &&
           p->simulationABI==K5Lua50Double34 && p->campaign==K5PluginKauravaV34 &&
           p->busy && p->stock && p->nonce && p->resource && p->flag && p->text &&
           p->listen && p->scene && p->board;
}
// No VM ownership. Refuse an ordinary battle or an older script before any
// game order or roster allocation. The host declares its ABI before K5Open34.
bool canBind(lua_State* L) {
    if(!L || !lua_checkstack(L,3)) return false;
    const auto top=lua_gettop(L);
    lua_pushliteral(L,"K5Control34_Protocol");
    lua_rawget(L,LUA_GLOBALSINDEX);
    bool ok=lua_type(L,-1)==LUA_TNUMBER && lua_tonumber(L,-1)==K5ABIVersion34;
    lua_settop(L,top);
    for(auto key:{"K5Control20_Bind","K5Control20_Roster","K5Control20_Release",
                  "K5Control20_Submit","K5Control20_Sample","K5Control27_Held",
                  "K5Points23_Sample","K5Control34_Selected","K5Intel35_Sample"}) {
        lua_pushstring(L,key);
        lua_rawget(L,LUA_GLOBALSINDEX);
        ok=ok && lua_isfunction(L,-1);
        lua_settop(L,top);
    }
    return ok;
}
struct Canvas34 {
    std::vector<K5Paint34> items;
    std::deque<Str> labels;
    void beginField() { items.push_back({K5Clip34,38,78,510,510,0,0,0,0,0,{}}); }
    void endField() { items.push_back({K5EndClip34,0,0,0,0,0,0,0,0,0,{}}); }
    void rect(net::Rect25 r,uint32_t fill,uint32_t edge=none,int width=0) {
        items.push_back({K5Rect34,r.x,r.y,r.w,r.h,fill,edge,width,0,0,{}});
    }
    void line(int x,int y,int u,int v,uint32_t color,int width) {
        items.push_back({K5Line34,x,y,u,v,color,none,width,0,0,{}});
    }
    void ring(int x,int y,int r,uint32_t color,uint32_t edge=none,int width=0) {
        items.push_back({K5Ring34,x,y,r,0,color,edge,width,0,0,{}});
    }
    void lozenge(int x,int y,int r,uint32_t color) {
        items.push_back({K5Diamond34,x,y,r,0,color,none,0,0,0,{}});
    }
    void label(int x,int y,const Str& text,int size,uint32_t color,
               net::ink25::Align align=net::ink25::left,bool bold=false) {
        labels.push_back(text);
        items.push_back({K5Label34,x,y,0,0,color,none,size,int(align),int(bold),borrow(labels.back())});
    }
};
} // namespace

struct K5Session34 final:net::Surface30 {
    K5Host34 api;
    const std::thread::id thread=std::this_thread::get_id();
    std::unique_ptr<st::Client> client;
    std::unique_ptr<st::Runtime> run;
    net::Scene30 view;
    net::Stream30 stream{};
    ui::Input28 receiver;
    uint64_t listener=0,netId=0;
    bool closing=false,inStock=false;
    unsigned depth=0;
    bool panel=false;
    bool local() const { return thread==std::this_thread::get_id(); }
    K5Session34(const K5Host34& hooks,std::unique_ptr<st::Client> platform)
        :api(hooks), client(std::move(platform)),
         view(*this,[this](uint32_t site){return read(ui::mapKey27(site));}) {}
    Str read(Bytes path) {
        if(path.empty()) return {};
        return Str(take(api.resource(api.user,borrow(path)),64u*1024*1024));
    }
    bool activate(Str content) {
        if(!client) return false;
        ui::Services services{true,true,true,true,[this](Bytes launch) {
            if(inStock || !run) return false;
            const auto request=run->menu().loading();
            inStock=true;
            const bool ok=api.stock(api.user,borrow(launch),request?request->value:0)==1;
            inStock=false;
            return ok;
        },[this](){return api.nonce(api.user);}};
        run=st::start(*client,vc::Campaign::KauravaV,std::move(content),std::move(services),
                      [this](Bytes key){return read(key);});
        return run && run->running();
    }
    ui::Screen28 bind(uint64_t movie) {
        return {{
            [this,movie](const Str& key,bool value){return api.flag(api.user,movie,borrow(key),int(value))==1;},
            [this,movie](const Str& key,const Str& value){
                return api.text(api.user,movie,borrow(key),borrow(value))==1;}
        },[this,movie](ui::Input28 handler) {
            receiver={}; listener=0;
            uint64_t id=handler?ui::detail28::next():0;
            if(api.listen(api.user,movie,id)!=1) return false;
            receiver=std::move(handler); listener=id;
            return true;
        }};
    }
    bool replace(const net::Ground30&,const net::View30& frame) override {
        std::vector<K5Actor34> army;
        std::vector<K5Point34> flags;
        std::vector<K5Contact35> visible;
        visible.reserve(frame.contacts.size());
        army.reserve(frame.actors.size()); flags.reserve(frame.points.size());
        for(const auto& a:frame.actors)
            army.push_back({a.instance,a.id,a.kind,a.hp,a.maximum,uint32_t(a.mine),uint32_t(a.selected),
                            uint32_t(a.pending),a.position.x,a.position.y,a.position.z,
                            a.yaw,a.restPhase,a.walkPhase,a.walking});
        for(const auto& f:frame.points)
            flags.push_back({f.position.x,f.position.y,f.position.z,f.point.kind,f.point.owner,f.point.locked});
        for(const auto& item:frame.contacts)
            visible.push_back({item.position.x,item.position.y,item.position.z,item.kind});
        K5Scene34 image{frame.stream,frame.battle,frame.token,frame.province,frame.tyrant.hp,frame.tyrant.maximum,
                        uint32_t(army.size()),uint32_t(flags.size()),army.data(),flags.data(),
                        uint32_t(visible.size()),visible.empty()?nullptr:visible.data()};
        return api.scene(api.user,&image)==1;
    }
    void clear() noexcept override { api.scene(api.user,nullptr); }
    void blank() {
        run->menu().campaign().blur();
        if(panel) { panel=false; api.board(api.user,0,0,nullptr,0); }
    }
    void hide() {
        blank();
        if(stream.id) view.disconnect(stream);
        stream={}; netId=0;
    }
    void observe(uint64_t ms) {
        auto channel=run->menu().network();
        auto& campaign=run->menu().campaign();
        if(!channel || campaign.status()!=ui::Status27::Fighting || !campaign.observe30().token) {
            if(stream.id || panel) hide();
            return;
        }
        if(channel->value!=netId) {
            hide();
            stream=view.connect();
            netId=channel->value;
        }
        if(view.draw(stream,campaign,ms)==net::Draw30::Invalid) hide();
    }
};
namespace {
using Menu34=st::Menu;
struct Entry34 {
    K5Session34& session;
    explicit Entry34(K5Session34& s):session(s) { ++session.depth; }
    ~Entry34() { --session.depth; }
};
template<class T,class Fn>
T enter(K5Session34* c,T failed,Fn fn,bool fromStock=false) noexcept {
    if(!c || !c->local() || c->closing || !c->run || !c->run->running() ||
       (c->depth && !(fromStock && c->inStock && c->depth==1))) return failed;
    Entry34 scope(*c);
    try { return fn(c->run->menu()); }
    catch(...) {return failed;}
}
K5Session34* connect(const K5Host34* api,K5Bytes34 id,std::unique_ptr<st::Client> client) {
    if(!valid(api) || !client) return nullptr;
    auto c=std::make_unique<K5Session34>(*api,std::move(client));
    if(!c->activate(Str(take(id,64)))) return nullptr;
    return c.release();
}
} // namespace

#ifdef K5_TEST_CLIENT34
// Only the reference build may substitute the offline platform.
K5Session34* K5Offline34(const K5Host34* api,K5Bytes34 id,std::unique_ptr<st::Client> client) {
    return connect(api,id,std::move(client));
}
#endif

K5Session34* K5Open34(const K5Host34* api,K5Bytes34 id) try {
    if(!valid(api) || api->busy(api->user)!=0 || take(id,64).size()!=64) return nullptr;
    return connect(api,id,st::currentSteamClient([busy=api->busy,user=api->user]{return busy(user)!=0;}));
} catch(...) { return nullptr; }
int K5Close34(K5Session34** ref) try {
    if(!ref) return 0;
    auto c=*ref;
    if(!c) return 1;
    if(!c->local() || c->depth) return 0;
    c->closing=true;
    {
        Entry34 scope(*c);
        c->hide();
        if(!c->run->close()) return 0;
    }
    *ref=nullptr;
    delete c;
    return 1;
} catch(...) { return 0; }
uint64_t K5Attach34(K5Session34* c,uint64_t movie,uint64_t load) {
    if(!movie) return 0;
    return enter(c,uint64_t{},[&](Menu34& m) {
        auto id=load?m.attach(ui::Surface::Map,c->bind(movie),ui::Load28{load})
                    :m.attach(ui::Surface::Main,c->bind(movie));
        return id?id->value:0;
    },true);
}
uint64_t K5AttachMap38(K5Session34* c,uint64_t movie,uint64_t load,K5Snapshot38 reader) {
    if(!movie || !reader) return 0;
    return enter(c,uint64_t{},[&](Menu34& m) {
        std::optional<ui::Load28> ticket;
        if(load) ticket=ui::Load28{load};
        auto id=m.attach(ui::Surface::Map,c->bind(movie),ticket,[c,movie,reader] {
            std::pair<Bytes,Bytes> views;
            K5Bytes34 save{},race{};
            if(c->api.busy(c->api.user)==0 && reader(c->api.user,movie,&save,&race)==1 &&
               save.data && save.size && save.size<=1024*1024 && race.data && race.size && race.size<=64) {
                views={take(save,1024*1024),take(race,64)};
            }
            return views;
        });
        return id?id->value:0;
    },true);
}
int K5Detach34(K5Session34* c,uint64_t attachment) {
    return enter(c,0,[&](Menu34& m){return m.detach({attachment});},true);
}
int K5Movie34(K5Session34* c,uint64_t id,K5Bytes34 command,K5Bytes34 argument,uint64_t ms) {
    return enter(c,int(K5Rejected34),[&](Menu34&) {
        if(!id || id!=c->listener || !c->receiver) return K5Rejected34;
        // A launch may synchronously replace our receiver during this call.
        auto fn=c->receiver;
        const auto cmd=take(command,1024);
        if(cmd!="K5Party") return K5Pass34;
        const auto route=fn(cmd,take(argument,64),ms);
        return route==ui::Route28::Handled?K5Handled34:K5Rejected34;
    });
}
int K5Loaded34(K5Session34* c,uint64_t load,K5Bytes34 checkpoint,K5Bytes34 race) {
    return enter(c,0,[&](Menu34& m){
        return m.mapLoaded({load},take(checkpoint,1024*1024),take(race,64));
    },true);
}
int K5Cancelled34(K5Session34* c,uint64_t load) {
    return enter(c,0,[&](Menu34& m){return m.loadCancelled({load});},true);
}
int K5Tick34(K5Session34* c,uint64_t ms,K5Origin34 origin) {
    return enter(c,0,[&](Menu34&) {
        net::Battle20::Requester request;
        if(origin) request=[&](uint32_t squad)->std::optional<uint32_t>{
            int result=origin(c->api.user,squad);
            if(result==-1) return {};
            return uint32_t(result);
        };
        if(!c->run->tick(ms,request)) { c->hide(); return false; }
        c->observe(ms);
        return true;
    });
}
int K5CanAdvance34(K5Session34* c) {
    return enter(c,0,[](Menu34& m){return m.controlsMap();});
}
int K5FieldMissing34(K5Session34* c) {
    return enter(c,0,[](Menu34& m){return m.campaign().status()==ui::Status27::Missing;});
}
int K5RetryField34(K5Session34* c) {
    return enter(c,0,[&](Menu34& m){
        if(!m.campaign().reloadPanel()) return false;
        c->hide();
        return true;
    });
}
int K5Overview34(K5Session34* c,K5Map34* out) {
    if(!out) return 0;
    *out={};
    return enter(c,0,[&](Menu34& m) {
        auto raw=m.campaign().overview();
        if(!raw || raw->sites.size()!=36) return false;
        out->revision=raw->digest;
        out->selected=raw->selected; out->target=raw->target;
        for(uint32_t i=0;i<36;++i) {
            const auto& p=raw->sites.at(i);
            out->sites[i]={p.owner,p.strength,uint32_t(p.buildings.size()),uint32_t(p.garrison.size())};
        }
        return true;
    });
}
int K5TurnNow34(K5Session34* c,K5Turn34* out) {
    if(!out) return 0;
    *out={};
    return enter(c,0,[&](Menu34& m){
        auto id=m.campaign().ticket();
        if(!id) return false;
        *out={id->session,id->connection,id->serial};
        return true;
    });
}
int K5SaveBegin34(K5Session34* c,K5Save34* out) {
    if(!out) return 0;
    *out={};
    return enter(c,0,[&](Menu34& m){
        if(!m.controlsMap()) return false;
        auto id=m.campaign().save();
        if(!id) return false;
        *out={{id->session,id->connection,id->serial},id->request};
        return true;
    });
}
int K5SaveEnd34(K5Session34* c,K5Save34 stamp,K5Bytes34 checkpoint,int cancelled) {
    return enter(c,0,[&](Menu34& m) {
        const auto& t=stamp.turn;
        const vc::save22::Mark id{t.session,t.connection,t.serial,stamp.request};
        if(cancelled) return m.campaign().saveCancelled(id);
        const auto record=(!checkpoint.data || checkpoint.size>1024*1024)?Bytes{}:take(checkpoint,1024*1024);
        return m.campaign().saved(id,record).status==vc::save22::Status::Confirmed;
    });
}
int K5Prepare34(K5Session34* c,K5Turn34 id,K5Bytes34 cp) {
    return enter(c,0,[&](Menu34& m){
        return m.controlsMap() && m.campaign().prepare(turn(id),take(cp,1024*1024));
    });
}
int K5Begin34(K5Session34* c,K5Turn34 id,void* state,K5Bytes34 tactical,uint32_t slot) {
    return enter(c,0,[&](Menu34& m){
        auto vm=static_cast<lua_State*>(state);
        auto now=m.campaign().ticket();
        return m.controlsMap() && now && *now==turn(id) && canBind(vm) &&
               m.campaign().begin(*now,vm,take(tactical,64u*1024*1024),slot);
    });
}
int K5Selection34(K5Session34* c,K5Turn34 id) {
    return enter(c,int(K5Blocked34),[&](Menu34& m){
        using Decision=net::Battle20::Selection;
        const auto selected=m.campaign().selected(turn(id));
        if(selected==Decision::Allowed) return K5Stock34;
        return selected==Decision::Partner?K5Partner34:K5Blocked34;
    });
}
int K5Finish34(K5Session34* c,K5Turn34 id) {
    return enter(c,0,[&](Menu34& m){return m.campaign().finish(turn(id));});
}
int K5Advance34(K5Session34* c,K5Turn34 id,K5Bytes34 cp) {
    return enter(c,0,[&](Menu34& m){return m.campaign().advance(turn(id),take(cp,1024*1024));});
}
uint64_t K5Draw34(K5Session34* c,int width,int height,int x,int y,int attack) {
    return enter(c,uint64_t{},[&](Menu34& m) -> uint64_t {
        auto& combat=m.campaign();
        if(!c->stream.id || width<640 || width>16384 || height<480 || height>16384 ||
           combat.status()!=ui::Status27::Fighting) { c->blank();return 0; }
        std::optional<net::Pixel25> at;
        if(x>=0 && y>=0 && x<width && y<height) at=net::Pixel25{x,y};
        Canvas34 sink;
        const auto id=combat.draw(sink,net::Viewport25(width,height),at,attack!=0);
        c->panel=true; // A provider can fail halfway through applying the frame.
        if(!id || sink.items.empty() || sink.items.size()>UINT32_MAX ||
           c->api.board(c->api.user,width,height,sink.items.data(),uint32_t(sink.items.size()))!=1) {
            c->blank();
            return 0;
        }
        return id;
    });
}
int K5Down34(K5Session34* c,uint64_t image,int x,int y,int shift) {
    return enter(c,0,[&](Menu34& m) {
        return c->panel && m.campaign().down(image,{x,y},shift!=0);
    });
}
int K5Up34(K5Session34* c,uint64_t image,int x,int y) {
    return enter(c,0,[&](Menu34& m){return c->panel && m.campaign().up(image,{x,y});});
}
K5Dispatch34 K5Direct34(K5Session34* c,uint64_t image,int x,int y,int attack) {
    return enter(c,K5Dispatch34{},[&](Menu34& m){
        if(!c->panel) return K5Dispatch34{};
        auto result=m.campaign().direct(image,{x,y},attack!=0);
        return K5Dispatch34{result.sent,result.busy,result.failed};
    });
}
void K5Blur34(K5Session34* c) {
    enter(c,0,[&](Menu34&){c->blank();return 1;});
}
