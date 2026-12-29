// AstraSeer team equipment effects. See cpp/sbs/NOTICE.txt.
#pragma once
#include <algorithm>
#include <any>

namespace astra_outfits {
// On-stage storage is discarded on substitution. A round number, rather
// than a countdown action, keeps healing suppression through the round end.
constexpr int cloud_healing = -446101;
constexpr int cloud_seen = -446102;  // one key per wearer (subtract side)
constexpr int cloud_damage = -446104;
constexpr int missed = -446105;
constexpr int resisted = -476101;

template <class Context>
int healing_modifier(Context* c, int side) {
    const auto& store = c->getPet(side).on_stage_storage;
    int modifier = c->heal_mod_pct[side];
    if (auto it = store.find(cloud_healing); it != store.end() &&
        std::any_cast<int>(it->second) == c->roundCount)
        modifier = std::min(modifier, -75);
    return modifier;
}

template <class Context>
bool wearing(Context* c, int side, int suit) {
    const auto& ids = c->active_suits[side];
    return std::find(ids.begin(), ids.end(), suit) != ids.end();
}
} // namespace astra_outfits
