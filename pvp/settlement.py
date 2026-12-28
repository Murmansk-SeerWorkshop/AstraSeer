"""巅峰回合上限计数。只用于胜负结算，不决定换人、可行动性或战斗中是否全灭。"""


def count_survivors(rows, *, exclude_marked=False):
    """Accept Unit.info() rows or independently transcribed roster observations.

    Extra entities are never roster slots. A surviving holder of 黄金万象
    counts the team's 薇尔诗 once, regardless of the number of holders.
    """
    roster = [r for r in rows if not r.get('extra') and not r.get('counters', {}).get('消逝')]
    alive = [r for r in roster if r['hp'] > 0]
    golden = any(r.get('marks', {}).get('黄金万象') for r in alive)
    lost_poet = any(r['id'] == 4000 and r.get('soul') == 2098 and r['hp'] == 0
                    for r in roster)
    # 590 changes only the verdict. A living marked member can still switch.
    if exclude_marked:
        alive = [r for r in alive if not r.get('marks', {}).get('谋死')]
    return len(alive) + int(golden and lost_poet)
