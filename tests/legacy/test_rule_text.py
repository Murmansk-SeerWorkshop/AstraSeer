"""原创训练规则的完整匹配、数值边界与反向显示。"""
import unittest
from itertools import product

from legacy.rule_text import compile_line, format_line


class RuleTextTests(unittest.TestCase):
    def test_defaults_and_width(self):
        rule = compile_line(" 命中后, １００％概率削减敌方全部技能PP ２点。", "move")
        self.assertEqual(rule, dict(event="hit", op="pp", value=2, chance=100,
                                    condition="always", once=False))
        self.assertEqual(format_line(rule), "命中后，削减敌方全部技能PP 2点")

    def test_examples(self):
        examples = [
            ("命中后，本次先手，30%概率对敌造成40点固定伤害", "hit", "fixed", 40, 30, "first", False),
            ("登场时，自身体力不高于50%，自身获得80点护盾，每场限一次", "entry", "barrier", 80, 100, "low", True),
            ("命中后，按实际造成伤害的25%吸血", "hit", "drain_pct", 25, 100, "always", False),
            ("回合结束时，恢复自身最大体力的10%", "end", "heal_pct", 10, 100, "always", False),
            ("受击后，解除自身控制", "hurt", "cleanse", 1, 100, "always", False),
        ]
        for text, event, op, value, chance, condition, once in examples:
            with self.subTest(text=text):
                rule = compile_line(text, "move" if event == "hit" else "passive")
                self.assertEqual(rule, dict(event=event, op=op, value=value, chance=chance,
                                            condition=condition, once=once))
                self.assertEqual(format_line(rule), text)

    def test_roundtrip_and_limits(self):
        shared = dict(heal_pct=100, barrier=500, cleanse=1, immunity=5, boost=2)
        attacks = dict(shared, fixed=500, loss_pct=100, purge=1, drain_pct=100, stun=3, pp=5)
        for event in ("hit", "entry", "start", "end", "hurt"):
            kind = "move" if event == "hit" else "passive"
            allowed = attacks if event == "hit" else shared
            conditions = ("always", "low", "first") if event == "hit" else ("always", "low")
            for op, maximum in allowed.items():
                for val, chance, once, cond in product({1, maximum}, (1, 99, 100), (True, False), conditions):
                    rule = dict(event=event, op=op, value=val, chance=chance, condition=cond, once=once)
                    self.assertEqual(compile_line(format_line(rule), kind), rule)
                for val in (0, -1, maximum + 1, 1.5, True):
                    with self.assertRaises(ValueError):
                        format_line(dict(rule, value=val))

    def test_passive_restrictions(self):
        for action in ("本次先手，自身获得4点护盾", "对敌造成5点固定伤害", "清除敌方强化",
                       "敌方受控2回合", "按实际造成伤害的5%吸血", "削减敌方全部技能PP 1点",
                       "对敌造成敌方最大体力的5%伤害"):
            with self.assertRaises(ValueError):
                compile_line("受击后，" + action, "passive")

    def test_reject_unknown_or_partial_lines(self):
        for s in (None, 123, "", " ", "登场时，解除自身控制", "命中后，每场限一次",
                  "命中后，敌方残血，清除敌方强化", "命中后，本次先手，自身体力不高于50%，清除敌方强化",
                  "命中后，清除敌方强化并免控", "命中后，清除敌方强化，每场限一次，另有条件",
                  "命中后，0%概率清除敌方强化", "命中后，101%概率清除敌方强化", "命中后，敌方受控4回合",
                  "命中后，自身免控1 2回合", "命中后，自身攻击提升1.5级", "命中后，对敌造成501点固定伤害",
                  "命中后，清除敌方强化\n", "命中后，清除敌方强化。命中后，解除自身控制",
                  "命中后，清除敌方强化，，每场限一次", "命中后，只能使用一次，解除自身控制"):
            with self.subTest(s=s), self.assertRaises(ValueError):
                compile_line(s, "move")
        with self.assertRaises(ValueError):
            compile_line("命中后，解除自身控制", "skill")
        with self.assertRaises(ValueError):
            compile_line("命中后，解除自身控制", "passive")

    def test_reject_noncanonical_dictionary(self):
        base = compile_line("命中后，清除敌方强化", "move")
        for change in ({"chance": 101}, {"chance": True}, {"once": 1}, {"condition": "other"},
                       {"op": "other"}, {"event": "other"}, {"event": "hurt"}, {"extra": 7}):
            with self.assertRaises(ValueError):
                format_line(dict(base, **change))
        for bad in (None, {"event": "hit"}, {"unknown": 1}, []):
            with self.assertRaises(ValueError):
                format_line(bad)


if __name__ == "__main__":
    unittest.main()
