"""
main.py — command-line interface for the Local RAG Assistant.

This file adds NO new RAG logic. It only:
  1. Loads the models once, via rag.load_models().
  2. Loops, asking the user for questions.
  3. For each question, calls rag.answer_question() and prints the
     answer + sources in a clean, readable format.
  4. Optionally (with --debug) also prints the retrieved chunks and
     their similarity scores, so retrieval can be demonstrated directly.

Run it with:
    python main.py
    python main.py --debug
"""

import argparse

import rag


def print_header():
    print("=" * 50)
    print("  Local RAG Assistant")
    print("=" * 50)
    print("Ask a question about the documents in documents/.")
    print("Type 'quit' or 'exit' to stop.\n")


def print_debug_block(results):
    """Show retrieved chunks, their similarity scores, and source files.

    This is exactly what Phase 6 testing needs to demonstrate that
    retrieval is actually happening, not just that an answer appeared.
    """
    print("\n[debug] Retrieved chunks:")
    if not results:
        print("  (none — no chunks matched)")
        return
    for rank, (chunk, score) in enumerate(results, start=1):
        preview = chunk["chunk_text"][:80].replace("\n", " ")
        print(f"  #{rank}  score={score:.4f}  source={chunk['source']}")
        print(f'       "{preview}..."')


def run_query_loop(chat_client, embedding_client, debug: bool):
    while True:
        question = input("Question: ").strip()

        # Empty input: don't crash, don't call the model, just re-prompt.
        if not question:
            continue
        if question.lower() in ("quit", "exit"):
            break

        answer, sources, results = rag.answer_question(chat_client, embedding_client, question)

        if debug:
            print_debug_block(results)

        print("\nAnswer:")
        print(answer if answer else "(no answer generated)")

        print("\nSources:")
        if sources:
            for s in sources:
                print(f"  - {s}")
        else:
            print("  (none — no matching documents found)")
        print()


def main():
    parser = argparse.ArgumentParser(description="Local RAG Assistant CLI")
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Show retrieved chunks and similarity scores before each answer.",
    )
    args = parser.parse_args()

    print_header()
    embedding_client, chat_client, embedding_model, chat_model = rag.load_models()

    try:
        run_query_loop(chat_client, embedding_client, debug=args.debug)
    finally:
        # Always unload models on the way out, even if something above
        # raised an exception, so the program doesn't leave models
        # sitting loaded in memory.
        embedding_model.unload()
        chat_model.unload()
        print("Goodbye.")


if __name__ == "__main__":
    main()
