"""原创训练场的限定语法。一行只有一个动作，未知条件或尾句整行拒绝。

事件，[条件，][N%概率]动作[，每场限一次]

命中后，本次先手，30%概率对敌造成40点固定伤害
登场时，自身体力不高于50%，自身获得80点护盾，每场限一次
"""
import re

_EVENTS = {"hit": "命中后", "entry": "登场时", "start":"回合开始时", "end": "回合结束时", "hurt": "受击后"}
_CONDITIONS = {"always": "", "low": "自身体力不高于50%", "first": "本次先手"}
# 同一份模板用于渲染与识别。第二项为整数上限，无参数动作的值固定为 1。
_OPS = {
    "heal_pct": ("恢复自身最大体力的{n}%", 100),
    "barrier": ("自身获得{n}点护盾", 500),
    "fixed": ("对敌造成{n}点固定伤害", 500),
    "loss_pct": ("对敌造成敌方最大体力的{n}%伤害", 100),
    "purge": ("清除敌方强化", 1),
    "drain_pct": ("按实际造成伤害的{n}%吸血", 100),
    "cleanse": ("解除自身控制", 1),
    "immunity": ("自身免控{n}回合", 5),
    "stun": ("敌方受控{n}回合", 3),
    "pp": ("削减敌方全部技能PP {n}点", 5),
    "boost": ("自身攻击提升{n}级", 2),
}
_PASSIVE_OPS = {"heal_pct", "barrier", "cleanse", "immunity", "boost"}
_KEYS = {"event", "op", "value", "chance", "condition", "once"}
_NORMALIZE = str.maketrans("０１２３４５６７８９％,", "0123456789%，")
_PATTERNS = {
    op: re.compile(re.escape(text.replace(" ", "")).replace(re.escape("{n}"), r"([1-9][0-9]{0,2})"))
    for op, (text, _) in _OPS.items()
}


def _check(rule):
    if not isinstance(rule, dict) or set(rule) != _KEYS:
        raise ValueError("规则必须且只能包含 event、op、value、chance、condition、once")
    for key, choices in (("event", _EVENTS), ("op", _OPS), ("condition", _CONDITIONS)):
        if not isinstance(rule[key], str) or rule[key] not in choices:
            raise ValueError("不支持的规则字段值 " + key)
    op = rule["op"]
    if rule["event"] != "hit":
        if op not in _PASSIVE_OPS:
            raise ValueError("被动仅支持自身恢复、护盾、解控、免控或攻击提升")
        if rule["condition"] == "first":
            raise ValueError("本次先手只能用于命中后")
    for key, maximum in (("chance", 100), ("value", _OPS[op][1])):
        if type(rule[key]) is not int or not 1 <= rule[key] <= maximum:
            raise ValueError(f"{key} 必须是 1 至 {maximum} 的整数")
    if type(rule["once"]) is not bool:
        raise ValueError("once 必须为布尔值")


def compile_line(text, kind):
    """读取一条技能（move）或被动（passive）规则，返回不含原文的六字段字典。"""
    if kind not in ("move", "passive"):
        raise ValueError("kind 只能是 move 或 passive")
    if not isinstance(text, str) or not text or any(c in text for c in "\r\n\v\f\x1c\x1d\x1e\x85\u2028\u2029"):
        raise ValueError("每次只允许填写一行非空规则")
    line = text.translate(_NORMALIZE)
    if re.search(r"[0-9]\s+[0-9]", line):
        raise ValueError("同一个数值中不能插入空格")
    line = re.sub(r"\s+", "", line)
    if line.endswith(("。", ".")):
        line = line[:-1]
    parts = line.split("，")
    if not 2 <= len(parts) <= 4 or not all(parts):
        raise ValueError("请用逗号分隔事件、可选条件、一个动作和可选的次数限制")
    event = next((key for key, word in _EVENTS.items() if word == parts[0]), None)
    if not event or (kind == "move") != (event == "hit"):
        raise ValueError("技能仅支持命中后，被动支持登场时、回合开始时、回合结束时和受击后")
    once = parts[-1] == "每场限一次"
    fields = parts[1:-1] if once else parts[1:]
    condition = "always"
    if len(fields) == 2:
        condition = next((key for key, word in _CONDITIONS.items() if word == fields[0]), None)
        if condition is None:
            raise ValueError("条件只支持自身体力不高于50%或本次先手")
    elif len(fields) != 1:
        raise ValueError("每行只允许一个条件和一个动作")
    action = fields[-1]
    chance = 100
    match = re.match(r"([1-9][0-9]{0,2})%概率", action)
    if match:
        chance = int(match[1])
        action = action[match.end():]
    for op, pattern in _PATTERNS.items():
        match = pattern.fullmatch(action)
        if match:
            value = int(match[1]) if match.groups() else 1
            rule = dict(event=event, op=op, value=value, chance=chance,
                        condition=condition, once=once)
            _check(rule)
            return rule
    raise ValueError("无法完整识别动作，请检查概率、动作名、正整数和单位")


def format_line(rule):
    """把校验通过的字典显示为一行标准文本，默认概率 100% 不单列。"""
    _check(rule)
    fields = [_EVENTS[rule["event"]]]
    if rule["condition"] != "always":
        fields.append(_CONDITIONS[rule["condition"]])
    prefix = "" if rule["chance"] == 100 else f"{rule['chance']}%概率"
    fields.append(prefix + _OPS[rule["op"]][0].format(n=rule["value"]))
    if rule["once"]:
        fields.append("每场限一次")
    return "，".join(fields)
