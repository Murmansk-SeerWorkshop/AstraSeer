"""Partial, independently transcribed field checks. Never chain simulated states."""
from dataclasses import dataclass
import json
from . import imitation as im, rong
from .state import Cast, Unit
from .catalog import STAGES
from .engine import Battle

FILE = im.ROOT / 'replays' / '实机对照.json'


def observations():
    return json.loads(FILE.with_name('逐回合实战.json').read_text(encoding='utf8'))


def _check_moves(row):
    # Initialize only the visible fields. The skill banner is the evidence of
    # use, not the PP difference. No previous predicted endpoint is reused.
    before, after = row['before'], row['after']
    b = Battle([dict(uid=row['actor'], panel={'hp':row['max']})], [row['foe']])
    u, v = b.front(0), b.front(1)
    b.turn = u.turn = v.turn = row['turn']
    u.hp = before['active']
    u.pp.update({int(k):n for k,n in before['pp'].items()})
    u.spend_pp(row['skill'])
    predicted = u.pp.copy()
    seen = {int(k):n for k,n in after['pp'].items()}
    zeroed = sorted(k for k in predicted if predicted[k] and seen.get(k) == 0)
    clear_ok = None
    if row['foe_skill'] == 28091 and 'boosts' in row and row['first'] == 'actor':
        # Start at the independently observed pre-hit stages. Only test the
        # successful clear and the number of distinct slots, never the RNG seed.
        boosts = row['boosts']
        u.stages.update(zip(STAGES, boosts['before'], strict=True))
        b.resolve_hit(Cast(v, u, v.skills[28091], False))
        clear_ok = (any(n > 0 for n in boosts['before']) and
                    [u.stages[k] for k in STAGES] == boosts['after'])
        n = sum(predicted[k] > 0 and u.pp[k] == 0 for k in predicted)
        pp_ok = (len(zeroed) == n and
                 all(seen.get(k) == (0 if k in zeroed else p) for k,p in predicted.items()))
    else:
        pp_ok = seen == predicted
    return dict(turn=row['turn'], delta=after['active']-before['active'],
                zeroed=zeroed, clear_ok=clear_ok, pp_ok=pp_ok)


def field_report(rows=None):
    """One uninterrupted target. Intersect only the stable pre/post-hit readings."""
    from liveboard.health import possible
    rows = observations() if rows is None else rows
    if len({(r['bvid'], r['actor'], r['foe']) for r in rows}) != 1:
        raise ValueError('请对同一场、同一对阵的受击片段分别核对。')
    rounds, compatible = [], None
    for row in rows:
        hit = row['hit']
        choices = possible(dict(before=hit['from_pct'], after=hit['to_pct'], loss=hit['damage'],
                                from_digits=1, to_digits=1))
        compatible = choices if compatible is None else compatible & choices
        rounds.append(dict(_check_moves(row), damage=hit['damage'],
                           capacities=sorted({n for _,n in choices})))
    return dict(rounds=rounds, capacities=sorted({n for _,n in compatible}))


@dataclass(frozen=True)
class Check:
    field: str
    initial: tuple
    actual: tuple
    measured: tuple
    link: str
    pending: str

    @property
    def matches(self):
        return self.actual == self.measured


def compare():
    checks = []
    for r in json.loads(FILE.read_text(encoding='utf8')):
        uid, sid = r['actor'],r['skill']
        a, z = r['before'],r['after']
        link = f"https://www.bilibili.com/video/{r['bvid']}/?t={r['start']}"
        u = Unit(uid,0,0,panel={'hp':r['max']})
        u.hp = a['active']
        pending = [r['scope']]
        if r['kind']=='pair_hp' and sid == 38568:
            u.reserve.hp = a['reserve']
            initial = (u.hp,u.reserve.hp)
            rong.exchange(u)
            actual = (u.hp,u.reserve.hp)
            measured = (z['active'],z['reserve'])
            field = '主位 / 副位体力'
        elif r['kind']=='used_pp' and sid == 38567:
            u.pp.update({int(k):n for k,n in a['pp'].items()})
            initial = (u.pp[sid],)
            u.spend_pp(sid)
            actual = (u.pp[sid],)
            measured = (z['pp'][str(sid)],)
            field = '所用技能 PP'
            for other,n in u.pp.items():
                seen = z['pp'][str(other)]
                if other != sid and n != seen:
                    pending.append(f'{im.move(uid,other)} PP {a["pp"][str(other)]}→{seen}')
            if a['active'] != z['active']:
                pending.append(f'我方体力 {a["active"]}→{z["active"]}')
        else:
            raise ValueError('未知实机核对项目。')
        label = f'{im.move(uid,sid)}  第 {a["turn"]} 至 {z["turn"]} 回合  {field}'
        checks.append(Check(label,initial,actual,measured,link,'  '.join(pending)))
    return tuple(checks)


def audit():
    from .peak_terms import coverage
    d = im.corpus()
    paired = im.evaluate(d.fit,d.test)
    report = im.history_score(d)
    total = len(d.fit)+len(d.test)
    n = paired.tested
    labeled = sum(bool(r['skill']) for r in d.observations)
    actors = len({r['actor'] for r in d.observations if r['actor']})
    lines = [
        coverage(), '',
        '归山老犬  ·  2026-12-25  ·  AlphaSeer 圣皇实战',
        '公开预览图和播放器抽查。只记录左侧实际出现的技能，无法确认每次均由 AI 决定。',
        f'横幅候选 {len(d.observations)} 条，辨出 {labeled} 条，涉及 {actors} 只精灵。出招前局面可用 {total} 条。',
        '排除原因  ' + '，'.join(f'{k} {v}' for k,v in d.excluded.items()),
        '',
        '录像复测  ·  同一条长录像，前 23 段用于拟合，后 10 段留出，两条短剪辑未计入。',
        f'只看完整局面  ·  学习 {len(d.fit)} 条，复测 {n} 条，能给出候选 {paired.covered} 条。',
        f'首选命中 {paired.hits}/{n}，前两项 {paired.top2}/{n}，同批常用招基线 {paired.baseline}/{n}。',
        f'其中 {report["unseen_pair"]} 条的精灵和技能组合未在完整学习样本中出现。',
        f'补入仅有横幅的频次  ·  学习 {labeled-report["action_test"]} 条。以下为同一留出集上的探索性复算。',
        f'首选命中 {report["hits"]}/{n}，前两项 {report["top2"]}/{n}，同批常用招基线 {report["baseline"]}/{n}。',
        f'全部留出横幅按常用招猜中 {report["action_hits"]}/{report["action_test"]}。缺少出招前状态的记录只贡献次数。',
        '只统计出招是否一致，未覆盖换人、无法行动或胜负。未将结果用于替换自动建议。',
        '',
        '实机局部核对  ·  每项单独从录像读数开始，未核实整回合伤害或胜负。']
    def fmt(nums):
        return '/'.join(map(str,nums))
    for x in compare():
        label = '相符' if x.matches else '存在差异'
        lines += [f'{label}  ·  {x.field}',f'起点 {fmt(x.initial)}，推算 {fmt(x.actual)}，画面 {fmt(x.measured)}。',
                  x.pending, x.link, '']
    field = field_report()
    lines.append('戎对东辉 · 第 6 至 8 回合逐段核对（第 6 回合与上项重合）')
    for r in field['rounds']:
        verdict = '相符' if r['pp_ok'] else '有差异'
        clear = '' if r['clear_ok'] is None else ('，消强相符' if r['clear_ok'] else '，消强有差异')
        lines.append(f"第 {r['turn']} 回合  PP 变化数量{verdict}{clear}  "
                     f"东辉受击 −{r['damage']}，戎体力净变化 {r['delta']:+}。")
    sizes = ' 或 '.join(map(str,field['capacities'])) or '无共同候选'
    lines += [f'按受击前后的百分比交叉反推，东辉体力上限候选为 {sizes}。',
              '未预测随机清空的具体技能，未核准回血分项、面板或完整伤害。']
    return '\n'.join(lines).rstrip()


def stamp(sec):
    return f'{sec//3600:02d}:{sec//60%60:02d}:{sec%60:02d}'


def examples(actor):
    model = im.history()
    counts = model.observed(actor)
    if not counts:
        return f'{im.name(actor)}在学习段没有可辨的横幅。'
    lines = [f'{im.name(actor)}  ·  学习段横幅 {sum(counts.values())} 条',
             '  /  '.join(f'{im.move(actor,k)} ×{v}' for k,v in counts.most_common()),
             '仅列有出招前读数的片段。双方血量按画面估读，回合按时间轴对齐。']
    for x in model.pairs:
        if x.scene.actor == actor:
            s = x.scene
            lines += [f'{stamp(x.before)}  第 {x.segment} 段  第 {s.turn} 回合  {s.hp}% 对 {im.name(s.foe)}'
                      f' {s.foe_hp}%  ·  {im.move(actor,x.skill)}',x.url]
    if len(lines)==3:
        lines.append('未找到出招前局面清楚的片段。')
    return '\n'.join(lines)
