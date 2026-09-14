"""
rag.py — the full RAG pipeline: question -> retrieval -> grounded answer.

This file does NOT reimplement retrieval; it imports retrieve() from
retrieval.py and adds one new step on top: taking the retrieved chunks,
turning them into a context block, and asking a local chat model to
answer using ONLY that context.

Pipeline (matches the architecture in the project brief):
    question
      -> query embedding + similarity search   (retrieval.retrieve)
      -> top chunks
      -> context construction                  (build_context, this file)
      -> local LLM                             (Foundry Local chat client)
      -> final answer + sources
"""

import re
import time

from foundry_local_sdk import Configuration, FoundryLocalManager

import retrieval

CHAT_MODEL_ALIAS = "qwen2.5-7b"
EMBEDDING_MODEL_ALIAS = retrieval.EMBEDDING_MODEL_ALIAS  # keep both in one place

# This system prompt is the main guardrail against the model inventing
# answers. It's sent once per request, ahead of the context + question.
SYSTEM_PROMPT = (
    "You are CyberRAG, a defensive cybersecurity assistant. Use only the retrieved "
    "context for factual claims; if the answer is absent, say so. Keep answers short, "
    "clear, and direct (normally 2-5 sentences unless the user asks for detail). "
    "Answer in the requested language. For Turkish, use natural Turkish sentence "
    "structure but keep established cybersecurity terms in English when clearer, such "
    "as process, network connection, DNS query, source IP, destination IP, port, payload, "
    "endpoint, log, SIEM, Sysmon, Event ID, domain, and C2. Never invent awkward Turkish "
    "translations such as 'domeyn', 'domän', or 'dönüştürücü' for these terms. "
    "Do not add meta-commentary about translation, language, or the prompt. Conversation "
    "history is only for resolving explicit references in follow-up questions; it is not "
    "a factual source. Keep a defensive Blue Team/SOC/DFIR perspective and do not turn "
    "definitions into offensive step-by-step instructions."
)


# ---------------------------------------------------------------------------
# Language detection
#
# Relying on the system prompt alone to make the model answer in the
# user's language was not reliable enough in practice (phi-3.5-mini
# would sometimes answer in English to a Turkish question). This
# detects the language deterministically, in application code, and
# tells the model explicitly which language to answer in — the model
# no longer has to infer it.
# ---------------------------------------------------------------------------

# Characters that are effectively unique to Turkish among the two
# languages this app supports. Any one of these appearing anywhere in
# the question is enough to call it Turkish.
TURKISH_CHARS = set("çÇğĞıİöÖşŞüÜ")

# Very common Turkish question/function words. Needed because some
# Turkish questions use no special characters at all — e.g. "SIEM
# nedir?" — so character-checking alone would miss them.
TURKISH_WORDS = {
    "nedir", "nelerdir", "nasıl", "neden", "ne", "hangi", "gösterir",
    "açıkla", "peki", "bunun", "bunların", "farkı", "farkları",
    "midir", "mıdır", "mudur", "müdür", "için", "ile", "veya", "değil",
    "var", "yok", "bu", "şu",
}


def detect_language(question: str) -> str:
    """Return "Turkish" or "English" for a question, using simple rules.

    Two independent signals are checked; either one is enough to
    classify the question as Turkish:
      1. Any Turkish-specific character (ç, ğ, ı, İ, ö, ş, ü) appears
         anywhere in the raw text.
      2. Any whole word in the question matches a small set of common
         Turkish question words (checked case-insensitively, on actual
         words — not a substring match, so "ne" doesn't falsely match
         inside an unrelated English word).

    If neither signal fires, the question is treated as English.
    """
    if any(ch in TURKISH_CHARS for ch in question):
        return "Turkish"

    words = re.findall(r"[a-zA-ZçÇğĞıİöÖşŞüÜ]+", question.lower())
    if any(word in TURKISH_WORDS for word in words):
        return "Turkish"

    return "English"


def build_context(results: list[tuple[dict, float]]) -> str:
    """Turn retrieved (chunk, score) pairs into a labeled context block.

    Each chunk is labeled with its source filename, so the model (and
    later, our own code) can tell which document each piece of text
    came from. Example output:

        [Source: faq.txt]
        <chunk text>

        [Source: notes.md]
        <chunk text>
    """
    if not results:
        return "(no relevant context was found)"
    parts = [f"[Source: {chunk['source']}]\n{chunk['chunk_text']}" for chunk, _ in results]
    return "\n\n".join(parts)


def build_user_message(question: str, context: str, response_language: str) -> str:
    """Combine the context, question, and target response language.

    response_language is computed by detect_language() before this is
    called, and stated explicitly here (e.g. "Response language:
    Turkish") rather than left for the model to infer from the
    question's wording — that inference was not reliable enough on its
    own with this model.
    """
    return (
        f"Response language: {response_language}\n\n"
        f"Context:\n{context}\n\n"
        f"Question: {question}\n\n"
        f"Answer using only the context above, and write your entire "
        f"answer in {response_language}."
    )


def get_sources(results: list[tuple[dict, float]]) -> list[str]:
    """Return the unique source filenames behind the retrieved chunks, in order."""
    seen = []
    for chunk, _ in results:
        if chunk["source"] not in seen:
            seen.append(chunk["source"])
    return seen


# How many prior conversation messages (user + assistant turns
# combined) to send along with a new question, so the model can
# resolve follow-ups like "what about Event ID 22?" without the
# context window growing unbounded across a long conversation.
MAX_HISTORY_MESSAGES = 4
MAX_OUTPUT_CHARS = 1800


def _contextual_retrieval_query(question: str, history: list[dict] | None) -> str:
    """Use prior user turns only for *explicit* follow-ups.

    A short question is not automatically a follow-up: for example, ``SOC nedir?``
    must be retrieved on its own instead of being polluted by the previous Sysmon
    topic. Context is added only when the wording contains a clear reference such
    as ``peki``, ``bunların``, ``bunun``, ``what about`` or ``difference``.
    """
    q = question.strip()
    if not history:
        return q

    q_lower = q.lower()
    turkish_followup = (
        "peki", "bunun", "bunların", "bunlar", "şunun", "şunların",
        "önceki", "aynı", "farkı", "farkları", "ikisi", "ikisinin",
    )
    english_followup = (
        "what about", "how about", "the difference", "what's the difference",
        "what is the difference", "those", "them", "both of", "previous",
    )
    is_followup = any(marker in q_lower for marker in turkish_followup + english_followup)

    if not is_followup:
        return q

    prior_users = [
        m.get("content", "").strip()
        for m in history
        if m.get("role") == "user" and m.get("content", "").strip()
    ]
    if not prior_users:
        return q

    # One recent user turn is usually enough to resolve references and avoids
    # dragging an older, unrelated topic into semantic retrieval.
    return f"{prior_users[-1]} | {q}"


def _has_repetition(text: str) -> bool:
    """Stop obvious generation loops without altering normal repeated technical terms."""
    normalized = re.sub(r"\s+", " ", text.lower()).strip()
    if len(normalized) < 180:
        return False
    # Detect a 4-12 word phrase repeated four times consecutively.
    return re.search(r"(?:\b[\wçğıöşü-]+\b[ ,.;:!?]*){4,12}(?:\s*\1){3}", normalized) is not None if False else any(
        normalized.count(phrase) >= 4
        for phrase in re.findall(r"(?:\b[\wçğıöşü-]+\b\s*){4,8}", normalized[-700:])
        if len(phrase.strip()) >= 20
    )


def answer_question(
    chat_client,
    embedding_client,
    question: str,
    top_k: int = retrieval.TOP_K,
    history: list[dict] | None = None,
    on_update=None,
) -> tuple[str, list[str], list[tuple[dict, float]]]:
    """Run retrieval + grounded generation, with timing and loop protection."""
    total_start = time.perf_counter()

    retrieval_query = _contextual_retrieval_query(question, history)
    t0 = time.perf_counter()
    results = retrieval.retrieve(embedding_client, retrieval_query, top_k=top_k)
    retrieval_seconds = time.perf_counter() - t0

    t0 = time.perf_counter()
    context = build_context(results)
    response_language = detect_language(question)
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    if history:
        messages.extend(history[-MAX_HISTORY_MESSAGES:])
    messages.append({
        "role": "user",
        "content": build_user_message(question, context, response_language),
    })
    prompt_seconds = time.perf_counter() - t0

    t0 = time.perf_counter()
    answer_parts = []
    answer = ""
    stopped_for_repetition = False
    for chunk in chat_client.complete_streaming_chat(messages):
        if not chunk.choices:
            continue
        content = chunk.choices[0].delta.content
        if not content:
            continue
        answer_parts.append(content)
        answer = "".join(answer_parts)
        if on_update:
            on_update(answer)
        if len(answer) >= MAX_OUTPUT_CHARS:
            answer = answer[:MAX_OUTPUT_CHARS].rstrip() + "…"
            break
        if _has_repetition(answer):
            stopped_for_repetition = True
            break

    inference_seconds = time.perf_counter() - t0
    if stopped_for_repetition:
        # Remove the most obvious repeated tail while preserving the useful beginning.
        sentences = re.split(r"(?<=[.!?])\s+", answer)
        cleaned = []
        seen = set()
        for sentence in sentences:
            key = re.sub(r"\W+", " ", sentence.lower()).strip()
            if key and key in seen:
                break
            cleaned.append(sentence)
            if key:
                seen.add(key)
        answer = " ".join(cleaned).strip()

    sources = get_sources(results)
    total_seconds = time.perf_counter() - total_start
    print(
        "[timing] "
        f"retrieval={retrieval_seconds:.2f}s | "
        f"prompt_build={prompt_seconds:.3f}s | "
        f"llm_inference={inference_seconds:.2f}s | "
        f"total={total_seconds:.2f}s | "
        f"retrieval_query={retrieval_query!r}"
    )
    return answer, sources, results


def load_models():
    """Initialize Foundry Local and load both the embedding and chat models.

    Returns (embedding_client, chat_client, embedding_model, chat_model).
    The last two are returned so the caller can unload() them when done.
    """
    config = Configuration(app_name="local_rag_assistant")
    FoundryLocalManager.initialize(config)
    manager = FoundryLocalManager.instance

    print(f"Loading embedding model '{EMBEDDING_MODEL_ALIAS}'...")
    embedding_model = manager.catalog.get_model(EMBEDDING_MODEL_ALIAS)
    embedding_model.download(lambda p: print(f"\r  {p:5.1f}%", end="", flush=True))
    print()
    embedding_model.load()
    embedding_client = embedding_model.get_embedding_client()

    print(f"Loading chat model '{CHAT_MODEL_ALIAS}'...")
    chat_model = manager.catalog.get_model(CHAT_MODEL_ALIAS)
    chat_model.download(lambda p: print(f"\r  {p:5.1f}%", end="", flush=True))
    print()
    chat_model.load()
    chat_client = chat_model.get_chat_client()

    print("Both models loaded.\n")
    return embedding_client, chat_client, embedding_model, chat_model


def main():
    """Standalone test: ask questions, get grounded answers + sources."""
    embedding_client, chat_client, embedding_model, chat_model = load_models()

    print("Type a question (or 'quit'):\n")
    while True:
        question = input("Question: ").strip()
        if not question or question.lower() == "quit":
            break

        answer, sources, results = answer_question(chat_client, embedding_client, question)

        print("\nAnswer:")
        print(answer)
        print("\nSources:")
        if sources:
            for s in sources:
                print(f"  - {s}")
        else:
            print("  (none)")
        print()

    embedding_model.unload()
    chat_model.unload()
    print("Done.")


if __name__ == "__main__":
    main()
