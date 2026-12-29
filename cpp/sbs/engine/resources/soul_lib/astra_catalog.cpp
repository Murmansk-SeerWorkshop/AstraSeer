// AstraSeer offline PvP. See cpp/sbs/NOTICE.txt.
// AstraSeer local soul programs. The EID is the effect_icon key, not the
// soulmark display id. All parameters use the complete official row.
#include "common.h"
#include "../damage_amp.h"
#include "../entry_window.h"
#include <astra_priority.h>
#include <primitives/battle_primitives.h>

namespace {
using Node = const SoulNodeArgs&;
constexpr auto ok = EffectResult::kOk;
using Stat = NumericalPropertyIndex;

const auto& params(BattleContext* c, int s) {
    return c->getPet(s).soulMark.args.owned_int_args;
}
bool attack_chosen(BattleContext* c, int s) {
    const int slot = c->roundChoice[s][1];
    return c->roundChoice[s][0] == 1 && slot >= 0 && slot < 5
        && c->getPet(s).skills[slot].type != SkillType::Attribute;
}
template<class F>
void stage_watch(BattleContext* c, int s, EventType event, int source, F fn) {
    c->event_center_.register_watcher(event, s, c->roundCount, 0, false, fn,
        WatcherScope::ON_STAGE, c->watcher_valid_id[s], source, BattleCallbackCopy::Audited);
}

// A non-removable effect with an absolute end. It belongs either to this
// entry (ghost fire) or to the whole party (three-turn critical window).
void after_death(BattleContext* c, int s, State when, int id, int turns,
                 EffectScope scope, std::vector<int> values, EffectFn fn) {
    const int start = c->roundCount + 1;
    Effect effect(id, 0, s, turns, EffectArgs(std::move(values)), fn);
    auto node = std::make_unique<ContinuousEffect>(effect, when, s, turns, start);
    node->source_id_ = id;
    node->scope_ = scope;
    c->passive_effects.register_effect(when, s, std::move(node), c->round_effect_valid_id[s]);
}

// 975 阿尔蒂克. Entry charges and the permanent damage bonus use different
// clocks. Seals are limited to two entrances, the first-turn reaction is not.
constexpr int visits = -97501, boost = -97502;
EffectResult arctic_entry(BattleContext* c, Node a) {
    const int s = a.owner, t = 1 - s, first = entry_window::first(c);
    const auto& row = params(c, s);
    auto& memory = c->getPet(s).soulmark_storage;
    const int times = any_int_or(memory[visits]) + 1;
    memory[visits] = times;
    if (times <= row.at(0)) {
        const auto seal = [&](SealKind kind, int when) {
            c->rule_center_.grant_seal(s, c->on_stage[s], 975, t, kind, 0, 1, false,
                                       EffectScope::ON_STAGE, nullptr, 0, false, when);
        };
        seal(SealKind::SEAL_ATTRIBUTE, first);
        seal(SealKind::SEAL_ATTACK, first + 1);
    }
    stage_watch(c, s, EventType::EVENT_SKILL_USED, 975,
        [s, t, first](BattleContext* b, const BattleEvent& e) {
            if (e.actor != t || b->roundCount != first || b->getPet(s).hp <= 0) return;
            const auto& args = params(b, s);
            if (e.used_attribute) {
                g_core->drain_hp(b, s, t, args.at(2));
            } else {
                b->grant_attack_boost(s, 975, 1, args.at(1),
                    BattleContext::BoostConsumption::AfterDamage, BattleContext::BoostStage::General);
            }
        });
    return ok;
}
EffectResult arctic(BattleContext* c, Node a) {
    auto& p = c->getPet(a.owner);
    if (p.hp <= 0) return ok;
    const auto& row = params(c, a.owner);
    const int bonus = any_int_or(p.soulmark_storage[boost]);
    if (c->currentState == State::BATTLE_ROUND_END)
        p.soulmark_storage[boost] = std::min(row.at(4), bonus + row.at(3));
    else
        c->ws.damage_add_pct[a.owner] += bonus;
    return ok;
}

// 1003 圣霆雷伊. Snapshot positive stat kinds once. Count real uses (including
// status moves and misses), not selections, passes or time on the bench.
constexpr int thunder_kinds = -100301, rescued = -100302, enhanced = -100303;
EffectResult thunder_entry(BattleContext* c, Node a) {
    const int s = a.owner;
    stage_watch(c, s, EventType::EVENT_SKILL_USED, 1003,
        [s](BattleContext* b, const BattleEvent& e) {
            if (e.actor != s) return;
            auto& count = b->getPet(s).soulmark_storage[enhanced];
            const int remaining = any_int_or(count);
            if (remaining > 0) count = remaining - 1;
        });
    stage_watch(c, s, EventType::EVENT_ATTACK_RESOLVED, 1003,
        [s](BattleContext* b, const BattleEvent& e) {
            const int t = 1 - s;
            const auto& foe = b->getPet(t);
            if (e.actor != s || foe.hp <= 0 || b->getPet(s).hp <= 0) return;
            const int kinds = any_int_or(b->getPet(s).on_stage_storage[thunder_kinds], -1);
            if (kinds > 0) {
                g_core->deal_pink_damage(b, t, params(b, s).at(0) * kinds, DamageKind::FIXED, s);
            } else if (kinds == 0) {
                const int percent = 100 * foe.hp / std::max(1, resolve_pet_max_hp(foe));
                g_core->apply_anomaly_checked(b, t, int(AbnormalStatusId::Paralysis), -1, s,
                                              percent, ChanceSource::SoulMark);
            }
        });
    return ok;
}
EffectResult thunder(BattleContext* c, Node a) {
    const int s = a.owner, t = 1 - s;
    auto& p = c->getPet(s);
    if (p.hp <= 0) return ok;
    const auto& row = params(c, s);
    if (c->currentState == State::BATTLE_ROUND_START) {
        p.on_stage_storage[thunder_kinds] = int(std::ranges::count_if(
            c->ability_levels[t], [](int stage) { return stage > 0; }));
    } else if (c->currentState == State::BATTLE_FIRST_MOVE_RIGHT) {
        if (attack_chosen(c, s) && any_int_or(p.on_stage_storage[thunder_kinds], -1) == 0)
            c->ws.preemptive_level[s] += row.at(1);
        if (any_int_or(p.soulmark_storage[enhanced]) > 0) {
            c->ws.preemptive_level[s] += row.at(4);
            amp_extra(c, s, 100);
        }
    } else if (p.hp < c->getPet(t).hp && p.hp * row.at(2) < resolve_pet_max_hp(p) &&
               !p.soulmark_storage.contains(rescued)) {
        p.soulmark_storage[rescued] = 1;
        p.soulmark_storage[enhanced] = row.at(3);
        g_core->heal_amount(c, s, resolve_pet_max_hp(p));
        g_core->clear_stat_drops(c, s);
        g_core->dispel_active_anomalies(c, s);
        g_core->break_round_effects(c, t);
        g_core->consume_shield(c, t, c->getPet(t).shield_bank_.total(), nullptr);
    }
    return ok;
}

// 1928 潘克多斯, glossary 163. Pin the caster's attack at death. The first
// hit raises exposure for the next hit, once per attack even on a multi-hit.
constexpr int exposure = -192801;
EffectResult ghost_start(BattleContext* c, Node a) {
    const int s = a.owner, count = c->getPet(s).hp < c->getPet(1 - s).hp ? 3 : 2;
    if (c->getPet(s).hp <= 0) return ok;
    int pool[] = {0, 1, 2, 3, 4, 5};
    const int delta = params(c, s).at(count - 2);
    for (int i = 0; i < count; ++i) {
        const int pick = choose_soul_range(*c, 1928, i, s, s, i, 5);
        std::swap(pool[pick], pool[i]);
        g_core->stat_change(c, s, pool[i], delta);
    }
    return ok;
}
EffectResult ghost_tick(BattleContext* c, const EffectArgs& a) {
    const int target = a.int_args[0];
    if (c->getPet(target).hp > 0)
        g_core->deal_pink_damage(c, target, a.int_args[1], DamageKind::PERCENT_VALUE, 1 - target);
    return ok;
}
EffectResult ghost_death(BattleContext* c, Node a) {
    const int s = a.owner, t = 1 - s;
    if (c->getPet(s).hp > 0 || c->getPet(t).hp <= 0) return ok;
    const auto& row = params(c, s);
    const int damage = c->ws.getTempAbilityValue(s, Stat::PHYSICAL_ATTACK) * row.at(2) / 100;
    const int step = row.at(3), cap = row.at(4), end = c->roundCount + row.at(5);
    c->getPet(t).on_stage_storage[exposure] = 0;
    after_death(c, t, State::BATTLE_ROUND_END, 1928, row.at(5),
                EffectScope::ON_STAGE, {t, damage}, &ghost_tick);
    c->register_damage_effect(DamagePhase::AMP_EXTRA, t, DamageEffectCategory::AMP,
        [end](BattleContext* b, int target) {
            auto& d = b->resolvedDamage;
            if (b->roundCount > end || !d.isRed || d.isDirect || d.defenderId != target) return;
            const int pct = any_int_or(b->getPet(target).on_stage_storage[exposure]);
            d.final = int(1LL * d.final * (100 + pct) / 100);
        }, EffectScope::ON_STAGE, BattleCallbackCopy::Audited);
    stage_watch(c, t, EventType::EVENT_ATTACK_RESOLVED, 1928,
        [t, end, step, cap](BattleContext* b, const BattleEvent& e) {
            if (e.target != t || b->roundCount > end) return;
            auto& value = b->getPet(t).on_stage_storage[exposure];
            value = std::min(cap, any_int_or(value) + step);
        });
    return ok;
}

// 2106 迹. The first playable turn after a KO is the next round.
constexpr int arrival = -210603;
EffectResult trace_entry(BattleContext* c, Node a) {
    // A substitute gets this callback while the FSM still owns the switch
    // or replacement state, not the initial ENTER_EXIT_STAGE state.
    c->getPet(a.owner).on_stage_storage[arrival] = entry_window::first(c);
    return ok;
}
EffectResult trace(BattleContext* c, Node a) {
    const int s = a.owner;
    auto& p = c->getPet(s);
    if (c->currentState == State::BATTLE_DEFEAT_STATUS) {
        if (p.hp <= 0 && c->getPet(1 - s).hp > 0)
            g_core->stat_boost_reversal(c, 1 - s);
    } else if (p.hp > 0 && any_int_or(p.on_stage_storage[arrival], -1) == c->roundCount) {
        if (c->currentState == State::BATTLE_FIRST_MOVE_RIGHT)
            astra_priority::grant(c, s, params(c, s).at(0));
        else
            c->ws.boost_pierced[1 - s] = true;
    }
    return ok;
}

// 2242 西塔伦. Failure to reverse a negative stat is not a no-debuff start.
EffectResult western_start(BattleContext* c, Node a) {
    const int s = a.owner;
    auto& p = c->getPet(s);
    if (p.hp <= 0) return ok;
    const auto& row = params(c, s);
    if (std::ranges::any_of(c->ability_levels[s], [](int stage) { return stage < 0; })) {
        if (g_core->stat_reversal(c, s) == StatReversalResult::REVERSED)
            g_core->heal_amount(c, s, resolve_pet_max_hp(p) * row.at(0) / 100);
    } else {
        c->ws.damage_add_pct[s] += row.at(1);
        c->ws.damage_reduce_add[s][0] += row.at(2);
    }
    return ok;
}
EffectResult western_crit(BattleContext* c, const EffectArgs& a) {
    c->ws.must_crit[a.int_args[0]] = true;
    return ok;
}
EffectResult western_death(BattleContext* c, Node a) {
    const int s = a.owner, t = 1 - s;
    if (c->getPet(s).hp > 0) return ok;
    if (c->getPet(t).hp > 0) {
        g_core->clear_stat_boosts_as(c, t, s);
        g_core->break_round_effects(c, t);
    }
    after_death(c, s, State::BATTLE_FIRST_MOVE_RIGHT, 2242, params(c, s).at(3),
                EffectScope::TEAM, {s}, &western_crit);
    return ok;
}
}  // namespace

#define ASTRA_NODE(state, fn, pvp) \
    SOUL_NODE(State::state, &fn, false, false, SoulScope::STAGE, pvp)
SOUL_PROGRAM(975, {
    ASTRA_NODE(OPERATION_ENTER_EXIT_STAGE, arctic_entry, true),
    ASTRA_NODE(BATTLE_ROUND_START, arctic, true),
    ASTRA_NODE(BATTLE_ROUND_END, arctic, true)})
SOUL_PROGRAM(1003, {
    ASTRA_NODE(OPERATION_ENTER_EXIT_STAGE, thunder_entry, true),
    ASTRA_NODE(BATTLE_ROUND_START, thunder, true),
    ASTRA_NODE(BATTLE_FIRST_MOVE_RIGHT, thunder, true),
    ASTRA_NODE(BATTLE_ROUND_END, thunder, true)})
SOUL_PROGRAM(1928, {
    ASTRA_NODE(BATTLE_ROUND_START, ghost_start, false),
    ASTRA_NODE(BATTLE_DEFEAT_STATUS, ghost_death, false)})
SOUL_PROGRAM(2106, {
    ASTRA_NODE(OPERATION_ENTER_EXIT_STAGE, trace_entry, true),
    ASTRA_NODE(BATTLE_FIRST_MOVE_RIGHT, trace, true),
    ASTRA_NODE(BATTLE_FIRST_SKILL_EFFECT, trace, true),
    ASTRA_NODE(BATTLE_SECOND_SKILL_EFFECT, trace, true),
    ASTRA_NODE(BATTLE_DEFEAT_STATUS, trace, true)})
SOUL_PROGRAM(2242, {
    ASTRA_NODE(BATTLE_ROUND_START, western_start, false),
    ASTRA_NODE(BATTLE_DEFEAT_STATUS, western_death, false)})
#undef ASTRA_NODE
// Historical soul versions, selected only by the isolated DB-backed probes.
// Keep stage-local counters on the host. The live catalog still loads the
// latest official row for each species.
#include "../moves_lib/add09_carrier.h"

namespace {
namespace legacy {
using StateId = AbnormalStatusId;

// Helpers use the same native primitives as current marks and never edit
// opposing base stats or bypass immunity checks.
struct Turn {
    BattleContext* c;
    int s, t;
    ElfPet& me;
    ElfPet& other;
    const std::vector<int>& a;
    Turn(BattleContext* ctx, int owner)
        : c(ctx), s(owner), t(1 - s), me(c->getPet(s)), other(c->getPet(t)), a(params(c, s)) {}

    int hp() const { return resolve_pet_max_hp(me); }
    int foe_hp() const { return resolve_pet_max_hp(other); }
    bool attacking() const { return attack_chosen(c, s); }
    bool used() const { return c->skill_use_seq[s] > c->ws.skill_use_seq_round_start[s]; }
    bool hit() const { return used() && c->ws.skill_exec_result[s] == SkillExecResult::HIT; }
    bool status(int side) const { return c->has_any_active_abnormal_status(side); }
    bool boosted(int side) const {
        return std::ranges::any_of(c->ability_levels[side], [](int x) { return x > 0; });
    }
    bool apply(StateId state, int pct = 100, int rounds = -1) const {
        if (other.hp <= 0) return false;
        return anomaly_triggered(g_core->apply_anomaly_checked(
            c, t, int(state), rounds, s, pct, ChanceSource::SoulMark));
    }
    void immune(ImmunityType type, int duration) const {
        const int mark = me.soulMark.id;
        c->grant_immunity(s, type, coverage_all(), 0, duration, mark, true,
                          EffectScope::ON_STAGE, 0, mark);
    }
    void priority(int n) const { c->ws.preemptive_level[s] += n; }
    void amplify(int n) const { c->ws.damage_add_pct[s] += n; }
    void reduce(int n) const { c->ws.damage_reduce_add[s][0] += n; }
    void evade(int n) const { c->ws.dodge_rate[s] += n / 100.f; }
    void critical() const { c->ws.must_crit[s] = true; }
    void damage(int value, DamageKind kind = DamageKind::PERCENT_VALUE) const {
        if (other.hp > 0 && value > 0) g_core->deal_pink_damage(c, t, value, kind, s);
    }
    int heal(int value) const {
        const int old = me.hp;
        if (me.hp > 0 && value > 0) g_core->heal_amount(c, s, value);
        return std::max(0, me.hp - old);
    }
    void all(int delta) const {
        for (int stat = 0; stat < 6; ++stat) {
            if (delta > 0) g_core->stat_change(c, s, stat, delta);
            else if (delta < 0) g_core->stat_drop(c, t, stat, -delta, s);
        }
    }
    // Draw without replacement. Return whether special attack was drawn.
    bool sample(int count, int delta) const {
        std::array<int, 6> pool{0, 1, 2, 3, 4, 5};
        bool special = false;
        for (int i = 0; i < std::min(6, count); ++i) {
            const int k = choose_soul_range(*c, me.soulMark.id, i, s, delta > 0 ? s : t, i, 5);
            std::swap(pool[i], pool.at(k));
            special |= pool[i] == int(Stat::SPECIAL_ATTACK);
            if (delta > 0) g_core->stat_change(c, s, pool[i], delta);
            else g_core->stat_drop(c, t, pool[i], -delta, s);
        }
        return special;
    }
    int key(int i) const { return -700000 - me.soulMark.id * 10 - i; }
    void set(int i, int v) const { me.on_stage_storage[key(i)] = v; }
    int get(int i, int def = -1) const {
        const auto it = me.on_stage_storage.find(key(i));
        return it == me.on_stage_storage.end() ? def : any_int_or(it->second, def);
    }
    void next(int i) const { set(i, c->roundCount + 1); }
    bool due(int i) const { return get(i) == c->roundCount; }
};

// 801, 1103, 1299 and 1436 react to a specific attack, not every turn or
// each individual hit of a multi-hit move. On-stage subscriptions expire
// when the host leaves, so a new occupant cannot inherit the reaction.
template<int Id>
EffectResult enter(BattleContext* c, Node n) {
    const int s = n.owner;
    Turn u(c, s);
    if constexpr (Id == 994) {
        u.immune(ImmunityType::STAT_DROP, 0);
        return ok;
    }
    if constexpr (Id == 1299 || Id == 1103) {
        stage_watch(c, s, EventType::EVENT_SKILL_USED, Id,
            [s](BattleContext* ctx, const BattleEvent& e) {
                if (e.actor != s || ctx->getPet(s).hp <= 0) return;
                Turn a(ctx, s);
                if constexpr (Id == 1299) {
                    if (!e.used_attribute) a.damage((ctx->roundCount + 1) * a.a.at(0), DamageKind::FIXED);
                } else a.set(1, 0);  // consume next-skill priority
            });
    }
    if constexpr (Id == 801 || Id == 1103 || Id == 1436) {
        stage_watch(c, s, EventType::EVENT_ATTACK_RESOLVED, Id,
            [s](BattleContext* ctx, const BattleEvent& e) {
                if (ctx->getPet(s).hp <= 0 || ctx->getPet(1 - s).hp <= 0) return;
                Turn a(ctx, s);
                const auto& row = a.a;
                if (e.actor == s) {
                    if constexpr (Id == 1103)
                        if (ctx->ws.raw_attack_damage[s] > row.at(2)) a.set(1, row.at(3));
                    return;
                }
                if (e.actor != a.t) return;
                const int received = ctx->ws.round_taken_attack_damage[s];
                if constexpr (Id == 801) {
                    if (received > 0) a.sample(row.at(0), -row.at(1));
                } else if constexpr (Id == 1103) {
                    if (received > row.at(0)) a.apply(StateId::Icebound, row.at(1));
                } else if constexpr (Id == 1436) {
                    if (received > row.at(1)) {
                        a.damage(received * row.at(2) / 100);
                        a.apply(StateId::Fatigue, row.at(3));
                    } else if (received < row.at(1)) a.next(1);
                }
            });
    }
    return ok;
}

template<int Id>
EffectResult start(BattleContext* c, Node n) {
    Turn u(c, n.owner);
    if (u.me.hp <= 0 || u.other.hp <= 0) return ok;
    const auto& p = u.a;
    if constexpr (Id == 801) {
        if (std::ranges::all_of(c->ability_levels[u.t], [](int x) { return x < 0; })) {
            g_core->break_round_effects(c, u.t);
            u.apply(StateId::Fear);
        }
    } else if constexpr (Id == 994) {
        if (u.get(0) < 0) u.set(0, u.me.hp);
        if (c->roundChoice[u.s][0] == 1 &&
            std::ranges::none_of(c->ability_levels[u.t], [](int x) { return x < 0; }))
            u.all(-p.at(0));
        if (u.me.hp > u.other.hp) {
            u.priority(p.at(1));
            u.amplify(p.at(2));
        }
    } else if constexpr (Id == 1103) {
        u.priority(u.get(1, 0));
        u.set(0, int(u.me.hp < u.other.hp));
        if (u.me.hp > u.other.hp && u.attacking()) u.amplify(100);  // the 100% higher-HP bonus is literal in 1103
        if (u.get(0)) u.reduce(p.at(4));
    } else if constexpr (Id == 1104) {
        if (!g_core->has_active_anomaly(c, u.t, int(StateId::Icebound))) u.priority(p.at(2));
    } else if constexpr (Id == 1201) {
        u.evade(p.at(u.me.hp < u.other.hp ? 1 : 0));
        u.reduce(p.at(2));
        if (u.due(0)) u.priority(p.at(5));
        if (u.attacking()) {
            if (u.sample(p.at(3), p.at(4))) {
                g_core->stat_change(c, u.s, int(Stat::PHYSICAL_ATTACK), 2);
                g_core->stat_change(c, u.s, int(Stat::SPEED), 2);
            }
        } else if (c->roundChoice[u.s][0] == 1) u.next(0);
    } else if constexpr (Id == 1299) {
        if (u.due(0)) u.priority(p.at(2));
    } else if constexpr (Id == 1436) {
        u.set(0, int(u.status(u.t)));
        if (u.due(1)) {
            u.priority(p.at(4));
            u.amplify(p.at(5));
        }
    } else if constexpr (Id == 1538) {
        const bool full = u.me.hp == u.hp();
        u.set(0, int(full));
        if (full) {
            u.immune(ImmunityType::ANOMALY, 1);
            u.immune(ImmunityType::STAT_DROP, 1);
            if (u.attacking() && p.at(0) == 100) u.critical();
        }
        if (u.attacking() && c->roundCount <= u.get(1)) {
            u.priority(p.at(4));
            u.amplify(p.at(5));
        }
    } else if constexpr (Id == 1553) {
        if (!u.boosted(u.t)) {
            if (u.attacking() && p.at(0) == 100) u.critical();
        } else if (g_core->clear_stat_boosts_as(c, u.t, u.s) > 0) {
            u.apply(StateId::Burn, p.at(2));
        }
    } else if constexpr (Id == 1737) {
        u.set(0, u.me.hp);
        if (u.attacking() && u.due(1) && p.at(1) == 100) u.critical();
        if (u.attacking() && u.due(2)) u.priority(p.at(5));
    } else if constexpr (Id == 1917) {
        if (u.status(u.s)) {
            u.evade(p.at(0));
            u.reduce(p.at(1));
        }
    }
    return ok;
}

template<int Id>
EffectResult after(BattleContext* c, Node n) {
    Turn u(c, n.owner);
    if (u.me.hp <= 0 || !u.used()) return ok;
    const auto& p = u.a;
    if constexpr (Id == 1103) {
        if (u.get(0) == 1 && u.other.hp > 0) g_core->drain_hp(c, u.s, u.t, p.at(5));
    } else if constexpr (Id == 1104) {
        if (u.hit() && u.other.hp > 0) {
            if (!u.apply(StateId::Icebound, p.at(0))) g_core->break_round_effects(c, u.t);
            if (u.attacking() && g_core->has_active_anomaly(c, u.t, int(StateId::Icebound)))
                u.damage(u.foe_hp() / p.at(1));
        }
    } else if constexpr (Id == 1436) {
        if (u.get(0) == 1 && u.other.hp > 0 && u.attacking() && u.hit())
            g_core->drain_hp(c, u.s, u.t, p.at(0));
    } else if constexpr (Id == 1538) {
        if (u.get(0) == 0 && u.attacking() && u.hit())
            u.heal(c->ws.raw_attack_damage[u.s] * p.at(1) / 100);
    } else if constexpr (Id == 1737) {
        if (u.attacking() && u.other.hp > 0) {
            if (u.apply(StateId::Icebound, p.at(0))) u.next(1);
            else {
                const int amount = u.foe_hp() * p.at(2) / 100;
                u.damage(amount, DamageKind::FIXED);
                if (u.me.hp * 100 < u.hp() * p.at(3)) u.heal(amount);
            }
        }
    }
    return ok;
}

template<int Id>
EffectResult finish(BattleContext* c, Node n) {
    Turn u(c, n.owner);
    if (u.me.hp <= 0) return ok;
    const auto& p = u.a;
    if constexpr (Id == 994) {
        if (100 * u.me.hp < u.get(0) * p.at(3)) {
            const int amount = u.hp() / p.at(4);
            u.heal(amount);
            u.damage(amount);
        }
        u.set(0, u.me.hp);
    } else if constexpr (Id == 1299) {
        if (u.other.hp > u.me.hp) u.damage(u.heal(u.hp() / p.at(1)));
        else if (u.other.hp < u.me.hp) u.next(0);
    } else if constexpr (Id == 1538) {
        if (u.me.hp * p.at(2) < u.hp() &&
            u.me.soulmark_storage.emplace(u.key(2), true).second) {
            g_core->dispel_active_anomalies(c, u.s);
            g_core->clear_stat_drops(c, u.s);
            u.set(1, c->roundCount + p.at(3));
        }
    } else if constexpr (Id == 1553) {
        if (u.status(u.s) || u.status(u.t)) g_core->pp_reduce(c, u.t, p.at(3));
    } else if constexpr (Id == 1737) {
        if (u.me.hp > u.get(0)) u.all(p.at(4));
        else if (u.me.hp < u.get(0)) u.next(2);
    } else if constexpr (Id == 1917) {
        if (u.status(u.s)) u.apply(StateId::Paralysis, p.at(2));
        else u.heal(u.hp() / p.at(3));
    }
    return ok;
}
}  // namespace legacy
}  // namespace

#define HISTORICAL(when, function, id) \
    SOUL_NODE(State::when, &legacy::function<id>, false, false, SoulScope::STAGE, true)
#define ON_ENTRY(id) HISTORICAL(OPERATION_ENTER_EXIT_STAGE, enter, id)
#define ON_START(id) HISTORICAL(BATTLE_ROUND_START, start, id)
#define ON_END(id) HISTORICAL(BATTLE_ROUND_END, finish, id)
#define ON_ACTION(id) HISTORICAL(BATTLE_FIRST_AFTER_ACTION, after, id), \
                      HISTORICAL(BATTLE_SECOND_AFTER_ACTION, after, id)
SOUL_PROGRAM(801,  {ON_ENTRY(801), ON_START(801)})
SOUL_PROGRAM(994,  {ON_ENTRY(994), ON_START(994), ON_END(994)})
SOUL_PROGRAM(1103, {ON_ENTRY(1103), ON_START(1103), ON_ACTION(1103)})
SOUL_PROGRAM(1104, {ON_START(1104), ON_ACTION(1104)})
SOUL_PROGRAM(1201, {ON_START(1201)})
SOUL_PROGRAM(1299, {ON_ENTRY(1299), ON_START(1299), ON_END(1299)})
SOUL_PROGRAM(1436, {ON_ENTRY(1436), ON_START(1436), ON_ACTION(1436)})
SOUL_PROGRAM(1538, {ON_START(1538), ON_ACTION(1538), ON_END(1538)})
SOUL_PROGRAM(1553, {ON_START(1553), ON_END(1553)})
SOUL_PROGRAM(1737, {ON_START(1737), ON_ACTION(1737), ON_END(1737)})
SOUL_PROGRAM(1917, {ON_START(1917), ON_END(1917)})
#undef ON_ACTION
#undef ON_END
#undef ON_START
#undef ON_ENTRY
#undef HISTORICAL

// Optional older soul rows. Data selection and owner dispatch remain native.
// All counters here are per occupant unless explicitly stored on the pet.
#include "fix51e_shield.h"

namespace {
namespace legacy {
void grant_shield(const Turn& u, int amount, int cap = 0) {
    const int id = u.me.soulMark.id;
    auto& bank = u.me.shield_bank_;
    if (cap) amount = std::min(amount, cap - bank.quantity_of(id));
    if (amount > 0) bank.add(ShieldBank::kSoulShieldPriority, amount, id, 0);
}

void reflect_status(const Turn& u, int rounds) {
    const int id = u.me.soulMark.id, slot = u.c->on_stage[u.s];
    const int first = u.c->round_effect_start_round(u.s, rounds);
    auto& center = u.c->rule_center_;
    center.grant_immune(u.s,int(ImmunityType::ANOMALY),coverage_all(),0,rounds,first,
                        id,false,EffectScope::ON_STAGE,slot,0,id);
    center.grant_reflect(u.s,slot,id,u.s,rounds,EffectScope::ON_STAGE,0,first);
}

// Consume a protection charge on actual use, never on a cancelled choice.
// Preparing a reduction is separate so the first hit sees the whole window.
template<int Id>
void protect_once(const Turn& u) {
    stage_watch(u.c, u.s, EventType::EVENT_SKILL_USED, Id,
        [s=u.s](BattleContext* b, const BattleEvent& e) {
            if (e.actor != 1-s || e.used_attribute) return;
            Turn v(b,s);
            if (v.get(4) > 0 && v.due(5)) v.set(4,v.get(4)-1);
        });
}

template<int Id>
void after_ko(const Turn& u) {
    stage_watch(u.c,u.s,EventType::EVENT_OPPONENT_DEFEATED,Id,
        [s=u.s](BattleContext* b,const BattleEvent& e) {
            if (e.actor != s || e.target != 1-s || b->getPet(s).hp <= 0) return;
            Turn v(b,s);
            v.set(6,1);
            v.set(7,b->roundCount);
        });
    stage_watch(u.c,u.s,EventType::EVENT_ENTER_STAGE,Id,
        [s=u.s](BattleContext* b,const BattleEvent& e) {
            if (e.actor != 1-s) return;
            Turn v(b,s);
            if (v.me.hp <= 0 || v.get(6) != 1) return;
            v.set(6,0);
            if constexpr (Id == 1173) g_core->drain_hp(b,s,1-s,v.a.at(2));
            if constexpr (Id == 1344) {
                if (!v.apply(StateId::Fear,v.a.at(3))) {
                    v.all(-v.a.at(4));
                    v.all(v.a.at(5));
                }
            }
        });
}

template<int Id>
EffectResult enter_early(BattleContext* c, Node n) {
    Turn u(c,n.owner);
    const int s = u.s;
    const auto& r = u.a;
    if constexpr (Id == 1113 || Id == 1116 || Id == 1284 || Id == 1316)
        soul_shield::expire_on_leave(c,s,Id);
    if constexpr (Id == 1113 || Id == 1116) protect_once<Id>(u);
    if constexpr (Id == 1173 || Id == 1344) after_ko<Id>(u);
    if constexpr (Id == 1031 || Id == 1473) {
        c->register_damage_effect(DamagePhase::REDUCE_PCT,s,DamageEffectCategory::MITIGATE,
            [](BattleContext* b,int side) {
                auto& d = b->resolvedDamage;
                if (d.defenderId != side || !d.isRed || d.final <= 0) return;
                Turn v(b,side);
                const int hp = Id == 1031 ? v.me.hp : v.hp();
                if (d.final * v.a.at(0) > hp) {
                    d.reduce_extra(v.a.at(1));
                } else if constexpr (Id == 1473) {
                    if (d.final * v.a.at(2) < hp)
                        v.damage(d.final * v.a.at(3) / 100);
                }
            },EffectScope::ON_STAGE,BattleCallbackCopy::Audited);
    }
    if constexpr (Id == 1473) {
        stage_watch(c,s,EventType::EVENT_SKILL_USED,Id,
            [s](BattleContext* b,const BattleEvent& e) {
                if (e.actor == s && !e.used_attribute) b->ws.boost_pierced[1-s] = true;
            });
        c->register_damage_effect(DamagePhase::CAP,s,DamageEffectCategory::MITIGATE,
            [](BattleContext* b,int side) {
                auto& d = b->resolvedDamage;
                if (d.defenderId != side || !d.isRed || d.final <= 0 ||
                    b->ws.attack_credential[1-side].ignore_damage_limit) return;
                Turn v(b,side);
                if (v.get(2) <= 0) return;
                d.final = std::min(d.final,v.a.at(6));
                v.set(2,v.get(2)-1);
            },EffectScope::ON_STAGE,BattleCallbackCopy::Audited);
    }
    if constexpr (Id == 1113) {
        stage_watch(c,s,EventType::EVENT_SHIELD_BROKEN,Id,
            [s](BattleContext* b,const BattleEvent& e) {
                Turn v(b,s);
                if (e.target != s || e.actor != 1-s || v.me.shield_bank_.total() || v.me.hp <= 0) return;
                v.damage(v.foe_hp()/v.a.at(2));
                v.set(4,v.a.at(3));
                v.set(5,-1);
            });
    } else if constexpr (Id == 1116) {
        const int living = c->seerRobot[s].allive();
        const int shield = std::min(600,living*r.at(2));
        grant_shield(u,shield);
        const int boost = g_core->count_dead(c,s,DeadScope::ALL)*r.at(5);
        u.set(1,boost);
        if (shield < 300) u.set(4,r.at(3));
        if (boost < r.at(6)) u.set(2,1);
    } else if constexpr (Id == 1316) {
        grant_shield(u,r.at(0));
        c->register_damage_effect(DamagePhase::BLOCK,s,DamageEffectCategory::BLOCK,
            [](BattleContext* b,int side) {
                Turn v(b,side);
                const auto& d = b->resolvedDamage;
                if (v.get(1) <= 0 || d.skip_routine_block ||
                    b->ws.attack_credential[1-side].ignore_attack_immunity) return;
                if (try_block_current_red_damage(b,side)) v.set(1,v.get(1)-1);
            },EffectScope::ON_STAGE,BattleCallbackCopy::Audited);
    }
    return ok;
}

template<int Id>
EffectResult start_early(BattleContext* c, Node n) {
    Turn u(c,n.owner);
    const auto& r = u.a;
    if constexpr (Id == 1007) {
        u.set(0,int(u.status(u.t)));
        if (u.attacking() && u.me.hp > u.other.hp) {
            u.priority(r.at(0));
            u.amplify(r.at(1));
        }
        if (u.attacking() && u.get(1) > 0) u.priority(r.at(4));
    } else if constexpr (Id == 1031) {
        u.set(0,int(u.me.hp*r.at(2) < u.hp()));
        if (u.get(0)) {
            u.priority(r.at(3));
            u.amplify(r.at(4));
        }
    } else if constexpr (Id == 1113) {
        const bool up = u.boosted(u.s);
        if (up) grant_shield(u,r.at(0),400);
        u.set(0,int(!up));
    } else if constexpr (Id == 1116) {
        const int slot = c->roundChoice[u.s][1];
        if (c->roundChoice[u.s][0] == 1 && slot >= 0 && slot < 5) {
            const int id = u.me.skills[slot].id;
            if (u.get(0) == id) u.priority(r.at(0));
            else if (u.get(0) > 0) {
                const int amount = std::min(u.hp()-u.me.hp, u.hp()/r.at(1));
                u.heal(amount);
                u.damage(amount);
            }
            u.set(0,id);
            if (u.attacking()) u.amplify(u.get(1,0));
        }
    } else if constexpr (Id == 1173) {
        if (u.me.hp == u.hp()) u.priority(r.at(0));
        else u.amplify(r.at(1));
        if (u.due(0) && u.attacking()) u.critical();
    } else if constexpr (Id == 1284) {
        if (u.due(0)) u.priority(r.at(1));
    } else if constexpr (Id == 1316) {
        if (u.me.shield_bank_.total() > 0) u.priority(r.at(1));
    }
    if constexpr (Id == 1113 || Id == 1116) {
        if (u.get(4) > 0 && attack_chosen(c,u.t)) {
            u.reduce(r.at(4));
            u.set(5,c->roundCount);
        }
    }
    return ok;
}

template<int Id>
EffectResult use_early(BattleContext* c, Node n) {
    Turn u(c,n.owner);
    const auto& r = u.a;
    if constexpr (Id == 1284) {
        if (c->is_second_mover(u.s)) u.next(0);
        else u.damage(c->ws.getTempAbilityValue(u.s,Stat::SPEED)*r.at(0)/100);
        switch (choose_soul_range(*c,Id,0,u.s,u.s,0,4)) {
        case 0: u.all(-r.at(2)); break;
        case 1: u.all(r.at(3)); break;
        case 2: u.apply(StateId::Fear,r.at(4)); break;
        case 3: grant_shield(u,r.at(5)); break;
        case 4: u.critical(); break;
        }
        return ok;
    }
    if (!u.attacking()) return ok;
    if constexpr (Id == 1007) {
        if (u.get(1) > 0) {
            u.set(1,u.get(1)-1);
            u.apply(StateId::Incinerate,r.at(5));
        }
    } else if constexpr (Id == 1116) {
        if (u.get(2) == 1) {
            g_core->break_round_effects(c,u.t);
            u.critical();
            u.set(2,0);
        }
    } else if constexpr (Id == 1316) {
        const int pct = std::min(r.at(6),u.get(0,0)+r.at(4));
        u.set(0,pct);
        u.amplify(pct);
    }
    return ok;
}

template<int Id>
EffectResult after_early(BattleContext* c, Node n) {
    Turn u(c,n.owner);
    if (u.me.hp <= 0 || !u.attacking() || !u.used()) return ok;
    const auto& r = u.a;
    if constexpr (Id == 1173) {
        if (u.other.hp > 0 && !u.due(7)) u.next(0);
    } else if constexpr (Id == 1031) {
        if (u.get(0) == 1) u.heal(c->ws.round_taken_attack_damage[u.t]*r.at(5)/100);
    } else if constexpr (Id == 1344) {
        if (u.hit() && u.other.hp > 0) {
            const int chance = std::min(100,r.at(0)+u.get(0,0));
            if (u.apply(StateId::Fear,chance)) u.set(0,0);
            else {
                g_core->drain_hp(c,u.s,u.t,r.at(1));
                u.set(0,u.get(0,0)+r.at(2));
            }
        }
    } else if constexpr (Id == 1473) {
        if (u.hit() && u.other.hp > 0 && u.boosted(u.t) && !u.apply(StateId::Icebound,r.at(4)))
            u.set(2,r.at(5));
    }
    return ok;
}

template<int Id>
EffectResult end_early(BattleContext* c, Node n) {
    Turn u(c,n.owner);
    if (u.me.hp <= 0) return ok;
    const auto& r = u.a;
    if constexpr (Id == 1007) {
        if (u.me.hp < u.other.hp) {
            if (u.apply(StateId::Paralysis,100,r.at(2))) u.apply(StateId::Burn,100,r.at(6));
            else u.set(1,r.at(3));
        }
        if (u.get(0) == 1) u.damage(u.heal(u.hp()/3));
    } else if constexpr (Id == 1031) {
        if (u.me.hp*2 > u.hp()) reflect_status(u,r.at(6));
    } else if constexpr (Id == 1113) {
        if (u.get(0) == 1 && u.other.hp > 0) {
            const int amount = u.foe_hp()/r.at(1);
            g_core->drain_hp(c,u.s,u.t,r.at(1));
            if (u.me.hp > 0) grant_shield(u,amount,400);
        }
    } else if constexpr (Id == 1316) {
        if (c->ws.round_taken_attack_damage[u.s] > 0) u.set(1,r.at(3));
        else u.damage(u.heal(r.at(2)),DamageKind::FIXED);
    }
    return ok;
}
}  // namespace legacy
}  // namespace

#define CLASSIC(phase, fn, id) SOUL_NODE(State::phase,&legacy::fn<id>,false,false,SoulScope::STAGE,true)
#define ENTRY_OLD(id) CLASSIC(OPERATION_ENTER_EXIT_STAGE, enter_early, id)
#define START_OLD(id) CLASSIC(BATTLE_ROUND_START, start_early, id)
#define USE_OLD(id) CLASSIC(BATTLE_FIRST_BEFORE_SKILL_HIT, use_early, id), \
                    CLASSIC(BATTLE_SECOND_BEFORE_SKILL_HIT, use_early, id)
#define AFTER_OLD(id) CLASSIC(BATTLE_FIRST_AFTER_ACTION, after_early, id), \
                      CLASSIC(BATTLE_SECOND_AFTER_ACTION, after_early, id)
#define FINISH_OLD(id) CLASSIC(BATTLE_ROUND_END, end_early, id)
SOUL_PROGRAM(1007,{START_OLD(1007), USE_OLD(1007), FINISH_OLD(1007)})
SOUL_PROGRAM(1031,{ENTRY_OLD(1031), START_OLD(1031), AFTER_OLD(1031),
                   CLASSIC(BATTLE_ROUND_REDUCTION_NEW_ROUND_END, end_early, 1031)})
SOUL_PROGRAM(1113,{ENTRY_OLD(1113), START_OLD(1113), FINISH_OLD(1113)})
SOUL_PROGRAM(1116,{ENTRY_OLD(1116), START_OLD(1116), USE_OLD(1116)})
SOUL_PROGRAM(1173,{ENTRY_OLD(1173), START_OLD(1173), AFTER_OLD(1173)})
SOUL_PROGRAM(1284,{ENTRY_OLD(1284), START_OLD(1284), USE_OLD(1284)})
SOUL_PROGRAM(1316,{ENTRY_OLD(1316), START_OLD(1316), USE_OLD(1316), FINISH_OLD(1316)})
SOUL_PROGRAM(1344,{ENTRY_OLD(1344), AFTER_OLD(1344)})
SOUL_PROGRAM(1473,{ENTRY_OLD(1473), AFTER_OLD(1473)})
#undef ENTRY_OLD
#undef START_OLD
#undef USE_OLD
#undef AFTER_OLD
#undef FINISH_OLD
#undef CLASSIC

// Late historical variants. The two thunder summons are consumed by the
// first attack of an entry. Attribute moves do not spend the charge.
namespace {
namespace legacy {
void clear_random_pp(const Turn& u, int count) {
    std::vector<int> slots;
    for (int i=0;i<5;++i) {
        const auto& k = u.other.skills[i];
        if (k.id > 0 && k.pp > 0) slots.push_back(i);
    }
    for (int i=0;i<count && !slots.empty();++i) {
        const int k = choose_soul_range(*u.c,u.me.soulMark.id,i,u.s,u.t,0,int(slots.size())-1);
        g_core->pp_zero_slot(u.c,u.t,slots.at(k),u.s);
        slots.erase(slots.begin()+k);
    }
}

// Run in the attacker's bucket after its own multiplier modifications.
EffectResult cap_matchup(BattleContext* c,const EffectArgs& args) {
    const int s=args.int_args[0], t=1-s;
    if (c->on_stage[s]!=args.int_args[1] || c->getPet(s).soulMark.id!=1778 ||
        Turn(c,s).get(0)!=1) return ok;  // snapshot at round start, even if cleansed later
    auto& w=c->ws;
    const double ratio=w.restraint_view[t] < 0 ?
        g_core->restraint_multiplier(w.skill_element_view[t],w.view_elementalAttributes[s])
        : w.restraint_view[t];
    if (ratio > 2.) w.restraint_view[t]=2.;
    return ok;
}

EffectResult fortress_entry(BattleContext* c,Node n) {
    Turn u(c,n.owner);
    const int s = u.s;
    const int allies = std::max(0,c->seerRobot[s].allive()-1);
    soul_shield::expire_on_leave(c,s,1778);
    grant_shield(u,u.a.at(0)+allies*u.a.at(1));
    if (!allies) u.me.soulmark_storage[u.key(3)] = true;
    c->register_pink_damage_effect(PinkDamagePhase::REDUCE_EXTRA,s,
        [](BattleContext* b,int side) {
            Turn v(b,side);
            auto& d = b->resolvedPink;
            if (d.target==side && v.me.soulmark_storage.count(v.key(3)))
                d.final = d.final*(100-v.a.at(2))/100;
        },EffectScope::ON_STAGE,BattleCallbackCopy::Audited);
    stage_watch(c,s,EventType::EVENT_ATTACK_RESOLVED,1778,
        [s](BattleContext* b,const BattleEvent& e) {
            Turn v(b,s);
            if (e.actor!=1-s || v.me.hp<=0 || v.other.hp<=0 || v.get(0)!=0) return;
            if (roll_soul_percent(*b,1778,0,s,1-s,v.a.at(3))) {
                const int amount = choose_soul_range(*b,1778,1,s,1-s,v.a.at(4),v.a.at(5));
                v.damage(amount,DamageKind::FIXED);
            } else {
                const int loss = choose_soul_range(*b,1778,2,s,1-s,v.a.at(6),v.a.at(7));
                g_core->pp_reduce(b,1-s,loss);
            }
        });
    return ok;
}

template<int Id>
EffectResult bolt_entry(BattleContext* c,Node n) {
    Turn u(c,n.owner);
    const bool first=u.me.soulmark_storage.try_emplace(u.key(1),true).second;
    u.set(0,first?u.a.at(0):u.a.at(1));
    return ok;
}

template<int Id>
EffectResult start_late(BattleContext* c,Node n) {
    Turn u(c,n.owner);
    const auto& r = u.a;
    if constexpr (Id == 1590) {
        const int left=u.me.hp*2;
        u.set(2,(left>u.hp())-(left<u.hp()));
    } else if constexpr (Id == 1596) {
        if (u.due(1)) u.amplify(u.get(2));
        if (u.get(0)>0 && u.attacking()) {
            c->grant_penetration(u.s,1,true,false,0,1,RuleCategory::PENETRATE_ATTACK,
                                 EffectScope::ON_STAGE,Id);
        }
    } else if constexpr (Id == 1715) {
        if (u.status(u.s) || u.status(u.t)) {
            grant_shield(u,u.hp()/r.at(0));
            clear_random_pp(u,r.at(1));
        }
        const int slot=c->roundChoice[u.s][1];
        if (c->roundChoice[u.s][0]!=1 || slot<0 || slot>=5) return ok;
        const int kind=int(u.me.skills[slot].type);
        if (u.get(0)==kind) {
            u.priority(r.at(2));
            u.amplify(choose_soul_range(*c,Id,1,u.s,u.s,50,100));
        } else if (u.get(0)>=0) {
            const int amount = u.hp()/r.at(3);
            u.heal(amount);
            u.damage(amount);
        }
        u.set(1,int(u.get(0)>=0));
    } else if constexpr (Id == 1778) {
        u.set(0,int(u.status(u.s)));
        if (u.get(0)) {
            for (auto when : {State::BATTLE_FIRST_SKILL_EFFECT,State::BATTLE_SECOND_SKILL_EFFECT}) {
                Effect fx(Id,0,u.t,1,EffectArgs(std::vector<int>{u.s,c->on_stage[u.s]}),cap_matchup);
                auto node=std::make_unique<ContinuousEffect>(fx,when,u.t,1,c->roundCount);
                node->source_id_=Id;
                node->once_=true;
                c->register_soulmark_effect(when,u.t,std::move(node));
            }
        }
    } else if constexpr (Id == 1833) {
        const auto active=[c](int i) { return c->has_round_effects(i) || c->rule_center_.has_round_type(i); };
        if (active(u.t) && u.attacking()) u.priority(r.at(2));
        u.set(0,int(active(u.s)));
    }
    return ok;
}

template<int Id>
EffectResult use_late(BattleContext* c,Node n) {
    Turn u(c,n.owner);
    if (!u.attacking()) return ok;
    const int charge=u.get(0,0);
    u.set(0,0);
    if constexpr (Id == 1590) {
        if (u.get(2)>0) u.amplify(u.a.at(2)*(c->is_second_mover(u.s)?1:2));
        u.set(3,int(charge>0));
        if (charge>0 && roll_soul_percent(*c,Id,0,u.s,u.s,charge)) u.critical();
    } else if constexpr (Id == 1596) {
        if (charge>0) u.apply(StateId::Paralysis,charge);
    }
    return ok;
}

template<int Id>
EffectResult after_late(BattleContext* c,Node n) {
    Turn u(c,n.owner);
    if (u.me.hp<=0 || !u.used()) return ok;
    const auto& r=u.a;
    if constexpr (Id == 1590) {
        if (u.attacking() && u.hit() && u.other.hp>0) {
            if (u.get(3)==1) u.damage(c->ws.round_taken_attack_damage[u.t]*r.at(1)/100);
            if (u.get(2)<0) u.damage((u.hp()-u.me.hp)*r.at(4)*(c->is_second_mover(u.s)?1:2)/100);
        }
    } else if constexpr (Id == 1715) {
        u.set(0,int(c->ws.skill_type_view[u.s]));
        if (u.get(1)==1 && u.other.hp>0) {
            auto roll = g_core->attach_random_anomalies(c,u.t,anomaly_pool_all(),r.at(5),
                                                       r.at(4),u.s,ChanceSource::SoulMark);
            if (!roll.landed) u.set(2,c->roundCount);
        }
    } else if constexpr (Id == 1833) {
        if (!c->is_second_mover(u.s)) u.reduce(r.at(0));
        if (u.get(0)==1 && u.other.hp>0 && !u.apply(StateId::Incinerate,r.at(3))) {
            c->rule_center_.grant_immune(u.t,int(ImmunityType::SKILL_HEAL_BLOCK),coverage_all(),0,
                r.at(4),c->round_effect_start_round(u.s,r.at(4)),0,true,EffectScope::ON_STAGE,-1,0,Id);
        }
    }
    return ok;
}

template<int Id>
EffectResult end_late(BattleContext* c,Node n) {
    Turn u(c,n.owner);
    if (u.me.hp<=0) return ok;
    const auto& r=u.a;
    if constexpr (Id == 1596) {
        if (u.me.hp*r.at(2)<u.hp() && u.other.hp>0) {
            if (!u.apply(StateId::Paralysis,r.at(3))) g_core->break_round_effects(c,u.t);
        } else if (u.me.hp*r.at(4)>u.hp()) {
            u.next(1);
            u.set(2,choose_soul_range(*c,Id,2,u.s,u.s,r.at(5),r.at(6)));
        }
    } else if constexpr (Id == 1715) {
        if (u.due(2) && u.other.hp>0) g_core->drain_hp(c,u.s,u.t,r.at(6));
    } else if constexpr (Id == 1778) {
        if (u.get(0)==1) u.heal(u.hp()/3);
    } else if constexpr (Id == 1833) {
        if (c->preemptive_right!=PreemptiveRight::NONE && !c->is_second_mover(u.s))
            u.damage(u.foe_hp()/r.at(1));
    }
    return ok;
}
}  // namespace legacy
}  // namespace

#define PRIOR(phase, fn, id) SOUL_NODE(State::phase,&legacy::fn<id>,false,false,SoulScope::STAGE,true)
#define OLD_ROUND(id) PRIOR(BATTLE_ROUND_START, start_late, id)
#define OLD_BOLT(id) PRIOR(OPERATION_ENTER_EXIT_STAGE,bolt_entry,id), OLD_ROUND(id), \
        PRIOR(BATTLE_FIRST_BEFORE_SKILL_HIT,use_late,id), PRIOR(BATTLE_SECOND_BEFORE_SKILL_HIT,use_late,id)
#define OLD_POST(id) PRIOR(BATTLE_FIRST_AFTER_ACTION, after_late, id), PRIOR(BATTLE_SECOND_AFTER_ACTION, after_late, id)
#define OLD_END(id) PRIOR(BATTLE_ROUND_END, end_late, id)
SOUL_PROGRAM(1590,{OLD_BOLT(1590),OLD_POST(1590)})
SOUL_PROGRAM(1596,{OLD_BOLT(1596),OLD_END(1596)})
SOUL_PROGRAM(1715,{OLD_ROUND(1715),OLD_POST(1715),OLD_END(1715)})
SOUL_PROGRAM(1778,{SOUL_NODE(State::OPERATION_ENTER_EXIT_STAGE,&legacy::fortress_entry,false,false,SoulScope::STAGE,true),
                   OLD_ROUND(1778),OLD_END(1778)})
SOUL_PROGRAM(1833,{OLD_ROUND(1833),OLD_POST(1833),PRIOR(BATTLE_ROUND_REDUCTION_NEW_ROUND_END,end_late,1833)})
#undef OLD_END
#undef OLD_POST
#undef OLD_BOLT
#undef OLD_ROUND
#undef PRIOR
