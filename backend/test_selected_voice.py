from backend.app import _voice_for_language


def test_selected_indian_bengali_male_voice_is_preserved():
    assert _voice_for_language(
        "male", "bn", "bn-IN-BashkarNeural", "bn-BD-NabanitaNeural"
    ) == "bn-IN-BashkarNeural"


def test_selected_indian_bengali_female_voice_is_preserved():
    assert _voice_for_language(
        "female", "bn", "bn-BD-PradeepNeural", "bn-IN-TanishaaNeural"
    ) == "bn-IN-TanishaaNeural"


def test_selected_voice_uses_language_equivalent_for_mixed_language_text():
    assert _voice_for_language(
        "male", "en", "bn-IN-BashkarNeural", "bn-BD-NabanitaNeural"
    ) == "en-US-GuyNeural"
