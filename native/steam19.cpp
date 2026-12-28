#include "movie21.hpp"
#include "panel25.hpp"

template class vc::party21::Front<>;

// Compile the actual Valve interface specialisation independently of test doubles.
namespace vc::session19 {
template class SteamEndpoint<>;
template bool Panel25::down<SteamLink>(SteamLink&,uint64_t,Pixel25,bool);
template bool Panel25::up<SteamLink>(SteamLink&,uint64_t,Pixel25);
template Dispatch25 Panel25::direct<SteamLink>(SteamLink&,uint64_t,Pixel25,bool);
bool pump(SteamLink& connection,bool (*consume)(const Move&)) {
    return consume && connection.tick(consume);
}
}
