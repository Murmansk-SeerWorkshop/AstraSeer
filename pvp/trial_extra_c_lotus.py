"""Report 29268 once per entry after soul 2059 has applied both lotus skills."""
from . import soul_group_d_forms as forms
from .terms import references, skill_args, soul_args


RULES = {2416: ('iconInherent', 'enter', {29268: ()})}
_ENTRY = '世母登记入场'


def available():
    """A three-turn-only version of soul 2059 cannot implement 2416."""
    if not callable(getattr(forms, '_lotuses', None)):
        return False
    try:
        return (forms.MARKS.get(2059, ())[:3] == (4872, 2478, (1, 0))
                and soul_args(2059, 2478, 2) == (1, 0)
                and skill_args(29268, 2416, 0) == () and len(references()['skills']['29268']) == 1)
    except ValueError:
        return False


def enter(b, u, v, sid, eid, args):
    # The public dispatcher checks availability, equipment and active slots.
    if (u.uid, u.soul, u.soul_eid) != (4872, 2059, 2478) or u.memory[_ENTRY] == u.entries:
        return False
    # Battle.enter already ran the soul. Its after_turn chooses the form
    # using actual damage, including the normal 54% threshold with both slots.
    anger, mercy = forms._lotuses(u)
    turns = u.charges['百天浮世络']
    if not mercy or turns != 4 + int(anger):
        return False
    for key in ('弹控', '免弱化'):
        effect = u.effects.get(key)
        if (not effect or effect.removable or not effect.value
                or effect.start != u.turn or effect.stop != u.turn + turns):
            return False
    u.memory[_ENTRY] = u.entries
    return True
