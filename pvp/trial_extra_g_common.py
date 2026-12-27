"""Status resolution for trial G's opponent-directed ailments."""


def inflict(b, u, v, name, *, chance=1):
    # Glossary 319. As in trial_effects._applied, reject 星赐 conversion.
    # Successful 焚烬, 冰封, 感染 and 诅咒 may already have evolved on return.
    before = v.status.get('星赐')
    return b.inflict(u, v, name, chance=chance) and v.status.get('星赐') == before
