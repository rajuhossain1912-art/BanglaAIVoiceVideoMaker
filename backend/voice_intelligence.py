"""Lightweight automatic speech-style selection for free neural TTS providers.

This module does not claim emotion synthesis where the provider has no style API.
It selects a language-matched neural voice and conservative prosody settings from
text cues, while preserving the original narration text.
"""
import re


_BN_VOICES = {
    "male": ["bn-BD-PradeepNeural", "bn-IN-BashkarNeural"],
    "female": ["bn-BD-NabanitaNeural", "bn-IN-TanishaaNeural"],
}
_EN_VOICES = {
    "male": ["en-US-GuyNeural"],
    "female": ["en-US-JennyNeural"],
}

_BN_FEMALE_CUES = ("ভালোবাসা", "মা", "মমতা", "অনুভূতি", "কোমল", "গল্প", "কবিতা")
_BN_MALE_CUES = ("সংবাদ", "প্রতিবেদন", "ঘোষণা", "দায়িত্ব", "নেতৃত্ব", "সতর্কতা")
_EN_FEMALE_CUES = ("love", "gentle", "story", "poem", "care", "feeling")
_EN_MALE_CUES = ("news", "report", "announcement", "warning", "leadership", "documentary")


def analyze_speech_style(text: str, language: str) -> dict:
    """Return deterministic voice/prosody hints; never rewrite user text."""
    source = str(text or "").strip()
    normalized = source.lower()
    lang = "bn" if language == "bn" else "en"

    if lang == "bn":
        female_score = sum(cue in source for cue in _BN_FEMALE_CUES)
        male_score = sum(cue in source for cue in _BN_MALE_CUES)
    else:
        female_score = sum(cue in normalized for cue in _EN_FEMALE_CUES)
        male_score = sum(cue in normalized for cue in _EN_MALE_CUES)

    if female_score > male_score:
        gender = "female"
    elif male_score > female_score:
        gender = "male"
    else:
        # A neutral tie-breaker avoids making every text sound the same.
        gender = "female" if len(source) % 2 else "male"

    if re.search(r"[!?！？]{2,}", source) or any(
        cue in normalized for cue in ("অসাধারণ", "দারুণ", "অভিনন্দন", "amazing", "wonderful", "congratulations")
    ):
        style = "energetic"
        rate, pitch = "+4%", "+2Hz"
    elif any(cue in normalized for cue in ("দুঃখ", "কষ্ট", "শোক", "বেদনা", "sad", "grief", "sorry")):
        style = "gentle"
        rate, pitch = "-7%", "-2Hz"
    elif any(cue in normalized for cue in ("জরুরি", "সতর্ক", "সাবধান", "warning", "urgent", "alert")):
        style = "serious"
        rate, pitch = "-3%", "-1Hz"
    elif "?" in source or "؟" in source:
        style = "question"
        rate, pitch = "+0%", "+1Hz"
    elif any(cue in normalized for cue in ("অনুপ্রেরণা", "সাফল্য", "স্বপ্ন", "আত্মবিশ্বাস", "inspire", "success", "dream")):
        style = "inspirational"
        rate, pitch = "+1%", "+1Hz"
    else:
        style = "natural"
        rate, pitch = "+0%", "+0Hz"

    voices = (_BN_VOICES if lang == "bn" else _EN_VOICES)[gender]
    return {
        "language": lang,
        "style": style,
        "gender": gender,
        "voice_candidates": list(voices),
        "rate": rate,
        "pitch": pitch,
    }
