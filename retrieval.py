"""
retrieval.py — finds the chunks most relevant to a user's question.

This file has two responsibilities:
  1. Math: cosine_similarity() and find_relevant() — pure functions,
     no SDK or database involved, so they're easy to test on their own.
  2. Wiring: embed_query() and retrieve() — connect that math to a real
     embedding model and the chunks stored in SQLite by ingest.py.

Why cosine similarity: it measures the ANGLE between two vectors,
ignoring their length. Two embeddings that point in a similar direction
represent similar meaning, even if one vector happens to be "longer"
than the other. A score of 1.0 means identical direction (very similar
meaning), 0.0 means unrelated, negative means opposite.
"""

import math

from foundry_local_sdk import Configuration, FoundryLocalManager

import database

EMBEDDING_MODEL_ALIAS = "qwen3-embedding-0.6b"

TOP_K = 3  # how many chunks to retrieve per question


def cosine_similarity(a: list[float], b: list[float]) -> float:
    """Return the cosine similarity between two equal-length vectors.

    cosine_similarity = (a . b) / (|a| * |b|)
    where "a . b" is the dot product and "|a|" is the vector's length
    (its Euclidean norm).
    """
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(x * x for x in b))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


def find_relevant(
    query_embedding: list[float], chunks: list[dict], top_k: int = TOP_K
) -> list[tuple[dict, float]]:
    """Rank stored chunks by similarity to the query embedding.

    `chunks` is the list of dicts returned by database.get_all_chunks()
    (each has "id", "source", "chunk_text", "embedding").

    Returns the top_k (chunk, score) pairs, highest similarity first.
    """
    scored = [
        (chunk, cosine_similarity(query_embedding, chunk["embedding"]))
        for chunk in chunks
    ]
    scored.sort(key=lambda pair: pair[1], reverse=True)
    return scored[:top_k]


def embed_query(embedding_client, query: str) -> list[float]:
    """Convert a single user question into an embedding vector.

    Uses the SAME embedding model that ingest.py used for the documents
    — comparing vectors from two different embedding models would be
    meaningless, since each model has its own vector space.
    """
    response = embedding_client.generate_embedding(query)
    return response.data[0].embedding


def retrieve(embedding_client, query: str, top_k: int = TOP_K) -> list[tuple[dict, float]]:
    """End-to-end: embed the query, load stored chunks, return the top matches."""
    query_embedding = embed_query(embedding_client, query)

    conn = database.get_connection()
    chunks = database.get_all_chunks(conn)
    conn.close()

    if not chunks:
        return []

    return find_relevant(query_embedding, chunks, top_k=top_k)


def _print_results(query: str, results: list[tuple[dict, float]]) -> None:
    print(f"\nQuery: {query}")
    if not results:
        print("  No chunks found (did you run ingest.py yet?)")
        return
    print(f"Top {len(results)} matches:\n")
    for rank, (chunk, score) in enumerate(results, start=1):
        preview = chunk["chunk_text"][:100].replace("\n", " ")
        print(f"  #{rank}  score={score:.4f}  source={chunk['source']}")
        print(f"       \"{preview}...\"\n")


def main():
    """Standalone test: type questions, see which chunks + scores come back.

    This does NOT call the chat model at all — it only exercises
    retrieval, so you can confirm the search itself works (this is the
    "debug mode" view: retrieved chunks, similarity scores, sources)
    before wiring it into the full RAG pipeline in rag.py.
    """
    print("Step 1/2: Loading embedding model...")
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
    print("  done.")

    print("\nStep 2/2: Retrieval test — type a question (or 'quit')\n")
    while True:
        query = input("Question: ").strip()
        if not query or query.lower() == "quit":
            break
        results = retrieve(embedding_client, query)
        _print_results(query, results)

    embedding_model.unload()
    print("Done.")


if __name__ == "__main__":
    main()
