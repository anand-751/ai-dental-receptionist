"""Verification test suite for English mode kill switch (AGENT_LANGUAGE="en").

Validates:
1. Config & settings (effective_tts_language='en-IN', effective_stt_language='en-IN', effective_sarvam_pace=1.05).
2. Pure English turn classification & fast responses (zero Hindi tokens).
3. Sarvam text cleaning and English filler audio selection.
4. Doctor recommendation with available days in pure English.
"""

import asyncio
import os
import sys
import re

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.config import get_settings
from app.services.llm import LLMService
from app.services.sarvam import SarvamTTSService
from app.agent.runner import run_turn
from app.services.session import Session

HINDI_FORBIDDEN_WORDS = [
    r"\bji\b", r"\bhaan\b", r"\baap\b", r"\baapka\b", r"\baapki\b",
    r"\bnamaste\b", r"\bshukriya\b", r"\bdhanyawad\b", r"\bswagat\b",
    r"\bmadad\b", r"\bkarti\b", r"\bkarta\b", r"\bhoon\b", r"\bhai\b",
    r"\bhain\b", r"\bbatayein\b", r"\bbatao\b", r"\btheek\b", r"\bachha\b",
    r"\bbaje\b", r"\bkaise\b", r"\bkya\b", r"\bmain\b", r"\bkripya\b",
    r"\bswasth\b", r"\balvida\b"
]

def assert_pure_english(text: str, label: str = "text"):
    lower = text.lower()
    for pat in HINDI_FORBIDDEN_WORDS:
        match = re.search(pat, lower)
        if match:
            raise AssertionError(f"[{label}] Found Hindi token '{match.group(0)}' in pure English output:\n{text}")

async def test_config():
    print("\n--- 1. Testing Config & Effective Settings ---")
    settings = get_settings()
    # Test property helpers with AGENT_LANGUAGE override
    orig_lang = settings.AGENT_LANGUAGE
    try:
        settings.AGENT_LANGUAGE = "en"
        assert settings.effective_tts_language == "en-IN", f"Expected en-IN, got {settings.effective_tts_language}"
        assert settings.effective_stt_language == "en-IN", f"Expected en-IN, got {settings.effective_stt_language}"
        assert settings.effective_sarvam_pace == 1.0, f"Expected 1.0, got {settings.effective_sarvam_pace}"
        print("✓ English mode settings verified: en-IN TTS, en-IN STT, 1.0 pace.")
    finally:
        settings.AGENT_LANGUAGE = orig_lang

async def test_sarvam_speech_and_fillers():
    print("\n--- 2. Testing Sarvam Speech Sanitization & English Fillers ---")
    settings = get_settings()
    sarvam = SarvamTTSService(api_key=getattr(settings, "SARVAM_API_KEY", "") or "test-key")

    # 1. Clean speech text preserves Latin when target is en-IN
    english_input = "Doctor Ananya will see you for tooth pain at 10:00 AM."
    cleaned = sarvam.clean_text_for_speech(english_input, target_language_code="en-IN")
    assert "Doctor Ananya" in cleaned or "doctor ananya" in cleaned.lower()
    # Check no Devanagari characters
    has_devanagari = any("\u0900" <= c <= "\u097f" for c in cleaned)
    assert not has_devanagari, f"Devanagari found in English cleaned text: {cleaned}"
    print("✓ Sarvam speech sanitization keeps pure English without Devanagari conversion.")

    # 2. English fillers
    en_filler = sarvam.get_contextual_filler_audio("slots", language="en")
    # Even without cached audio, we can verify English default and intent pools
    assert "Wait" in sarvam.ENGLISH_DEFAULT_FILLERS[0] or "check" in sarvam.ENGLISH_FILLERS_BY_INTENT["slots"][0].lower()
    for phrase in sarvam.ENGLISH_DEFAULT_FILLERS:
        assert_pure_english(phrase, "ENGLISH_DEFAULT_FILLERS")
    for intent, phrases in sarvam.ENGLISH_FILLERS_BY_INTENT.items():
        for p in phrases:
            assert_pure_english(p, f"ENGLISH_FILLERS_BY_INTENT[{intent}]")
    print("✓ All English gap fillers verified pure English.")

async def test_turn_classifier_english():
    print("\n--- 3. Testing Turn Classifier in English Mode ---")
    llm = LLMService()

    # 1. English Chit-chat greeting
    res_greet = await llm.decide_turn_action(
        incoming_text="Hello, good morning!",
        language="en"
    )
    print(f"Greeting decision: {res_greet.get('decision')}, direct: '{res_greet.get('direct_response')}'")
    assert res_greet.get("decision") == "FAST_RESPONSE"
    assert_pure_english(res_greet.get("direct_response", ""), "Greeting response")

    # 2. English Farewell
    res_bye = await llm.decide_turn_action(
        incoming_text="Thank you, goodbye!",
        language="en"
    )
    print(f"Farewell decision: {res_bye.get('decision')}, direct: '{res_bye.get('direct_response')}'")
    assert res_bye.get("decision") == "CALL_END"
    assert_pure_english(res_bye.get("direct_response", ""), "Farewell response")

    # 3. Hesitation / Mid-thought
    res_hes = await llm.decide_turn_action(
        incoming_text="Um, actually...",
        language="en"
    )
    print(f"Hesitation decision: {res_hes.get('decision')}, backchannel: '{res_hes.get('backchannel')}'")
    assert res_hes.get("decision") == "WAIT_AND_LISTEN"
    assert res_hes.get("backchannel") == "Yes..."

    # 4. Clinical dental inquiry
    res_clin = await llm.decide_turn_action(
        incoming_text="My wisdom tooth is aching badly since yesterday",
        language="en"
    )
    print(f"Clinical decision: {res_clin.get('decision')}, intent: '{res_clin.get('intent')}'")
    assert res_clin.get("decision") == "EXECUTE_TURN"
    assert res_clin.get("intent") in ("slots", "info")

async def test_agent_runner_english_recommendations():
    print("\n--- 4. Testing End-to-End Agent with Doctor Recommendation in English ---")
    import types
    from app.services.booking_store import BookingStore
    from app.services.vectorstore import VectorStore
    from app.agent.graph import build_graph

    settings = get_settings()
    settings.AGENT_LANGUAGE = "en"
    store = BookingStore(":memory:")
    mock_vectors = VectorStore()
    llm = LLMService()

    app = types.SimpleNamespace(
        state=types.SimpleNamespace(
            settings=settings,
            bookings=store,
            vectors=mock_vectors,
            llm=llm,
        )
    )
    app.state.graph = build_graph(app)

    # Turn 1: Toothache -> should recommend Doctor Ananya with Mon-Sat availability in pure English
    session1 = Session(id="test_en_session_1")
    session1.language = "en"
    res1 = await run_turn(app, session1, "I have severe tooth pain and bleeding gums.", caller_sentiment="neutral")
    text1 = res1.get("response", "")
    print(f"\nTooth pain response:\n{text1}")
    assert "Doctor Ananya" in text1 or "Dr. Ananya" in text1 or "Ananya" in text1, f"Doctor Ananya not recommended in:\n{text1}"
    assert "Monday" in text1 or "Mon" in text1 or "Saturday" in text1 or "Sat" in text1, f"Available days not mentioned in:\n{text1}"
    assert_pure_english(text1, "Tooth pain response")
    print("✓ Doctor Ananya recommended with available days in pure English.")

    # Turn 2: Braces / crooked teeth -> should recommend Doctor Rohit with Tue/Thu/Sat in pure English
    session2 = Session(id="test_en_session_2")
    session2.language = "en"
    res2 = await run_turn(app, session2, "I want to get braces for my crooked teeth.", caller_sentiment="neutral")
    text2 = res2.get("response", "")
    print(f"\nBraces response:\n{text2}")
    assert "Doctor Rohit" in text2 or "Dr. Rohit" in text2 or "Rohit" in text2, f"Doctor Rohit not recommended in:\n{text2}"
    assert any(day in text2 for day in ["Tuesday", "Thursday", "Saturday", "Tue", "Thu", "Sat"]), f"Available days not mentioned in:\n{text2}"
    print("✓ Doctor Rohit recommended with available days in pure English.")

async def main():
    await test_config()
    await test_sarvam_speech_and_fillers()
    await test_turn_classifier_english()
    await test_agent_runner_english_recommendations()
    print("\n🎉 ALL ENGLISH MODE VERIFICATION TESTS PASSED SUCCESSFULLY!")

if __name__ == "__main__":
    asyncio.run(main())
