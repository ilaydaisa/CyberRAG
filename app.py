"""
app.py — Streamlit web interface for CyberRAG.

This file adds NO new RAG logic, same rule as main.py. It only:
  1. Loads the models once per server process (via st.cache_resource,
     Streamlit's equivalent of "load once, reuse across every request").
  2. Manages conversation state: a list of chats, each holding its own
     message history, so a user can ask follow-up questions within the
     same conversation (ChatGPT-style), not just one question at a time.
  3. Calls rag.answer_question() for each question — passing recent
     conversation messages as `history` so the model can resolve
     follow-ups — and displays the answer, sources, and retrieval
     details per message.

Run it with:
    streamlit run app.py

Design note on why models are cached and never unloaded here: main.py
(the CLI) unloads models with model.unload() when the user types 'quit',
because the CLI process then exits. A Streamlit app is a long-running
server — there's no natural "quit" moment while it's serving requests —
so this app deliberately loads models once when the server starts and
keeps them loaded for the server's lifetime. Switching or creating
conversations never touches model loading at all; it only changes
which entry in st.session_state.conversations is "current".
"""

import uuid

import streamlit as st

import rag

# ---------------------------------------------------------------------------
# Page setup
# ---------------------------------------------------------------------------

st.set_page_config(
    page_title="CyberRAG",
    page_icon=None,  # no emoji/icon — keep the browser tab plain and professional
    layout="wide",
)

# ---------------------------------------------------------------------------
# Styling
#
# Design tokens (kept in one place so the palette is easy to adjust):
#   --bg            near-black slate — main app background
#   --panel         panel/card background, one step lighter than --bg
#   --border        hairline border color for panels and inputs
#   --text          primary text color (off-white, not pure white)
#   --text-muted    secondary text color (labels, captions)
#   --accent        the one accent color — cool steel blue, used sparingly
#                    (the Ask button, New Chat, the selected chat item)
#   --status-online / --status-loading / --status-error
#                   status dot colors, deliberately desaturated (no neon)
#
# Fonts: system font stacks only (no external/CDN font loading) — this
# keeps the app consistent with its own "runs fully offline" positioning.
# Monospace is used specifically for technical/data values (similarity
# scores, model names, filenames) to visually separate "data" from
# "prose" without relying on color.
#
# Button styling note: Streamlit renders each button with
# data-testid="stBaseButton-{kind}" where kind is "primary",
# "secondary", or "tertiary" (verified against the installed
# Streamlit version's frontend bundle, not guessed). We use three
# distinct kinds so each has its own visual role:
#   - type="primary"   -> Ask button (solid CTA) and the currently
#                          selected chat in the sidebar (tinted, not
#                          solid, via a sidebar-scoped override below).
#   - type="secondary" -> every non-selected chat in the sidebar list,
#                          styled as a quiet, ghost-style row.
#   - type="tertiary"  -> the New Chat button: an outlined action,
#                          visually distinct from both of the above.
# ---------------------------------------------------------------------------

CUSTOM_CSS = """
<style>
:root {
    --bg: #11151b;
    --panel: #171c24;
    --border: #2a323d;
    --text: #e4e8ef;
    --text-muted: #8a93a3;
    --accent: #4e86d6;
    --accent-hover: #3d6fb5;
    --status-online: #3fa37d;
    --status-loading: #c99a4b;
    --status-error: #c25b54;
    --sans: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
    --mono: ui-monospace, SFMono-Regular, "SF Mono", Consolas, "Liberation Mono", monospace;
}

/* Hide Streamlit's default chrome (hamburger menu, footer) for a
   cleaner, more product-like feel rather than an obvious Streamlit app. */
#MainMenu { visibility: hidden; }
footer { visibility: hidden; }

/* Hide ONLY the small running/status icon that appears to the left of
   the "Stop" button while a script is executing (and its seasonal
   variants). Confirmed against the installed Streamlit version's
   frontend bundle. Does NOT touch "Stop", "Deploy", the sidebar
   collapse control, or the rest of the toolbar. */
[data-testid="stStatusWidgetRunningIcon"],
[data-testid="stStatusWidgetRunningManIcon"],
[data-testid="stStatusWidgetNewYearsIcon"] {
    display: none;
}

.stApp {
    background-color: var(--bg);
    color: var(--text);
    font-family: var(--sans);
}

/* Cap the main content width so text doesn't stretch edge-to-edge on
   wide screens, and center it. Streamlit's native sidebar control
   handles collapsing it, and the main area reflows/widens
   automatically when that happens — native behavior, no extra CSS. */
.main .block-container {
    max-width: 760px;
    padding-top: 2.5rem;
}

[data-testid="stSidebar"] {
    background-color: var(--panel);
    border-right: 1px solid var(--border);
}

[data-testid="stSidebar"] .block-container {
    padding-top: 2rem;
}

/* ---------- Header (main area) ---------- */

.cyberrag-title {
    font-size: 1.6rem;
    font-weight: 600;
    color: var(--text);
    margin-bottom: 0.15rem;
}

.cyberrag-subtitle {
    font-size: 0.95rem;
    color: var(--text-muted);
    margin-bottom: 0.75rem;
}

.cyberrag-tagline {
    font-size: 0.8rem;
    color: var(--text-muted);
    font-family: var(--mono);
    margin-bottom: 1.5rem;
}

/* Status indicator: a small dot + label, no icons/emoji */
.status-row {
    display: flex;
    align-items: center;
    gap: 0.5rem;
    margin-bottom: 1.25rem;
    font-size: 0.85rem;
}

.status-dot {
    width: 8px;
    height: 8px;
    border-radius: 50%;
    display: inline-block;
}

.status-label {
    color: var(--text-muted);
}

/* ---------- Chat transcript (main area) ---------- */

.chat-question {
    margin-top: 1.75rem;
    margin-bottom: 1rem;
}

.chat-question:first-child {
    margin-top: 0;
}

.chat-question-text {
    font-size: 0.95rem;
    color: var(--text);
    padding-bottom: 0.75rem;
    border-bottom: 1px solid var(--border);
}

.cyberrag-panel {
    background-color: var(--panel);
    border: 1px solid var(--border);
    border-radius: 6px;
    padding: 1rem 1.1rem;
    margin-bottom: 1rem;
}

.cyberrag-panel-label {
    font-size: 0.75rem;
    color: var(--text-muted);
    margin-bottom: 0.4rem;
}

.cyberrag-source-item {
    font-family: var(--mono);
    font-size: 0.85rem;
    color: var(--text);
    padding: 0.15rem 0;
}

.cyberrag-score {
    font-family: var(--mono);
    color: var(--accent);
}

.cyberrag-chunk-preview {
    font-size: 0.85rem;
    color: var(--text-muted);
    margin-top: 0.2rem;
    margin-bottom: 0.6rem;
}

.chat-empty-note {
    font-size: 0.88rem;
    color: var(--text-muted);
    margin-bottom: 1.5rem;
}

/* ---------- Sidebar: System Configuration ---------- */

.sidebar-config-item {
    margin-bottom: 0.65rem;
}

.sidebar-config-label {
    font-size: 0.72rem;
    color: var(--text-muted);
    margin-bottom: 0.1rem;
}

.sidebar-config-value {
    font-family: var(--mono);
    font-size: 0.85rem;
    color: var(--text);
}

/* ---------- Sidebar: Chats ---------- */

.sidebar-section-label {
    font-size: 0.72rem;
    color: var(--text-muted);
    margin: 1rem 0 0.4rem 0;
    padding-top: 0.75rem;
    border-top: 1px solid var(--border);
}

.sidebar-empty-note {
    font-size: 0.82rem;
    color: var(--text-muted);
}

/* Inputs */
.stTextInput input {
    background-color: var(--panel);
    color: var(--text);
    border: 1px solid var(--border);
}

/* Ask button (main area) — solid accent CTA */
button[data-testid="stBaseButton-primary"] {
    background-color: var(--accent);
    color: #ffffff;
    border: none;
    border-radius: 4px;
}

button[data-testid="stBaseButton-primary"]:hover {
    background-color: var(--accent-hover);
    color: #ffffff;
}

/* All sidebar buttons: shared layout (color handled per-kind below) */
[data-testid="stSidebar"] .stButton button {
    text-align: left;
    justify-content: flex-start;
    font-size: 0.82rem;
    padding: 0.35rem 0.6rem;
    border-radius: 4px;
    font-family: var(--sans);
}

/* Sidebar: non-selected chat (secondary) — ghost list row */
[data-testid="stSidebar"] button[data-testid="stBaseButton-secondary"] {
    background-color: transparent;
    color: var(--text-muted);
    border: 1px solid transparent;
}

[data-testid="stSidebar"] button[data-testid="stBaseButton-secondary"]:hover {
    background-color: var(--border);
    color: var(--text);
}

/* Sidebar: selected chat (primary) — tinted, not solid, so it doesn't
   compete with the main Ask button's solid fill. More specific than
   the generic primary-button rule above, so it wins. */
[data-testid="stSidebar"] button[data-testid="stBaseButton-primary"] {
    background-color: rgba(78, 134, 214, 0.15);
    color: var(--accent);
    border: 1px solid var(--accent);
}

[data-testid="stSidebar"] button[data-testid="stBaseButton-primary"]:hover {
    background-color: rgba(78, 134, 214, 0.22);
    color: var(--accent);
}

/* Sidebar: New Chat (tertiary) — outlined action, distinct from both
   the ghost list rows and the tinted selected-chat row above. */
[data-testid="stSidebar"] button[data-testid="stBaseButton-tertiary"] {
    background-color: transparent;
    color: var(--accent);
    border: 1px solid var(--accent);
    font-weight: 500;
    justify-content: center;
}

[data-testid="stSidebar"] button[data-testid="stBaseButton-tertiary"]:hover {
    background-color: rgba(78, 134, 214, 0.12);
    color: var(--accent);
}

/* Expander (System Configuration, Retrieval Details) */
[data-testid="stExpander"] {
    border: 1px solid var(--border);
    border-radius: 6px;
    background-color: var(--panel);
}

/* Small answer-generation indicator. No text; disappears as soon as the
   first answer content arrives. */
.cyberrag-loader-wrap {
    height: 28px;
    display: flex;
    align-items: center;
    padding-left: 0.15rem;
    margin: 0.15rem 0 0.4rem 0;
}

.cyberrag-loader {
    width: 14px;
    height: 14px;
    border: 2px solid var(--border);
    border-top-color: var(--accent);
    border-radius: 50%;
    animation: cyberrag-spin 0.8s linear infinite;
}

@keyframes cyberrag-spin {
    to { transform: rotate(360deg); }
}
</style>
"""

st.markdown(CUSTOM_CSS, unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# Model loading (cached once per server process)
# ---------------------------------------------------------------------------


@st.cache_resource(show_spinner=False)
def get_clients():
    """Load the embedding + chat models once and reuse them for every request.

    st.cache_resource is Streamlit's mechanism for caching objects that
    shouldn't be recreated on every rerun (like a loaded model). Nothing
    about conversation switching or creation below ever calls this
    again — it only happens once per server process.
    """
    embedding_client, chat_client, _embedding_model, _chat_model = rag.load_models()
    return embedding_client, chat_client


def status_dot(color: str) -> str:
    return f'<span class="status-dot" style="background-color:{color};"></span>'


def truncate(text: str, max_chars: int = 32) -> str:
    """Shorten text to fit comfortably as a single sidebar line."""
    text = text.strip()
    if len(text) <= max_chars:
        return text
    return text[: max_chars - 1].rstrip() + "\u2026"  # single-character ellipsis


# ---------------------------------------------------------------------------
# Conversation state
#
# conversations: list of dicts, each shaped like:
#   {
#       "id": str,
#       "title": str | None,   # None until the first question is asked
#       "messages": [
#           {"role": "user", "content": "..."},
#           {"role": "assistant", "content": "...", "sources": [...], "results": [...]},
#           ...
#       ],
#   }
#
# Only conversations with at least one message (title is not None) are
# listed under "Chats" in the sidebar — a freshly created empty
# conversation is simply the current working chat until it has a first
# question, at which point that question becomes its title.
# ---------------------------------------------------------------------------


def new_chat() -> None:
    """Start a new, empty conversation and make it the current one.

    This never touches model loading — get_clients() stays cached from
    the first time the server started, regardless of how many
    conversations are created or switched between.
    """
    conv_id = str(uuid.uuid4())
    st.session_state.conversations.insert(0, {"id": conv_id, "title": None, "messages": []})
    st.session_state.current_conversation_id = conv_id


def get_current_conversation() -> dict:
    for conv in st.session_state.conversations:
        if conv["id"] == st.session_state.current_conversation_id:
            return conv
    # Fallback: should not normally happen, but if the current id ever
    # doesn't match anything (e.g. state was cleared), start fresh.
    new_chat()
    return get_current_conversation()


if "conversations" not in st.session_state:
    st.session_state.conversations = []
if "current_conversation_id" not in st.session_state:
    new_chat()

MAX_CHATS_KEPT = 20  # cap on how many conversations are kept in the sidebar


# ---------------------------------------------------------------------------
# Header
# ---------------------------------------------------------------------------

st.markdown('<div class="cyberrag-title">CyberRAG</div>', unsafe_allow_html=True)
st.markdown(
    '<div class="cyberrag-subtitle">Local Cybersecurity Knowledge Assistant</div>',
    unsafe_allow_html=True,
)
st.markdown(
    '<div class="cyberrag-tagline">Powered locally by Microsoft Foundry Local</div>',
    unsafe_allow_html=True,
)

status_placeholder = st.empty()
status_placeholder.markdown(
    f'<div class="status-row">{status_dot("var(--status-loading)")}'
    f'<span class="status-label">Initializing models...</span></div>',
    unsafe_allow_html=True,
)

try:
    with st.spinner(""):
        embedding_client, chat_client = get_clients()
    status_placeholder.markdown(
        f'<div class="status-row">{status_dot("var(--status-online)")}'
        f'<span class="status-label">Local / Offline — models loaded, no network calls</span></div>',
        unsafe_allow_html=True,
    )
except Exception as exc:
    status_placeholder.markdown(
        f'<div class="status-row">{status_dot("var(--status-error)")}'
        f'<span class="status-label">Model loading failed — see error below</span></div>',
        unsafe_allow_html=True,
    )
    st.error(f"Could not load Foundry Local models: {exc}")
    st.stop()


# ---------------------------------------------------------------------------
# Sidebar
# ---------------------------------------------------------------------------

with st.sidebar:
    st.markdown('<div class="cyberrag-title" style="font-size:1.1rem;">CyberRAG</div>', unsafe_allow_html=True)

    if st.button("New Chat", key="new_chat_button", type="tertiary", width="stretch"):
        new_chat()
        st.rerun()

    # --- System Configuration: collapsed by default ---
    with st.expander("System Configuration", expanded=False):
        config_items = [
            ("Runtime", "Foundry Local"),
            ("Chat Model", rag.CHAT_MODEL_ALIAS),
            ("Embedding Model", rag.EMBEDDING_MODEL_ALIAS),
            ("Storage", "SQLite"),
            ("Retrieval", "Cosine Similarity"),
            ("Knowledge Domain", "Cybersecurity / Blue Team"),
        ]
        config_html = "".join(
            f'<div class="sidebar-config-item">'
            f'<div class="sidebar-config-label">{label}</div>'
            f'<div class="sidebar-config-value">{value}</div>'
            f"</div>"
            for label, value in config_items
        )
        st.markdown(config_html, unsafe_allow_html=True)

    # --- Chats: always visible (not an expander), newest first ---
    st.markdown('<div class="sidebar-section-label">Chats</div>', unsafe_allow_html=True)

    named_chats = [c for c in st.session_state.conversations if c["title"]][:MAX_CHATS_KEPT]

    if not named_chats:
        st.markdown('<div class="sidebar-empty-note">No chats yet</div>', unsafe_allow_html=True)
    else:
        for conv in named_chats:
            is_selected = conv["id"] == st.session_state.current_conversation_id
            if st.button(
                truncate(conv["title"]),
                key=f"chat_item_{conv['id']}",
                type="primary" if is_selected else "secondary",
                width="stretch",
            ):
                st.session_state.current_conversation_id = conv["id"]
                st.rerun()


# ---------------------------------------------------------------------------
# Main area: chat transcript for the current conversation
# ---------------------------------------------------------------------------

current = get_current_conversation()

if not current["messages"]:
    st.markdown(
        '<div class="chat-empty-note">No messages yet — ask a question below.</div>',
        unsafe_allow_html=True,
    )

for msg_index, msg in enumerate(current["messages"]):
    if msg["role"] == "user":
        st.markdown(
            f'<div class="chat-question">'
            f'<div class="cyberrag-panel-label">Question</div>'
            f'<div class="chat-question-text">{msg["content"]}</div>'
            f"</div>",
            unsafe_allow_html=True,
        )
    else:  # assistant
        st.markdown('<div class="cyberrag-panel-label">Answer</div>', unsafe_allow_html=True)
        st.markdown(
            f'<div class="cyberrag-panel">{msg["content"] or "(no answer generated)"}</div>',
            unsafe_allow_html=True,
        )

        sources = msg.get("sources") or []
        st.markdown('<div class="cyberrag-panel-label">Retrieved Sources</div>', unsafe_allow_html=True)
        if sources:
            sources_html = "".join(f'<div class="cyberrag-source-item">{s}</div>' for s in sources)
        else:
            sources_html = '<div class="cyberrag-source-item">(none — no matching documents found)</div>'
        st.markdown(f'<div class="cyberrag-panel">{sources_html}</div>', unsafe_allow_html=True)

        results = msg.get("results") or []
        with st.expander(
            "Retrieval Details",
            expanded=False,
            key=f"retrieval_details_{current['id']}_{msg_index}",
        ):
            if not results:
                st.markdown(
                    '<span class="cyberrag-chunk-preview">No chunks matched this question.</span>',
                    unsafe_allow_html=True,
                )
            for rank, (chunk, score) in enumerate(results, start=1):
                preview = chunk["chunk_text"][:160].replace("\n", " ")
                st.markdown(
                    f'<div><span class="cyberrag-score">#{rank}  score={score:.4f}</span> '
                    f'<span class="cyberrag-source-item" style="display:inline;">'
                    f'source={chunk["source"]}</span></div>'
                    f'<div class="cyberrag-chunk-preview">"{preview}..."</div>',
                    unsafe_allow_html=True,
                )


# ---------------------------------------------------------------------------
# Question form
#
# clear_on_submit=True: the input goes back to empty and ready for the
# next question immediately after each answer, since this is now a
# multi-turn conversation rather than a single one-shot question.
# Pressing Enter inside the text input submits the form, same as
# clicking Ask — no extra JS needed.
# ---------------------------------------------------------------------------

st.markdown('<div class="cyberrag-panel-label">Question</div>', unsafe_allow_html=True)
with st.form(key="ask_form", clear_on_submit=True):
    col_input, col_button = st.columns([5, 1])
    with col_input:
        question = st.text_input(
            "Question",
            placeholder="Ask a cybersecurity question about the knowledge base...",
            label_visibility="collapsed",
        )
    with col_button:
        submitted = st.form_submit_button("Ask", type="primary", width="stretch")

if submitted and question.strip():
    question = question.strip()

    # Build LLM history BEFORE adding the current question so the same user
    # turn is never sent twice.
    history_for_llm = [
        {"role": m["role"], "content": m["content"]} for m in current["messages"]
    ]

    # Persist the user's message immediately. This makes the conversation
    # state correct even while the local model is still generating.
    current["messages"].append({"role": "user", "content": question})
    if current["title"] is None:
        current["title"] = question

    # Also render the submitted question immediately in this same Streamlit
    # run. Without this, the transcript above would not show the new question
    # until the final st.rerun() after generation finishes.
    st.markdown(
        f'<div class="chat-question">'
        f'<div class="cyberrag-panel-label">Question</div>'
        f'<div class="chat-question-text">{question}</div>'
        f'</div>',
        unsafe_allow_html=True,
    )

    # Show a small, text-free loading indicator until the first answer
    # content arrives. The question remains visible above it.
    loading_placeholder = st.empty()
    loading_placeholder.markdown(
        '<div class="cyberrag-loader-wrap"><div class="cyberrag-loader"></div></div>',
        unsafe_allow_html=True,
    )

    # Stream the answer directly below the visible question.
    live_answer = st.empty()
    render_state = {"first_update_received": False}

    def show_partial_answer(partial: str) -> None:
        if not render_state["first_update_received"]:
            loading_placeholder.empty()
            render_state["first_update_received"] = True
        live_answer.markdown(
            f'<div class="cyberrag-panel-label">Answer</div>'
            f'<div class="cyberrag-panel">{partial}</div>',
            unsafe_allow_html=True,
        )

    try:
        answer, sources, results = rag.answer_question(
            chat_client,
            embedding_client,
            question,
            history=history_for_llm,
            on_update=show_partial_answer,
        )
        loading_placeholder.empty()
    except Exception:
        loading_placeholder.empty()
        # If generation fails, remove the just-added user turn so the chat
        # state does not contain a question with no corresponding answer.
        if current["messages"] and current["messages"][-1].get("role") == "user":
            current["messages"].pop()
        raise

    current["messages"].append(
        {"role": "assistant", "content": answer, "sources": sources, "results": results}
    )

    st.rerun()
