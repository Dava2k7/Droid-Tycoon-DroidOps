import pytest
from droidops.droid_catalog import ALERT_CHOICES, RARITY_NAMES, VARIANT_NAMES
from droidops.droid_alert import (
    Word,
    DroidMatch,
    matching_droids,
    cautious_label_repair,
    UncertainMatchConfirmation,
    DroidTracker,
)
from droidops.hybrid_droid_detection import (
    visual_pair_matches,
)


def words(variant="diamond", rarity="mythic", y=20):
    return [
        Word(s, (10 + i * 85, y, 85 + i * 85, y + 20))
        for i, s in enumerate([variant, "droid", rarity, "spawned", "at", "the", "sandcrawler"])
    ]


@pytest.mark.parametrize("variant", VARIANT_NAMES)
@pytest.mark.parametrize("rarity", RARITY_NAMES)
def test_catalogue_pairs_are_recognised(variant, rarity):
    assert [m.pair for m in matching_droids(words(variant.lower(), rarity.lower()))] == [
        f"{variant} {rarity}"
    ]


def test_one_character_diamond_repair_and_aliases():
    assert cautious_label_repair("diamnd") == ("diamond", True)
    assert matching_droids(words("stella"))[0].pair == "Stellar Mythic"
    assert matching_droids(words("basic"))[0].pair == "Default Mythic"


@pytest.mark.parametrize("rarity", ["mythic", "legendary", "epic", "rare", "common"])
def test_unreadable_variant_cannot_create_an_alert_pair(rarity):
    assert matching_droids(words("unreadable", rarity)) == []


def test_uncertain_named_match_needs_another_capture():
    matches = matching_droids(words("kyber"))
    state = UncertainMatchConfirmation()
    assert state.confirm(matches, 1) == []
    assert state.confirm(matches, 1) == []
    assert len(state.confirm(matches, 1.1)) == 1


def test_visible_occurrence_does_not_repeat():
    matches = matching_droids(words("kyber"))
    state = DroidTracker()
    assert len(state.update(matches, 1)) == 1
    assert state.update(matches, 1.1) == []
    assert state.update(matches, 2) == []


def test_visual_pair_does_not_borrow_a_later_rarity():
    hits = [
        ("diamond", (10, 20, 80, 40), 0.99),
        ("rare", (100, 20, 150, 40), 0.99),
        ("mythic", (170, 20, 235, 40), 0.99),
    ]
    assert [m.pair for m in visual_pair_matches(hits, DroidMatch, Word)] == ["Diamond Rare"]


def test_catalogue_has_45_exact_choices():
    assert len(ALERT_CHOICES) == 45
    assert len(set(ALERT_CHOICES)) == 45


def test_fast_pass_requires_exact_pair_and_spawn_context():
    from droidops.droid_alert import context_verified_pairs

    full = words("kyber", "mythic")
    exact = matching_droids(full)
    assert [match.pair for match in context_verified_pairs(exact, full)] == ["Kyber Mythic"]
    no_context = [full[0], full[2]]
    assert context_verified_pairs(exact, no_context) == []
    approx = [Word(full[0].text, full[0].box, True), *full[1:]]
    assert context_verified_pairs(matching_droids(approx), approx) == []


def test_partial_fast_pass_never_realerts_when_full_pass_runs():
    early = matching_droids(words("kyber", "mythic"))
    other = matching_droids(words("beskar", "epic", y=100))
    tracker = DroidTracker()
    assert tracker.update(other, 1) == other
    # Quick pass must not retire the other card.
    assert tracker.update(early, 2, partial=True) == early
    assert tracker.tracks["Beskar Epic"][0].missing_since is None
    assert tracker.update(early + other, 2) == []


@pytest.mark.parametrize("pair", ALERT_CHOICES)
def test_all_pairs_ocr_dropout_and_motion_never_replay_same_occurrence(pair):
    tracker = DroidTracker()
    variant, rarity = pair.lower().split()
    initial = matching_droids(words(variant, rarity))
    shifted = matching_droids(words(variant, rarity, y=180))
    assert tracker.update(initial, 1) == initial
    # No verified clearance even after more than the old four-second timeout.
    assert tracker.update([], 1.2) == []
    assert tracker.update([], 12.0) == []
    assert tracker.update(shifted, 12.1, partial=True) == []
    assert tracker.update(shifted, 12.1) == []
    tracker.resume_after_visibility_gap()
    assert tracker.update(shifted, 30) == []


@pytest.mark.parametrize("pair", ALERT_CHOICES)
def test_all_pairs_rearm_only_after_observed_clearance(pair):
    from PIL import Image

    tracker = DroidTracker()
    variant, rarity = pair.lower().split()
    initial = matching_droids(words(variant, rarity))
    blank = Image.new("RGB", (700, 250))
    assert tracker.update(initial, 1) == initial
    assert tracker.update([], 2, blank) == []
    # A brief unreadable/empty frame must not rearm.
    assert tracker.update(initial, 2.2) == []
    assert tracker.update([], 3, blank) == []
    assert tracker.update([], 3.25, blank) == []
    assert tracker.update([], 3.51, blank) == []
    assert tracker.update(initial, 4) == initial
    assert tracker.update(initial, 4.2) == []


@pytest.mark.parametrize("pair", ALERT_CHOICES)
def test_new_row_can_alert_while_first_still_visible(pair):
    tracker = DroidTracker()
    variant, rarity = pair.lower().split()
    first = matching_droids(words(variant, rarity))
    second = matching_droids(words(variant, rarity, y=180))
    assert tracker.update(first, 1) == first
    assert tracker.update(first + second, 2, partial=True) == second
    assert tracker.update(first + second, 2) == []
    assert tracker.update(first + second, 9) == []


def test_kyber_replaced_by_different_confirmed_notification():
    tracker = DroidTracker()
    kyber = matching_droids(words("kyber"))
    other = matching_droids(words("beskar"))
    assert tracker.update(kyber, 1) == kyber
    assert tracker.update(other, 2, partial=True) == other
    assert all(m.pair != "Kyber Mythic" for m in tracker.update(kyber + other, 2))
    assert tracker.update(other, 3) == []
    assert tracker.update(other, 3.6) == []
    assert tracker.update(kyber, 4) == kyber


def test_textured_background_requires_sustained_visible_absence(monkeypatch):
    from PIL import Image
    from droidops.droid_alert import WatchedRow

    state = DroidTracker()
    match = matching_droids(words("rainbow", "epic"))
    textured = Image.new("RGB", (700, 250))
    monkeypatch.setattr(WatchedRow, "clearly_empty", lambda *args: False)
    monkeypatch.setattr(WatchedRow, "visual_reference_valid", lambda *args: True)
    monkeypatch.setattr(WatchedRow, "still_visible", lambda *args: False)
    assert state.update(match, 1) == match
    assert state.update([], 2, textured) == []
    assert state.update(match, 2.3, textured) == []
    assert state.update([], 3, textured) == []
    assert state.update([], 3.4, textured) == []
    assert state.update([], 3.8, textured) == []
    assert state.update([], 4.2, textured) == []
    assert state.update([], 4.6, textured) == []
    assert state.update(match, 5, textured) == match
