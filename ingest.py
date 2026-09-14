"""
ingest.py — builds the knowledge base.

Run this whenever you add or change files in the documents/ folder:

    python ingest.py

What it does, step by step:
  1. Reads every .txt/.md file in documents/.
  2. Splits each file's text into overlapping chunks (so a chunk near
     the end of one "window" still has nearby context).
  3. Sends every chunk to a local embedding model (in one batch call —
     much faster than embedding chunks one at a time).
  4. Wipes and rewrites the chunks table in SQLite with the new data.

This is intentionally a SEPARATE script from asking questions
(rag.py / main.py). Embeddings are only computed here, once, and then
reused for every question afterward — we never re-embed the documents
just because the user asked something.
"""

from pathlib import Path

from foundry_local_sdk import Configuration, FoundryLocalManager

import database

DOCUMENTS_DIR = Path(__file__).parent / "documents"

EMBEDDING_MODEL_ALIAS = "qwen3-embedding-0.6b"

# How chunking works: we split each document into overlapping windows of
# words (not characters), because word boundaries keep chunks readable.
#   CHUNK_SIZE_WORDS   -> how many words go in one chunk
#   OVERLAP_WORDS      -> how many words are repeated between consecutive
#                         chunks, so an idea that spans a chunk boundary
#                         still appears whole in at least one chunk
CHUNK_SIZE_WORDS = 150
OVERLAP_WORDS = 30


def load_documents() -> list[tuple[str, str]]:
    """Read every .txt/.md file in documents/. Returns [(filename, text), ...]."""
    if not DOCUMENTS_DIR.exists():
        DOCUMENTS_DIR.mkdir(parents=True)

    files = sorted(
        [p for p in DOCUMENTS_DIR.iterdir() if p.suffix.lower() in (".txt", ".md")]
    )
    if not files:
        print(f"No .txt or .md files found in {DOCUMENTS_DIR}/")
        print("Add some documents there and run this script again.")
    return [(p.name, p.read_text(encoding="utf-8")) for p in files]


def chunk_text(
    text: str, chunk_size_words: int = CHUNK_SIZE_WORDS, overlap_words: int = OVERLAP_WORDS
) -> list[str]:
    """Split text into overlapping chunks of `chunk_size_words` words.

    Example with chunk_size_words=4, overlap_words=1 on "a b c d e f g":
      chunk 1: "a b c d"
      chunk 2: "d e f g"   (starts 1 word back into the previous chunk)

    We move the window forward by (chunk_size_words - overlap_words) words
    each time, so consecutive chunks always share `overlap_words` words.
    """
    words = text.split()
    if not words:
        return []

    step = max(chunk_size_words - overlap_words, 1)
    chunks = []
    start = 0
    while start < len(words):
        window = words[start : start + chunk_size_words]
        chunks.append(" ".join(window))
        if start + chunk_size_words >= len(words):
            break
        start += step
    return chunks


def main():
    print("Step 1/4: Reading documents...")
    documents = load_documents()
    if not documents:
        return
    print(f"  found {len(documents)} file(s): {[name for name, _ in documents]}")

    print("\nStep 2/4: Splitting documents into chunks...")
    # chunk_records holds (source_filename, chunk_text) for every chunk
    # across every document, before embeddings are attached.
    chunk_records: list[tuple[str, str]] = []
    for name, text in documents:
        doc_chunks = chunk_text(text)
        print(f"  {name}: {len(doc_chunks)} chunk(s)")
        for c in doc_chunks:
            chunk_records.append((name, c))

    if not chunk_records:
        print("No text content found to chunk. Nothing to ingest.")
        return
    print(f"  total chunks: {len(chunk_records)}")

    print(f"\nStep 3/4: Generating embeddings with '{EMBEDDING_MODEL_ALIAS}'...")
    config = Configuration(app_name="local_rag_assistant")
    FoundryLocalManager.initialize(config)
    manager = FoundryLocalManager.instance

    embedding_model = manager.catalog.get_model(EMBEDDING_MODEL_ALIAS)
    embedding_model.download(
        lambda p: print(f"\r  downloading model: {p:5.1f}%", end="", flush=True)
    )
    print()
    embedding_model.load()
    embedding_client = embedding_model.get_embedding_client()

    # One batch call for all chunks is much faster than calling the
    # embedding model once per chunk.
    texts = [chunk_text_ for _, chunk_text_ in chunk_records]
    response = embedding_client.generate_embeddings(texts)
    embeddings = [item.embedding for item in response.data]
    print(f"  generated {len(embeddings)} embedding(s), "
          f"{len(embeddings[0])} dimensions each")

    embedding_model.unload()

    print("\nStep 4/4: Storing chunks + embeddings in SQLite...")
    conn = database.get_connection()
    database.init_db(conn)
    database.clear_chunks(conn)  # rebuild from scratch each ingestion run
    rows = [
        (source, text, emb)
        for (source, text), emb in zip(chunk_records, embeddings)
    ]
    database.insert_chunks_batch(conn, rows)
    total = database.count_chunks(conn)
    conn.close()
    print(f"  stored {total} chunks in {database.DB_PATH}")

    print("\nSUCCESS: Knowledge base built. You can now run retrieval/RAG queries.")


if __name__ == "__main__":
    main()
