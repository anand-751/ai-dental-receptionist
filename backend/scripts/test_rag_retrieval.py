"""
Read-only RAG retrieval inspection script (ChromaDB + fastembed).

Prints clean, screenshot-friendly output showing:
- Collection metadata (model, chunk count, top_k, cosine distance metric)
- Whether each query would be intercepted by ClinicKnowledgeStore (RAM cache)
  or reach Chroma RAG
- Top-K retrieved chunks with exact chunk ID, source, cosine distance, and text

Usage (run from backend/):
    python scripts/test_rag_retrieval.py
    python scripts/test_rag_retrieval.py "your custom question"
    python scripts/test_rag_retrieval.py --top-k 4 "question 1" "question 2"
    python scripts/test_rag_retrieval.py --chunks
"""

import argparse
import sys
import textwrap
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import get_settings
from app.services.clinic_knowledge import ClinicKnowledgeStore
from app.services.vectorstore import VectorStore


DEFAULT_QUERIES = [
    ("STRONG  | English — Booking policy", "What is the cancellation and refund policy for bookings?"),
    ("STRONG  | English — Prep instructions", "How should I prepare before a root canal treatment?"),
    ("WEAK    | Hinglish — Cleaning fee", "daant saaf karwane ka kitna charge hai?"),
    ("WEAK    | Hinglish — RCT prep", "root canal se pehle khaana khaa sakte hain kya?"),
    ("WEAK    | Out-of-scope — No threshold", "Do you accept Ayushman Bharat government card for braces?"),
    ("WEAK    | Missing info — Accessibility", "Is wheelchair access or an elevator available at the clinic?"),
]

WIDTH = 78


def wrap_block(text: str, indent: str = "    ") -> str:
    lines = []
    for raw_line in text.splitlines():
        if not raw_line.strip():
            lines.append("")
            continue
        lines.extend(
            textwrap.wrap(
                raw_line,
                width=WIDTH - len(indent),
                initial_indent=indent,
                subsequent_indent=indent,
            )
        )
    return "\n".join(lines)


def print_header(store: VectorStore, settings, top_k: int) -> None:
    print("=" * WIDTH)
    print("RAG RETRIEVAL CHECK (READ-ONLY)")
    print("=" * WIDTH)
    print(f"Collection : {settings.CHROMA_COLLECTION} ({settings.CHROMA_DIR})")
    print(f"Chunks     : {store.count()}")
    print(f"Embedding  : {settings.EMBEDDING_MODEL}")
    print(f"Top-K      : {top_k}  |  Metric: cosine distance (lower = closer match)")
    print("=" * WIDTH)


def dump_all_chunks(store: VectorStore) -> None:
    data = store._col.get(include=["documents", "metadatas"])
    ids = data.get("ids") or []
    docs = data.get("documents") or []
    metas = data.get("metadatas") or []

    print(f"\nSTORED CHUNKS ({len(ids)} total)\n")
    for cid, doc, meta in sorted(zip(ids, docs, metas), key=lambda x: x[0]):
        src = (meta or {}).get("source", "?")
        print("-" * WIDTH)
        print(f"ID: {cid}  |  source: {src}  |  chars: {len(doc)}")
        print(wrap_block(doc, indent="  "))
    print("-" * WIDTH)


def run_query(store: VectorStore, ram_store: ClinicKnowledgeStore, label: str, query: str, top_k: int) -> None:
    ram_hit = ram_store.match(query, language="en")
    ram_status = (
        f"YES (category={ram_hit['category']})" if ram_hit else "NO (goes to Chroma RAG)"
    )

    emb = store._embedder.embed_one(query)
    res = store._col.query(
        query_embeddings=[emb],
        n_results=min(top_k, store.count()),
        include=["documents", "metadatas", "distances"],
    )

    ids = (res.get("ids") or [[]])[0]
    docs = (res.get("documents") or [[]])[0]
    metas = (res.get("metadatas") or [[]])[0]
    dists = (res.get("distances") or [[]])[0]

    print(f"\n[{label}]")
    print(f"Query          : {query}")
    print(f"RAM Cache Hit? : {ram_status}")
    print("-" * WIDTH)

    if not docs:
        print("  (No chunks retrieved)")
        return

    for rank, (cid, doc, meta, dist) in enumerate(zip(ids, docs, metas, dists), 1):
        src = (meta or {}).get("source", "?")
        sim = 1.0 - float(dist)
        print(
            f"  #{rank}  id={cid:<16} source={src:<16} "
            f"dist={float(dist):.4f}  sim={sim:.4f}"
        )
        print(wrap_block(doc, indent="      "))
        if rank < len(docs):
            print()

    print("=" * WIDTH)


def main() -> None:
    settings = get_settings()
    parser = argparse.ArgumentParser(description="Inspect Chroma RAG retrieval in isolation.")
    parser.add_argument("queries", nargs="*", help="Optional custom queries to test.")
    parser.add_argument("--top-k", type=int, default=settings.RAG_TOP_K, help="Number of chunks to retrieve.")
    parser.add_argument("--chunks", action="store_true", help="Dump all stored chunks and exit.")
    args = parser.parse_args()

    store = VectorStore()
    print_header(store, settings, args.top_k)

    if store.count() == 0:
        print("Collection is empty. Run `python scripts/ingest_kb.py` from backend/ first.")
        return

    if args.chunks:
        dump_all_chunks(store)
        return

    ram_store = ClinicKnowledgeStore(clinic_name=settings.CLINIC_NAME)

    if args.queries:
        pairs = [(f"CUSTOM {i}", q) for i, q in enumerate(args.queries, 1)]
    else:
        pairs = DEFAULT_QUERIES

    for label, query in pairs:
        run_query(store, ram_store, label, query, args.top_k)


if __name__ == "__main__":
    main()
