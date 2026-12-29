// Modified by AstraSeer for offline PvP. See cpp/sbs/NOTICE.txt.
// 476. Accuracy is a single multiplier. The resistance gate reads the
// live slots in battle_primitives.cpp so a suit never mutates a build.
#include "common.h"

namespace {
EffectResult light(BattleContext* c, const EffectArgs& args) {
    const int s = resolve_owner_from_args(c, args);
    c->ws.hit_rate_mod[s] *= 1.15f;
    c->anomaly_duration_cap[s] = 2;
    return EffectResult::kOk;
}
} // namespace

SUIT_PROGRAM(476, SoulMarkNodeRef(State::BATTLE_ROUND_START, &light, false, true))
