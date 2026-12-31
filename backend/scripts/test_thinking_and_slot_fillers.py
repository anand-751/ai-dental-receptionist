import asyncio
import os
import sys
from pathlib import Path

# Add backend to sys.path
backend_dir = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(backend_dir))

from app.config import get_settings
from app.services.clinic_knowledge import ClinicKnowledgeStore
from app.services.sarvam import SarvamTTSService


def test_intent_routing_and_fillers():
    settings = get_settings()
    clinic_kb = ClinicKnowledgeStore()
    sarvam = SarvamTTSService(
        api_key=settings.SARVAM_API_KEY,
        default_speaker=settings.SARVAM_TTS_SPEAKER,
        default_language=settings.SARVAM_TTS_LANGUAGE,
        default_pace=1.0,
    )

    test_cases = [
        # (text, language, expected_is_slot, expected_is_doc, expected_intent, forbidden_fillers)
        (
            "Uh, hi Ananya. Actually, uh, I wanted to know that, uh, how many doctors do you have?",
            "en",
            False,
            True,
            "thinking",
            ["Wait, I'll check the schedule...", "Checking available slots...", "One moment, checking timings..."],
        ),
        (
            "Who are your dental specialists?",
            "en",
            False,
            True,
            "thinking",
            ["Wait, I'll check the schedule...", "Checking available slots..."],
        ),
        (
            "Tell me about Dr. Rohit Verma",
            "en",
            False,
            True,
            "thinking",
            ["Wait, I'll check the schedule...", "Checking available slots..."],
        ),
        (
            "Okay, got it. So, actually I wanted to book appointment for regarding the gum bleeding for my son.",
            "en",
            True,
            False,
            "slots",
            ["Ah... okay, well...", "Um... let me see..."],
        ),
        (
            "Oh yeah, actually check for the Saturday, next Saturday.",
            "en",
            True,
            False,
            "slots",
            ["Ah... okay, well...", "Um... let me see..."],
        ),
        (
            "Okay, so I would be more convenient for 5 p.m.",
            "en",
            True,
            False,
            "slots",
            ["Ah... okay, well...", "Um... let me see..."],
        ),
        (
            "Aapke yahan kitne doctors hain?",
            "hi",
            False,
            True,
            "thinking",
            ["Wait, slots check karti hoon...", "Doctor ka schedule dekh rahi hoon..."],
        ),
        (
            "Kal subah ka appointment book kar do",
            "hi",
            True,
            False,
            "slots",
            ["Haan... achha... dekhiye...", "Hmm... dekhiye..."],
        ),
    ]

    print("=" * 70)
    print("RUNNING INTENT ROUTING & FILLER SELECTION VERIFICATION")
    print("=" * 70)

    all_passed = True

    for text, lang, exp_slot, exp_doc, exp_intent, forbidden in test_cases:
        is_slot = clinic_kb.is_slot_or_booking_query(text)
        is_doc = clinic_kb.is_doctor_inquiry(text)

        # Replicate websocket.py logic
        if is_slot:
            intent = "slots"
        elif is_doc:
            intent = "thinking"
        else:
            intent = "thinking"

        # Determine filler
        filler = sarvam.get_contextual_filler_audio(intent=intent, language=lang)
        filler_text = filler["text"] if filler else "NO_FILLER"
        has_b64 = bool(filler and filler.get("audio_b64"))

        slot_ok = (is_slot == exp_slot)
        doc_ok = (is_doc == exp_doc)
        intent_ok = (intent == exp_intent)
        filler_ok = filler_text not in forbidden and has_b64

        passed = slot_ok and doc_ok and intent_ok and filler_ok
        if not passed:
            all_passed = False

        status = "PASSED" if passed else "FAILED"
        print(f"\n[{status}] Query: '{text[:60]}...' (lang={lang})")
        print(f"  -> is_slot={is_slot} (exp: {exp_slot}), is_doc={is_doc} (exp: {exp_doc})")
        print(f"  -> intent={intent} (exp: {exp_intent})")
        print(f"  -> filler chosen: '{filler_text}' (audio_cached={has_b64})")

        if not passed:
            print(f"  FAILED DETAILS: slot_ok={slot_ok}, doc_ok={doc_ok}, intent_ok={intent_ok}, filler_ok={filler_ok}")

    print("\n" + "=" * 70)
    if all_passed:
        print("ALL TESTS PASSED SUCCESSFULLY! GAP FILLER GATING VERIFIED!")
    else:
        print("SOME TESTS FAILED - PLEASE REVIEW")
    print("=" * 70)
    return all_passed


if __name__ == "__main__":
    success = test_intent_routing_and_fillers()
    sys.exit(0 if success else 1)
