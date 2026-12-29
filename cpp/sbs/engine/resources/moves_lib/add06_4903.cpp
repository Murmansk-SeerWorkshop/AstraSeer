// Modified by AstraSeer for offline PvP. See cpp/sbs/NOTICE.txt.


#include "common.h"
#include "../absorb.h"
#include "add09_carrier.h"
#include <primitives/battle_primitives.h>
namespace {
EffectResult sword(BattleContext *c, const EffectArgs &a) {
    auto* ctx = c; // The argument guard reports malformed rows through ctx.
    EFFECT_ARG_GUARD(c && a.int_args && a.int_count >= 11 && a.int_args[2] > 0,
                     2476, a, "missing fifth PP step or status parameters");
    auto p = a.int_args;
    int s = p[0], t = p[1];
    const auto& mine = c->getPet(s).skills[4];
    const auto& other = c->getPet(t).skills[4];
    if (mine.id <= 0 || other.id <= 0 || mine.pp <= other.pp) return EffectResult::kOk;
    const int diff = (mine.pp - other.pp) / p[2];
    if (diff < 1) return EffectResult::kOk;
    if (diff > 0) c->ws.preemptive_level[s] += diff;
    std::vector<int> pool(p + 3, p + 9);
    int count = p[9], duration = p[10];
    c->event_center_.register_watcher(
        EventType::EVENT_HIT, s, c->roundCount, 1, false,
        [s, t, pool, count, duration, diff](BattleContext *w, const BattleEvent &e) {
            if (e.actor != s || w->ws.hit_invalid_detected[s])
                return;


            for (int step = 0; step < diff && w->getPet(t).hp > 0; ++step) {
                auto remaining = pool;
                for (int i = 0; i < count && !remaining.empty(); ++i) {
                    const int at = choose_skill_range(*w, 2476, step * count + i, s, t,
                                                       0, int(remaining.size()) - 1);
                    const int status = remaining.at(at);
                    remaining.erase(remaining.begin() + at);
                    const auto applied = g_core->apply_anomaly(w, t, status, duration, s);
                    if (!anomaly_triggered(applied)) g_core->break_round_effects(w, t);
                }
            }
        },
        WatcherScope::ON_STAGE, c->watcher_valid_id[s]);
    return EffectResult::kOk;
}
EffectResult absorb(BattleContext *c, const EffectArgs &a) {
    auto p = a.int_args;
    int s = p[0], t = p[1], rounds = 0;
    for (int until : c->abnormal_status_end_round[t])
        rounds += std::max(0, until - int(c->roundCount));
    int n = rounds / p[2] * p[3] * (c->ws.preemptive_level[s] > p[4] ? 2 : 1);
    (void)absorb_hp::take(c, s, t, n, DamageKind::FIXED);
    return EffectResult::kOk;
}
} // namespace
SKILL_EFFECT(2476, sword);
SKILL_EFFECT(2477, absorb);
