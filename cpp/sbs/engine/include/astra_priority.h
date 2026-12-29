// AstraSeer offline PvP. See cpp/sbs/NOTICE.txt.
#pragma once
#include <fsm/battleContext.h>

namespace astra_priority {
// Store a one-turn ceiling on its source. Leaving the field clears the
// per-entry map. Delayed switches to either seat use the same comparison.
constexpr int stamp_key = -210601, limit_key = -210602;
inline void grant(BattleContext* c, int source, int ceiling) {
    auto& local = c->getPet(source).on_stage_storage;
    local[stamp_key] = c->roundCount;
    local[limit_key] = ceiling;
}
inline void apply(BattleContext* c) {
    for (int source : {0, 1}) {
        auto& pet = c->getPet(source);
        if (pet.hp <= 0) continue;
        const auto& local = pet.on_stage_storage;
        const auto stamp = local.find(stamp_key);
        if (stamp == local.end() || std::any_cast<int>(stamp->second) != c->roundCount) continue;
        int& level = c->ws.preemptive_level[1 - source];
        level = std::min(level, std::any_cast<int>(local.at(limit_key)));
    }
}
}  // namespace astra_priority
