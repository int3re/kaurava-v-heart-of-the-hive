// Test-only Win64 host. Use the same exported C ABI for every movie operation.
// K5Offline34 supplies the SDK double without opening the real platform.
#include "bridge34.hpp"
#include "test_platform33.hpp"

K5Session34* K5Offline34(const K5Host34*, K5Bytes34, std::unique_ptr<vc::steam33::Client>);

namespace {
offline33::Platform* directory = nullptr;
uint64_t nonce = 111111;
}

extern "C" __declspec(dllexport) K5Session34* Start37(
    decltype(K5Host34::stock) stock, decltype(K5Host34::flag) flag,
    decltype(K5Host34::text) text, decltype(K5Host34::listen) listen) try {
    if(directory) return nullptr;
    auto users = std::make_unique<offline33::Platform>(true);
    users->two = true; // "Другой" then "Напарник". Only the second is a valid test recipient.
    auto* active = users.get();
    K5Host34 host{
        sizeof(K5Host34), K5ABIVersion34, K5Lua50Double34, K5PluginKauravaV34, nullptr,
        [](void*) { return 0; }, stock,
        [](void*) { return ++nonce; },
        [](void*, K5Bytes34) { return K5Bytes34{}; },
        flag, text, listen,
        [](void*, const K5Scene34* scene) { return int(!scene); },
        [](void*, int32_t, int32_t, const K5Paint34* paint, uint32_t) { return int(!paint); }
    };
    const auto& tag = offline33::buildTag;
    auto* session = K5Offline34(&host, {tag.data(), uint32_t(tag.size())}, std::move(users));
    if(session) directory = active;
    return session;
} catch(...) { return nullptr; }

extern "C" __declspec(dllexport) int Invites37() {
    return directory ? int(directory->invites) : -1;
}

extern "C" __declspec(dllexport) int Stop37(K5Session34** session) {
    if(!K5Close34(session)) return 0;
    directory = nullptr;
    return 1;
}
