# Bright Dental Clinic — AI Dental Receptionist (Voice AI Agent)

A real-time, bilingual (**English & Hindi/Hinglish**) AI voice receptionist prototype for **Bright Dental Clinic**. Built for low-latency spoken conversations, it answers patient questions using a two-tier knowledge layer (in-memory FAQ cache + ChromaDB RAG), recommends the right specialist doctor, checks live availability on Google Calendar, and collects appointment booking deposits via Stripe.

---

## Key Features

- **Real-Time Voice Pipeline:** Streaming speech-to-text (Sarvam `saaras:v3-realtime` or browser Web Speech API) and natural text-to-speech (**Sarvam Bulbul v3**, **Rumik AI Silk**, or browser fallback) over WebSockets.
- **Bilingual Support (`hi` / `en`):** Seamless English and Hindi/Hinglish conversations with automatic TTS/STT language and pace switching via `AGENT_LANGUAGE`.
- **Two-Tier Knowledge System (RAG + RAM Cache):**
  - **Tier 1 (`ClinicKnowledgeStore`):** Sub-5ms in-memory matching for common static FAQs (timings, location, consultation fee, preparation, emergencies) with 10-minute idle TTL eviction.
  - **Tier 2 (`VectorStore` + `rag_answer`):** Persistent ChromaDB vector store (`clinic_kb`, cosine distance) powered by local `fastembed` (`BAAI/bge-small-en-v1.5`) embeddings over Markdown knowledge files, combined with specialist doctor matching.
- **Agentic Workflow (LangGraph):** Router/responder architecture with guardrails, turn classification, thinking/slot-checking gap fillers, and barge-in handling.
- **Multi-LLM Support:** Configurable primary provider (`PRIMARY_LLM_PROVIDER`) supporting **Gemini** (`gemini-2.5-flash`) and **Groq** (`qwen/qwen3.8-27b` / Llama models).
- **Live Booking & Payments:**
  - **Google Calendar** integration for real-time slot availability and event creation.
  - **Stripe** integration for booking fee collection (`₹500` default) and webhook confirmation.
  - **SQLite** booking store (`bookings.db`) and concurrent call queue management.
  - Built-in **mock mode** (`DEV_MOCK_EXTERNALS=true`) so the app runs locally even without Calendar or Stripe credentials.
- **Observability & Evaluation:** Dedicated local **Langfuse** Docker stack for tracing, latency monitoring (~500–800 ms target conversational loop), evaluations, and cost tracking.
- **Web Frontend:** Clean React + TypeScript + Vite + Tailwind CSS call interface with live transcript, audio playback, and status feedback.

---

## Architecture

```mermaid
flowchart LR
    U[Patient / Browser Mic] <-->|WebSocket Audio & Events| API[FastAPI Backend]
    API --> STT[STT: Sarvam Realtime / Browser]
    STT --> GUARD[Guardrails & Turn Classifier]
    GUARD --> RAM{RAM FAQ Cache Hit?}
    RAM -->|Yes, <5ms| TTS[TTS: Sarvam Bulbul v3 / Rumik / Browser]
    RAM -->|No| AGENT[LangGraph Agent]
    AGENT --> RAG[ChromaDB Vector Search + Doctor Match]
    AGENT --> CAL[Google Calendar Tool]
    AGENT --> PAY[Stripe Payment Tool]
    RAG --> LLM[Gemini / Groq LLM]
    CAL --> LLM
    PAY --> LLM
    LLM --> TTS
    TTS --> U
    AGENT -.-> LF[Langfuse Observability Stack]
```

---

## Tech Stack

| Layer | Technologies |
| :--- | :--- |
| **Backend** | Python 3.11+, FastAPI, Uvicorn, Pydantic v2, httpx, SQLite |
| **Agent & LLM** | LangGraph, LangChain Core, Gemini (`gemini-2.5-flash`), Groq |
| **RAG & Embeddings** | ChromaDB (persistent, cosine space), `fastembed` (`BAAI/bge-small-en-v1.5`) |
| **Voice (STT / TTS)** | Sarvam AI (`saaras:v3-realtime` STT, `bulbul:v3` TTS), Rumik AI Silk TTS, Browser fallback |
| **Integrations** | Google Calendar API, Stripe Checkout & Webhooks |
| **Frontend** | React 18, TypeScript, Vite 6, Tailwind CSS 4, Lucide Icons |
| **Observability** | Langfuse v2 (self-hosted via Docker Compose) |

---

## Project Structure

```text
.
├── backend/
│   ├── app/
│   │   ├── agent/          # LangGraph graph, nodes, prompts, guardrails, harness, runner, state
│   │   ├── api/            # WebSocket stream, audio/TTS endpoints, profile, Stripe webhooks
│   │   ├── knowledge/      # Markdown knowledge base (clinic_faqs.md)
│   │   ├── services/       # VectorStore, embeddings, ingest, clinic_knowledge, STT/TTS, Calendar, Stripe, LLM, observability
│   │   ├── tools/          # rag_answer, calendar_tool, payment_tool, booking_admin, registry
│   │   ├── config.py       # Pydantic settings loader
│   │   └── main.py         # FastAPI app entrypoint & service warmup
│   ├── scripts/            # Standalone test, ingestion, and evaluation scripts
│   ├── Dockerfile
│   ├── requirements.txt
│   └── .env.example        # Safe environment variable template
├── frontend/
│   ├── src/
│   │   ├── components/     # CallScreen and UI components
│   │   ├── services/       # TTS and client audio helpers
│   │   └── App.tsx
│   ├── package.json
│   └── vite.config.ts
├── docker-compose.yml            # Backend service
├── docker-compose.langfuse.yml   # Dedicated local Langfuse observability stack
├── README_OBSERVABILITY.md       # Detailed Langfuse setup guide
├── run_mobile_ngrok.sh           # Helper for mobile testing via ngrok
└── .gitignore                    # Excludes .env, credentials, tokens, DBs, venv, node_modules
```

---

## Quick Start

### 1. Clone the repository

```bash
git clone https://github.com/anand-751/ai-dental-receptionist.git
cd ai-dental-receptionist
```

### 2. Backend Setup

```bash
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r backend/requirements.txt

cp backend/.env.example backend/.env
# Fill in your API keys inside backend/.env
```

Build (or rebuild) the local ChromaDB knowledge index:

```bash
cd backend
../.venv/bin/python scripts/ingest_kb.py
```

Run the FastAPI server:

```bash
cd backend
../.venv/bin/python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### 3. Frontend Setup

In a second terminal:

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173` in your browser.

### 4. Langfuse Observability (Optional, Docker)

Start the dedicated local Langfuse containers for traces, metrics, evaluations, and cost tracking:

```bash
docker compose -f docker-compose.langfuse.yml up -d
```

Or run the backend together with Langfuse:

```bash
docker compose -f docker-compose.yml -f docker-compose.langfuse.yml up -d
```

Langfuse UI is available at `http://localhost:3000`. See [README_OBSERVABILITY.md](README_OBSERVABILITY.md) for details.

---

## Environment Variables

Copy `backend/.env.example` to `backend/.env`. Real `.env` files, OAuth tokens (`token.json`), and Google credentials (`credentials.json`, `service-account*.json`) are all excluded via `.gitignore`.

| Variable | Default | Description |
| :--- | :--- | :--- |
| `CLINIC_NAME` | `Bright Dental Clinic` | Clinic display name used in prompts and greetings |
| `PRIMARY_LLM_PROVIDER` | `gemini` | Active LLM provider (`gemini` or `groq`) |
| `GEMINI_API_KEY` / `GEMINI_MODEL` | `gemini-2.5-flash` | Gemini credentials and model |
| `GROQ_API_KEY` / `GROQ_ROUTER_MODEL` / `GROQ_RESPONDER_MODEL` | — | Groq credentials and router/responder models |
| `TTS_PROVIDER` | `sarvam` | Active TTS engine (`sarvam`, `rumik`, or `browser`) |
| `STT_PROVIDER` | `sarvam` | Active STT engine (`sarvam` or `browser`) |
| `AGENT_LANGUAGE` | `hi` | `hi` (Hindi/Hinglish) or `en` (Pure English) |
| `SARVAM_API_KEY` | — | Required for Sarvam STT & Bulbul v3 TTS |
| `SARVAM_TTS_MODEL` / `SARVAM_TTS_SPEAKER` | `bulbul:v3` / `simran` | Sarvam voice configuration |
| `RUMIK_API_KEY` / `RUMIK_TTS_MODEL` / `RUMIK_TTS_SPEAKER` | `mulberry` / `aisha` | Optional alternate TTS provider |
| `EMBEDDING_MODEL` | `BAAI/bge-small-en-v1.5` | `fastembed` embedding model |
| `CHROMA_DIR` / `CHROMA_COLLECTION` | `./data/chroma` / `clinic_kb` | ChromaDB persistence path and collection |
| `KB_DIR` / `RAG_TOP_K` | `./app/knowledge` / `4` | Knowledge base path and retrieval count |
| `GOOGLE_CALENDAR_ID` | `primary` | Google Calendar target ID |
| `GOOGLE_TOKEN_FILE` / `GOOGLE_SERVICE_ACCOUNT_FILE` | `token.json` | Google Calendar auth file (gitignored) |
| `STRIPE_SECRET_KEY` / `STRIPE_WEBHOOK_SECRET` | — | Stripe payment keys |
| `BOOKING_FEE_RUPEES` | `500` | Booking deposit amount |
| `PAYMENT_REQUIRED_FOR_BOOKING` | `true` | Toggle payment step before confirming booking |
| `DEV_MOCK_EXTERNALS` | `true` | Mock Calendar & Stripe when keys are missing |
| `LANGFUSE_ENABLED` / `LANGFUSE_HOST` | `true` / `http://localhost:3000` | Langfuse tracing toggle and URL |
| `LANGFUSE_PUBLIC_KEY` / `LANGFUSE_SECRET_KEY` | local dev defaults | Langfuse project keys |

---

## Testing & RAG Evaluation Scripts

Run scripts from `backend/` using the repo virtual environment (`../.venv/bin/python`):

```bash
# Inspect RAG retrieval in isolation (read-only: prints chunk IDs, cosine distances, RAM cache hit)
../.venv/bin/python scripts/test_rag_retrieval.py
../.venv/bin/python scripts/test_rag_retrieval.py "What is the cancellation and refund policy for bookings?"
../.venv/bin/python scripts/test_rag_retrieval.py --chunks   # Audit all stored chunks

# Test in-memory clinic FAQ cache, exclusions, and TTL eviction
../.venv/bin/python scripts/test_ram_clinic_knowledge.py

# Rebuild ChromaDB index from app/knowledge/*.md
../.venv/bin/python scripts/ingest_kb.py

# Test voice, booking, calendar, payment, and observability integrations
../.venv/bin/python scripts/test_sarvam_tts.py
../.venv/bin/python scripts/test_google_calendar.py
../.venv/bin/python scripts/test_payment_flow.py
../.venv/bin/python scripts/test_observability.py
```

---

## RAG System Notes & Known Prototype Limitations

This prototype uses a compact sample knowledge base (`backend/app/knowledge/clinic_faqs.md`, 9 chunks) to test retrieval behavior under live voice constraints. Isolated retrieval evaluation surfaced a few clear areas for improvement:

1. **English-only embeddings on Hinglish queries:** `BAAI/bge-small-en-v1.5` performs well on English queries (e.g., booking/cancellation policy hits rank #1 with cosine distance `0.2628`), but struggles with romanised Hinglish (e.g., *"daant saaf karwane ka kitna charge hai?"* misses the pricing chunk in top-4). Next step: benchmark a multilingual embedder (e.g., `intfloat/multilingual-e5-small`) or query translation inside the turn-classifier step.
2. **Pre-RAG keyword misrouting:** Broad keyword rules in `ClinicKnowledgeStore` can occasionally intercept multi-intent Hinglish queries (e.g., matching `"charge"` as `consultation_fee` instead of `pricing_cleaning`).
3. **Chunk overlap across headings:** `chunk_markdown(max_chars=320, overlap_chars=48)` applies raw trailing-character overlap across Markdown sections, producing truncated prefix fragments on chunks. Switching to heading-scoped chunks eliminates this noise.
4. **No similarity threshold:** `VectorStore.query()` always returns `RAG_TOP_K = 4` chunks even for out-of-scope questions. Adding a cosine-distance cutoff prevents unrelated context from reaching the responder LLM.

---

## Security & Secrets Hygiene

- All `.env` files, `token.json`, `credentials.json`, `service-account*.json`, local SQLite databases (`data/`), ChromaDB persistence files, `.venv/`, and `node_modules/` are ignored via `.gitignore`.
- Never commit API keys or OAuth tokens. Use `backend/.env.example` as the template for local setup.
