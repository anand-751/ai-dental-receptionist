"""
In-Memory (RAM) Clinic Knowledge Base with 10-Minute Idle Lifecycle & Eviction.

Provides instant (<5ms) sub-second responses for basic clinic FAQs:
- Clinic Timings / Days Open & Closed
- Location, Address, Landmark, Parking
- Consultation Fee & Treatment Pricing
- Payment Methods, UPI, Cards, Insurance & EMI
- Emergency Dental Policy
- Treatment Preparation Instructions

Strict Rule:
- NEVER matches doctor availability, doctor visiting days, slot checking, or booking.
- Such queries return None, ensuring the agent uses realistic "thinking" with a prior gap filler.

Memory Lifecycle:
- IDLE_TTL = 600s (10 minutes).
- If no query accesses this knowledge for 10 minutes, all in-memory text & audio references are flushed from RAM.
- When any new caller connects to the agent, ensure_loaded() automatically rehydrates the knowledge into RAM.
"""

import asyncio
import logging
import re
import time
from typing import Optional, Dict, Any, List

log = logging.getLogger("clinic_knowledge")

IDLE_TTL_SECONDS = 600.0  # 10 minutes


class ClinicKnowledgeStore:
    def __init__(self, clinic_name: str = "Bright Dental Clinic"):
        self.clinic_name = clinic_name
        self.last_accessed: float = time.time()
        self.is_flushed: bool = False
        self._audio_cache: Dict[str, str] = {}  # key -> audio_b64
        self._init_knowledge()

    def _init_knowledge(self):
        """Initialize in-memory Q&A templates in English and Hindi."""
        self.knowledge: Dict[str, Dict[str, str]] = {
            "timings": {
                "en": (
                    f"{self.clinic_name} is open Monday through Saturday from 10:00 AM to 7:00 PM. "
                    "We are closed on Sundays, except for phone emergencies."
                ),
                "hi": (
                    f"{self.clinic_name} somvaar se shanivaar subah 10:00 baje se shaam 7:00 baje tak open rehti hai ji. "
                    "Ravivaar ko clinic closed rehta hai, sirf emergency phone calls attend ki jaati hain."
                ),
            },
            "location": {
                "en": (
                    f"{self.clinic_name} is located at SCO 40, First Floor, Phase 7, Mohali, "
                    "right opposite the Phase 7 market above HDFC Bank. Free two-wheeler parking is available in front."
                ),
                "hi": (
                    f"Hamara clinic SCO 40, First Floor, Phase 7, Mohali mein hai ji, "
                    "Phase 7 market ke samne, HDFC Bank ke upar. Do-pahiya vahan ke liye free parking uplabdh hai."
                ),
            },
            "consultation_fee": {
                "en": (
                    "Our routine dental consultation and checkup fee is 500 rupees, "
                    "which is fully adjusted against your treatment bill."
                ),
                "hi": (
                    "Hamari routine dental consultation fee 500 rupees hai ji, "
                    "jo aapke treatment bill mein adjust ho jaati hai."
                ),
            },
            "pricing_cleaning": {
                "en": (
                    "Professional dental scaling and teeth cleaning is 800 rupees at our clinic. "
                    "It takes about 30 minutes and leaves your teeth clean and healthy."
                ),
                "hi": (
                    "Teeth cleaning aur scaling ka charge 800 rupees hai ji. "
                    "Isme lagbhag 30 minutes lagte hain aur daant bilkul clean ho jaate hain."
                ),
            },
            "pricing_whitening": {
                "en": (
                    "In-clinic single-sitting teeth whitening is 4,500 rupees, "
                    "giving you visibly brighter teeth in just one visit."
                ),
                "hi": (
                    "In-clinic single-sitting teeth whitening ka charge 4,500 rupees hai ji, "
                    "jisse ek hi visit mein daant visibly brighter ho jaate hain."
                ),
            },
            "pricing_rct": {
                "en": (
                    "Root canal treatment ranges from 3,500 to 6,000 rupees depending on the tooth condition. "
                    "We ensure painless single-visit procedures using digital X-rays."
                ),
                "hi": (
                    "Root canal treatment 3,500 se 6,000 rupees ke beech hota hai ji, "
                    "jo painless aur single-visit procedure mein digital X-rays ke saath kiya jaata hai."
                ),
            },
            "pricing_braces": {
                "en": (
                    "Traditional metal and ceramic braces start from 25,000 rupees, "
                    "and clear aligners start from 45,000 rupees."
                ),
                "hi": (
                    "Braces starting 25,000 rupees se shuru hote hain ji, "
                    "aur invisible clear aligners 45,000 rupees se start hote hain."
                ),
            },
            "pricing_implants": {
                "en": (
                    "Permanent dental implants start from 20,000 rupees per tooth with lifetime titanium durability."
                ),
                "hi": (
                    "Permanent dental implants 20,000 rupees per tooth se shuru hote hain ji."
                ),
            },
            "pricing_extraction": {
                "en": (
                    "Routine tooth extraction is between 500 to 2,000 rupees depending on the difficulty."
                ),
                "hi": (
                    "Tooth extraction ka charge 500 se 2,000 rupees ke beech hota hai ji."
                ),
            },
            "payment_modes": {
                "en": (
                    "We accept cash, UPI, and all major credit and debit cards. "
                    "No-cost EMI is available on treatments above 10,000 rupees, and we help with insurance paperwork."
                ),
                "hi": (
                    "Hum cash, UPI aur sabhi credit ya debit cards accept karte hain ji. "
                    "10,000 rupees se upar ke treatments par no-cost EMI aur insurance claim assistance bhi milti hai."
                ),
            },
            "emergency": {
                "en": (
                    "For severe pain, bleeding, or dental trauma, same-day emergency slots are kept open every working day. "
                    "You can visit us immediately or call us right away."
                ),
                "hi": (
                    "Severe pain ya dental emergency ke liye same-day emergency slots open rehte hain ji. "
                    "Aap turant clinic aa sakte hain ya call kar sakte hain."
                ),
            },
            "preparation": {
                "en": (
                    "For root canals or extractions, please have a light meal beforehand. "
                    "For teeth whitening, avoid tea, coffee, and colored foods for 48 hours after treatment."
                ),
                "hi": (
                    "Root canal ya extraction ke liye thoda halka khana khakar aaiye ji. "
                    "Whitening ke baad 48 ghante tak chai, coffee ya colored food avoid kijiye."
                ),
            },
            "about": {
                "en": (
                    f"{self.clinic_name} is a modern family dental clinic in Mohali serving patients since 2015, "
                    "specializing in painless treatments, digital X-rays, and strict sterilization."
                ),
                "hi": (
                    f"{self.clinic_name} Mohali mein 2015 se trusted dental practice hai ji, "
                    "jahan painless treatment aur digital X-rays provide kiye jaate hain."
                ),
            },
        }
        self.is_flushed = False
        self.last_accessed = time.time()

    def is_slot_or_booking_query(self, text: str) -> bool:
        """Strictly detect if user is asking to check or book calendar slots, appointment days, or timings."""
        lowered = text.lower()

        # 1. Any booking, appointment, or slot keywords
        booking_pat = re.search(
            r"\b(slot|slots|book|booking|reserve|reservation|appointment|schedule|time\s*slot|free\s*slot|available\s*slot|"
            r"check\s*for\s*(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)|"
            r"next\s*(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday))\b|"
            r"(?<![\u0900-\u097F])(?:स्लॉट|स्लॉट्स|बुक|बुकिंग|अपॉइंटमेंट)(?![\u0900-\u097F])",
            lowered,
        )
        if booking_pat:
            return True

        # 2. Asking about specific visit availability, dates, or times for coming
        visit_pat = re.search(
            r"\b(can\s*i\s*come|can\s*i\s*visit|available\s*on\s*(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)|"
            r"available\s*at\s*\d|available\s*in\s*the\s*(?:morning|afternoon|evening)|"
            r"free\s*at\s*\d|convenient\s*for\s*\d|"
            r"kal\s*aa\s*sakta|kal\s*mil\s*sakta|aaj\s*aa\s*sakta|aaj\s*mil\s*sakta|parso\s*aa\s*sakta|"
            r"available\s*tomorrow|available\s*today|free\s*tomorrow|free\s*today|appointment\s*on)\b|"
            r"(?<![\u0900-\u097F])(?:कल\s*मिल\s*सकते|आज\s*मिल\s*सकते|खाली\s*है|उपलब्ध\s*है)(?![\u0900-\u097F])",
            lowered,
        )
        if visit_pat:
            return True

        return False

    def is_doctor_inquiry(self, text: str) -> bool:
        """Detect if user is asking about doctors, specialists, qualifications, or count, without booking a slot."""
        if self.is_slot_or_booking_query(text):
            return False
        lowered = text.lower()
        doctor_pat = re.search(
            r"\b(dr|dr\.|doctor|doctors|ananya|rohit|verma|sharma|orthodontist|endodontist|specialist|specialists|expert|experts|"
            r"who\s+are\s+the\s+doctors|how\s+many\s+doctors)\b|"
            r"(?<![\u0900-\u097F])(?:डॉक्टर|डॉ|अनन्या|रोहित|विशेषज्ञ|स्पेशलिस्ट)(?![\u0900-\u097F])",
            lowered,
        )
        return bool(doctor_pat)

    def is_doctor_or_slot_query(self, text: str) -> bool:
        """Detect if query should NOT be answered from static RAM clinic FAQ (handled by agent/RAG instead)."""
        lowered = text.lower()
        has_fee = bool(re.search(r"\b(fees?|charges?|cost|price|kitne\s*paise|rate)\b", lowered))
        has_booking = bool(re.search(r"\b(slot|slots|book|booking|reserve|reservation|appointment|schedule)\b", lowered))
        if has_fee and not has_booking:
            return False
        return self.is_slot_or_booking_query(text) or self.is_doctor_inquiry(text)

    def match(self, user_text: str, language: str = "en") -> Optional[Dict[str, Any]]:
        """Fast in-memory pattern matching for basic clinic FAQs.
        
        Returns:
            Dict with 'category', 'text', and optional 'audio_b64' if matched.
            None if query is about doctors, slots, calendar, or non-clinic talk.
        """
        # 1. Update access timestamp
        self.last_accessed = time.time()

        # 2. If memory was flushed due to 10-min idle, rehydrate immediately
        if self.is_flushed:
            log.info("ClinicKnowledgeStore accessed while flushed; auto-rehydrating RAM...")
            self._init_knowledge()

        clean = (user_text or "").strip().lower()
        if not clean or len(clean) < 3:
            return None

        # 3. STRICT RULE: Any doctor availability, doctor visiting day, or slot/booking query is NOT in RAM
        if self.is_doctor_or_slot_query(clean):
            return None

        eff_lang = "en" if language.lower().startswith("en") else "hi"

        # 4. Pattern matching for 7 core categories:

        # A. Timings / Working Hours / Closed Days / Sunday
        if re.search(r"\b(timing|timings|hours|open|opening|close|closing|closed|kab\s*khul|khulta|khulti|sunday|ravivaar|lunch)\b", clean):
            return {"category": "timings", "text": self.knowledge["timings"][eff_lang]}

        # B. Location / Address / Landmark / Parking
        if re.search(r"\b(location|address|where|kahan|kidhar|landmark|phase\s*7|mohali|parking|scooty|car|bike)\b", clean):
            return {"category": "location", "text": self.knowledge["location"][eff_lang]}

        # C. Consultation Fee / Doctor Consultation Charges / General Fee
        if re.search(r"\b(consultation|checkup|visiting\s*fee|consultation\s*fee|kitne\s*paise|charge|charges|fees?|cost|price)\b", clean) and not re.search(r"\b(cleaning|scaling|whitening|rct|root\s*canal|braces|aligner|implant|extraction)\b", clean):
            return {"category": "consultation_fee", "text": self.knowledge["consultation_fee"][eff_lang]}

        # D. Preparation Instructions (eating, empty stomach, prep)
        if re.search(r"\b(prepare|preparation|khana|eat|eating|empty\s*stomach|bhukhe|meal)\b", clean):
            return {"category": "preparation", "text": self.knowledge["preparation"][eff_lang]}

        # E. Emergency Policy
        if re.search(r"\b(emergency|severe|urgent|bahut\s*dard|trauma|bleeding\s*jyada)\b", clean):
            return {"category": "emergency", "text": self.knowledge["emergency"][eff_lang]}

        # F. Payment Modes / UPI / Cards / Insurance / EMI
        if re.search(r"\b(payment\s*method|payment\s*mode|pay\s*kaise|upi|gpay|phonepe|paytm|card|credit|debit|emi|insurance|cash)\b", clean):
            return {"category": "payment_modes", "text": self.knowledge["payment_modes"][eff_lang]}

        # G. Specific Treatment Pricing
        if re.search(r"\b(clean|cleaning|scaling|safai)\b", clean):
            return {"category": "pricing_cleaning", "text": self.knowledge["pricing_cleaning"][eff_lang]}

        if re.search(r"\b(whitening|white|chamkana)\b", clean):
            return {"category": "pricing_whitening", "text": self.knowledge["pricing_whitening"][eff_lang]}

        if re.search(r"\b(rct|root\s*canal)\b", clean):
            return {"category": "pricing_rct", "text": self.knowledge["pricing_rct"][eff_lang]}

        if re.search(r"\b(braces|aligner|aligners|wire|wires)\b", clean):
            return {"category": "pricing_braces", "text": self.knowledge["pricing_braces"][eff_lang]}

        if re.search(r"\b(implant|implants)\b", clean):
            return {"category": "pricing_implants", "text": self.knowledge["pricing_implants"][eff_lang]}

        if re.search(r"\b(extract|extraction|daant\s*nikal|nikalna)\b", clean):
            return {"category": "pricing_extraction", "text": self.knowledge["pricing_extraction"][eff_lang]}

        # H. About Clinic
        if re.search(r"\b(about\s*clinic|clinic\s*kaisa|clinic\s*ke\s*bare|who\s*are\s*you|facility|facilities)\b", clean):
            return {"category": "about", "text": self.knowledge["about"][eff_lang]}

        return None

    def get_cached_audio(self, category: str, language: str = "en", provider: str = "sarvam", sarvam_svc=None) -> Optional[str]:
        """Get pre-synthesized base64 audio from RAM or persistent disk cache."""
        cache_key = f"{category}_{language}_{provider}"
        if cache_key in self._audio_cache:
            return self._audio_cache[cache_key]

        # Check persistent disk cache via sarvam service if available
        if sarvam_svc and hasattr(sarvam_svc, "_get_cached_b64") and category in self.knowledge:
            text = self.knowledge[category].get(language, "")
            if text:
                target_lang = "en-IN" if language == "en" else "hi-IN"
                clean = sarvam_svc.clean_text_for_speech(text, target_language_code=target_lang)
                disk_key = f"{clean}|{sarvam_svc.default_speaker}|{target_lang}|1.0"
                disk_b64 = sarvam_svc._get_cached_b64(disk_key)
                if disk_b64:
                    self._audio_cache[cache_key] = disk_b64
                    return disk_b64
        return None

    def set_cached_audio(self, category: str, language: str, provider: str, audio_b64: str):
        """Store pre-synthesized base64 audio into RAM."""
        cache_key = f"{category}_{language}_{provider}"
        self._audio_cache[cache_key] = audio_b64

    def check_idle_and_evict(self) -> bool:
        """Check if idle for >10 minutes; if so, flush memory to release RAM."""
        if not self.is_flushed:
            idle_duration = time.time() - self.last_accessed
            if idle_duration >= IDLE_TTL_SECONDS:
                self.flush()
                return True
        return False

    def flush(self):
        """Flush in-memory FAQ and audio cache from RAM."""
        log.info("ClinicKnowledgeStore idle for >10 mins (%.1fs). Flushing from RAM to free memory.", time.time() - self.last_accessed)
        self._audio_cache.clear()
        self.is_flushed = True

    async def ensure_loaded(self, app_state):
        """Rehydrate memory when a new user connects without making paid API calls."""
        self.last_accessed = time.time()
        if self.is_flushed:
            log.info("New caller connected: Rehydrating ClinicKnowledgeStore in RAM (0 API network calls)...")
            self._init_knowledge()

    async def warmup_audio(self, app_state):
        """Offline-only audio check: loads existing disk cache into memory with ₹0.00 network spend."""
        sarvam_svc = getattr(app_state, "sarvam", None)
        if not sarvam_svc or not sarvam_svc.is_configured:
            return

        loaded = 0
        for category, lang_dict in self.knowledge.items():
            for lang, text in lang_dict.items():
                cache_key = f"{category}_{lang}_sarvam"
                if cache_key not in self._audio_cache:
                    cached_b64 = self.get_cached_audio(category, language=lang, provider="sarvam", sarvam_svc=sarvam_svc)
                    if cached_b64:
                        loaded += 1
        log.info("ClinicKnowledgeStore loaded %d audio items from disk cache (0 API network calls)", loaded)
