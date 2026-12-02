# Voice provider matrix

This document records the free/best-effort voice providers wired into the backend. Public demos are not an SLA: they may sleep, queue, change their API, exhaust free quotas, or stop serving requests.

## Automatic text-to-speech (not voice cloning)

- Primary: Microsoft Edge Neural TTS, with automatic text-cue analysis to select a language-matched male/female neural voice and conservative rate/pitch settings.
- Fallback: Google TTS when Edge is unavailable or returns unusable audio.
- Text cues can select broad delivery hints (natural, gentle, serious, energetic, question, inspirational); this is heuristic prosody selection, not a claim that the provider exposes studio emotion controls.
- Bengali voice candidates prioritize Bangladesh voices; English uses US neural voices.
- If both services are unavailable, the backend returns a clear Bengali error and asks the user to retry. It does not generate robotic local speech.
- Edge TTS uses an unofficial service interface; availability and free access are best-effort, not guaranteed.
- The runtime image does not install eSpeak NG. It is not a health-check requirement or an automatic speech fallback.

## Standalone MP3 export

- `POST /api/tts/mp3` accepts Bangla, English, or mixed-script text and returns an `audio/mpeg` MP3 file.
- The Android app saves the generated file under `Music/Bangla AI` using Android MediaStore; no storage-permission prompt is required on supported modern Android versions.
- This export uses automatic neural TTS and does not upload a personal voice sample.

## Bengali voice cloning

The backend tries these providers in order for Bengali text:

| Order | Provider | Space | Status in app | Notes |
|---|---|---|---|---|
| 1 | Bengali CosyVoice3 | `kawshikbuet17/bengali-cosyvoice3-tts-demo` | Primary | Bengali cross-lingual cloning. This is the default Bengali clone provider. |
| 2 | Vakya / IndicF5-compatible Gradio Space | Operator-configured | Optional fallback (disabled by default) | Set `VOICE_CLONE_BN_VAKYA_SPACES` only to a real Gradio Space whose API matches the adapter. The IndicF5 model repository alone is not a hosted Space and must not be placed here. |
| 3 | Maya 2 Native | `maya-research/maya2-native-studio` | Default fallback | Multilingual Bengali/English cloning through the Studio `/clone_speak` API. Requires a 3–10 second clean reference clip and a transcript of that clip. The hosted ZeroGPU demo may queue, sleep, or exhaust shared free capacity. |
| 4 | Bengali XTTS-v2 | `EMTIAZZ/bangla-xtts-tts` | Optional fallback (disabled by default) | Enable only after confirming the intended use is non-commercial or obtaining broader written rights; the fine-tune is Coqui XTTS-derived. Set `VOICE_CLONE_BN_XTTS_SPACES=EMTIAZZ/bangla-xtts-tts` to opt in. |

XTTS remains disabled by default because of its non-commercial license restrictions. The optional Vakya pool also remains disabled unless an operator explicitly configures a verified compatible Space. Maya is configured as the default Bengali fallback after the primary CosyVoice and optional Vakya pool.

## English voice cloning

| Order | Provider | Space | Status in app | Notes |
|---|---|---|---|---|
| 1 | Chatterbox | `ResembleAI/Chatterbox` | Primary | English voice cloning. |
| 2 | Chatterbox Multilingual | `ResembleAI/Chatterbox-Multilingual-TTS` | Fallback | Multilingual model; English is supported, Bengali is not listed in its supported-language set. |
| 3 | Qwen3-TTS Base | `Qwen/Qwen3-TTS` | Fallback after Chatterbox pool | English voice cloning through the Space's Base model, using the 0.6B variant and a transcript of the reference clip. The demo uses Hugging Face ZeroGPU. |

## Runtime and privacy safeguards

- Bengali text is routed only to Bengali-capable providers; standalone English text is routed only to English-capable providers.
- A shared per-job deadline bounds all provider attempts. Individual calls also receive a timeout.
- Provider failures do not bypass audio/script verification or video publication safety checks.
- Reference audio is sent to a third-party Space only after the user selects own-voice cloning and submits the job. Automated tests must not upload a user's personal audio.
- The backend normalizes a temporary server-side copy. The original recording saved on the phone is not modified.
- Do not add paid endpoints, API keys, or billing requirements as automatic fallbacks.

## Free-tier caveats

Hugging Face ZeroGPU is shared and quota-limited. Free CPU Spaces may sleep when idle. “Free” means no required paid API plan in this configuration; it does not mean guaranteed uptime, unlimited requests, or fixed generation time. Real Bengali, English, and mixed-language cloning quality and latency still require consented, real-device evaluation.

## References

- Bengali CosyVoice3 model card: https://huggingface.co/kawshikbuet17/bengali-cosyvoice3-tts
- Bengali CosyVoice3 demo: https://huggingface.co/spaces/kawshikbuet17/bengali-cosyvoice3-tts-demo
- Maya 2 Native model: https://huggingface.co/maya-research/maya2-native
- Maya 2 Native Studio: https://huggingface.co/spaces/maya-research/maya2-native-studio
- Bengali XTTS Space: https://huggingface.co/spaces/EMTIAZZ/bangla-xtts-tts
- XTTS fine-tune model card: https://huggingface.co/EMTIAZZ/xtts-bangla-finetuned
- Chatterbox model card: https://huggingface.co/ResembleAI/chatterbox
- Qwen3-TTS Space: https://huggingface.co/spaces/Qwen/Qwen3-TTS
- Hugging Face ZeroGPU documentation: https://huggingface.co/docs/hub/main/spaces-zerogpu
- Coqui Public Model License: https://huggingface.co/coqui/XTTS-v2/blob/main/LICENSE.txt
