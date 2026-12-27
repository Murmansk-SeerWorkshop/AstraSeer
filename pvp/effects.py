"""Shared state transitions. Keep ability stages, ailments, counters and timed effects separate."""
from .catalog import STAGES, NAMES
from .peak_terms import params
from .terms import status_name
from .state import ATTACHED, CONTROL, RESTRICT, WEAK
from . import ancient, armor, chaos, conditions, constellation, dragon, guardian, ice, machines, monica, radiance, sand, serpent, thunder, tide, warriors

STAGE_NAME = {**NAMES, 'acc': '命中'}


class Effects:
    def chance(self, probability, *, cast=None, check=None):
        # Keep guaranteed outcomes out of the RNG stream, including sure hits.
        roll = self.rng.random() if 0 < probability < 1 else None
        if cast is not None and self.ledger is not None:
            cast.__dict__.setdefault('_formula', {})[check] = dict(probability=probability, roll=roll)
        return probability >= 1 or (roll is not None and roll < probability)

    def bench_safe(self, u):
        return u is not self.front(u.side) and (monica.protects(self, u) or any(
            p.uid == 4500 for team in self.teams for p in team))

    def pp(self, u, change, ids=None):
        if change < 0 and self.bench_safe(u):
            return 0
        delta = 0
        for sid in (ids if ids is not None else u.pp):
            new = min(u.skills[sid].pp, max(0, u.pp[sid] + change))
            if u.pp[sid] and not new and change <= -99:
                armor.mark(self, u.side, armor.GOLD)
                if armor.active(self, u.side, armor.GOLD):
                    new = min(5, u.pp[sid])
            if (u.pp[sid] and not new and change <= -99 and u.memory['琼华之庇']):
                u.memory['琼华之庇'] -= 1
                new = 1
                self.enemy(u).give('失先', 2, removable=False)
            delta += new - u.pp[sid]
            if self.ledger is not None:
                self.ledger.pp(self, u, sid, u.pp[sid], new, '效果')
            u.pp[sid] = new
        if delta:
            self.note(u, f'技能 PP 合计 {delta:+d}')
        return delta

    def purge(self, u):
        if u.value('锁回合'):
            return False
        keys = [k for k, effect in u.effects.items() if effect.removable]
        for k in keys:
            del u.effects[k]
        if keys:
            self.note(u, '消除回合效果 ' + '、'.join(keys))
            if '大雨' in keys:
                tide.rain_purged(self, u)
            if '沙尘反制' in keys:
                self.enemy(u).charges['命中失效'] = params(27923, 1786)[1]
        return bool(keys)

    def change(self, u, n, keys=STAGES):
        if n < 0 and self.enemy(u).temp['限制攻效']:
            return False
        if n < 0 and (dragon.absorb(self, u, '弱化') or self.immune(u, '弱化')):
            self.note(u, '免疫能力下降')
            return False
        changed = {}
        for key in keys:
            value = max(-6, min(6, u.stages[key] + n))
            if u.value('禁止强化'):
                value = min(0, value)
            if self.enemy(u).uid == 3414 and self.enemy(u).hp:
                value = min(self.enemy(u).stages[key], value)
            if value != u.stages[key]:
                changed[key] = value - u.stages[key]
                u.stages[key] = value
        if changed:
            if u.uid == 3414:
                chaos.equalize(self, u)
            label = ('全属性' if len(changed) == 6 else '、'.join(STAGE_NAME[k] for k in changed))
            self.note(u, f'{label} {n:+d}')
        return bool(changed)

    def clear_stages(self, u, positive=True):
        if u.value('锁强化' if positive else '锁弱化'):
            return {}
        gone = {k: v for k, v in u.stages.items() if v > 0} if positive else {
            k: -v for k, v in u.stages.items() if v < 0}
        for key in gone:
            u.stages[key] = 0
        if gone:
            self.note(u, '清除强化' if positive else '解除弱化')
            if positive and u.value('失强封属'):
                self.enemy(u).give('封属', 1, later=self.enemy(u).acted)
            if positive and u.value('失强吸取'):
                divisor = params(26131, 1109)[1] if u.uid == 3613 else 3
                self.drain(u, self.enemy(u), self.enemy(u).maxhp//divisor)
        return gone

    def steal(self, u, v, times=1):
        if u.value('禁止强化'):
            return False
        taken = self.clear_stages(v)
        for key, n in taken.items():
            self.change(u, times*n, (key,))
        return bool(taken)

    def reverse_down(self, u):
        down = self.clear_stages(u, False)
        for key, n in down.items():
            self.change(u, n, (key,))
        return down

    def reverse_up(self, v, times=1):
        if not v.up or self.enemy(v).temp['限制攻效'] or dragon.absorb(self, v, '弱化') or self.immune(v, '弱化'):
            return {}
        turned = {k: n for k, n in v.stages.items() if n > 0}
        for key, n in turned.items():
            v.stages[key] = -min(6, n*times)
        if turned:
            self.note(v, '强化被反转')
        return turned

    def cleanse(self, u, keys=None):
        gone = [k for k in u.status if keys is None or k in keys]
        for key in gone:
            del u.status[key]
        if gone:
            self.note(u, '解除' + '、'.join(gone))
        return len(gone)

    def convert_status(self, u, to, keys=None):
        """SeerAPI glossary 310: convert in place, never reapply via inflict."""
        gone = [key for key in u.status if keys is None or key in keys]
        if not u.hp or not gone:
            return False
        if self.legacy_replay:
            self.cleanse(u, gone)
            return self.inflict(self.enemy(u), u, to)
        # Use the one-turn default when the clause specifies no new duration.
        extend = ((u.acted and (to in CONTROL or to == '臣服'))
                  or (to in conditions.PERIODIC and self.enemy(u).temp['行动开始']))
        expires = max(u.status.get(to, 0), u.turn + 1 + int(extend))
        for key in gone:
            del u.status[key]
        u.status[to] = expires
        self.note(u, '、'.join(gone) + '转化为' + to)
        return True

    def shorten(self, u):
        changed = False
        for key in tuple(u.status):
            changed = True
            u.status[key] -= 1
            if u.status[key] <= u.turn:
                conditions.expire(self, u, key, later=False)
        return changed

    def immune(self, u, kind):
        if (kind in ('异常','弱化') and u.temp['芳馨免疫']) or (kind=='异常' and u.memory['芳馨截止'] > self.turn):
            return True
        if dragon.available(u, kind):
            return True
        if kind in ('固定', '百分比') and (u.value('弹粉') or armor.active(self, u.side, '五行免粉')):
            return True
        if kind in ('固定', '百分比', '弱化', '异常'):
            if self.party[u.side].get('辛之印记', 0) >= self.turn:
                return True
            if (u.uid == 3788 and 0 < u.memory['辛阵亡回合'] < self.turn and kind != '异常'):
                return True
        if u.uid == 3586 and kind == '异常':
            return True
        if u.uid == 3291 and kind in ('百分比', '固定', '弱化'):
            return True
        if kind in ('异常', '弱化') and self.star_aid(u) and u.slot == 0 and self.party[u.side].get('星皇之佑', 0):
            return True
        if u.value('觉醒') and kind in ('异常', '弱化'):
            return True
        if u.value('固有免控') and kind == '异常':
            return True
        return bool(u.value('免'+kind))

    def star_aid(self, u):
        party = self.party[u.side]
        if not party.get('额外星皇') and not any(
                p.uid == 3291 and not p.memory['消逝'] for p in self.teams[u.side]):
            return False
        if party.get('隔绝', 0) >= self.turn and u.uid != 3291:
            return False
        return bool(u.reserve) or not any(self.front(s).reserve for s in (0, 1))

    def inflict(self, src, dst, status, turns=1, chance=1, *, reflected=False, later=False):
        if not dst.hp:
            return False
        if src is not dst and not reflected:
            if src.temp['限制攻效'] or self.party[src.side].get('圣语空心', 0) >= self.turn:
                return False
            src.attempts.append((status, turns))
            thunder.observe(self, src, chance)
            if chance <= .5:
                armor.mark(self, src.side, armor.WOOD)
                if armor.active(self, src.side, armor.WOOD):
                    return False
        if not self.chance(chance):
            return False
        if dragon.absorb(self, dst, '异常'):
            return False
        if src is not dst:
            if (dst.uid == 3432 and status not in RESTRICT
                    and self.party[src.side].get('没夜之月', 0) >= self.turn):
                self.note(src, '没夜之月阻止附加' + status)
                return False
            if dst.value('弹控') or dst.spend('反弹异常'):
                self.note(dst, '免疫并反弹' + status)
                if not reflected:
                    self.inflict(dst, src, status, turns, reflected=True, later=later)
                return False
            blocked = (self.immune(dst, '异常') or (status in CONTROL and '凝滞' in dst.status)
                       or (status in WEAK and dst.value('免弱化异常')) or dst.spend('免异常'))
            if (status == '臣服' and dst.charges['拥君之盾']) or (status == '麻痹' and dst.charges['绝缘之罩']):
                blocked = True
            if not blocked and dst.memory.pop('重生免异常', 0):
                blocked = True
            if dst.uid == 3711 and self.chance(monica.layers(dst)*.25):
                blocked = True
            if not blocked and self.party[dst.side].get('免异常次数'):
                self.party[dst.side]['免异常次数'] -= 1
                blocked = True
            if blocked or self.chance(armor.resistance(self, dst, status) / 100):
                self.note(dst, '免疫' + status)
                return False
        if constellation.replace(self, dst, status):
            status, turns = '星赐', 3
        # An action already completed cannot be retroactively blocked.
        extend = (later or (dst.acted and (status in CONTROL or status == '臣服'))
                  or (status in conditions.PERIODIC and self.enemy(dst).temp['行动开始']))
        stop = dst.turn + turns + int(extend)
        if dst.status.get(status, 0) >= stop:
            return False
        dst.status[status] = stop
        self.note(dst, f'进入{status} {turns} 回合')
        if status in (*conditions.EVOLVE, '诅咒') and dst.spend('终止衍化'):
            conditions.expire(self, dst, status, later=False)
        return True

    def bench_target(self, src, dst):
        """Check a specified support target before dispatching the effect."""
        if src is self.front(src.side) or self.party[dst.side].get('隔绝', 0) >= self.turn:
            return False
        armor.mark(self, src.side, armor.WATER)
        if src.side == dst.side and armor.active(self, src.side, armor.WATER):
            return False
        if dst.marks.get('讨') and src.side == dst.side:
            src.marks['连诛'] = src.marks.get('连诛', 0) + 1
            self.note(src, '受到连诛')
        return True

    def set_hp(self, u, value, kind, *, src=None, reason=''):
        """An explicit HP assignment bypasses shields, anti-heal and hit effects."""
        before = u.hp
        if value < before and u is not self.front(u.side) and not self.legacy_replay and monica.protects(self, u):
            self.note(u, '宁界之律阻止场下体力减少')
            return
        u.hp = value
        if self.ledger is not None:
            self.ledger.direct(self, src or u, u, kind, before, reason=reason, raw=abs(before-value))

    def limit_hp(self, u, cap, *, src=None, reason=''):
        if self.ledger is None:
            u.limit_hp(cap)
            return
        old = u.maxhp
        bodies = [(body, body.hp) for body in (u.body, u.reserve) if body is not None]
        u.limit_hp(cap)
        for body, before in bodies:
            self.ledger.direct(self, src, u, '体力上限', before, body=body, reason=reason,
                               max_before=old, max_after=u.maxhp)

    def sacrifice(self, u):
        before = u.hp
        u.sacrifice()
        if self.ledger is not None:
            self.ledger.direct(self, u, u, '主动退场', before)

    def heal(self, u, n, *, skill=True):
        if self.ledger is None:
            return self._heal(u, n, skill)
        event = self.ledger.begin(self, None, u, '恢复', n)
        gain = self._heal(u, n, skill, event)
        self.ledger.end(event, u, recovered=gain)
        return gain

    def _heal(self, u, n, skill, event=None):
        if not u.hp or (skill and u.value('禁疗')):
            if event:
                event['reason'] = '体力为零' if not u.hp else '禁疗'
            return 0
        if u.marks.get('连诛') and self.enemy(u).uid == 4950 and u is self.front(u.side):
            if event:
                event['reason'] = '连诛'
            return 0
        if '星赎' in u.status:
            n *= 1.3
        if self.enemy(u).value('抑疗') or self.enemy(u).value('减疗'):
            n *= .5
        rival = self.enemy(u)
        released = self.party[1-u.side]
        if min(released.get('继承拥君', 0), released.get('继承绝缘', 0)) >= self.turn:
            if event:
                event['reason'] = '继承拥君及绝缘'
            return 0
        if rival.uid == 4510 and rival.hp:
            n *= .5
        before = u.hp
        if event:
            event['adjusted'] = max(0, int(n))
        u.hp += max(0, int(n))
        if u.hp > before:
            self.note(u, f'恢复 {u.hp-before} 点体力')
        return u.hp-before

    def drain(self, u, v, n, kind='百分比', *, skill=True):
        loss = self.damage(u, v, n, kind)
        self.heal(u, loss, skill=skill)
        return loss

    def clear_shield(self, u):
        value, u.shield = u.shield, 0
        if value:
            warriors.shield_broken(self, u)
            self.note(u, f'护盾消失 {value}')
        return value

    def on_attacked(self, src, dst, n):
        if dst.hp and dst.value('地岩装甲'):
            self.clear_stages(src)
        if dst.hp and (dst.value('繁荫') or dst.value('生命长河')):
            if dst.value('生命长河'):
                _, code, turns = params(26130, 1077)
                if not self.inflict(dst, src, status_name(code), later=True):
                    src.give('封属' if self.legacy_replay else '属性命中失效', turns, later=True)
            else:
                _, chance, code = params(28646, 663)
                self.inflict(dst, src, status_name(code), chance=chance/100, later=True)
        if dst.hp and dst.value('六芒'):
            self.pp(src, -99, self.rng.sample(list(src.pp), 2))
        if dst.hp and dst.value('受击疲惫'):
            self.inflict(dst, src, '疲惫', chance=dst.value('受击疲惫'), later=True)
        if dst.hp and dst.value('霸威'):
            self.change(dst, dst.value('霸威'))
        if dst.hp and dst.value('虚妄幻境'):
            _, chance, code, drop = params(26274, 1322)
            if not self.inflict(dst, src, status_name(code), chance=chance/100, later=True):
                self.change(src, -drop)
        if dst.hp and dst.value('鸣天'):
            _, chance, code = params(29455, 1200)
            if not self.inflict(dst, src, status_name(code), chance=chance/100, later=True):
                self.purge(src)
        if dst.uid == 3586 and dst.hp:
            if n < warriors.HIT_THRESHOLD:
                self.change(dst, 1, self.rng.sample(STAGES, warriors.STAGE_COUNT))
                self.pp(src, -99, self.rng.sample(list(src.pp), 1))
            elif n > warriors.HIT_THRESHOLD:
                self.change(src, -1, self.rng.sample(STAGES, warriors.STAGE_COUNT))
                dst.give('减伤', 1, warriors.REDUCTION/100, later=True, removable=False)

    def blessing(self, u):
        if not u.hp and u.temp.pop('无圣显',0):
            self.set_hp(u, u.maxhp, '复活', reason='无圣显')
            self.cleanse(u)
            self.clear_stages(u,False)
            self.note(u,'无圣显恢复全部体力')
            return
        if u.uid == 3311:
            radiance.revive(self, u)
            return
        if u.uid != 3586 or u.hp:
            return
        if u.temp['圣战祝福']:
            self.set_hp(u, u.maxhp//warriors.REVIVE_DIVISOR, '保命', reason='圣战祝福')
        elif not u.memory['已祝福']:
            u.temp['圣战祝福'] = u.memory['已祝福'] = 1
            self.set_hp(u, u.maxhp//warriors.REVIVE_DIVISOR, '保命', reason='圣战祝福')
            self.note(u, '圣战祝福，保留半血')
            v = self.enemy(u)
            self.damage(u, v, u.hp, '百分比')
            self.clear_stages(v)
            self.purge(v)

    def ko(self, src, dst):
        if dst is not self.front(dst.side) and not self.legacy_replay and monica.protects(self, dst):
            self.note(dst, '宁界之律阻止场下体力归零')
            return
        if dst.hp:
            if self.ledger is not None:
                event = self.ledger.begin(self, src, dst, '归零', dst.hp)
            self.note(src, '令对方体力归零')
            dst.hp = 0
            self.blessing(dst)
            if self.ledger is not None:
                self.ledger.end(event, dst, loss=event['before'])

    def damage(self, src, dst, amount, kind, *, cast=None, reflected=False, reason=''):
        """Return damage credited before survival effects. The ledger also reports net HP."""
        amount = max(0, int(amount))
        if self.ledger is None:
            return self._damage(src, dst, amount, kind, cast, reflected)
        event = self.ledger.begin(self, src, dst, kind, amount, cast=cast, reason=reason)
        loss = self._damage(src, dst, amount, kind, cast, reflected, event)
        self.ledger.end(event, dst, loss=loss)
        return loss

    def _damage(self, src, dst, amount, kind, cast, reflected, event=None):
        silent = cast and cast.bonus
        if not amount or not dst.hp:
            if event:
                event['reason'] = '伤害为零' if not amount else '体力为零'
            return 0
        if src.uid == 3311 and src.element == '神灵' and kind in ('固定', '百分比'):
            if event:
                event.update(kind='真实', reason=f'神灵将{kind}转为真实')
            kind = '真实'
        if self.party[src.side].get('圣语空心', 0) >= self.turn:
            if event:
                event['reason'] = '圣语空心'
            return 0
        if self.bench_safe(dst):
            if event:
                event['reason'] = '场下保护'
            return 0
        if kind != '真实':
            if '臣服' in src.status and src.side != dst.side:
                if event:
                    event['reason'] = '臣服'
                self.note(src, f'臣服使{kind}伤害归零')
                return 0
            if dragon.absorb(self, dst, kind):
                if event:
                    event['reason'] = '龙鳞吸收'
                return 0
            if kind in ('固定', '百分比') and dst.value('弹粉') and not reflected and not silent:
                if event:
                    event['reason'] = '弹粉'
                self.damage(dst, src, amount, kind, reflected=True, reason='弹粉反伤')
                return 0
            # Client helper 179 groups damage immunity with damage blocking,
            # after ordinary reductions and caps, before conversion or shield.
            guard = kind == '攻击' and not self.legacy_replay and dst.value('免攻击')
            if not guard and self.immune(dst, kind):
                if event:
                    event['reason'] = '免疫' + kind
                self.note(dst, f'免疫{kind}伤害')
                return 0
            if dst.value('易伤'):
                amount *= 2
            # SeerAPI config-sources/unity/helper.json 174–181. Extra damage
            # (fixed/percentage) has separate resistance and cover rules.
            if kind == '攻击' and dst.spend('下击易伤'):
                amount *= 2
            if kind == '攻击' and dst.spend('古龙减伤'):
                dst.temp['心盾'] = 1
            amount = max(0, amount - dst.value('抵减') - dst.charges.pop('抵减', 0))
            if dst.temp['心盾']:
                amount //= 2
            if kind in ('固定', '百分比'):
                bonus = .25*bool(src.charges['绝缘之罩']) + .5*(self.party[src.side].get('继承绝缘', 0) >= self.turn)
                amount = int(amount*(1+bonus+src.value('帝录粉伤')+src.value('千铭粉伤')+.1*src.memory['灵茉之芯']))
                if '星哲' in src.status:
                    amount = amount*13//10
                resist = dst.resist[kind] + (warriors.RESIST if dst.uid == 3586 else 0)
                amount = amount * max(0, 100-resist) // 100
                if dst.value('减粉'):
                    amount = int(amount*(1-dst.value('减粉')))
                if dst.value('奔流减粉'):
                    amount = amount*(100-dst.value('奔流减粉'))//100
                if dst.spend('粉减半'):
                    amount //= 2
                if dst.value('粉伤上限'):
                    amount = min(amount, dst.value('粉伤上限'))
                absorb = min(amount, dst.cover)
                if event:
                    event.update(adjusted=amount, cover=absorb)
                dst.cover -= absorb
                amount -= absorb
                if absorb and not dst.cover and dst.spend('琼林'):
                    self.pp(dst, params(37193, 2122)[1])
            elif kind == '攻击':
                ignore = cast.ignore_reduction if cast else 0
                ceiling = .3 if src.temp['减伤上限'] else 1
                ordinary = dst.value('减伤') + dst.temp['魔君减伤']
                # Glossaries 87, 487 and 488 plus helper 177. Only 琼华之庇
                # says extra reduction, so it gets its own multiplier.
                law = .08*monica.layers(dst) if dst.uid == 3711 else 0
                if not self.legacy_replay:
                    ordinary += law
                if dst.uid == 3673 and cast and cast.first:
                    ordinary += serpent.REDUCTION/100
                reduction = min(ceiling, ordinary) * (1-ignore)
                if cast and not cast.move.special and dst.value('免物攻伤害'):
                    reduction = min(ceiling, 1) * (1-ignore)
                amount = int(amount*(1-reduction))
                if dst.uid == 3711 or dst.memory['琼华之庇']:
                    rate = (law if self.legacy_replay else 0) + .04*monica.shelter(dst)
                    amount = int(amount*(1-min(ceiling, rate)*(1-ignore)))
                if dst.spend('减半'):
                    rate = ancient.REDUCTION/100 if dst.soul == 832 else .5
                    amount = int(amount*(1-min(ceiling, rate)*(1-ignore)))
                if dst.uid == 3432:
                    amount = ice.reduce(self, dst, amount, ignore, ceiling)
                if not src.value('穿限') and not (cast and cast.id in (32340, 17589)):
                    if src.value('输出上限'):
                        amount = min(amount, src.value('输出上限'))
                    if dst.temp['芳馨上限']:
                        amount = min(amount, dst.temp['芳馨上限'])
                    if amount < dst.value('免小伤'):
                        if event:
                            event['reason'] = '免小伤'
                        return 0
                    if dst.value('帝录限伤'):
                        amount = min(amount, dst.value('帝录限伤'))
                    if dst.value('免大伤') and amount > dst.value('免大伤'):
                        if event:
                            event['reason'] = '免大伤'
                        return 0
                    if dst.value('承伤上限'):
                        amount = min(amount, dst.value('承伤上限'))
                    if dst.uid == 4354:
                        amount = sand.cap(self,dst,src,amount,cast)
                if not silent and amount and not src.value('穿限') and not (cast and cast.id == 32340) and dst.spend('天锻'):
                    _, limit, rate = params(29455, 1834)
                    if amount > limit:
                        excess = (amount-limit)*rate//100
                        amount = limit
                        self.damage(dst, src, excess, '百分比', reflected=not self.legacy_replay, reason='天锻反伤')
                if guard:
                    if event:
                        event.update(adjusted=0, reason='免疫攻击')
                    self.note(dst, '免疫攻击伤害')
                    return 0
                if cast and (cast.damage_guard or (dst.uid == 3414 and chaos.guard(self, dst, cast))):
                    if event:
                        event.update(adjusted=0, reason='魔君抵挡')
                    return 0
                if event:
                    event['adjusted'] = amount
            else:
                raise ValueError(f'未知伤害类别 {kind}')
            if amount > 0 and (dst.value('转化') or dst.spend('转化') or (kind == '攻击' and dst.spend('攻击转化'))):
                if event:
                    event['reason'] = '转化为恢复'
                self.heal(dst, amount)
                return 0
            if kind == '攻击':
                if not (cast and cast.ignore_shield):
                    absorb = min(amount, dst.shield)
                    if event:
                        event['shield'] = absorb
                    dst.shield -= absorb
                    amount -= absorb
                    if absorb:
                        self.note(dst, f'护盾抵挡 {absorb}')
                        if not dst.shield:
                            warriors.shield_broken(self, dst)
            if dst.uid == 3788:
                if event:
                    event['share_before'] = dst.memory['辛']
                    unshared = amount
                amount = guardian.share(self, dst, amount)
                if event:
                    event.update(shared=unshared-amount, share_after=dst.memory['辛'])
        elif dst is not self.front(dst.side):
            amount = min(amount, dst.hp - 1)
        if event:
            event['pending'] = max(0, int(amount))
        loss = min(dst.hp, max(0, int(amount)))
        if loss:
            dst.hp -= loss
            if kind == '攻击':
                dst.temp['技能承伤'] += amount
                dst.memory['上次受击'] = amount
            if kind == '固定':
                self.this_fixed += loss
            if dst is not self.front(dst.side):
                party = self.party[dst.side]
                party['场下受伤'] = party.get('场下受伤', 0)+loss
            src.temp['造成伤害'] += loss
            src.memory['上次伤害'] = loss
            dst.temp['受到伤害'] += loss
            self.note(dst, f'{kind}伤害 -{loss}，剩余 {dst.hp}/{dst.maxhp}')
            if not silent:
                if not dst.hp and machines.trait(self, dst, '顽强'):
                    self.set_hp(dst, 2 if dst.traits['顽强'] >= 3 else 1, '保命', reason='顽强')
                if dst.hp*8 <= dst.maxhp and machines.trait(self, dst, '回神'):
                    self.set_hp(dst, dst.maxhp, '保命', reason='回神')
                self.blessing(dst)
                machines.lethal(self, dst)
            elif not dst.hp:
                dst.temp['不触发遗愿'] = 1
            if kind == '真实' and '砥砺' in dst.status and not dst.attempts:
                self.heal(dst, loss*8//10, skill=False)
            if kind == '攻击' and src.uid == 3432 and src.hp:
                ice.lifesteal(self, src, loss)
            if kind == '攻击' and src.value('觉醒'):
                self.heal(src, loss, skill=False)
            if src.lead == '御' and src.reserve and src is not dst:
                src.memory['钺蓄势'] += loss
            if not silent and kind == '攻击' and dst.lead == '御' and dst.hp and src is not dst:
                self.damage(dst, src, loss, '真实', reason='御反伤')
        return loss
