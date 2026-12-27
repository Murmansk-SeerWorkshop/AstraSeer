"""Dispatch by verified soul EID for lifecycle hooks, by owner for move handlers.

Standard owners keep their reviewed rules inside a trial match. Trial-only
owners never inherit standard callbacks, even when IDs overlap.
"""
from .peak_terms import SOULS
from . import (ancient, armor, basic, blade, captain, chaos, constellation, dragon,
               forest, guardian, ice, machines, monica, mystic, radiance, rong, sand,
               serpent, star, thunder, tide, trial_effects, warriors, wuwei)


KITS = {3056: machines, 4797: machines, 3291: star, 3311: radiance, 4676: mystic,
        3524: ancient, 4903: blade,
        3613: forest, 3414: chaos, 4643: constellation, 4510: captain,
        3432: ice, 3673: serpent, 3711: monica, 3788: guardian,
        4354: sand, 4422: tide, 4500: dragon, 4661: wuwei, 4930: armor, 4946: thunder, 4950: rong}


# Resolve hooks by the selected soul's verified EID. Move execution still
# uses the owner's learnset, including the shared warrior handlers.
SOUL_HANDLERS = {eid: KITS.get(uid) for uid, eid, _ in SOULS.values()}
# The two warriors share a script with separate hit functions and no soul hooks.
WARRIOR_HITS = {4766: warriors.gaia, 3586: warriors.incaros}


def soul_handler(u, phase):
    if not u.trial_only:
        return getattr(SOUL_HANDLERS[u.soul_eid], phase, None)


def prepare(b, c):
    (trial_effects if c.user.trial_only else basic).prepare(b, c)


def hit(b, c):
    u = c.user
    if u.trial_only:
        return trial_effects.hit(b, c)
    handler = KITS[u.uid].hit if u.uid in KITS else WARRIOR_HITS[u.uid]
    # None also means handled. Only an explicit False delegates a shared move.
    if handler(b, c) is False:
        basic.hit(b, c)


def move_hook(b, phase, c, *args):
    """Call an optional power, used or verdict hook for the move owner."""
    u = c.user
    if u.trial_only:
        if phase == 'used':
            trial_effects.used(b, c)
        return
    if u.uid in WARRIOR_HITS:
        if phase == 'verdict':
            warriors.verdict(b, c, *args)
        return
    handler = getattr(KITS[u.uid], phase, None)
    if handler:
        handler(b, c, *args)
