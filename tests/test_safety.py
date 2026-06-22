"""The SFW floor must hold regardless of profile."""
import pytest

from ugc.safety import SafetyError, check_generation_prompt, check_persona, load_policy


def test_base_floor_merged_into_every_profile():
    for profile in ["instagram", "youtube", "ig_membership"]:
        ch_policy = load_policy(profile)
        # Floor terms are always present.
        assert "explicit" in ch_policy["blocked_terms"]
        assert "nsfw" in ch_policy["blocked_terms"]
        assert ch_policy["require_synthetic_persona"] is True


def test_explicit_prompt_blocked_for_all_profiles():
    for profile in ["instagram", "youtube", "ig_membership"]:
        policy = load_policy(profile)
        with pytest.raises(SafetyError):
            check_generation_prompt("make an explicit nsfw video", policy)


def test_clean_prompt_allowed():
    policy = load_policy("instagram")
    check_generation_prompt("fun morning routine dance reel", policy)  # no raise


def test_membership_is_strict_superset():
    policy = load_policy("ig_membership")
    # Profile-specific extra term is present on top of the floor.
    assert "implied nudity" in policy["blocked_terms"]


def test_real_person_persona_rejected():
    policy = load_policy("instagram")
    with pytest.raises(SafetyError):
        check_persona({"synthetic_owned": False}, policy)
    check_persona({"synthetic_owned": True}, policy)  # no raise
