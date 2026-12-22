from backend.voice_intelligence import analyze_speech_style


def test_bengali_auto_voice_uses_bangladesh_local_male_voice():
    result = analyze_speech_style("দায়িত্ব ও নেতৃত্বের কথা বলুন।", "bn")
    assert result["gender"] == "male"
    assert result["voice_candidates"] == ["bn-BD-PradeepNeural"]


def test_bengali_auto_voice_uses_bangladesh_local_female_voice():
    result = analyze_speech_style("ভালোবাসা ও মমতার গল্প বলুন।", "bn")
    assert result["gender"] == "female"
    assert result["voice_candidates"] == ["bn-BD-NabanitaNeural"]


def test_english_auto_voice_selection_is_unchanged():
    result = analyze_speech_style("Tell an inspiring story.", "en")
    assert result["language"] == "en"
    assert result["voice_candidates"] == ["en-US-JennyNeural"]
