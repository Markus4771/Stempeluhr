from app.services.pcsc_reader import classify_atr, CardObservation

def test_yubikey_not_legacy():
    atr = bytes.fromhex("3B8D80018073C021C057597562694B6579F9")
    assert classify_atr(atr) == "security_key"

def test_legacy_card_candidate_only():
    atr = bytes.fromhex("3B8180018080")
    assert classify_atr(atr) == "legacy_candidate"

def test_observation_not_authentication():
    observation = CardObservation("Feitian", "3B8180018080", "043E22CA707380", "legacy_candidate")
    assert observation.uid_hex == "043E22CA707380"
    assert not hasattr(observation, "employee_id")
