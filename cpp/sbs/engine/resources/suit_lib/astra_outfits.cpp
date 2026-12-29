// AstraSeer team suit hooks, SeerAPI 4c7b35c4. See cpp/sbs/NOTICE.txt.
#include "common.h"
#include <astra_outfit_effects.h>

namespace {
using namespace astra_outfits;
using R = EffectResult;
using C = BattleContext;

R silver(C* c, const EffectArgs& a) {
    const int s = resolve_owner_from_args(c, a);
    if (c->ws.skill_type_view[s] != static_cast<int>(SkillType::Attribute))
        c->ws.damage_add_pct[s] += c->is_second_mover(s) ? 30 : 60;
    return R::kOk;
}

R cloud_start(C* c, const EffectArgs& a) {
    const int s = resolve_owner_from_args(c, a);
    // Both fields must be checked even when the first was just occupied.
    for (int i : {0, 1}) {
        if (c->getPet(i).on_stage_storage.try_emplace(cloud_seen-s, true).second)
            c->ws.must_crit[s] = true;
    }
    if (c->plugin_storage.try_emplace(cloud_seen-s, true).second) {
        c->event_center_.register_watcher(EventType::EVENT_TAKE_DAMAGE, s, c->roundCount, 0, false,
            [s](C* ctx, const BattleEvent& e) {
                if (e.actor == s && e.target == 1-s && e.amount > 0 &&
                    e.damage_kind == static_cast<int>(DamageKind::NORMAL))
                    ctx->getPet(s).on_stage_storage[cloud_damage] = ctx->skill_use_seq[s];
            }, WatcherScope::TEAM, 0);
    }
    return R::kOk;
}

R cloud_end(C* c, const EffectArgs& a) {
    const int s = resolve_owner_from_args(c, a);
    auto& src = c->getPet(s);
    auto& dst = c->getPet(1-s);
    if (src.hp <= 0 || dst.hp <= 0 || c->skill_use_seq[s] <= c->ws.skill_use_seq_round_start[s]
        || c->ws.skill_type_view[s] == static_cast<int>(SkillType::Attribute))
        return R::kOk;
    if (c->ws.skill_exec_result[s] == SkillExecResult::SKILL_INVALID &&
        !src.on_stage_storage.contains(missed)) return R::kOk;
    const bool dealt = any_int_or(src.on_stage_storage[cloud_damage], -1) == c->skill_use_seq[s];
    if (c->crit_happened[s] || !dealt)
        dst.on_stage_storage[cloud_healing] = c->roundCount;
    if (!c->crit_happened[s] || !dealt) {
        const int loss = resolve_pet_max_hp(dst) - dst.hp;
        if (loss >= 4)
            g_core->deal_pink_damage(c, 1-s, loss/4, DamageKind::PERCENT_VALUE, s);
    }
    return R::kOk;
}
} // namespace

SUIT_PROGRAM(365,
    SoulMarkNodeRef(State::BATTLE_FIRST_ATTACK_DAMAGE, &silver),
    SoulMarkNodeRef(State::BATTLE_SECOND_ATTACK_DAMAGE, &silver))

SUIT_PROGRAM(446,
    SoulMarkNodeRef(State::BATTLE_ROUND_START, &cloud_start),
    SoulMarkNodeRef(State::BATTLE_FIRST_ACTION_END, &cloud_end),
    SoulMarkNodeRef(State::BATTLE_SECOND_ACTION_END, &cloud_end))
