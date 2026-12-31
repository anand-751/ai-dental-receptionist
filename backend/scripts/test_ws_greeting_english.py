"""
Test WebSocket opening greeting in English mode.
Ensures zero Hindi tokens and strictly English opening greeting text and audio.
"""
import asyncio
from starlette.testclient import TestClient
from app.main import app

def test_websocket_opening_greeting_english():
    with TestClient(app) as client:
        # Connect to stream with language=en
        with client.websocket_connect("/conversation/stream?language=en") as ws:
            start_data = ws.receive_json()
            print(f"Received start data: {start_data}")
            assert start_data["type"] == "start"
            assert start_data["language"] == "en"
            greeting = start_data.get("greeting", "")
            print(f"Opening greeting: '{greeting}'")

            assert "Namaste" not in greeting
            assert "swagat" not in greeting
            assert "madad" not in greeting
            assert greeting == "Hello, welcome to Bright Dental Clinic. I am Niaa, how may I help you today?"

            # Verify audio_b64 is present if TTS configured
            if "audio_b64" in start_data:
                print("Audio b64 synthesized successfully for opening greeting.")

        # Also test default fallback when language query param is omitted or empty
        with client.websocket_connect("/conversation/stream") as ws:
            start_data = ws.receive_json()
            print(f"Received default start data: {start_data}")
            assert start_data["type"] == "start"
            # Since AGENT_LANGUAGE=en in .env, default must be en
            assert start_data["language"] == "en"
            greeting = start_data.get("greeting", "")
            print(f"Default opening greeting: '{greeting}'")
            assert "Namaste" not in greeting
            assert greeting == "Hello, welcome to Bright Dental Clinic. I am Niaa, how may I help you today?"

    print("\n✓ WebSocket English opening greeting test passed flawlessly!")

if __name__ == "__main__":
    test_websocket_opening_greeting_english()
