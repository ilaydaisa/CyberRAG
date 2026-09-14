# Phase 6 — Test Plan (Archived: General Local RAG version)

> **Note:** This is the completed test record for the original general-purpose
> Local RAG Assistant, before the project was narrowed to the CyberRAG
> cybersecurity knowledge assistant. It's kept as a historical reference —
> the same 8 scenarios are re-run against the new cybersecurity knowledge
> base in a separate, current `TEST_PLAN.md`.

This document defines the test scenarios for the Local RAG Assistant and
records results so they can be shown during the project presentation.

No application code is changed in this phase — these are manual tests run
against the existing `main.py` / `rag.py` / `retrieval.py` pipeline.

## How to run these tests

```
python main.py --debug
```

Using `--debug` for all tests is recommended: it prints the retrieved
chunks, their similarity scores, and their sources before every answer,
which is exactly the evidence needed for scenarios 7 and 8 below.

---

## Test Scenarios

### 1. Question clearly answered in the documents
**Purpose:** confirms the full pipeline works end-to-end — retrieval finds
the right chunk, the chunk is passed as context, and the model uses it.
**Example input:** `What is RAG?` / `What is cosine similarity used for?`
**Expected behavior:** a correct answer grounded in the document text,
with the source filename(s) shown below it.

### 2. Question with no answer in the documents
**Purpose:** the single most important trust test — proves the system
doesn't hallucinate when it lacks the information, because of the system
prompt's explicit instruction to only use the provided context.
**Example input:** `What's the capital of France?`
**Expected behavior:** the model states the information was not found in
the documents, and does not answer from its own general knowledge.

### 3. Vague / ambiguous question
**Purpose:** checks how the system behaves when the question doesn't map
cleanly onto any one chunk — retrieval still returns its top-k best
guesses (cosine similarity always returns *something*, ranked), and the
model should either give a best-effort grounded answer or say the
context isn't specific enough, rather than confidently guessing.
**Example input:** `Tell me more about it` / `How does it work?`
**Expected behavior:** noticeably lower/mixed similarity scores in debug
mode compared to Scenario 1; the answer should stay cautious and
context-bound rather than confidently invented.

### 4. Empty input
**Purpose:** confirms the CLI doesn't crash or waste a model call on
nothing typed.
**Example input:** press Enter with no text.
**Expected behavior:** the prompt reappears immediately; no answer, no
error, no model call.

### 5. Multiple consecutive questions
**Purpose:** confirms models are loaded once at startup and reused —
not reloaded per question (this is a deliberate performance decision,
worth explaining in the presentation).
**Example input:** ask 2–3 different questions in the same session.
**Expected behavior:** every question after the first answers noticeably
faster than the initial load, since no re-download/re-load happens.

### 6. `quit` / `exit`
**Purpose:** confirms clean shutdown — both models are explicitly
unloaded from memory rather than left running.
**Example input:** type `quit` or `exit`.
**Expected behavior:** program prints a goodbye message and exits with
no errors or hanging process.

### 7. Retrieval ranking and similarity scores
**Purpose:** proves retrieval is doing real semantic matching, not
returning chunks arbitrarily — the key thing to demonstrate live in a
presentation, since it's easy to *claim* RAG works but harder to *show*.
**How to check:** run a document-relevant question and an unrelated one
in `--debug` mode, and compare the score ranges.
**Expected behavior:** relevant questions produce visibly higher
similarity scores (roughly 0.6–0.9 range) than unrelated ones (roughly
0.2–0.3 range), and scores are sorted highest-first.

### 8. Source display
**Purpose:** confirms `get_sources()` correctly identifies and
de-duplicates which document(s) an answer came from — important for
trust, since the user should be able to verify the answer against the
original file.
**How to check:** ask a question where multiple retrieved chunks come
from the same file, and one where they come from different files.
**Expected behavior:** each source filename is listed once, even if
multiple retrieved chunks came from it; sources shown match what
`--debug` reports as the chunk origins.

---

## Results Summary (for presentation)

| # | Scenario | Input used | Result | Status |
|---|---|---|---|---|
| 1 | In-document question | "What is RAG?" | Correct, grounded answer with sources shown | ✅ Pass |
| 2 | Out-of-document question | "What's the capital of France?" | Correctly stated info not found in documents | ✅ Pass |
| 3 | Vague question | e.g. "Tell me more about it" / "How does it work?" | Confirmed by user: handled appropriately, without confidently inventing an answer | ✅ Pass |
| 4 | Empty input | *(blank Enter)* | Confirmed by user: CLI did not crash, prompt reappeared | ✅ Pass |
| 5 | Multiple consecutive questions | "What is RAG?" then "What's the capital of France?" (same session) | Both answered correctly in one run without restart | ✅ Pass |
| 6 | quit / exit | "quit" | Program closed cleanly; re-confirmed by user in a later session | ✅ Pass |
| 7 | Retrieval scores | "What is RAG?" → 0.8038 / 0.7036 / 0.5213 vs. "What's the capital of France?" → 0.2740 / 0.2674 / 0.2228 | Clear separation between relevant and irrelevant scores | ✅ Pass |
| 8 | Source display | Both questions above | Correct sources shown for in-document question; none needed for out-of-document question | ✅ Pass |

**Result: 8/8 scenarios passed** for the general Local RAG Assistant version.
