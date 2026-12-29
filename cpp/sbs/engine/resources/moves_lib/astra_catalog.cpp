// AstraSeer offline PvP. See cpp/sbs/NOTICE.txt.
// 4c7b35c4 skill_effect_type 754 / 1059 / 1780 / 1063.
// Compiled solely in the private 506749fd overlay. All numeric parameters
// below are supplied by the skill row (and verified before catalog admission).
#include "limited_skill.h"
#include "../entry_window.h"

namespace {
constexpr auto ok = EffectResult::kOk;

EffectResult against_kings(BattleContext* ctx, const EffectArgs& args) {
    EFFECT_ARG_GUARD(ctx && args.int_count == 3, 1063, args, "missing King Alliance bonus");
    const int side = args.int_args[0];
    switch (ctx->getPet(1 - side).id) {
        // 王·雷伊 / 卡修斯 / 布莱克 / 缪斯 / 盖亚. No fuzzy name match.
        case 3142: case 3170: case 3190: case 3205: case 3242:
            ctx->ws.damage_add_pct[side] += args.int_args[2];
    }
    return ok;
}

EffectResult successor_turn(BattleContext* ctx, const EffectArgs& a) {
    const int side = a.int_args[0];
    if (ctx->getPet(side).hp <= 0 || ctx->roundChoice[side][0] != 1) return ok;
    switch (a.int_args[1]) {
        case 754:
            // We are already in the order bucket. grant_guaranteed_first()
            // schedules an additional future turn and would miss the first.
            ctx->ws.guaranteed_first[side] = std::max(ctx->ws.guaranteed_first[side], 1);
            ctx->ws.must_crit[side] = true;
            ctx->ws.must_hit_grant[side] = true;
            break;
        case 1059:
            ctx->ws.damage_add_pct[side] += a.int_args[2];
            ctx->ws.preemptive_level[side] += a.int_args[3];
            break;
        case 1780:
            // A pass does not consume "the next N skills".
            if (ctx->skill_use_seq[side] < a.int_args[2])
                ctx->ws.preemptive_level[side] += a.int_args[3];
            break;
    }
    return ok;
}

template<int Id>
EffectResult sacrifice(BattleContext* ctx, const EffectArgs& a) {
    EFFECT_ARG_GUARD(ctx && a.int_count == (Id == 754 ? 3 : 7), Id, a, "bad handoff row");
    const int s = a.int_args[0], t = 1 - s;
    auto& user = ctx->getPet(s);
    if (user.hp <= 0) return ok;
    const auto* params = a.int_args + 2;
    int duration = -1, amount = 0, priority = 0, shield = 0;
    if constexpr (Id == 754) {
        duration = params[0];
    } else if constexpr (Id == 1059) {
        g_core->attach_random_anomalies(ctx, t, anomaly_pool_control(), params[1],
                                        params[0], s, ChanceSource::Skill);
        duration = params[2];
        amount = params[3];
        priority = params[4];
    } else {
        EFFECT_ARG_GUARD(params[0] > 0 && params[1] > 0, Id, a, "nonpositive denominator");
        const int damage = ctx->getPet(t).hp / params[0];
        shield = std::min(params[4], max_hp_of(ctx, t) / params[1]);
        amount = params[2];
        priority = params[3];
        g_core->deal_pink_damage(ctx, t, damage, DamageKind::PERCENT_VALUE, s);
    }
    limited_skill::watch(ctx, s, Id, EventType::EVENT_ENTER_STAGE, WatcherScope::TEAM, 0,
        [=](BattleContext* c, const BattleEvent& e) {
            if (e.actor != s) return false;
            if (shield > 0) c->getPet(s).shield_bank_.add(0, shield, Id, 0);
            const int cap = Id == 1780 ? c->skill_use_seq[s] + amount : amount;
            constexpr auto state = State::BATTLE_FIRST_MOVE_RIGHT;
            Effect effect(Id, 0, s, duration, EffectArgs(std::vector<int>{s, Id, cap, priority}),
                          &successor_turn);
            auto node = std::make_unique<ContinuousEffect>(
                effect, state, s, duration, entry_window::first(c, e));
            node->source_id_ = Id;
            c->register_skill_effect(state, s, std::move(node));
            return true;
        });
    user.hp = 0;
    g_core->defeat_pet(ctx, s, ctx->on_stage[s], t, DefeatCause::HP_CONSUME);
    return ok;
}
EffectResult butterfly(BattleContext* c, const EffectArgs& a) { return sacrifice<754>(c, a); }
EffectResult torres(BattleContext* c, const EffectArgs& a) { return sacrifice<1059>(c, a); }
EffectResult ghost_fire(BattleContext* c, const EffectArgs& a) { return sacrifice<1780>(c, a); }

// Alternate skills. All require real hydrated skill rows. None is a fallback
// used to bypass the approved bar or to fill an empty slot.
void spend_all(BattleContext* ctx, int s) {
    auto& caster = ctx->getPet(s);
    if (caster.hp <= 0) return;
    caster.hp = 0;
    g_core->defeat_pet(ctx, s, ctx->on_stage[s], 1 - s, DefeatCause::HP_CONSUME);
}

EffectResult burn_hp(BattleContext* ctx, const EffectArgs& a) {
    EFFECT_ARG_GUARD(ctx && a.int_count == 2, 137, a, "unexpected 137 arguments");
    const int s = a.int_args[0];
    auto& pet = ctx->getPet(s);
    pet.hp -= pet.hp / 2;
    for (int stat : {0, 4}) g_core->stat_change(ctx, s, stat, 2);
    return ok;
}

EffectResult clear_then_drop(BattleContext* ctx, const EffectArgs& a) {
    EFFECT_ARG_GUARD(ctx && a.int_count == 4 && unsigned(a.int_args[2]) < 6 &&
                     a.int_args[3] < 0, 621, a, "invalid dispel penalty");
    constexpr int stat[] = {0, 2, 1, 3, 4, 5};  // SeerAPI order -> stat_drop index
    const int s = a.int_args[0], t = 1 - s;
    if (g_core->clear_stat_boosts_as(ctx, t, s) > 0)
        g_core->stat_drop(ctx, t, stat[a.int_args[2]], -a.int_args[3], s);
    return ok;
}

EffectResult reduce_current_hp(BattleContext* ctx, const EffectArgs& a) {
    EFFECT_ARG_GUARD(ctx && a.int_count == 4 && a.int_args[2] >= a.int_args[3] &&
                     a.int_args[3] > 0, 1051, a, "invalid HP bound");
    auto& target = ctx->getPet(1 - a.int_args[0]);
    if (target.hp > a.int_args[2]) target.hp = a.int_args[3];
    return ok;
}

EffectResult reduce_max_hp(BattleContext* ctx, const EffectArgs& a) {
    EFFECT_ARG_GUARD(ctx && a.int_count == 3 && a.int_args[2] > 0, 1518, a, "invalid HP deduction");
    const int s = a.int_args[0], t = 1 - s;
    if (ctx->getPet(t).hp > 0) g_core->reduce_max_hp_flat(ctx, t, ctx->on_stage[t], a.int_args[2], 1);
    spend_all(ctx, s);
    return ok;
}

EffectResult immunity_tick(BattleContext* ctx, const EffectArgs& a) {
    const int s = a.int_args[0], epoch = ctx->round_effect_valid_id[s];
    ctx->grant_immunity(s, ImmunityType::ANOMALY, coverage_all(), 0, 1,
                        1006, false, EffectScope::ON_STAGE, 0, 1006, ImmunityTier::Modern,
                        [=](const BattleContext* c, int) { return c->round_effect_valid_id[s] == epoch; });
    return ok;
}

EffectResult large_hit(BattleContext* ctx, const EffectArgs& a) {
    EFFECT_ARG_GUARD(ctx && a.int_count == 4 && a.int_args[3] > 0, 1006, a, "invalid threshold");
    const int s = a.int_args[0], threshold = a.int_args[2], rounds = a.int_args[3];
    limited_skill::watch(ctx, s, 1006, EventType::EVENT_ATTACK_RESOLVED, WatcherScope::ON_STAGE, 1,
        [=](BattleContext* c, const BattleEvent& event) {
            if (event.actor != s) return false;
            if (c->ws.raw_attack_damage[s] > threshold)
                register_next_rounds_effect(c, State::BATTLE_ROUND_START, s, 1006, rounds,
                                            {s, 1 - s}, &immunity_tick);
            return true;
        });
    return ok;
}

EffectResult sacrifice_control(BattleContext* ctx, const EffectArgs& a) {
    EFFECT_ARG_GUARD(ctx && a.int_count == 5 && a.int_args[4] > 0, 1345, a, "invalid sacrifice row");
    const int s = a.int_args[0], t = 1 - s;
    const int pct = a.int_args[2], n = a.int_args[3], denominator = a.int_args[4];
    // This is an attacking move. Do not defeat the caster before resolving
    // the regular attack, or its base damage would be silently dropped.
    limited_skill::watch(ctx, s, 1345, EventType::EVENT_ATTACK_RESOLVED, WatcherScope::ON_STAGE, 1,
        [=](BattleContext* c, const BattleEvent& event) {
            if (event.actor != s) return false;
            if (c->getPet(t).hp > 0 && !g_core->attach_random_anomalies(
                    c, t, anomaly_pool_control(), n, pct, s, ChanceSource::Skill).landed)
                g_core->deal_pink_damage(c, t, max_hp_of(c, t) / denominator, DamageKind::PERCENT_VALUE, s);
            spend_all(c, s);
            return true;
        });
    return ok;
}

// A static minimum/maximum comes from custom_skill_combo_rules. Override
// the roll only when the owner's condition is actually active. PP is read
// before the cost of this use, and charge before the post-action deduction.
template<int Id>
void wider_combo(BattleContext* c, int s, int lo, int hi) {
    c->ws.combo_count_resolver[s] = [=](BattleContext* b) {
        return choose_skill_range(*b, Id, 0, s, 1 - s, lo, hi);
    };
}
EffectResult charged_combo(BattleContext* ctx, const EffectArgs& a) {
    EFFECT_ARG_GUARD(ctx && a.int_count == 5 && a.int_args[2] > 0 &&
        a.int_args[3] >= a.int_args[2] && a.int_args[4] > 0, 1546, a, "invalid charge range");
    const int s = a.int_args[0];
    const auto& memory = ctx->getPet(s).soulmark_storage;
    constexpr int charge_key = 1770001;  // upstream 1595 on the same owner
    const auto entry = memory.find(charge_key);
    if (entry == memory.end()) return ok;
    const int layers = any_int_or(entry->second);
    if (layers > 0)
        wider_combo<1546>(ctx, s, a.int_args[2], a.int_args[3] + layers * a.int_args[4]);
    return ok;
}
EffectResult low_pp_combo(BattleContext* ctx, const EffectArgs& a) {
    EFFECT_ARG_GUARD(ctx && a.int_count == 7 && a.int_args[2] == 1 &&
        a.int_args[3] > 0 && a.int_args[6] >= a.int_args[4], 1577, a, "invalid PP range");
    const int s = a.int_args[0], k = ctx->roundChoice[s][1];
    if (unsigned(k) < 5 && ctx->getPet(s).skills[k].pp < a.int_args[5])
        wider_combo<1577>(ctx, s, a.int_args[3], a.int_args[6]);
    return ok;
}
}  // namespace

SKILL_EFFECT(1063, against_kings)
SKILL_EFFECT(754, butterfly)
SKILL_EFFECT(1059, torres)
SKILL_EFFECT(1780, ghost_fire)
SKILL_EFFECT(137, burn_hp)
SKILL_EFFECT(621, clear_then_drop)
SKILL_EFFECT(1006, large_hit)
SKILL_EFFECT(1051, reduce_current_hp)
SKILL_EFFECT(1345, sacrifice_control)
SKILL_EFFECT(1518, reduce_max_hp)
SKILL_EFFECT(1546, charged_combo)
SKILL_EFFECT(1577, low_pp_combo)

// Alternative move effects. Installed only on the current pinned engine.
#include "add02_heal.h"
#include "../damage_amp.h"

namespace {
// 41. Both current carriers say fire. The second argument (5) is not the
// fire type. The official skill_types entry for pure fire is 3.
EffectResult water_barrier(BattleContext* ctx, const EffectArgs& a) {
    EFFECT_ARG_GUARD(ctx && a.int_count == 4 && a.int_args[2] > 0, 41, a, "invalid 41 duration");
    const int s = a.int_args[0], t = 1 - s;
    limited_skill::during(ctx, s, 41, EventType::EVENT_SKILL_USED, a.int_args[2],
        [=](BattleContext* c, const BattleEvent& e) {
            if (e.actor != t || e.used_attribute) return;
            for (const auto& skill : c->getPet(t).skills) {
                if (skill.id != e.skill_id || skill.element[0] != 3) continue;
                auto& multipliers = c->ws.damage_reduce_mul[s];
                for (int& pct : multipliers) {
                    if (!pct) { pct = 50; return; }
                }
                multipliers[3] = 100 - (100 - multipliers[3]) / 2;
                return;
            }
        });
    return ok;
}

// 435 and 1182. Charge the successor's attacks, never its passes or
// attribute skills. Ties with another forced-first still use the native FSM.
constexpr int relay_key(int id) { return -350000 - id; }
EffectResult relay_order(BattleContext* ctx, const EffectArgs& a) {
    const int s = a.int_args[0], id = a.int_args[1], k = ctx->roundChoice[s][1];
    auto& p = ctx->getPet(s);
    if (ctx->roundChoice[s][0] != 1 || unsigned(k) >= 5 ||
        p.skills[k].type == SkillType::Attribute || any_int_or(p.on_stage_storage[relay_key(id)]) <= 0)
        return ok;
    if (id == 435) {
        ctx->ws.guaranteed_first[s] = std::max(1, ctx->ws.guaranteed_first[s]);
        ctx->ws.must_hit_grant[s] = true;
    } else ++ctx->ws.preemptive_level[s];  // effect_des 108
    return ok;
}
void relay(BattleContext* ctx, int s, int id, int attacks) {
    limited_skill::watch(ctx, s, id, EventType::EVENT_ENTER_STAGE, WatcherScope::TEAM, 0,
        [=](BattleContext* c, const BattleEvent& enter) {
            if (enter.actor != s) return false;
            c->getPet(s).on_stage_storage[relay_key(id)] = attacks;
            const auto stage = State::BATTLE_FIRST_MOVE_RIGHT;
            Effect trigger(id, 0, s, -1, EffectArgs(std::vector<int>{s, id}), &relay_order);
            auto order = std::make_unique<ContinuousEffect>(
                trigger, stage, s, -1, entry_window::first(c, enter));
            order->source_id_ = id;
            c->passive_effects.register_effect(stage, s, std::move(order), c->round_effect_valid_id[s]);
            limited_skill::watch(c, s, id, EventType::EVENT_SKILL_USED, WatcherScope::ON_STAGE, 0,
                [=](BattleContext* x, const BattleEvent& e) {
                    if (e.actor != s || e.used_attribute) return false;
                    auto& remaining = x->getPet(s).on_stage_storage[relay_key(id)];
                    const int n = any_int_or(remaining);
                    if (n <= 0) return true;
                    remaining = n - 1;
                    if (id == 1182) {
                        if (roll_skill_percent(*x, 1182, 0, s, 1 - s, 50)) amp_extra(x, s, 100);
                        g_core->deal_pink_damage(x, 1 - s, max_hp_of(x, s) / 3, DamageKind::FIXED, s);
                    }
                    return n == 1;
                });
            return true;
        });
    spend_all(ctx, s);
}

EffectResult furnace(BattleContext* ctx, const EffectArgs& a) {
    EFFECT_ARG_GUARD(ctx && a.int_count == 2, 435, a, "unexpected 435 arguments");
    relay(ctx, a.int_args[0], 435, 1);
    return ok;
}
EffectResult final_light(BattleContext* ctx, const EffectArgs& a) {
    EFFECT_ARG_GUARD(ctx && a.int_count == 4 && a.int_args[2] > 0 && a.int_args[3] > 0,
                     1182, a, "invalid miracle relay");
    const int s = a.int_args[0];
    auto& foe = ctx->getPet(1 - s);
    foe.hp = std::min(foe.hp, a.int_args[2]);
    relay(ctx, s, 1182, a.int_args[3]);
    return ok;
}

EffectResult river(BattleContext* ctx, const EffectArgs& a) {
    EFFECT_ARG_GUARD(ctx && a.int_count == 2, 1324, a, "unexpected 1324 arguments");
    const int s = a.int_args[0];
    // The caster is about to leave. The original target's entrance epoch
    // must still match, and only the skill self-heal channel is blocked.
    skill_heal::block(ctx, s, 1324, 3, 0, EffectScope::TEAM);
    g_core->deal_pink_damage(ctx, 1 - s, max_hp_of(ctx, s), DamageKind::PERCENT_VALUE, s);
    spend_all(ctx, s);
    return ok;
}

// 1331. EID 1162 already owns the next-attack priority and drain. Do not
// repeat them here. Keep the two-charge cap shared with 1329 and 1330.
EffectResult dragon(BattleContext* ctx, const EffectArgs& a) {
    EFFECT_ARG_GUARD(ctx && a.int_count == 4 && a.int_args[3] > 0, 1331, a, "invalid dragon charges");
    const int s = a.int_args[0], t = 1 - s, status = a.int_args[2], count = a.int_args[3];
    limited_skill::watch(ctx, s, 1331, EventType::EVENT_OPPONENT_DEFEATED, WatcherScope::ON_STAGE, 1,
        [=](BattleContext* c, const BattleEvent& e) {
            if (e.actor != s || e.target != t || c->getPet(s).hp <= 0) return false;
            auto& charges = c->getPet(s).on_stage_storage[1820001];  // effect_des 103
            charges = std::min(2, any_int_or(charges) + count);
            limited_skill::watch(c, s, 1331, EventType::EVENT_ENTER_STAGE, WatcherScope::TEAM, 0,
                [=](BattleContext* b, const BattleEvent& entered) {
                    if (entered.actor != t) return false;
                    g_core->apply_anomaly_checked(b, t, status, random_anomaly_duration(), s, 100,
                                                  ChanceSource::Skill);
                    return true;
                });
            return true;
        });
    return ok;
}

EffectResult fixed_or_die(BattleContext* ctx, const EffectArgs& a) {
    EFFECT_ARG_GUARD(ctx && a.int_count == 3 && a.int_args[2] > 0, 1282, a, "invalid fixed damage");
    const int s = a.int_args[0];
    g_core->deal_pink_damage(ctx, 1 - s, a.int_args[2], DamageKind::FIXED, s);
    return ok;
}

void weaken(BattleContext* c, int s, int amount) {
    for (int i = 0; i < 6; ++i) g_core->stat_drop(c, 1 - s, i, amount, s);
}
EffectResult wilt(BattleContext* ctx, const EffectArgs& a) {
    EFFECT_ARG_GUARD(ctx && a.int_count == 4 && a.int_args[2] > 0 && a.int_args[3] > 0,
                     1509, a, "invalid status or PP penalty");
    const int s = a.int_args[0], t = 1 - s;
    weaken(ctx, s, a.int_args[2]);
    std::array<int, 5> slots{};
    int n = 0;
    for (int i = 0; i < 5; ++i) if (ctx->getPet(t).skills[i].pp > 0) slots[n++] = i;
    for (int i = 0; i < std::min(n, a.int_args[3]); ++i) {
        const int k = choose_skill_range(*ctx, 1509, i, s, t, i, n - 1);
        std::swap(slots[i], slots.at(k));
        g_core->pp_zero_slot(ctx, t, slots[i], s);
    }
    return ok;
}

// A miss and a seal share the invalid branch, but only a real miss kills
// the user of 1282. A team listener checks the actual acting pet and ID on
// every event. Never remove HP from a bench owner of a similar skill.
void invalid_or_crit(BattleContext* c, int s, int, int id) {
    if (!c->plugin_storage.emplace(-360000 - 2 * id - s, true).second) return;
    const auto event = id == 1413 ? EventType::EVENT_SKILL_USED : EventType::EVENT_SKILL_INVALID;
    c->event_center_.register_watcher(event, s, c->roundCount, 0, false,
        [=](BattleContext* ctx, const BattleEvent& e) {
            if (e.actor != s || ctx->getPet(s).hp <= 0 || (id == 1282 && e.blocked)) return;
            const auto& bar = ctx->getPet(s).skills;
            const auto skill = std::ranges::find_if(bar, [&](const Skills& m) { return m.id == e.skill_id; });
            if (skill == bar.end()) return;
            for (const auto& term : skill->rawEffectRecords) {
                if (term.effect_id != id) continue;
                if (id == 1413) {
                    // Replace the base rate before the engine's single roll.
                    // Retain unrelated additive and multiplicative modifiers.
                    ctx->ws.crit_rate_add[s] += (term.args.at(0) - skill->critical_strike_rate) *
                                                 ctx->ws.crit_rate_mod[s];
                    return;
                }
                if (id == 1509) {
                    const int t = 1 - s;
                    weaken(ctx, s, 1);
                    ctx->getPet(t).on_stage_storage[-150903] = 3;
                    limited_skill::watch(ctx, t, 1509, EventType::EVENT_SKILL_USED,
                        WatcherScope::ON_STAGE, 0, [t](BattleContext* b, const BattleEvent& used) {
                            if (used.actor != t) return false;
                            auto& count = b->getPet(t).on_stage_storage[-150903];
                            const int n = any_int_or(count);
                            if (n <= 0) return true;
                            b->ws.skill_pp_cost_multiplier[t] *= 3;
                            count = n - 1;
                            return n == 1;
                        });
                }
                spend_all(ctx, s);
                return;
            }
        }, WatcherScope::TEAM, 0, id, BattleCallbackCopy::Audited);
}
EffectResult priority_if_normal(BattleContext* ctx, const EffectArgs& a) {
    EFFECT_ARG_GUARD(ctx && a.int_count == 5 && a.int_args[3] > 0, 1413, a, "invalid crit window");
    const int s = a.int_args[0];
    if (!ctx->crit_happened[s]) {
        register_next_rounds_effect(ctx, State::BATTLE_FIRST_MOVE_RIGHT, s, 1413, a.int_args[3],
            {s, a.int_args[4]}, [](BattleContext* c, const EffectArgs& args) {
                c->ws.preemptive_level[args.int_args[0]] += args.int_args[1];
                return ok;
            });
    }
    return ok;
}
}  // namespace
SKILL_EFFECT(41, water_barrier)
SKILL_EFFECT(435, furnace)
SKILL_EFFECT(1182, final_light)
SKILL_EFFECT(1282, fixed_or_die)
SKILL_EFFECT(1324, river)
SKILL_EFFECT(1331, dragon)
SKILL_EFFECT(1413, priority_if_normal)
SKILL_EFFECT(1509, wilt)
CARRY_EFFECT(1282, invalid_or_crit)
CARRY_EFFECT(1413, invalid_or_crit)
CARRY_EFFECT(1509, invalid_or_crit)

// Back-catalog moves only. No entry here changes the default bars.
namespace {
// 35: the contemporary test compares physical attack + defense or their
// special counterparts. The estimated 20 per positive stage needs a live
// replay, especially for mixed positive and negative stages. Never modify
// the move record or use the attacker's view after boost piercing.
EffectResult punishment(BattleContext* ctx, const EffectArgs& a) {
    EFFECT_ARG_GUARD(ctx && a.int_count==2,35,a,"bad penalty row");
    const int s=a.int_args[0];
    const auto& levels=ctx->ability_levels[1-s];
    const int kind=ctx->ws.skill_type_view[s];
    if (kind!=int(SkillType::Physical) && kind!=int(SkillType::Special)) return ok;
    const int positive=std::max(0,levels[kind]) + std::max(0,levels[kind+2]);
    auto& power=ctx->ws.skill_power_view[s];
    if (positive && power.value>0) power=power.value+20*positive;
    return ok;
}

// The floor is applied to the resolved damage, after mitigation and covers.
// Consuming the caster's HP uses the engine's self-sacrifice path.
EffectResult shadow_blast(BattleContext* ctx, const EffectArgs& a) {
    EFFECT_ARG_GUARD(ctx && a.int_count==2,112,a,"bad blast row");
    const int s=a.int_args[0], t=1-s;
    if (ctx->getPet(t).hp>0) {
        const int amount=choose_skill_range(*ctx,112,0,s,t,250,300);
        ctx->getPet(t).on_stage_storage[-112001]=true;
        g_core->deal_pink_damage(ctx,t,amount,DamageKind::FIXED,s);
        ctx->getPet(t).on_stage_storage.erase(-112001);
    }
    spend_all(ctx,s);
    return ok;
}

// 120 is provisional. The data says one quarter without specifying the
// denominator. The offline alternate uses the current value pending a
// wounded-target reference. Nobody carries it in the default catalog.
EffectResult fate(BattleContext* ctx, const EffectArgs& a) {
    EFFECT_ARG_GUARD(ctx && a.int_count==3 && a.int_args[2]>0,120,a,"bad fate row");
    const int s=a.int_args[0], t=roll_skill_percent(*ctx,120,0,s,1-s,50)?1-s:s;
    const int amount=ctx->getPet(t).hp/a.int_args[2];
    if (amount>0) g_core->deal_pink_damage(ctx,t,amount,DamageKind::PERCENT_VALUE,s);
    return ok;
}

// The loader currently admits only actual skills. In alternate probes a
// stone occupies a slot with its SeerAPI item ID. Do not guess from names
// such as "岩石之力", item grade or the small (overlapping) catalog ID.
EffectResult stone_check(BattleContext* ctx, const EffectArgs& a) {
    EFFECT_ARG_GUARD(ctx && a.int_count==3,1744,a,"bad stone condition");
    const int s=a.int_args[0];
    const auto& bar=ctx->getPet(1-s).skills;
    const bool carries=std::ranges::any_of(bar,[](const Skills& k) {
        return k.id>=1100001 && k.id<=1100105;
    });
    if (!carries) ctx->ws.damage_add_pct[s]+=a.int_args[2];
    return ok;
}

// The listener belongs to the user of the hit. Reusing the move replaces
// the previous listener. The resulting recovery charges follow the target
// until it switches out. HP reset and revival do not spend a charge.
EffectResult mist(BattleContext* ctx, const EffectArgs& a) {
    EFFECT_ARG_GUARD(ctx && a.int_count==4 && a.int_args[2]>0 && a.int_args[3]>=0 &&
                     a.int_args[3]<=100,2071,a,"bad recovery charges");
    const int s=a.int_args[0], t=1-s, count=a.int_args[2], pct=a.int_args[3];
    limited_skill::watch(ctx,s,2071,EventType::EVENT_DEATH,WatcherScope::ON_STAGE,0,
        [=](BattleContext* b,const BattleEvent& e) {
            if (e.target!=s || e.slot!=b->on_stage[s] || e.actor!=t || b->getPet(t).hp<=0)
                return false;
            auto& target=b->getPet(t).on_stage_storage;
            target[-207101]=count;
            target[-207102]=pct;
            return true;
        });
    return ok;
}
}  // namespace

SKILL_EFFECT(35,punishment)
SKILL_EFFECT(112,shadow_blast)
SKILL_EFFECT(120,fate)
SKILL_EFFECT(1744,stone_check)
SKILL_EFFECT(2071,mist)

#include "add09_carrier.h"
// These rows were routed into the general text parser without complete
// effects. Keep the guard + exact argument order in the skill namespace.
namespace {
EffectResult higher_drop(BattleContext* ctx,const EffectArgs& a) {
    EFFECT_ARG_GUARD(ctx && a.int_count==8,646,a,"bad stat tuple");
    const int s=a.int_args[0],t=1-s;
    if (ctx->getPet(s).hp<=ctx->getPet(t).hp) return ok;
    // Raw parameters alternate attack and defense. Native stat indexes put
    // both attacks first, then both defenses.
    constexpr int stat[] = {0,2,1,3,4,5};
    for (int i=0;i<6;++i) {
        const int level=a.int_args[2+i];
        if (level<0) g_core->stat_drop(ctx,t,stat[i],-level,s);
        else if (level>0) g_core->stat_change(ctx,t,stat[i],level);
    }
    return ok;
}
EffectResult butterfly_cast(BattleContext* ctx,const EffectArgs& a) {
    EFFECT_ARG_GUARD(ctx && a.int_count==8 && a.int_args[2]<=a.int_args[3] &&
                     a.int_args[4]<=a.int_args[5] && unsigned(a.int_args[7])<6,755,a,"bad butterfly row");
    const int s=a.int_args[0],t=1-s;
    auto& self=ctx->getPet(s);
    auto& foe=ctx->getPet(t);
    if (self.hp==foe.hp || self.hp<=0 || foe.hp<=0) return ok;
    if (self.hp>foe.hp) {
        const int amount=choose_skill_range(*ctx,755,0,s,t,a.int_args[2],a.int_args[3]);
        self.hp=1;
        g_core->deal_pink_damage(ctx,t,amount,DamageKind::FIXED,s);
    } else {
        const int amount=choose_skill_range(*ctx,755,1,s,t,a.int_args[4],a.int_args[5]);
        foe.on_stage_storage[-755002]=true;
        foe.on_stage_storage[-112001]=true;
        g_core->deal_pink_damage(ctx,t,amount,DamageKind::FIXED,s);
        foe.on_stage_storage.erase(-112001);
        foe.on_stage_storage.erase(-755002);
        // SeerAPI skill_effect_param 18 maps raw 1 to two turns.
        if (foe.on_stage_storage.erase(-755001) && foe.hp>0)
            g_core->apply_anomaly_checked(ctx,t,a.int_args[6],a.int_args[7]+1,s,100,ChanceSource::Skill);
        spend_all(ctx,s);
    }
    return ok;
}
EffectResult winter_sacrifice(BattleContext* ctx,const EffectArgs& a) {
    EFFECT_ARG_GUARD(ctx && a.int_count==6 && a.int_args[4]>0 && a.int_args[5]>0,1698,a,"bad ice row");
    const int s=a.int_args[0],t=1-s;
    const auto roll=g_core->apply_anomaly_checked(ctx,t,a.int_args[3],random_anomaly_duration(),
                                                  s,a.int_args[2],ChanceSource::Skill);
    if (!anomaly_triggered(roll) && ctx->getPet(t).hp>0) {
        const int amount=max_hp_of(ctx,s)/a.int_args[4];
        g_core->deal_pink_damage(ctx,t,amount,DamageKind::PERCENT_VALUE,s);
        const int duration=a.int_args[5];
        if (ctx->getPet(t).hp>0) ctx->rule_center_.grant_immune(t,int(ImmunityType::SKILL_HEAL_BLOCK),
            coverage_all(),0,duration,ctx->round_effect_start_round(s,duration),0,false,
            EffectScope::ON_STAGE,ctx->on_stage[t],0,1698);
    }
    spend_all(ctx,s);
    return ok;
}
}
SKILL_EFFECT(646,higher_drop)
SKILL_EFFECT(755,butterfly_cast)
SKILL_EFFECT(1698,winter_sacrifice)
