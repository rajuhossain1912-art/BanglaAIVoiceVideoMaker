"""Lightweight automatic speech-style selection for free neural TTS providers.

This module selects a language-matched neural voice and conservative prosody
settings from text cues. It never rewrites the user's narration and does not
claim studio emotion controls when a provider does not expose them.
"""
import re

# Bengali narration defaults to Bangladesh-local neural voices. Indian Bengali
# voices can produce a noticeably different accent and should not be silently
# selected for a Bangladesh-focused app.
_BN_VOICES = {
    "male": ["bn-BD-PradeepNeural"],
    "female": ["bn-BD-NabanitaNeural"],
}
_EN_VOICES = {
    "male": ["en-US-GuyNeural"],
    "female": ["en-US-JennyNeural"],
}


def analyze_speech_style(text: str, language: str) -> dict:
    source = str(text or "").strip()
    normalized = source.lower()
    lang = "bn" if language == "bn" else "en"

    if lang == "bn":
        female_score = sum(cue in source for cue in ("ভালোবাসা", "মা", "মমতা", "অনুভূতি", "কোমল", "গল্প", "কবিতা"))
        male_score = sum(cue in source for cue in ("সংবাদ", "প্রতিবেদন", "ঘোষণা", "দায়িত্ব", "নেতৃত্ব", "সতর্কতা"))
        sad_cues = ("দুঃখ", "কষ্ট", "শোক", "বেদনা")
        urgent_cues = ("জরুরি", "সতর্ক", "সাবধান")
        news_cues = ("সংবাদ", "প্রতিবেদন", "ঘোষণা", "নেতৃত্ব")
        energetic_cues = ("অসাধারণ", "দারুণ", "অভিনন্দন")
        inspiring_cues = ("অনুপ্রেরণা", "সাফল্য", "স্বপ্ন", "আত্মবিশ্বাস")
    else:
        female_score = sum(cue in normalized for cue in ("love", "gentle", "story", "poem", "care", "feeling"))
        male_score = sum(cue in normalized for cue in ("news", "report", "announcement", "warning", "leadership", "documentary"))
        sad_cues = ("sad", "grief", "sorry", "pain")
        urgent_cues = ("warning", "urgent", "alert", "caution")
        news_cues = ("news", "report", "announcement", "leadership", "documentary")
        energetic_cues = ("amazing", "wonderful", "congratulations", "fantastic")
        inspiring_cues = ("inspire", "success", "dream", "confidence")

    if any(cue in normalized for cue in sad_cues):
        style, rate, pitch = "gentle", "-7%", "-2Hz"
    elif any(cue in normalized for cue in urgent_cues + news_cues):
        style, rate, pitch = "serious", "-3%", "-1Hz"
    elif re.search(r"[!?！？]{2,}", source) or any(cue in normalized for cue in energetic_cues):
        style, rate, pitch = "energetic", "+4%", "+2Hz"
    elif "?" in source or "؟" in source:
        style, rate, pitch = "question", "+0%", "+1Hz"
    elif any(cue in normalized for cue in inspiring_cues):
        style, rate, pitch = "inspirational", "+1%", "+1Hz"
    else:
        style, rate, pitch = "natural", "+0%", "+0Hz"

    if female_score > male_score:
        gender = "female"
    elif male_score > female_score:
        gender = "male"
    elif style in ("gentle", "question", "inspirational"):
        gender = "female"
    else:
        gender = "male"

    voices = (_BN_VOICES if lang == "bn" else _EN_VOICES)[gender]
    return {
        "language": lang,
        "style": style,
        "gender": gender,
        "voice_candidates": list(voices),
        "rate": rate,
        "pitch": pitch,
    }
