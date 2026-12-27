"""Isolated deterministic turn resolver for the roster-based text simulator."""
import random
from .catalog import base_damage, best_type, effectiveness, same_type, scaled
from .state import Unit, Cast, CONTROL
from .effects import Effects
from .ledger import Ledger
from .trace import TracedRandom
from .settlement import count_survivors
from .skill_terms import DAMAGE, special_args
from .peak_terms import SOULS, params, with_effect
from .terms import status_name
from . import (ancient, armor, basic, blade, captain, chaos, conditions, constellation, dragon, forest, guardian, ice, machines, monica, mystic,
               radiance, rong, sand, serpent, star, thunder, tide, trial_effects, warriors, wuwei)


KITS = {3056: machines, 4797: machines, 3291: star, 3311: radiance, 4676: mystic,
        3524: ancient, 4903: blade,
        3613: forest, 3414: chaos, 4643: constellation, 4510: captain,
        3432: ice, 3673: serpent, 3711: monica, 3788: guardian,
        4354: sand, 4422: tide, 4500: dragon, 4661: wuwei, 4930: armor, 4946: thunder, 4950: rong}


# Resolve hooks by the selected soul's verified EID. Move execution still
# uses the owner's learnset, including the shared warrior handlers.
SOUL_HANDLERS = {eid: KITS.get(uid) for uid, eid, _ in SOULS.values()}
IF_WEAKENED = with_effect(881)
NO_WEAK = with_effect(760)
PIERCE = with_effect(699) | with_effect(2331) | {17589}
TYPE_BONUS = with_effect(1616)


class Battle(Effects):
    def __init__(self, left, right, seed=1, *, host=0, limit=50,
                 tie_break='random', turn_end_order='host', audit=False, legacy_replay=False, experimental=False):
        if type(experimental) is not bool or (experimental and legacy_replay):
            raise ValueError('试验模式开关须为布尔值且不可用于旧版回放。')
        self.experimental = experimental
        if type(host) is not int or host not in (0, 1) or type(limit) is not int or limit < 1:
            raise ValueError('房主方应为 0 或 1，回合上限必须为正整数。')
        if tie_break not in ('host', 'random') or turn_end_order not in ('initiative', 'host'):
            raise ValueError('同速判定只支持 host、random，回合结束顺序只支持 initiative、host。')
        self.tie_break, self.turn_end_order = tie_break, turn_end_order
        self.seed, self.rng = seed, TracedRandom(seed) if audit else random.Random(seed)
        self.turn, self.limit = 1, limit
        self.order = self.initiative = host, 1-host
        self.index = [0, 0]
        self.previous = [None, None]
        self.done, self.winner = False, None
        self.finish_reason = None
        self.legacy_replay = legacy_replay
        self.pending = ()
        self._at_start = False
        self.log = []
        self.teams = []
        self.party = [{}, {}]
        self.previous_fixed = self.this_fixed = 0
        for side, rows in enumerate((left, right)):
            if not 1 <= len(rows) <= 6:
                raise ValueError('每方需要 1 至 6 只精灵。')
            team = []
            for i, item in enumerate(rows):
                if isinstance(item, int):
                    item = {'uid': item}
                if not isinstance(item, dict) or 'uid' not in item:
                    raise ValueError('队伍成员需要图鉴编号。')
                if 'experimental' in item:
                    raise ValueError('请在对战设置中启用试验模式。')
                unit = Unit(side=side, slot=i, experimental=experimental, **item)
                if any(v.uid == unit.uid for v in team):
                    raise ValueError('同队精灵不能重复。')
                team.append(unit)
            self.teams.append(team)
        self.ledger = Ledger(self) if audit else None
        self.timeline = []
        self._phase('开局')
        if experimental:
            self.log.append('120 精灵试验对战 · 未实现的词条跳过，不计入正式评测。')
        for side in self.order:
            for u in self.teams[side]:
                self.trigger('initialize', u)
            if any(p.uid == 3291 for p in self.teams[side]):
                self.party[side]['星皇之佑'] = star.PROTECTION_TURNS
        for side in self.order:
            self.enter(self.front(side))
        self.start()
        self.opening = self.log[:]

    def front(self, side):
        return self.teams[side][self.index[side]]

    def enemy(self, u):
        return self.front(1-u.side)

    def note(self, u, message):
        who = '我方' if u.side == 0 else '对方'
        self.log.append(f'{who} {u.name} {message}')

    def _phase(self, name):
        self.phase = name
        if self.ledger is not None:
            self.timeline.append(dict(turn=self.turn, phase=name))

    def trigger(self, phase, u, *args):
        if u.trial_only:
            return
        func = getattr(SOUL_HANDLERS[u.soul_eid], phase, None)
        if func:
            if self.ledger is not None:
                # Dispatch is observable even if a conditional handler does nothing.
                self.timeline.append(dict(turn=self.turn, phase=self.phase, hook=phase,
                                          side=u.side, slot=u.slot, uid=u.uid, soul=u.soul))
            return func(self, u, *args)

    def snapshot(self):
        return dict(turn=self.turn, active=list(self.index), previous=self.previous.copy(),
                    teams=[[u.info() for u in team] for team in self.teams],
                    party=[dict(x) for x in self.party], previous_fixed=self.previous_fixed,
                    this_fixed=self.this_fixed, done=self.done, winner=self.winner)

    def enter(self, u):
        u.rival = self.enemy(u)
        u.rival.rival = u
        u.entries += 1
        if self.party[u.side].pop('后继失先', False):
            u.give('失先', 1, removable=False)
        self.note(u, '登场' + (f'，{u.lead}主位' if u.lead else ''))
        if u.trial_only:
            self.note(u, f'试验 · 魂印 {u.soul}（EID {u.soul_eid}）未实现')
        self.trigger('enter', u)
        if n := self.party[u.side].pop('后继首招无效', 0):
            u.charges['首招附加失效'] = n
        if self.party[u.side].pop('后继满血', False):
            self.heal(u, u.maxhp)
        if self.party[u.side].pop('后继满气', False):
            self.pp(u, 99)
        u.shield += self.party[u.side].pop('后继护盾', 0)
        u.cover += self.party[u.side].pop('后继护罩', 0)
        forest.renew(self, u)
        if n := self.party[u.side].pop('后继封属', 0):
            self.enemy(u).give('封属', n, later=self.enemy(u).acted)
        for _ in range(self.party[u.side].pop('后继回气', 0)):
            used = [s for s in u.pp if u.pp[s] < u.skills[s].pp]
            if used:
                self.pp(u, 1, [self.rng.choice(used)])
        if u.uid == 4766:
            u.marks.update(武道='血', 逆转=False)
            u.memory['衍化次数'] = u.memory['抵挡'] = 0
        if u.lead == '钺' and u.reserve:
            self.cleanse(u)
            self.cleanse(self.enemy(u))
            u.give('固有免控', 2, removable=False)
            u.give('登场先制', 2, 2, removable=False)

    def start(self):
        self._phase('回合开始')
        self.previous_fixed, self.this_fixed = self.this_fixed, 0
        for team in self.teams:
            for u in team:
                u.turn = self.turn
                if u.memory['消逝']:
                    continue
                if 0 < u.memory['芳馨截止'] <= self.turn:
                    del u.memory['芳馨截止']
                    self.limit_hp(u, u.maxhp-500, reason='芳馨之祝到期')
                u.reset_turn()
                u.effects = {k: e for k, e in u.effects.items() if e.stop > self.turn}
                u.status = {k: n for k, n in u.status.items() if n > self.turn}
        for side in self.order:
            self.trigger('pre_start', self.front(side))
        for side in self.order:
            u = self.front(side)
            if not u.hp:
                continue
            u.stay += 1
            u.field_turns += 1
            moon = self.party[side].get('没夜之月', 0)
            if moon >= self.turn:
                self.inflict(u, u, '魇昧', min(5, moon-self.turn+1))
            elif moon:
                del self.party[side]['没夜之月']
                self.cleanse(u, ['魇昧'])
            self.trigger('start', u)
        # Start-of-turn clearing, drains and forced switches can already be lethal.
        self.resolve_ko(during_start=True)
        if not self.done and not self.pending:
            self._phase('选招')

    def choices(self, side):
        return [i for i, x in enumerate(self.teams[side]) if x.hp > 0 and i != self.index[side]]

    def actions(self, side):
        if self.done:
            return []
        if self.pending:
            return (['switch:'+str(i) for i in self.choices(side)]
                    if side in self.pending else ['wait'])
        u = self.front(side)
        options = [mid for mid, n in u.pp.items() if n or self.free_pp(u, mid) or '超频' in u.status]
        if 28328 in options and not u.memory['第五解封']:
            options.remove(28328)
        if (not u.value('禁换') and not {'瘫痪', '凝滞'}.intersection(u.status)
                and not any(x.uid == 3311 and x.element == '神灵' for x in (u, self.enemy(u)))):
            options.extend('switch:'+str(i) for i in self.choices(side))
        return options or ['wait']

    @staticmethod
    def free_pp(u, mid):
        return (mid == 38568 or u.uid == 4661 or u.value('觉醒') or u.memory['宁界之律']
                or (u.uid == 3311 and u.element == '神灵'))

    def switch(self, side, slot, *, entering=False, replacement=False, during_start=False):
        self._switch_group([(side, slot)], entering=entering, replacement=replacement,
                           during_start=during_start)

    def _switch_group(self, swaps, *, entering=False, replacement=False, during_start=False):
        """Finish both departures and set both targets before either entry hook."""
        if not swaps:
            return
        if self.legacy_replay and len(swaps) > 1:
            for side, slot in swaps:
                self.switch(side, slot, entering=entering, replacement=replacement, during_start=during_start)
            return
        transfers = [self._leave(side, entering, replacement) for side, _ in swaps]
        for side, slot in swaps:
            self.index[side] = slot
            if replacement and not during_start:
                self.front(side).turn = self.turn+1
        for (side, _), (prayer, stacks) in zip(swaps, transfers):
            self._arrive(side, prayer, stacks, entering, replacement, during_start)

    def _leave(self, side, entering, replacement):
        old = self.front(side)
        prayer = old.marks.pop('星祈', 0)
        if entering or replacement:
            prayer = 0
        stacks = old.memory.pop('荒古之慑', 0)
        self.trigger('leave', old)
        old.reset_field()
        old.rival = None
        self.previous[side] = old.slot
        return prayer, stacks

    def _arrive(self, side, prayer, stacks, entering, replacement, during_start):
        u = self.front(side)
        self.enter(u)
        if during_start:
            u.stay = 1
            u.field_turns += 1
        if prayer:
            self.heal(u, prayer)
        if n := self.party[side].pop('龙神惩戒', 0):
            self.limit_hp(u, u.maxhp*(10-n)//10, reason='龙神惩戒')
        if stacks:
            self.damage(self.enemy(u), u, max(90*stacks, u.maxhp*9//100), '固定')
        if self.party[side].pop('继任臣服', False):
            self.inflict(self.enemy(u), u, armor.NEXT_STATUS, later=not replacement)
        elif not entering and not replacement and armor.active(self, side, '切换臣服'):
            self.inflict(self.enemy(u), u, armor.SWITCH_STATUS, chance=armor.SWITCH_CHANCE, later=True)
        if not (entering or replacement):
            u.temp['已切换'] = 1
            u.stay = 1
            u.field_turns += 1

    def expel(self, u):
        valid = self.choices(u.side)
        if valid:
            self.note(u, '被驱逐')
            self.switch(u.side, self.rng.choice(valid), entering=True)
            return True
        return False

    def priority(self, side, mid):
        u = self.front(side)
        m = u.skills[mid]
        if '束缚' in u.status or u.value('失先'):
            return 0
        value = m.priority + u.value('先制') - u.value('降先制') + u.value('登场先制')
        value += u.temp['先制'] + ('超频' in u.status) + bool(u.value('觉醒'))
        if u.charges['曙天']:
            value += constellation.DAWN_PRIORITY
        if m.attack:
            value += (u.lead == '钺') + u.value('攻击先制') + u.temp['攻击先制']
            if u.charges['攻击先制']:
                value += 2
            if u.uid == 3711:
                value += monica.layers(u)
            if u.uid == 4354:
                value += sand.priority(u,self.enemy(u))
        if u.down and (mid in IF_WEAKENED or (u.trial_only and trial_effects.has(mid, 881))):
            value += 3
        if (mid == 36613 and u.charges['拥君之盾']) or (mid == 36614 and u.charges['绝缘之罩']):
            value += 1
        if u.uid == 3524 and ancient.same(u, mid):
            value += ancient.PRIORITY if u.soul == 832 else 1
        if mid == 29351:
            value += blade.pp_gap(u, self.enemy(u))
        if mid == 37194 and u.hp > self.enemy(u).hp:
            value += params(37194, 836)[0]
        if mid == 38484 and self.enemy(u).up:
            value += 1
        if mid == 37911:
            value += 2*bool(self.enemy(u).up) + 2*(not u.up)
        if mid == 28808 and self.enemy(u).down:
            value += 2
        if mid in (37919, 17908) and effectiveness(self.enemy(u).element, u.element) > 1:
            value += 1
        if mid == 32907 and not u.memory['辛']:
            value += 1
        if tide.unboosted(u, mid):
            value += 1
        return value

    def _priorities(self, commands):
        # Skill priority converts to unit priority only in a skill vs skill turn.
        if not all(isinstance(cmd, int) for cmd in commands):
            return (0, 0)
        def effective(side):
            action, other = commands[side], commands[1-side]
            v = self.front(1-side)
            value = self.priority(side, action)
            if action == 38633 and v.skills[other].attack:
                value += 1
            if other == 38552 and not v.charges['已破先制']:
                value = min(0, value)
            if v.value('觉醒') or (other == 38634 and v.element == '神灵'):
                value = 0
            return value
        return effective(0), effective(1)

    def _order_actions(self, commands, priorities=None):
        # Replacing a unit happens before attacks, but never grants first-strike bonuses.
        skills = [s for s, cmd in enumerate(commands) if isinstance(cmd, int)]
        if not skills:
            return self.order[::-1]
        if len(skills) == 1:
            return skills[0], 1-skills[0]
        if priorities is None:
            priorities = self._priorities(commands)
        a, b = ((priorities[s], self.front(s).stat('spe')) for s in (0, 1))
        if a == b:
            first = self.order[0] if self.tie_break == 'host' else self.rng.randrange(2)
        else:
            first = int(b > a)
        return first, 1-first

    def strike(self, c):
        u, v, m = c.user, c.target, c.move
        if not m.attack:
            return
        if u.spend('破晓'):
            self.purge(v)
            c.crit = True
        offense, defense = ('spa', 'spd') if m.special else ('atk', 'def')
        rate = m.crit + u.value('暴击率')
        if c.id == 30381:
            rate += min(1, .2*u.uses[c.id])
        if c.id == 32045 and c.allows(696):
            base, step, cap = params(32045, 696)
            rate += min(cap, base + step*max(0, u.uses[c.id]-1))/100
        if c.id == 32907 and not u.memory['辛']:
            rate = .25
        if not c.checked_crit:
            c.crit = (c.crit or bool(u.value('必暴') or u.value('觉醒'))
                      or self.party[u.side].get('辛之印记', 0) >= self.turn
                      or self.chance(rate, cast=c, check='crit'))
        if c.crit and self.legacy_replay:
            c.multiplier *= 1+u.value('暴击增伤')
        if c.id in (32336, 31570) and c.allows(795):
            step, cap = DAMAGE[c.id][795]
            c.multiplier *= 1 + min(cap, step*u.uses[c.id])/100
        if u.spend('翻倍'):
            c.multiplier *= 1 + params(32911, 1256)[3]/100 if u.uid == 3788 else 2
        if c.id == 32909 and c.allows(1328):
            start, times, increment, cap = special_args(c.id, 1328)
            probability = min(cap, start + increment*max(0, u.uses[c.id]-1))/100
            if self.chance(probability):
                c.multiplier *= times
        if c.id == 32912 and not u.memory['辛'] and c.allows(1437):
            c.multiplier *= 1.5
        power_handler = getattr(KITS.get(u.uid), 'power', None)
        if power_handler:
            power_handler(self, c)
        element = '神灵' if c.id in (38634,38635) and u.element == '神灵' else m.element
        c.factor = effectiveness(element, v.element)
        c.factor = monica.factor(self, c, c.factor)
        if c.id in NO_WEAK or (u.trial_only and trial_effects.has(c.id, 760)):
            c.factor = max(1, c.factor)
        c.multiplier *= 1+.08*monica.shelter(u)
        if c.id in (32519, 38319):
            if c.id == 32519:
                if u.up and c.allows(842):
                    c.multiplier *= 1 + DAMAGE[c.id][842][0]/100
            elif c.allows(2425):
                start, group, threshold, step = DAMAGE[c.id][2425]
                count = sum(n <= threshold for p in (u, v) for n in p.pp.values())
                c.multiplier *= 1 + (start+step*(count//group))/100
        if c.id == 38536 and c.allows(882):
            c.power += params(38536, 882)[0]*u.up
        if c.id == 38019 and c.allows(882):
            c.power += params(38019, 882)[0]*u.up
        if c.id == 38538:
            if u.memory['雷辰'] and c.allows(2573):
                c.power += 160
        if c.id in (31091, 38553):
            if c.id == 38553 and c.allows(2590):
                base, step = DAMAGE[c.id][2590]
                c.multiplier *= 1 + (base+step*u.memory['弥沦之镜'])/100
            elif c.id == 31091 and v.status and c.allows(1048):
                c.multiplier *= 1 + DAMAGE[c.id][1048][0]/100
        if u.spend('择系'):
            c.factor = best_type((m.element, u.marks['择系']), v.element)
        if v.uid == 3586:
            c.factor = min(c.factor, warriors.TYPE_CAP)
        stab = (same_type(u.element, element) or (m.id in TYPE_BONUS and c.factor > 1)
                or (u.uid == 4500 and m.element == '龙'))
        mul = c.factor * (1.5 if stab else 1)
        if c.crit:
            resistance = v.resist['暴击'] + (warriors.RESIST if v.uid == 3586 else 0)
            mul *= 2 * max(0, 100-resistance)/100
        power = c.power // 2 if '烧伤' in u.status else c.power
        attack = max(u.stat('atk'), u.stat('spa')) if c.id == 37920 else u.stat(offense)
        if c.id == 38484 and u.stages[offense] < 0:
            attack = scaled(u.base[offense], -u.stages[offense])
        defense_stat = v.stat(defense, ignore_boost=c.crit or (c.id == 38074 and c.allows(2327))
                              or u.value('无视强化'))
        if c.id == 38393 and v.stages[defense] > 0:
            defense_stat = scaled(v.base[defense], -v.stages[defense])
        if u.spend('破防'):
            defense_stat = max(1, defense_stat*(100-machines.PIERCE)//100)
        roll = self.rng.randint(217, 255)
        raw = base_damage(power, attack, defense_stat, mul, roll)
        if self.ledger is not None:
            c.__dict__.setdefault('_formula', {}).update(
                power=power, attack=attack, defense=defense_stat, factor=c.factor, stab=stab,
                coefficient=mul, roll=roll, base=raw)
        increase = u.value('增伤') + u.temp['增伤'] + (.5 if u.lead == '钺' else 0)
        if c.crit and not self.legacy_replay:
            increase += u.value('暴击增伤')
        if u.uid == 4354 and u.temp['旧尘'] and not self.legacy_replay:
            increase += .8  # glossary 166, ordinary boost unlike 497
        increase += .5*bool(u.charges['拥君之盾']) + (self.party[u.side].get('继承拥君', 0) >= self.turn)
        # Client helper 174. Ordinary boosts add, extra boosts multiply.
        increase += (ancient.PER_FALLEN/100 if u.soul == 832 else .1)*u.charges['古龙增伤']+u.value('帝录增伤')
        if u.uid == 3673 and c.first:
            increase += serpent.BONUS/100
        if c.id == 38485 and c.allows(2531):
            increase += DAMAGE[c.id][2531][0]*armor.count(self)/100
        if c.id in (36632, 36635) and c.allows(1985):
            scales = u.memory['红色龙鳞'] or u.value('白色龙鳞')
            increase += DAMAGE[c.id][1985][0]*(2 if scales else 1)/100
        if c.id == 32519 and not u.up and c.allows(1152):
            increase += DAMAGE[c.id][1152][0]/100
        if u.uid == 4766:
            increase += warriors.GAIA_BOOST*(2 if u.marks['武道'] == '天' else 1)/100
        if c.id == 37511 and c.allows(2214):
            remaining = sum(1 for sid in v.pp if v.pp[sid] and v.skills[sid].attack)
            if remaining < v.memory['蚩庸之锁']:
                increase += params(37511, 2214)[0]/100
        if c.id == 38118 and c.allows(2352):
            increase += params(38118, 2352)[0]*(2 if v.status else 1)/100
        if c.id == 38019 and c.allows(1808) and any(e.removable for e in v.effects.values()):
            increase += params(38019, 1808)[0]/100
        if c.id == 37910 and c.allows(567) and effectiveness(v.element, u.element) > 1:
            c.multiplier *= 2
        if c.id == 31894 and u.up and c.allows(842):
            c.multiplier *= 1 + DAMAGE[c.id][842][0]/100
        if c.id == 38119:
            if c.allows(2353) and not u.shield:
                c.cost = min(u.maxhp*params(38119, 2353)[0]//100, u.hp-1)
            if c.allows(2350):
                c.floor = (u.maxhp-u.hp+c.cost)*params(38119, 2350)[0]*(1 if v.down else 2)//100
        if m.id == 38567 and u.lead == '钺' and c.first and c.allows(2588):
            increase += rong.first_bonus(u.entries)
        if m.id in (36142, 36143) and not u.up and c.allows(1152):
            increase += special_args(m.id, 1152)[0]/100
        c.multiplier *= (1 + increase) * (1 + u.value('额外增伤'))
        c.multiplier *= conditions.damage_factor(u, v)
        c.multiplier *= 1-u.value('输出降低')
        if self.ledger is not None:
            c._formula['multiplier'] = c.multiplier
        c.raw = max(c.floor, u.value('最低伤害'), int(raw * c.multiplier))
        if '沸涌' in v.status:
            c.raw = max(c.raw, v.maxhp*(5 if c.crit else 3)//10)
        if (m.id == 38567 and u.lead == '御') or (m.id == 38020 and u.charges['算力限制']):
            # Absolute prohibition on direct attack damage, including any floor.
            c.raw = 0
        c.ignore_shield = c.ignore_shield or bool(u.reserve) or (c.id in (37911, 38075) and c.allows(1568))
        if not c.bonus and v.uid == 4766 and not c.pierce:
            warriors.guard(self, c)
            if c.invalid:
                if self.ledger is not None:
                    self.ledger.blocked(self, c, '武道抵挡')
                return
        if c.crit and v.stages[defense] > 0:
            v.stages[defense] = 0
        if c.cost:
            self.set_hp(u, u.hp-c.cost, '消耗')
            self.note(u, f'消耗 {c.cost} 体力')
        if u.spend('穿伤'):
            c.ignore_reduction = special_args(29467, 2586)[1]/100
        elif armor.active(self, u.side, armor.ROCK):
            c.ignore_reduction = .5
        if c.crit and not c.bonus and (v.value('免暴') or v.spend('抵暴')):
            if v.uid == 3524:
                self.purge(v)
            c.invalid = c.blocked = True
            if self.ledger is not None:
                self.ledger.blocked(self, c, '免暴或抵暴')
            return
        if c.crit and v.value('反暴'):
            if self.ledger is not None:
                self.ledger.blocked(self, c, '反暴')
            self.set_hp(u, u.hp-c.raw, '反暴', src=v)
            self.blessing(u)
        elif c.crit and v.value('免暴伤'):
            if self.ledger is not None:
                self.ledger.blocked(self, c, '免疫暴击伤害')
            self.note(v, '免疫暴击伤害')
        elif c.crit and v.reserve:
            if self.ledger is not None:
                self.ledger.blocked(self, c, '双人魂印免疫暴击伤害')
            self.note(v, '双人魂印免疫暴击伤害')
        else:
            c.damage = self.damage(u, v, c.raw, '攻击', cast=c)
        c.limited = c.damage < c.raw
        if c.reflect:
            self.damage(v, u, c.damage, '百分比', reflected=not self.legacy_replay, reason='武道反伤')

    def resolve_hit(self, c):
        if c.user.trial_only:
            return trial_effects.hit(self, c)
        uid = c.user.uid
        if uid in KITS:
            handled = KITS[uid].hit(self, c)
        elif uid == 4766:
            handled = warriors.gaia(self, c)
        elif uid == 3586:
            handled = warriors.incaros(self, c)
        else:
            handled = False
        if handled is False:
            basic.hit(self, c)

    def execute(self, u, mid, first):
        if self.ledger is None:
            return self._execute(u, mid, first)
        prior, self.ledger.skill = self.ledger.skill, mid
        try:
            return self._execute(u, mid, first)
        finally:
            self.ledger.skill = prior

    def _execute(self, u, mid, first):
        v, m = self.enemy(u), u.skills[mid]
        if set(CONTROL).intersection(u.status) or u.value('停动') or (v.value('五门') and armor.BIND_STATUS in u.status):
            self.note(u, '无法行动')
            return
        if not u.pp[mid] and not self.free_pp(u, mid):
            self.note(u, '技能次数已被清空')
            return
        self.note(u, '使用 ' + m.name)
        if u.trial_only:
            from .trial import missing
            skipped = missing(u.uid, mid)
            if skipped:
                self.note(u, '试验 · 未实现效果 ' + '、'.join(skipped) + '，已跳过')
                if self.ledger is not None:
                    self.ledger.rule(self, u, '试验 · 跳过未实现效果', False, skipped=list(skipped))
        u.temp['本招先制'] = (u.temp['精灵先制'] if '精灵先制' in u.temp
                          else self.priority(u.side, mid))
        force = bool(self.trigger('before_use',u,m))
        old_pp = u.pp[mid]
        u.spend_pp(mid)
        if self.ledger is not None:
            self.ledger.pp(self, u, mid, old_pp, u.pp[mid], '出招')
        self.trigger('spent',u,m)
        u.uses[mid] += 1
        u.temp['使用技能'] += 1
        u.streak = u.streak + 1 if mid == u.last_move else 1
        u.last_move = mid
        c = Cast(u, v, m, first, power=m.power, bypass=force)
        if mid == 38020:
            self.cleanse(u)  # 2322 is inherent, independent of the hit check.
        if v.uid == 4510:
            captain.incoming(self, v, m.attack)
        if v.uid == 4676:
            mystic.respond(self, c)
            if not u.hp:
                c.invalid = True
                return c
        if u.uid == 3291:
            c.rage_chance = (star.RAGE_CHANCE/100 + u.value('星怒加成')) * (2 if u.spend('怒概率') else 1)
            c.rage_power = u.spend('怒威力')
        if m.attack:
            u.spend('攻击先制')
        elif v.value('瀚空之门'):
            self.pp(u, -self.rng.randint(1, 3))
        if v.value('虚空桎梏'):
            if m.attack:
                self.drain(v, u, u.maxhp//params(26542, 1269)[1])
                u.give('属性命中失效', params(26542, 1165)[1], later=True)
                if not u.hp:
                    c.invalid = True
                    return c
            else:
                self.pp(u, -params(26542, 861)[1])
        c.invalid = bool(u.value('技能无效') or u.spend('技能无效') or u.value('封攻' if m.attack else '封属') or (m.fifth and '沉默' in u.status)
                         or (not m.attack and self.chance(u.value('概率封属'))))
        locked = u.value('迷梦') or mystic.locked(u)
        if not m.attack and (locked or u.spend('封属') or self.party[u.side].pop('下一属性无效', False)):
            c.invalid = True
        if m.attack and self.party[u.side].pop('下一攻击无效', False):
            c.invalid = True
        if m.attack and u.spend('封攻'):
            c.invalid = True
        if (m.attack and v.value('溃梦') and m.power <= mystic.DREAM_POWER
                and not self.inflict(v, u, mystic.DREAM_STATUS, later=True)):
            c.invalid = c.blocked = True
        u.temp['限制攻效'] = bool(locked and m.attack)
        c.pierce = m.attack and (mid in PIERCE or (u.trial_only and trial_effects.has(mid, 699))
                                 or u.spend('穿免攻'))
        mute_hit = u.spend('首招附加失效')
        mute_hit |= u.spend('命中失效') if m.attack else bool(u.value('属性命中失效'))
        # 738 silences hit effects and attack damage. Whether this also
        # counts as invalidation for 1861 still needs a live observation.
        starfire = m.attack and bool(u.value('星火抑制'))
        c.broke_guard = bool(c.pierce and (v.value('免攻') or v.charges['免攻'] or v.uid == 4766))
        if m.attack and not c.pierce:
            if (v.value('免攻') or v.spend('免攻') or (self.legacy_replay and v.temp.pop('魔君抵挡', 0))
                    or monica.blocked(self, c) or dragon.rejects(c)
                    or (v.value('弱攻无效') and m.power < 160) or (v.value('五圣') and (u.down or v.down))):
                c.invalid = c.blocked = True
        if m.attack and u.charges['暴击强制命中']:
            c.checked_crit = True
            c.crit = (bool(u.value('必暴')) or self.party[u.side].get('辛之印记', 0) >= self.turn
                      or self.chance(m.crit, cast=c, check='crit'))
            c.bypass = c.bypass or (c.crit and u.spend('暴击强制命中'))
        sure = m.sure or u.value('觉醒') or u.value('必中') or c.bypass or tide.unboosted(u, mid)
        accuracy = scaled(round(m.accuracy*100), u.stage('acc')) / 100
        if m.attack and '混乱' in u.status:
            accuracy *= .2
        if m.attack and '易燃' in u.status:
            accuracy *= .7
        if not m.attack and '失神' in u.status and self.chance(.5):
            c.invalid = True
        c.missed = not c.invalid and not sure and not self.chance(accuracy, cast=c, check='accuracy')
        if m.special and v.value('避特攻') and not sure:
            c.missed = True
        blind = False
        if m.attack and '失明' in u.status and self.chance(.5):
            if sure and not self.legacy_replay:
                # glossary_entry/18: blind suppresses sure-hit damage and on-hit clauses.
                blind = True
            elif sure:
                c.invalid = True
            else:
                c.missed = True
        if not c.invalid and not sure and self.chance(v.temp['闪避']):
            c.missed = True
        if m.attack and not c.invalid:
            if v.value('星霞'):
                if not sure and self.chance(.5):
                    c.missed = True
                else:
                    constellation.cut_pp(self, u)
            if v.value('虚妄幻境') or v.value('沙尘闪避'):
                _, evade, drain_count = params(27923, 1235) if v.value('沙尘闪避') else params(26274, 1235)
                if not sure and self.chance(evade/100):
                    c.missed = True
                else:
                    self.pp(u, -99, self.rng.sample(list(u.pp), drain_count))
            if v.value('煞白之影'):
                _, evade, drain_count = params(31086, 1235)
                if not sure and self.chance(evade/100):
                    c.missed = True
                else:
                    self.pp(u, -99, self.rng.sample(list(u.pp), drain_count))
            if not sure and self.chance(v.value('闪避攻击')):
                c.missed = True
        c.bypass = c.bypass or bool(u.value('觉醒'))
        c.hit_muted = bool(mute_hit or starfire or blind)
        if (starfire or blind) and not c.invalid and not c.missed:
            if self.ledger is not None:
                self.ledger.blocked(self, c, '星火抑制' if starfire else '失明')
                if starfire:
                    self.ledger.rule(self, u, '星火抑制与技能无效分开处理（待实战核对）', True, effect_id=738)
        elif not c.invalid and not c.missed:
            if u.value('青萝'):
                forest.before(self, u, v)
            if m.attack:
                (trial_effects if u.trial_only else basic).prepare(self, c)
                self.trigger('prepare',u,c)
            self.strike(c)
            for _ in range(c.hits-1):
                if c.invalid or not u.hp or not v.hp:
                    break
                segment = Cast(u, v, m, first, power=c.power, damage_guard=c.damage_guard,
                               hit_muted=c.hit_muted, bypass=c.bypass)
                self.strike(segment)
                c.damage_guard |= segment.damage_guard
                c.raw += segment.raw
                c.damage += segment.damage
                c.crit |= segment.crit
        elif m.attack and self.ledger is not None:
            self.ledger.blocked(self, c, '技能无效' if c.invalid else '未命中')
        if c.invalid or c.missed:
            self.note(u, '技能无效' if c.invalid else '未命中')
        if (not c.invalid and not c.missed) or c.bypass:
            if m.attack:
                self.cleanse(v, ['睡眠'])
            if c.hit_muted and not c.bypass:
                self.note(u, ('攻击' if m.attack else '属性') + '技能命中效果失效')
            else:
                self.resolve_hit(c)
            if mid == 38567 and u.lead == '钺' and c.damage and c.allows(2589):
                self.heal(u, c.damage)
            if m.attack and v.hp and machines.trait(self, u, '瞬杀'):
                self.ko(u, v)
        self.after_use(c)
        if not v.hp and v.value('堕世') and not v.temp['不触发遗愿']:
            self.set_hp(v, v.maxhp, '复活', reason='堕世')
            self.note(v, '堕世恢复全部体力')
        u.temp['限制攻效'] = False
        return c

    def after_use(self, c):
        u, v, m = c.user, c.target, c.move
        if m.attack:
            v.temp['被攻击'] += 1
            if c.blocked or (c.raw and not c.damage and not c.missed and c.limited):
                armor.mark(self, u.side, armor.ROCK)
            if not c.invalid and not c.missed:
                if v.hp and v.value('命中反制'):
                    self.inflict(v, u, self.rng.choice(captain.COUNTERS), later=True)
                if '易燃' in v.status and '火' in m.element:
                    self.cleanse(v, ['易燃'])
                    self.inflict(v, v, '烧伤')
                if v.value('命中封属'):
                    u.give('封属', params(25338, 1125)[1], later=True)
                if v.value('命中臣服'):
                    self.inflict(v, u, status_name(params(29506, 2615)[2]), later=True)
                if u.value('攻击疲惫'):
                    self.inflict(u, v, status_name(params(25338, 470)[2]), chance=u.value('攻击疲惫'))
            if c.damage and '雷解' in u.status:
                self.damage(u, v, c.damage*6//10, '真实')
            self.on_attacked(u, v, c.damage)
            if u.value('吸血'):
                self.heal(u, c.damage*u.value('吸血'))
        if u.uid == 4766 and u.hp:
            warriors.gaia_after(self, c)
        if u.value('狂热'):
            self.damage(u, v, (u.maxhp+u.stat('atk'))*params(26056, 1336)[1]//100, '百分比')
        if u.value('用招回复'):
            self.heal(u, u.value('用招回复'))
        if u.uid == 4950 and m.attack:
            rong.after_attack(self, c)
        used = trial_effects.used if u.trial_only else getattr(KITS.get(u.uid), 'used', None)
        if used and u.hp:
            used(self, c)
        if v.hp and v is self.enemy(u):
            self.trigger('opponent_used',v,c)
        if u.value('沧吟'):
            self.damage(u, v, u.value('沧吟'), '真实')
        if v.hp and not m.attack and v.value('属惫'):
            self.inflict(v, u, '疲惫', chance=v.value('属惫'), later=True)
        if v.hp and not m.attack and v.value('古语'):
            procs = [self.inflict(v, u, key, later=True) for key in self.rng.sample(CONTROL, 2)]
            if not any(procs):
                self.purge(u)
        if u.hp and v.hp and u.value('吸取'):
            threshold, immune_bonus = 2, 0
            if u.uid in (4950, 4661):
                _, _, threshold, immune_bonus = (special_args(29467, 1647) if u.uid == 4950
                                                 else params(28781, 1647))
            elif u.uid == 3788:
                threshold = params(26543, 971)[2]
            elif u.uid == 3673:
                threshold = params(26275, 971)[2]
            elif u.uid == 3432:
                threshold = (params(29465, 971) if 29465 in u.skills else params(25653, 971))[2]
            elif u.uid == 3711:
                threshold = (params(29299, 971) if 29299 in u.skills else params(26359, 971))[2]
            elif u.uid == 4354:
                threshold = params(27924, 971)[2]
            elif u.uid == 4676:
                threshold = mystic.DRAIN_THRESHOLD
            elif u.uid == 4797:
                threshold = machines.DRAIN_THRESHOLD
            double = u.hp*threshold < u.maxhp
            if immune_bonus and self.immune(v, '百分比'):
                self.damage(u, v, immune_bonus, '真实')
            else:
                n = self.drain(u, v, v.maxhp * (2 if double else 1) // u.value('吸取'))
                if u.uid == 4676 and not n:
                    for ally in self.teams[u.side]:
                        if ally is not u:
                            self.heal(ally, mystic.RESERVE_HEAL)
        if u.hp and v.hp and v.value('星火'):
            rong.starfire_trigger(self, v, u, m.attack)
        if v.hp and m.attack and v.value('瀚空之门'):
            self.damage(v, u, u.maxhp//3, '百分比')
        if v.hp and not m.attack and v.value('神灵涤荡'):
            u.give('封攻', 2, later=True)
        if u.uid == 3291:
            star.rage(self, c)
        if self.party[u.side].get('星执者'):
            constellation.spend(self, u)

    def action_start(self, u, action):
        conditions.begin(self, u, action)

    @property
    def end_order(self):
        return self.initiative if self.turn_end_order == 'initiative' else self.order

    def finish_conditions(self):
        for side in self.end_order:
            conditions.finish(self, self.front(side))
            for p in self.teams[side]:
                if p.memory['蚩庸之锁'] and self.front(1-side).uid != 4676:
                    p.memory['蚩庸之锁'] -= 1

    def action_end(self, u):
        if u.hp:
            self.trigger('acted', u)
        if self.enemy(u).temp.pop('初选', 0):
            ancient.gain(self, self.enemy(u))
        if u.hp and self.star_aid(u):
            star_user = next((p for p in self.teams[u.side] if p.uid == 3291), None)
            # The summoned emperor provides the passive, without a bench body.
            if star_user is None or star_user is u or self.bench_target(star_user, u):
                self.heal(u, u.maxhp*(2 if u.reserve else 1)//star.GIFT_DIVISOR, skill=False)

    def end_phase(self, *, interrupted=False):
        # A fall at the first action boundary cancels only the battle-end window.
        # A fall at the second boundary may itself be a battle-end condition.
        if not interrupted:
            self._phase('战斗阶段结束')
            for side in self.initiative:
                u = self.front(side)
                if u.hp:
                    self.trigger('battle_end', u, self.enemy(u))
                    if u.uid == 4766:
                        self.heal(u, u.maxhp*(2 if u.marks['武道'] == '血' else 1)//warriors.GAIA_HEAL, skill=False)
                elif not u.temp['不触发遗愿'] and not u.memory['消逝']:
                    self.trigger('fallen_at_end', u, self.enemy(u))
        self._phase('回合结束')
        for side in self.end_order:
            u = self.front(side)
            if not u.hp:
                continue
            self.trigger('end', u, self.enemy(u))
            if u.value('圣甲气魄'):
                self.damage(u, self.enemy(u), u.value('圣甲气魄'), '固定')
            if u.value('心朽'):
                self.change(self.enemy(u), mystic.DECAY_AMOUNT, mystic.DECAY_KEYS)
            if u.value('龙寤'):
                self.damage(u, self.enemy(u), params(38075, 793)[2], '固定')
            if u.value('反馈'):
                for key, n in self.clear_stages(u, False).items():
                    self.change(self.enemy(u), -n, (key,))
            if not u.reserve and self.party[side].get('星皇之佑'):
                self.party[side]['星皇之佑'] -= 1
        self._phase('异常结算')
        self.finish_conditions()
        self._phase('回合结束后')
        for side in self.order:
            u = self.front(side)
            if u.hp:
                self.trigger('after_turn', u, self.enemy(u))
            if not self.legacy_replay:
                # glossary_entry/568. Consume pending 辰律 even if 雷伊 is on the bench.
                thunder.team_phase(self, side)

    def verdict(self, c):
        u, v = c.user, c.target
        if ((c.invalid or c.missed) and not c.bypass) or not u.hp:
            return
        ko = not v.hp and not v.reserve and not v.temp['主动退场']
        warriors.verdict(self, c, ko)
        handler = getattr(KITS.get(u.uid), 'verdict', None)
        if handler:
            handler(self, c, ko)
        if c.id == 38553 and c.allows(1040) and v.hp:
            chance, code, boost = params(38553, 1040)
            if not self.inflict(u, v, status_name(code), chance=chance/100, later=True):
                self.change(u, boost)
        if (c.id == 38567 and c.allows(2584) and ko and not self.party[u.side].get('额外星皇')
                and not any(p.uid == 3291 for p in self.teams[u.side])):
            self.party[u.side]['额外星皇'] = True
            self.note(u, '击败对手，获得额外星皇的星皇之赐（仅回血）')

    def team_phase(self):
        for side in self.order:
            thunder.team_phase(self, side)
            if self.party[side].get('星执者'):
                constellation.spend(self, self.front(side), recovery=True)

    def resolve_ko(self, *, during_start=False):
        # Entry damage can defeat a replacement, including the first half of a
        # paired unit. Resolve it before exposing the next decision to the planner.
        while not self.done and not self.pending and any(not self.front(s).hp for s in self.order):
            self._phase('阵亡判定')
            self._resolve_falls(during_start)
            # No replacement is required after the last playable turn.
            if not during_start and self.turn == self.limit and not self.legacy_replay:
                break

    def _defeated_at(self):
        # Happens before the opponent's victory check, also for entry damage.
        for side in self.order:
            u = self.front(side)
            if u.hp or u.reserve or u.out or u.temp['已判被击败']:
                continue
            u.temp['已判被击败'] = 1
            if self.party[side].get('星执者') and u.uid != 4643:
                self.party[side]['星执者'] += 300
            if not u.temp['不触发遗愿'] and not u.memory['消逝']:
                self.trigger('defeated_at', u)

    def _resolve_falls(self, during_start):
        self._defeated_at()
        for s in self.order:
            u = self.front(s)
            if u.hp or u.out:
                continue
            if u.reserve:
                u.body, u.reserve = u.reserve, None
                u.effects.pop('登场先制', None)
                u.effects.pop('固有免控', None)
                self.note(u, f'副位接替，{u.lead}主位')
                continue
            u.out = True
            self.note(u, '退场')
            if not u.temp['不触发遗愿'] and not u.memory['消逝']:
                self.trigger('defeated', u)
        live = [any(u.hp for u in team) for team in self.teams]
        if not all(live):
            self.done = True
            self.finish_reason = '阵亡'
            self.winner = live.index(True) if any(live) else None
            self._phase('终局')
            return
        if not during_start and self.turn == self.limit and not self.legacy_replay:
            return
        fallen = tuple(s for s in self.order if not self.front(s).hp)
        if not self.legacy_replay and any(len(self.choices(s)) > 1 for s in fallen):
            self.pending = fallen
            self._at_start = during_start
            self._phase('等待补位')
            return
        if fallen:
            self._phase('自动补位')
            self._switch_group([(s, self.choices(s)[0]) for s in fallen],
                               replacement=True, during_start=during_start)

    def _finish_turn(self):
        if self.done or self.pending:
            return
        if self.turn < self.limit:
            self.turn += 1
            self.start()
            return
        self.done = True
        if self.limit == 50 and not self.legacy_replay:
            self.finish_reason = '存活数'
            alive = [count_survivors(u.info() for u in team) for team in self.teams]
            self.winner = None if alive[0] == alive[1] else int(alive[1] > alive[0])
            self.log.append(f'第 50 回合结束，存活精灵 {alive[0]} 比 {alive[1]}。')
        else:
            self.finish_reason = '练习上限'
            self.log.append('到达练习回合上限，本局记为未决。')
        self._phase('终局')

    def _replace(self, commands):
        sides, during_start = self.pending, self._at_start
        self.pending, self._at_start = (), False
        self._phase('阵亡补位')
        self._switch_group([(s, int(commands[s][7:])) for s in sides],
                           replacement=True, during_start=during_start)
        self.resolve_ko(during_start=during_start)
        if not during_start:
            self._finish_turn()
        elif not self.done and not self.pending:
            self._phase('选招')

    def step(self, left, right):
        commands = left, right
        for s, cmd in enumerate(commands):
            if type(cmd) not in (int, str) or cmd not in self.actions(s):
                raise ValueError(f'第 {self.turn} 回合非法选择 {cmd!r}。')
        self.log = []
        if self.ledger is not None:
            self.ledger = Ledger(self)
            self.timeline = []
            self.rng.draws = []
        if self.pending:
            self._replace(commands)
            return self.log[:]
        self._phase('选择技能')
        for s in (0, 1):
            self.front(s).temp['选择技能'] = isinstance(commands[s], int)
            if isinstance(commands[s], int):
                self.front(s).temp['选择编号'] = commands[s]
        for s in self.order:
            self.trigger('selected', self.front(s), commands[s], commands[1-s])
        priorities = self._priorities(commands)
        self.initiative = self._order_actions(commands, priorities)
        selected = self.front(0), self.front(1)
        self._phase('切换')
        swaps = []
        for s in self.initiative:
            cmd = commands[s]
            if isinstance(cmd, int):
                selected[s].temp['精灵先制'] = priorities[s]
            elif cmd.startswith('switch:') and self.front(s).hp:
                swaps.append((s, int(cmd[7:])))
        self._switch_group(swaps)

        casts = {}
        interrupted = False
        for s in self.initiative:
            action = commands[s]
            u = self.front(s)
            self._phase('先手行动' if s == self.initiative[0] else '后手行动')
            if u.hp and self.enemy(u).hp:
                self.action_start(u, action)
            if u.hp and self.enemy(u).hp and isinstance(action, int) and u is selected[s]:
                c = self.execute(u, action, s == self.initiative[0])
                if c:
                    casts[s] = c
            self._phase('行动结束')
            self.front(s).acted = True
            self.action_end(self.front(s))
            if s == self.initiative[0] and any(not self.front(i).hp for i in self.order):
                interrupted = True
                self.log.append('先手行动后有精灵体力归零，战斗阶段中断。')
                break
        self.end_phase(interrupted=interrupted)
        self._phase('被击败时')
        self._defeated_at()
        self._phase('击败判定')
        for s in self.order:
            if s in casts:
                if self.ledger is not None:
                    self.ledger.skill = casts[s].id
                self.verdict(casts[s])
                if self.ledger is not None:
                    self.ledger.skill = None
        self._phase('队伍结算')
        self.team_phase()
        self.resolve_ko()
        self._finish_turn()
        return self.log[:]
