import asyncio
import os
import sys
from pathlib import Path

# Add backend to sys.path
backend_dir = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(backend_dir))

from app.config import get_settings
from app.services.sarvam import SarvamTTSService


async def main():
    settings = get_settings()
    sarvam = SarvamTTSService(
        api_key=settings.SARVAM_API_KEY,
        default_speaker=settings.SARVAM_TTS_SPEAKER,
        default_language=settings.SARVAM_TTS_LANGUAGE,
        default_pace=1.0,
    )

    if not sarvam.is_configured:
        print("Error: Sarvam API key not configured!")
        sys.exit(1)

    phrases_to_cache = [
        # English thinking fillers
        ("Ah... okay, well...", "en-IN"),
        ("Um... let me see...", "en-IN"),
        ("Well, let's see...", "en-IN"),
        ("Hmm... let's see...", "en-IN"),
        # Hindi thinking fillers
        ("Haan... achha... dekhiye...", "hi-IN"),
        ("Hmm... dekhiye...", "hi-IN"),
        ("Achha... ek minute...", "hi-IN"),
        ("Haan... dekhte hain...", "hi-IN"),
    ]

    print(f"Pre-caching {len(phrases_to_cache)} thinking gap fillers at pace 1.0...")

    for phrase, lang in phrases_to_cache:
        clean = sarvam.clean_text_for_speech(phrase, target_language_code=lang)
        cache_key = f"{clean}|{sarvam.default_speaker}|{lang}|1.0"
        existing = sarvam._get_cached_b64(cache_key)
        if existing:
            print(f"  [ALREADY CACHED] '{phrase}' ({lang}) -> key: {cache_key}")
            continue

        print(f"  [SYNTHESIZING] '{phrase}' ({lang}) ...")
        try:
            audio_bytes = await sarvam.synthesize(
                phrase,
                speaker=sarvam.default_speaker,
                target_language_code=lang,
                pace=1.0,
            )
            print(f"  -> Successfully cached {len(audio_bytes)} bytes for '{phrase}'")
        except Exception as e:
            print(f"  -> Failed to synthesize '{phrase}': {e}")

    print("\nPre-caching complete! Checking disk cache...")
    await sarvam.warmup([])
    print("All done!")


if __name__ == "__main__":
    asyncio.run(main())
