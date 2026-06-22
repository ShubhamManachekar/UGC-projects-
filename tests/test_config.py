from ugc import config


def test_channels_load_and_have_required_fields():
    chans = config.channels()
    assert {"instagram", "youtube_shorts", "ig_membership"} <= set(chans)
    for ch in chans.values():
        assert ch["persona"]
        assert ch["policy_profile"]
        assert ch["publisher"]


def test_membership_requires_approval():
    assert config.channel("ig_membership")["require_approval"] is True
    assert config.channel("instagram")["require_approval"] is False


def test_persona_synthetic_attestation_present():
    assert config.persona("aria")["synthetic_owned"] is True
