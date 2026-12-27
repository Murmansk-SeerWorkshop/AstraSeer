"""Explicit test allowlist shared by the offline menu and the frozen app."""

CORE_TESTS = (
    "tests.test_layout",
    "tests.legacy.test_arena",
    "tests.legacy.test_profiles",
    "tests.legacy.test_roster",
    "tests.legacy.test_rule_text",
    "tests.legacy.test_effect_battles",
    "tests.pvp.test_pvp",
    "tests.pvp.test_items",
    "tests.pvp.test_pvp_kits",
    "tests.pvp.test_pvp_shared",
    "tests.pvp.test_pvp_play",
    "tests.pvp.test_pvp_field",
    "tests.pvp.test_pvp_imitation",
    "tests.pvp.test_pvp_evidence",
    "tests.pvp.test_pvp_opponents",
    "tests.pvp.test_pvp_timing",
    "tests.pvp.test_pvp_ledger",
    "tests.pvp.test_pvp_primitives",
    "tests.pvp.test_pvp_replacement",
    "tests.pvp.test_pvp_trace",
    "tests.pvp.test_pvp_terms",
    "tests.pvp.test_pvp_seerapi",
    "tests.pvp.test_pvp_skill_terms",
    "tests.pvp.test_pvp_soul_terms",
    "tests.pvp.test_pvp_peak",
    "tests.pvp.test_pvp_peak_a",
    "tests.pvp.test_pvp_peak_b",
    "tests.pvp.test_pvp_peak_c",
    "tests.pvp.test_trial",
    "tests.pvp.test_trial_effects",
    "tests.pvp.test_trial_session",
    "tests.liveboard.test_trial_desktop",
    "tests.legacy.test_event_pack",
    "tests.legacy.test_replays",
    "tests.liveboard.test_liveboard",
    "tests.liveboard.test_windows",
    "tests.liveboard.test_dock",
    "tests.liveboard.test_session",
    "tests.liveboard.test_health",
)
DESKTOP_TESTS = (
    "tests.liveboard.test_fastocr",
    "tests.liveboard.test_desktop",
)

# Discovered in a checkout only. Never import training datasets into the app.
SOURCE_ONLY_TESTS = (
    "tests.pvp.test_field_audit",
    "tests.pvp.test_field_timing",
    "tests.pvp.test_training_randomizer",
)
