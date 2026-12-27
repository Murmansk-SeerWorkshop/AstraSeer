"""原创事件规则的对局测试。运行 python3 -m unittest -v test_effect_battles。"""
import json
import tempfile
import unittest
from pathlib import Path

from legacy import arena


def effect(op, value, *, event="hit", chance=100, condition="always", once=False):
    return dict(event=event, op=op, value=value, chance=chance, condition=condition, once=once)


def move(*effects, power=0, priority=0, pp=8, accuracy=1):
    m = dict(pp=pp, priority=priority, accuracy=accuracy)
    if power:
        m["power"] = power
    if effects:
        m["effects"] = list(effects)
    return m


def turn(battle, left, right):
    def action(text):
        return text if text.startswith("switch:") else "skill:" + text
    return battle.step(action(left), action(right))


class EffectBattles(unittest.TestCase):
    """默认 100 点体力，攻防相等，不设招式属性。用先制区分出手顺序。"""

    def battle(self, moves, passives=(), *, hp=100):
        path = (Path(__file__).resolve().parents[2]/'legacy/rules.json')
        rules = json.loads(path.read_text(encoding="utf8"))
        rules["engine"] = "events-v1"
        rules["moves"] = {"空手": rules["moves"]["空手"], **moves}
        for u in rules["units"]:
            u.update(hp=hp, atk=100, passive={}, moves=list(moves))
            u["def"] = 100
            if passives:
                u["effects"] = list(passives)
        self.addCleanup(arena.set_rules, None)
        with tempfile.TemporaryDirectory() as d:
            config = Path(d) / "fixture.json"
            config.write_text(json.dumps(rules, ensure_ascii=False), encoding="utf8")
            arena.set_rules(config)
        return arena.Battle(seed=123)

    def test_barrier_accumulates_to_maxhp_then_clears_on_switch(self):
        b = self.battle({"砌墙": move(effect("barrier", 30)), "静候": move()})
        u = b.front(0)
        for amount in (30, 60, 90, 100):
            turn(b, "砌墙", "静候")
            self.assertEqual((u.hp, u.barrier), (100, amount))
        turn(b, "switch:1", "静候")
        self.assertEqual((u.barrier, b.front(0).barrier), (0, 0))

    def test_entry_once_is_per_effect_per_unit_and_per_battle(self):
        b = self.battle({"静候": move()}, [
            effect("barrier", 3, event="entry"),
            effect("barrier", 5, event="entry", once=True),
            effect("barrier", 7, event="entry", once=True),
        ])
        self.assertEqual((b.front(0).barrier, b.front(1).barrier), (15, 15))
        turn(b, "switch:1", "静候")
        self.assertEqual(b.front(0).barrier, 15)
        turn(b, "switch:0", "静候")
        self.assertEqual(b.front(0).barrier, 3)
        self.assertEqual(arena.Battle(seed=123).front(0).barrier, 15)

    def test_hurt_requires_positive_direct_hp_loss(self):
        b = self.battle({
            "架盾": move(effect("barrier", 10), priority=2),
            "轻敲": move(power=10), "落砂": move(effect("fixed", 8)), "静候": move(),
        }, [effect("boost", 1, event="hurt")])
        u = b.front(0)
        turn(b, "架盾", "轻敲")
        self.assertEqual((u.hp, u.barrier, u.boost), (100, 0, 0))
        turn(b, "静候", "落砂")
        self.assertEqual((u.hp, u.boost), (92, 0))
        turn(b, "静候", "轻敲")
        self.assertEqual((u.hp, u.boost), (82, 1))

    def test_end_heal_includes_half_and_is_based_on_maxhp(self):
        b = self.battle({"静候": move(), "重敲": move(power=40), "轻敲": move(power=10)},
                        [effect("heal_pct", 10, event="end", condition="low")])
        turn(b, "静候", "重敲")
        self.assertEqual(b.front(0).hp, 60)
        turn(b, "静候", "轻敲")
        self.assertEqual(b.front(0).hp, 60)
        turn(b, "静候", "重敲")
        self.assertEqual(b.front(0).hp, 30)

    def test_drain_uses_actual_direct_hp_loss_and_excludes_fixed(self):
        b = self.battle({
            "静候": move(), "重敲": move(power=60), "中敲": move(power=40),
            "汲流": move(effect("drain_pct", 50), effect("fixed", 10), power=20),
        })
        turn(b, "重敲", "中敲")
        turn(b, "汲流", "静候")
        self.assertEqual((b.front(0).hp, b.front(1).hp), (70, 10))
        old = b.front(1)
        turn(b, "汲流", "静候")
        self.assertEqual((b.front(0).hp, old.hp), (75, 0))
        self.assertIsNot(b.front(1), old)

    def test_first_requires_two_skill_choices_and_correct_order(self):
        first = effect("loss_pct", 10, condition="first")
        b = self.battle({"先鸣": move(first, priority=1), "后鸣": move(first)}, hp=200)
        turn(b, "先鸣", "后鸣")
        turn(b, "先鸣", "后鸣")
        self.assertEqual((b.front(0).hp, b.front(1).hp), (200, 160))
        turn(b, "先鸣", "switch:1")
        self.assertEqual((b.front(1).hp, b.teams[1][0].hp), (200, 160))

    def test_pp_zero_cancels_queued_skill_without_spending_twice(self):
        b = self.battle({
            "断弦": move(effect("pp", 2), priority=2, pp=2),
            "中敲": move(power=35, pp=1),
        })
        turn(b, "断弦", "中敲")
        self.assertEqual(b.front(0).hp, 100)
        self.assertEqual(b.front(1).pp, {"断弦": 0, "中敲": 0})
        self.assertIn("skill:空手", b.actions(1))
        self.assertNotIn("skill:中敲", b.actions(1))

    def test_immunity_includes_current_turn_then_stun_costs_one_action(self):
        b = self.battle({
            "澄心": move(effect("immunity", 2), priority=2),
            "绊索": move(effect("stun", 1), priority=1),
            "轻敲": move(power=10), "静候": move(),
        })
        u, v = b.front(0), b.front(1)
        turn(b, "澄心", "绊索")
        self.assertEqual((u.immune, u.control), (1, 0))
        turn(b, "轻敲", "绊索")
        self.assertEqual((u.immune, v.hp), (0, 90))
        turn(b, "轻敲", "绊索")
        self.assertEqual((u.control, v.hp, u.pp["轻敲"]), (0, 90, 7))
        turn(b, "轻敲", "静候")
        self.assertEqual(v.hp, 80)

    def test_end_cleanse_removes_control_applied_after_acting(self):
        b = self.battle({"点水": move(power=10, priority=1), "绊索": move(effect("stun", 1))},
                        [effect("cleanse", 1, event="end", once=True)])
        for control, hp in ((0, 90), (1, 80)):
            turn(b, "点水", "绊索")
            self.assertEqual((b.front(0).control, b.front(1).hp), (control, hp))

    def test_purge_removes_enemy_boost_without_touching_own(self):
        b = self.battle({"聚气": move(effect("boost", 1)), "解结": move(effect("purge", 1)),
                         "静候": move()})
        turn(b, "聚气", "聚气")
        self.assertEqual((b.front(0).boost, b.front(1).boost), (1, 1))
        turn(b, "解结", "静候")
        self.assertEqual((b.front(0).boost, b.front(1).boost), (1, 0))

    def test_miss_skips_hit_effects(self):
        chip = effect("fixed", 15)
        b = self.battle({"虚晃": move(chip, power=10, accuracy=0),
                         "实击": move(chip, power=10), "静候": move()})
        turn(b, "虚晃", "静候")
        self.assertEqual((b.front(1).hp, b.front(0).pp["虚晃"]), (100, 7))
        turn(b, "实击", "静候")
        self.assertEqual(b.front(1).hp, 75)

    def test_chance_has_both_outcomes_and_replays_by_seed(self):
        self.battle({"掷石": move(effect("fixed", 10, chance=50)), "静候": move()})

        def outcomes():
            result = []
            for seed in range(1, 33):
                battle = arena.Battle(seed=seed)
                turn(battle, "掷石", "静候")
                result.append(battle.front(1).hp)
            return result

        first = outcomes()
        self.assertEqual(set(first), {90, 100})
        self.assertEqual(first, outcomes())


if __name__ == "__main__":
    unittest.main()
