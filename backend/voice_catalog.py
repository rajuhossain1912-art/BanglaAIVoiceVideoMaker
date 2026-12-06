"""Whitelisted, fixed-text audition samples for the accessible voice picker.

Preview is deliberately separate from video synthesis: it never accepts arbitrary
text, never falls back to a different voice, and never creates a downloadable job.
"""
import asyncio
import tempfile
from pathlib import Path


VOICE_CATALOG = {
    "bn-BD-PradeepNeural": {"language": "bn", "gender": "male", "label": "বাংলা পুরুষ — বাংলাদেশ"},
    "bn-IN-BashkarNeural": {"language": "bn", "gender": "male", "label": "বাংলা পুরুষ — ভারত"},
    "bn-BD-NabanitaNeural": {"language": "bn", "gender": "female", "label": "বাংলা নারী — বাংলাদেশ"},
    "bn-IN-TanishaaNeural": {"language": "bn", "gender": "female", "label": "বাংলা নারী — ভারত"},
    "en-US-GuyNeural": {"language": "en", "gender": "male", "label": "English male"},
    "en-US-JennyNeural": {"language": "en", "gender": "female", "label": "English female"},
}

_PREVIEW_TEXT = {
    "bn": "আসসালামু আলাইকুম। এটি একটি কণ্ঠ পরীক্ষার নমুনা।",
    "en": "Hello. This is a short voice preview sample.",
}


async def synthesize_voice_preview_bytes(voice_id: str) -> bytes:
    """Synthesize only the catalog's fixed sample with the exact requested voice."""
    voice = VOICE_CATALOG.get(voice_id)
    if voice is None:
        raise ValueError("Unsupported voice")
    import edge_tts

    with tempfile.TemporaryDirectory(prefix="bangla-voice-preview-") as temp_dir:
        output = Path(temp_dir) / "preview.mp3"
        communicate = edge_tts.Communicate(
            _PREVIEW_TEXT[voice["language"]],
            voice_id,
            rate="+0%",
            pitch="+0Hz",
        )
        await asyncio.wait_for(communicate.save(str(output)), timeout=20.0)
        if not output.is_file():
            raise RuntimeError("Voice preview file was not created")
        audio = output.read_bytes()
        if len(audio) < 100:
            raise RuntimeError("Voice preview was empty")
        return audio
