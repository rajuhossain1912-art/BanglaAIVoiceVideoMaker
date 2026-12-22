from backend.voice_intelligence import analyze_speech_style


def test_bengali_auto_voice_keeps_bangladesh_and_india_male_candidates():
    result = analyze_speech_style("দায়িত্ব ও নেতৃত্বের কথা বলুন।", "bn")
    assert result["gender"] == "male"
    assert result["voice_candidates"] == [
        "bn-BD-PradeepNeural",
        "bn-IN-BashkarNeural",
    ]


def test_bengali_auto_voice_keeps_bangladesh_and_india_female_candidates():
    result = analyze_speech_style("ভালোবাসা ও মমতার গল্প বলুন।", "bn")
    assert result["gender"] == "female"
    assert result["voice_candidates"] == [
        "bn-BD-NabanitaNeural",
        "bn-IN-TanishaaNeural",
    ]


def test_english_auto_voice_selection_is_unchanged():
    result = analyze_speech_style("Tell an inspiring story.", "en")
    assert result["language"] == "en"
    assert result["voice_candidates"] == ["en-US-JennyNeural"]
