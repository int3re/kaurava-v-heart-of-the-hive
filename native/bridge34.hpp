#pragma once
#include <stdint.h>

// Explicit, in-process host contract. No startup hook. All calls and callbacks
// use the campaign thread and borrowed buffers valid only during the call.
// A provider MUST know its own Lua ABI, implement stock order veto, and supply
// the application-owned data, movie, input, campaign and presentation events.
#ifdef __cplusplus
extern "C" {
#endif
#if defined(K5_BUILD_CLIENT34)
#define K5_API34 __declspec(dllexport)
#else
#define K5_API34
#endif

typedef struct K5Session34 K5Session34;
typedef struct { const char *data; uint32_t size; } K5Bytes34;
typedef struct { uint64_t session,connection,serial; } K5Turn34;
typedef struct { K5Turn34 turn; uint64_t request; } K5Save34;
typedef struct { uint32_t owner,strength,buildings,garrison; } K5Site34;
typedef struct {
    uint64_t revision;
    uint32_t selected,target;
    K5Site34 sites[36];
} K5Map34;
typedef struct {
    uint64_t instance;
    uint32_t id,kind,hp,maximum,mine,selected,pending;
    double x,y,z,yaw,rest,walk,mix;
} K5Actor34;
typedef struct { double x,y,z; uint32_t kind,owner,locked; } K5Point34;
typedef struct { double x,y,z; uint32_t kind; } K5Contact35;
typedef struct {
    uint64_t stream,battle,frame;
    uint32_t province,hp,maximum,actors,points;
    const K5Actor34 *army;
    const K5Point34 *flags;
    uint32_t contacts;
    const K5Contact35 *visible;
} K5Scene34;
// Logical board 1000x680, centred with aspect preserved. RGB or 0x1000000.
// For rectangles w/h are sizes, for lines endpoints, for rings w is radius.
// Labels are plain UTF-8. tx is alignment (left/centre/right), ty is bold.
enum K5Shape34 { K5Clip34=1, K5EndClip34, K5Rect34, K5Line34, K5Ring34, K5Diamond34, K5Label34 };
typedef struct {
    uint32_t kind;
    int32_t x,y,w,h;
    uint32_t fill,edge;
    int32_t weight,tx,ty;
    K5Bytes34 text;
} K5Paint34;
typedef struct { uint32_t sent,busy,failed; } K5Dispatch34;
enum { K5ABIVersion34=34, K5Lua50Double34=0x5008, K5PluginKauravaV34=5 };
enum { K5Pass34=0, K5Handled34=1, K5Rejected34=2 };
enum { K5Blocked34=0, K5Stock34=1, K5Partner34=2 };
typedef struct {
    uint32_t size,version,simulationABI,campaign;
    void *user;
    // Return one for success, zero for failure. Never throw across the ABI.
    int (*busy)(void *); // current stock multiplayer session
    int (*stock)(void *,K5Bytes34,uint64_t load); // load=0 is solo
    uint64_t (*nonce)(void *);
    // A data view is valid until the next provider call. Only fixed scenario keys.
    K5Bytes34 (*resource)(void *,K5Bytes34);
    int (*flag)(void *,uint64_t movie,K5Bytes34 path,int value);
    int (*text)(void *,uint64_t movie,K5Bytes34 path,K5Bytes34 value);
    // Replace receiver. Zero unsubscribes. Retain the token at event creation.
    int (*listen)(void *,uint64_t movie,uint64_t token);
    // Replace visible actors and points as a unit. Null means clear.
    int (*scene)(void *,const K5Scene34 *);
    // Submit a complete frame at once. A null array clears the board.
    int (*board)(void *,int32_t width,int32_t height,const K5Paint34 *,uint32_t count);
} K5Host34;

K5_API34 K5Session34 *K5Open34(const K5Host34 *,K5Bytes34 content);
K5_API34 int K5Close34(K5Session34 **); // Retry before releasing Lua, movies or Steam.
K5_API34 uint64_t K5Attach34(K5Session34 *,uint64_t movie,uint64_t load);
// Optional strategic screen extension, no change to K5Host34. For a solo
// map use load=0. Only provide this callback on a stable Kaurava V map.
// Return 1 and two views (committed .cmp, player race) valid until the
// next provider call, or 0 during loading, saving, combat or a busy screen.
typedef int (*K5Snapshot38)(void *,uint64_t movie,K5Bytes34 *save,K5Bytes34 *race);
K5_API34 uint64_t K5AttachMap38(K5Session34 *,uint64_t movie,uint64_t load,K5Snapshot38);
K5_API34 int K5Detach34(K5Session34 *,uint64_t attachment);
K5_API34 int K5Movie34(K5Session34 *,uint64_t token,K5Bytes34 command,K5Bytes34 arg,uint64_t ms);
K5_API34 int K5Loaded34(K5Session34 *,uint64_t load,K5Bytes34 checkpoint,K5Bytes34 race);
K5_API34 int K5Cancelled34(K5Session34 *,uint64_t load);
// Tick after the platform pump and simulation step. Optional origin for a new brood.
typedef int (*K5Origin34)(void *,uint32_t squad); // -1 automatic, 0 host, 1 guest
K5_API34 int K5Tick34(K5Session34 *,uint64_t ms,K5Origin34 origin);
K5_API34 int K5CanAdvance34(K5Session34 *);
// Guest only. Retry the host-provided local SGB on the next step. A failed
// frame may never be used for selection or orders, even after a retry.
K5_API34 int K5FieldMissing34(K5Session34 *);
K5_API34 int K5RetryField34(K5Session34 *);
K5_API34 int K5Overview34(K5Session34 *,K5Map34 *);
K5_API34 int K5TurnNow34(K5Session34 *,K5Turn34 *);
K5_API34 int K5SaveBegin34(K5Session34 *,K5Save34 *);
K5_API34 int K5SaveEnd34(K5Session34 *,K5Save34,K5Bytes34 checkpoint,int cancelled);
K5_API34 int K5Prepare34(K5Session34 *,K5Turn34,K5Bytes34 checkpoint);
K5_API34 int K5Begin34(K5Session34 *,K5Turn34,void *luaState,K5Bytes34 tactical,uint32_t slot);
// For stock orders bound to the CURRENT selection, immediately before dispatch.
K5_API34 int K5Selection34(K5Session34 *,K5Turn34);
K5_API34 int K5Finish34(K5Session34 *,K5Turn34);
K5_API34 int K5Advance34(K5Session34 *,K5Turn34,K5Bytes34 checkpoint);
K5_API34 uint64_t K5Draw34(K5Session34 *,int width,int height,int x,int y,int attack);
K5_API34 int K5Down34(K5Session34 *,uint64_t image,int x,int y,int shift);
K5_API34 int K5Up34(K5Session34 *,uint64_t image,int x,int y);
K5_API34 K5Dispatch34 K5Direct34(K5Session34 *,uint64_t image,int x,int y,int attack);
K5_API34 void K5Blur34(K5Session34 *);

#undef K5_API34
#ifdef __cplusplus
}
#endif
