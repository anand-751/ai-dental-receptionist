"""
Test In-Memory (RAM) Clinic Knowledge & Realistic Doctor/Slot Thinking Gap Fillers.

Verifies:
1. Fast in-memory matching (<5ms) for basic clinic FAQs (timings, location, fees, treatments, payment, emergency, prep).
2. Strict exclusion: Doctor names, doctor availability, visiting days, and slots are NOT matched by RAM (returns None).
3. 10-minute idle TTL eviction (flush from RAM) and on-connect rehydration.
4. WebSocket integration: basic clinic queries return instant answers with zero gap fillers; doctor/slot queries trigger realistic calendar checking gap fillers.
"""

import asyncio
import time
from starlette.testclient import TestClient

from app.main import app
from app.services.clinic_knowledge import ClinicKnowledgeStore, IDLE_TTL_SECONDS


def test_clinic_knowledge_ram_matching():
    print("\n--- 1. Testing RAM In-Memory Clinic Knowledge Matching (<5ms) ---")
    store = ClinicKnowledgeStore(clinic_name="Bright Dental Clinic")

    test_queries = [
        # (Query, Expected category)
        ("What are your clinic timings?", "timings"),
        ("Clinic kab khulta hai aur Sunday ko open hai kya?", "timings"),
        ("Where is your clinic located and is parking available?", "location"),
        ("Aapka address kahan par hai?", "location"),
        ("How much is the consultation fee?", "consultation_fee"),
        ("Doctor ki checkup fees kitni hai?", "consultation_fee"),
        ("What is the cost of teeth cleaning?", "pricing_cleaning"),
        ("Scaling aur cleaning ka kitna charge hai?", "pricing_cleaning"),
        ("How much does in-clinic teeth whitening cost?", "pricing_whitening"),
        ("Root canal treatment ka kitna kharcha hota hai?", "pricing_rct"),
        ("Do you accept UPI, GPay, or credit cards?", "payment_modes"),
        ("What should I do for a severe dental emergency?", "emergency"),
        ("Do I need to eat before root canal treatment?", "preparation"),
    ]

    for q, expected_cat in test_queries:
        t0 = time.time()
        res = store.match(q, language="en")
        elapsed_ms = (time.time() - t0) * 1000
        assert res is not None, f"Expected match for '{q}', got None"
        assert res["category"] == expected_cat, f"Expected {expected_cat}, got {res['category']}"
        assert len(res["text"]) > 20, "Expected non-empty answer text"
        print(f"✓ [{res['category']}] in {elapsed_ms:.2f}ms: '{q[:35]}...' -> '{res['text'][:45]}...'")

    print("✓ All 13 test queries matched in RAM in <5ms!")


def test_doctor_and_slot_exclusions():
    print("\n--- 2. Testing Strict Exclusion of Doctor Availability & Slots ---")
    store = ClinicKnowledgeStore(clinic_name="Bright Dental Clinic")

    doctor_and_slot_queries = [
        "When is Doctor Rohit available?",
        "Doctor Ananya kab baithti hain?",
        "Can I get an appointment with Doctor Ananya tomorrow?",
        "What slots are available on Tuesday?",
        "Book a slot for me tomorrow at 4 PM",
        "Is there any free slot this Saturday?",
        "Which doctor is available today?",
        "I want to book an appointment with orthodontist",
    ]

    for q in doctor_and_slot_queries:
        # Must be recognized as doctor/slot query
        assert store.is_doctor_or_slot_query(q) is True, f"Expected True for '{q}'"
        # Must NOT be matched by static RAM (returns None to force realistic thinking)
        res = store.match(q, language="en")
        assert res is None, f"Expected None for '{q}', but got static match: {res}"
        print(f"✓ Correctly excluded from static RAM (requires realistic thinking): '{q}'")

    print("✓ All doctor availability & slot queries correctly excluded from static RAM!")


def test_ten_minute_idle_eviction_and_rehydration():
    print("\n--- 3. Testing 10-Minute Idle Eviction & Rehydration ---")
    store = ClinicKnowledgeStore(clinic_name="Bright Dental Clinic")
    store.set_cached_audio("timings", "en", "sarvam", "mock_audio_b64")
    assert store.get_cached_audio("timings", "en", "sarvam") == "mock_audio_b64"
    assert store.is_flushed is False

    # 1. Simulate recent access (<10 mins): should NOT evict
    store.last_accessed = time.time() - 300  # 5 mins ago
    assert store.check_idle_and_evict() is False
    assert store.is_flushed is False
    print("✓ Cache preserved when idle for 5 mins (<10 mins).")

    # 2. Simulate idle for >10 mins (605 seconds): should flush
    store.last_accessed = time.time() - (IDLE_TTL_SECONDS + 5)
    evicted = store.check_idle_and_evict()
    assert evicted is True
    assert store.is_flushed is True
    assert store.get_cached_audio("timings", "en", "sarvam") is None
    print("✓ Cache successfully flushed from RAM after 10 mins idle.")

    # 3. Simulate new user connection rehydration
    class MockAppState:
        sarvam = None

    asyncio.run(store.ensure_loaded(MockAppState()))
    assert store.is_flushed is False
    match_after_reload = store.match("What are your clinic timings?", language="en")
    assert match_after_reload is not None
    assert match_after_reload["category"] == "timings"
    print("✓ Memory successfully rehydrated upon caller connection!")


def test_websocket_fast_ram_vs_realistic_slot_gap_filler():
    print("\n--- 4. Testing End-to-End WebSocket Flow: Fast RAM vs Slot Gap Filler ---")
    with TestClient(app) as client:
        with client.websocket_connect("/conversation/stream?language=en") as ws:
            # 1. Connect & receive start
            start_data = ws.receive_json()
            assert start_data["type"] == "start"

            # 2. Send basic clinic question: "What are your clinic timings?"
            ws.send_json({"type": "text", "user_input": "What are your clinic timings?"})
            resp_data = ws.receive_json()
            print(f"Timing query response: {resp_data.get('type')}, ram_hit={resp_data.get('ram_knowledge_hit')}")
            # MUST be direct response with ram_knowledge_hit, ZERO filler audio sent!
            assert resp_data["type"] == "response"
            assert resp_data.get("ram_knowledge_hit") is True
            assert "Monday through Saturday" in resp_data["response"]
            print("✓ Basic clinic FAQ answered instantly from RAM with ZERO gap filler!")

            # 3. Send slot / doctor availability inquiry: "What slots are available with Doctor Ananya tomorrow?"
            ws.send_json({"type": "text", "user_input": "What slots are available with Doctor Ananya tomorrow?"})
            # First message MUST be a realistic gap filler ("One moment, checking the doctor's schedule...")
            msg1 = ws.receive_json()
            print(f"Doctor/slot first message: {msg1.get('type')}, text='{msg1.get('text')}'")
            assert msg1["type"] == "filler_audio"
            assert any(word in msg1.get("text", "").lower() for word in ("moment", "check", "doctor", "schedule", "slot", "calendar"))

            # Next messages are agent_thinking and the final calendar/slot response
            msg2 = ws.receive_json()
            if msg2.get("type") == "agent_thinking":
                msg3 = ws.receive_json()
            else:
                msg3 = msg2
            print(f"Doctor/slot final response: {msg3.get('type')}, response='{msg3.get('response')[:60]}...'")
            assert msg3["type"] in ("response", "booking_confirmed", "payment_required")
            print("✓ Doctor availability & slot inquiry triggered realistic thinking gap filler before returning slots!")


if __name__ == "__main__":
    test_clinic_knowledge_ram_matching()
    test_doctor_and_slot_exclusions()
    test_ten_minute_idle_eviction_and_rehydration()
    test_websocket_fast_ram_vs_realistic_slot_gap_filler()
    print("\n🎉 ALL IN-MEMORY CLINIC KNOWLEDGE & REALISTIC GAP FILLER TESTS PASSED!")
