"""Build a normal trial cast without entry passives changing the inputs."""
from unittest.mock import patch

from pvp import Battle, trial_souls


def clause_battle(*args, **kwargs):
    # These individual callback tests supply stage, status, HP, PP and shield
    # conditions themselves. Do not let, e.g., 128 grant immunity on top of them.
    # Never suppress the opening in Match, replay, or joint mechanism tests.
    with patch.multiple(trial_souls, enter=None, start=None):
        return Battle(*args, **kwargs)
