"""Hit outcomes shared by the rules-5 group E clauses."""


def applied(b, u, v, status, chance=1):
    # Glossary 319. As in trial_effects._applied, conversion into 星赐
    # counts as a failed trigger even if inflict reports a state change.
    before = v.status.get('星赐')
    return b.inflict(u, v, status, chance=chance) and v.status.get('星赐') == before


def feedback(b, u, v, times=1):
    """Return (cleared, transferred). Follow 32336 and 25892, including locks."""
    gone = b.clear_stages(u, False)
    transferred = False
    for key, amount in gone.items():
        if b.change(v, -times*amount, (key,)):
            transferred = True
    return bool(gone), transferred
