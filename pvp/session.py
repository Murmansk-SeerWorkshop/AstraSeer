"""Shared text / desktop interface. Save only explicit, reproducible local simulation commands."""
from copy import deepcopy
import json
from pathlib import Path
from .engine import Battle
from .catalog import data, NAMES

FORMAT = 'seer-pvp-offline/1'
LEFT = (4950, 4766, 4946)
RIGHT = (3432, 3586, 3788)
LABELS = ('我方', '对方')
STATS = {**NAMES, 'acc': '命中'}


def resolve(name):
    name = str(name).strip()
    for uid, row in data().items():
        if name in (str(uid), row['name']):
            return uid
    raise ValueError(f'尚未收录 {name}，请用 --list 查看可用编号。')


def lineup(value):
    return [resolve(s) for s in value.replace('，',' ').replace(',',' ').split()]


def summary(u):
    parts = [f'{u.name}  {u.hp}/{u.maxhp}']
    if u.lead:
        parts.append(f'{u.lead}主位')
    if u.reserve:
        parts.append(f'副位{u.reserve.role} {u.reserve.hp}/{u.maxhp}')
    if u.shield:
        parts.append(f'盾 {u.shield}')
    if u.cover:
        parts.append(f'罩 {u.cover}')
    if u.uid == 3788:
        parts.append(f"辛 {u.memory['辛']}/{u.maxhp}")
    if u.uid == 4766 and '武道' in u.marks:
        parts.append(u.marks['武道']+'之道'+('·逆' if u.marks['逆转'] else ''))
    for key in ('雷辰', '弥沦之镜', '神途之熠', '宁界之律', '万相乖离'):
        if u.memory[key]:
            parts.append(f'{key} {u.memory[key]}')
    parts += [f'{key}×{u.marks[key]}' for key in ('讨', '连诛') if u.marks.get(key)]
    parts += [f'{STATS[k]}{n:+d}' for k, n in u.stages.items() if n]
    parts += [f'{k}({stop-u.turn})' for k, stop in u.status.items()]
    parts += [f'{k}({e.stop-u.turn})' for k, e in u.effects.items() if u.value(k)]
    parts += [f'{k}×{n}' for k, n in u.charges.items() if n and k != '已破先制']
    return '  '.join(parts)


def describe(b, side, action):
    if action == 'wait':
        return '跳过本回合'
    if isinstance(action, str):
        p = b.teams[side][int(action[7:])]
        return f'换入 {p.name}  {p.hp}/{p.maxhp}'
    u = b.front(side)
    m = u.skills[action]
    kind = '属性' if not m.attack else ('特攻' if m.special else '物攻') + str(m.power)
    pp = f'{u.pp[action]}/{m.pp}'
    if b.free_pp(u,action) or not m.pp:
        pp += '·可零次使用'
    return f'{m.name}  {kind}  先制{b.priority(side,action):+d}  PP {pp}'


def outcome(b):
    if not b.done:
        return '进行中'
    return LABELS[b.winner]+'获胜' if b.winner is not None else '未分胜负'


def canonical(value):
    return json.loads(json.dumps(value, ensure_ascii=False, allow_nan=False))


class Match:
    def __init__(self, left=LEFT, right=RIGHT, seed=1, host=0, limit=50,
                 tie_break='host', turn_end_order='initiative'):
        if type(seed) is not int:
            raise ValueError('种子需要整数。')
        self.setup = deepcopy(dict(left=list(left), right=list(right), seed=seed, host=host, limit=limit,
                                   tie_break=tie_break, turn_end_order=turn_end_order))
        self.battle = Battle(**self.setup)
        self.steps = []

    def play(self, left, right):
        b = self.battle
        commands = [left, right]
        actions = [describe(b, i, a) for i, a in enumerate(commands) if a in b.actions(i)]
        turn = b.turn
        events = b.step(*commands)
        item = dict(turn=turn, commands=commands, actions=actions, events=events,
                    state=b.snapshot())
        self.steps.append(item)
        return events

    def save(self, path):
        record = dict(format=FORMAT, setup=self.setup, opening=self.battle.opening,
                      steps=self.steps, result=outcome(self.battle))
        content = json.dumps(record, ensure_ascii=False, allow_nan=False, separators=(',', ':'))
        with Path(path).open('x', encoding='utf8') as f:
            f.write(content+'\n')

    @classmethod
    def replay(cls, data):
        if not isinstance(data, dict) or data.get('format') != FORMAT:
            raise ValueError('回放格式不匹配，请选择由本模拟器保存的 JSON 文件。')
        if not isinstance(data.get('steps'), list) or not isinstance(data.get('setup'), dict):
            raise ValueError('回放缺少有效阵容或动作记录。')
        m = cls(**data['setup'])
        if data.get('opening') != m.battle.opening:
            raise ValueError('初始状态与当前规则不一致。')
        for i, step in enumerate(data['steps'], start=1):
            if not isinstance(step, dict) or not isinstance(step.get('commands'), list) or len(step['commands']) != 2:
                raise ValueError(f'第 {i} 回合缺少双方出招。')
            m.play(*step['commands'])
            if canonical(m.steps[-1]) != canonical(step):
                raise ValueError(f'第 {i} 回合与当前规则结算不一致。')
        if data.get('result') != outcome(m.battle):
            raise ValueError('回放结局与当前规则结算不一致。')
        return m
