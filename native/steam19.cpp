#include "movie21.hpp"

template class vc::party21::Front<>;

// Compile the actual Valve interface specialisation independently of test doubles.
namespace vc::session19 {
template class SteamEndpoint<>;
bool pump(SteamLink& connection,bool (*consume)(const Move&)) {
    return consume && connection.tick(consume);
}
}
