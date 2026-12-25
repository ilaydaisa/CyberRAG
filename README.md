# CyberRAG: Local Cybersecurity Knowledge Assistant

CyberRAG is a local Retrieval-Augmented Generation (RAG) application built
for defensive cybersecurity knowledge. Using Microsoft Foundry Local, it runs
both the embedding model and the chat model locally on the user's Windows
machine. It retrieves information relevant to the user's question from a local
cybersecurity knowledge base and generates an answer, with its sources, grounded
in the retrieved context.

The project is designed as an educational knowledge assistant for Blue Team,
SOC and DFIR work. The current knowledge base covers topics such as SOC
fundamentals, SIEM and log analysis, Sysmon events, incident response, DFIR,
MITRE ATT&CK, phishing analysis, malware analysis, network traffic analysis and
privilege escalation detection.

## Key Features

-   Local model execution with Microsoft Foundry Local
-   `qwen2.5-7b` as the chat model
-   `qwen3-embedding-0.6b` as the embedding model
-   Storage of document chunks and embeddings in SQLite
-   Top-K = 3 retrieval using cosine similarity
-   Answer generation grounded in the retrieved cybersecurity documents
-   Display of the source files alongside every answer
-   A Retrieval Details section with similarity scores in the Streamlit UI
-   Support for questions in both Turkish and English
-   Use of conversation context for open follow-up questions such as
    "What about Event ID 22?" and "What is the difference between them?"
-   Chat history and support for multiple conversations
-   Creating a New Chat without reloading the models
-   A model caching mechanism with Streamlit
-   A text-free loading indicator while an answer is being generated
-   A CLI interface that can show debug retrieval output
-   A Blue Team / SOC / DFIR focused system prompt
-   Controls to limit answer length and repetition in local model generation

## Architecture

The application keeps document processing, storage, retrieval, answer
generation and the user interface in separate Python modules.

``` text
Cybersecurity Documents
          |
          v
       Chunking
          |
          v
   Document Embeddings
          |
          v
   SQLite knowledge.db
          |
          +-----------------------------+
                                        |
User Question                           |
       |                                |
       v                                |
Question Embedding                      |
       |                                |
       v                                |
Cosine Similarity <---------------------+
       |
       v
Most Relevant Top-K Chunks
       |
       v
Context Building
       |
       v
Local Chat Model
       |
       v
Grounded Answer + Sources
```

Summary of the RAG flow:

``` text
Documents → Chunking → Embeddings → SQLite
→ User Question → Query Embedding
→ Cosine Similarity → Top-K Context
→ Local LLM → Grounded Answer + Sources
```

## RAG Pipeline

### 1. Document Processing

`ingest.py` reads the `.txt` and `.md` files in the `documents/` folder. The
documents are split into chunks of roughly 150 words each. An embedding is then
created for every chunk with the `qwen3-embedding-0.6b` model.

The current cybersecurity knowledge base produces a total of 26 chunks from 10
documents.

### 2. Data Storage

For every chunk, `database.py` stores the following in an SQLite database:

-   source file name
-   chunk text
-   embedding vector

Because standard SQLite does not provide a native vector data type, the
embedding values are stored in JSON format.

The database lives at:

``` text
data/knowledge.db
```

When `ingest.py` is run again, the existing chunk records are cleared and the
knowledge base is rebuilt from the current contents of the `documents/` folder.

### 3. Retrieval

When the user submits a question, `retrieval.py` performs the following:

1.  Creates the question's embedding with the same embedding model used for the
    documents.
2.  Loads the chunks and embeddings stored in SQLite.
3.  Computes the cosine similarity between the question vector and each chunk
    vector.
4.  Sorts the results by similarity score.
5.  Returns the three highest-scoring chunks.

Processing both the documents and the user questions with the same embedding
model is important so that the vectors can be compared in the same semantic
space.

### 4. Contextual Follow-up Questions

`rag.py` includes a lightweight contextual retrieval mechanism for questions
that explicitly refer to the previous conversation.

For example:

``` text
What is a SOC?
```

is treated as a standalone question.

By contrast, a question such as:

``` text
What about Event ID 22?
```

can use the previous user message to make the retrieval query more meaningful.

This approach does not use the conversation history as a new source of
information; it only helps resolve references.

### 5. Grounded Answer Generation

The chunks found during retrieval are turned into a labeled context block and
sent to the local chat model. The CyberRAG system prompt asks the model to:

-   ground its factual answers in the retrieved context,
-   state when the information is not in the documents,
-   give short and clear answers,
-   keep a defensive cybersecurity perspective,
-   answer in Turkish or English depending on the question,
-   avoid unnecessarily translating established technical cybersecurity terms,
-   use the conversation history only to understand follow-up references.

Current chat model:

``` text
qwen2.5-7b
```

Current embedding model:

``` text
qwen3-embedding-0.6b
```

## Project File Structure

``` text
CyberRAG/
├── app.py
├── rag.py
├── retrieval.py
├── ingest.py
├── database.py
├── main.py
├── test_setup.py
├── requirements.txt
├── TEST_PLAN.md
├── TEST_PLAN_general_rag.md
├── documents/
│   ├── dfir_fundamentals.txt
│   ├── incident_response.txt
│   ├── malware_analysis_basics.txt
│   ├── mitre_attack_basics.txt
│   ├── network_traffic_analysis.txt
│   ├── phishing_analysis.txt
│   ├── privilege_escalation_detection.txt
│   ├── siem_log_analysis.txt
│   ├── soc_fundamentals.txt
│   └── sysmon_events.txt
└── data/
    └── knowledge.db
```

### Role of the Main Files

| File | Role |
|---|---|
| `app.py` | Streamlit web UI: conversations, New Chat, sources, retrieval details and loading state |
| `rag.py` | RAG flow, prompt building, language handling, follow-up context and answer generation with the local LLM |
| `retrieval.py` | Query embedding, cosine similarity and Top-K ranking |
| `ingest.py` | Document reading, chunking, embedding creation and knowledge base rebuilding |
| `database.py` | SQLite schema and chunk/embedding storage operations |
| `main.py` | Command-line interface and optional retrieval debug output |
| `test_setup.py` | Foundry Local environment/model check |

## Technologies Used

-   Python
-   Microsoft Foundry Local
-   Foundry Local WinML SDK
-   OpenAI-compatible Foundry Local model clients
-   Streamlit
-   SQLite
-   Cosine Similarity
-   Local embedding and chat models

The core dependency used on Windows:

``` text
foundry-local-sdk-winml
```

The project also uses the packages:

``` text
openai
streamlit
```

## Knowledge Base

The current knowledge base consists of 10 defensive cybersecurity documents:

| Document | Topic |
|---|---|
| `soc_fundamentals.txt` | SOC purpose, roles and basic workflow |
| `siem_log_analysis.txt` | SIEM and log analysis fundamentals |
| `sysmon_events.txt` | Important Sysmon events, including Event IDs 1, 3 and 22 |
| `incident_response.txt` | The incident response lifecycle |
| `dfir_fundamentals.txt` | Digital forensics and incident response fundamentals |
| `mitre_attack_basics.txt` | MITRE ATT&CK fundamentals |
| `phishing_analysis.txt` | Defensive phishing analysis |
| `malware_analysis_basics.txt` | Static and dynamic malware analysis fundamentals |
| `network_traffic_analysis.txt` | PCAP, flow data and defensive network analysis |
| `privilege_escalation_detection.txt` | Privilege escalation detection concepts |

The knowledge base is deliberately kept small and domain-focused. CyberRAG is
not a general-purpose internet chatbot; it aims to ground its answers in the
information found in the local documents.

## Installation

The project is configured for a Windows environment.

Clone the repository, then create and activate the virtual environment:

``` bat
git clone https://github.com/ilaydaisa/CyberRAG.git
cd CyberRAG
python -m venv .venv
.venv\Scripts\activate
```

Install the dependencies:

``` bat
pip install -r requirements.txt
```

## Model Configuration

CyberRAG currently uses the following models:

``` text
Chat Model:      qwen2.5-7b
Embedding Model: qwen3-embedding-0.6b
```

Model management is handled through `FoundryLocalManager` in `rag.py`. When
needed, Foundry Local downloads the selected model and then loads it locally.

In the Streamlit app the models are cached with `st.cache_resource`, so
creating a New Chat or switching between conversations does not require the
models to be reloaded each time.

## Building the Knowledge Base

Place the source `.txt` or `.md` documents into:

``` text
documents/
```

Then run:

``` bat
python ingest.py
```

The ingestion process:

1.  finds the documents,
2.  splits the documents into chunks,
3.  creates the embeddings,
4.  clears the previous chunk records,
5.  saves the new chunks and embeddings into `data/knowledge.db`.

With the current 10 cybersecurity documents, a total of 26 chunks with
1024-dimensional embeddings are produced.

When the contents of `documents/` change, the ingestion process must be run
again.

## Running the Streamlit App

After activating the virtual environment, run:

``` bat
streamlit run app.py
```

The Streamlit app normally opens in the browser at:

``` text
http://localhost:8501
```

The web interface provides:

-   a question input field,
-   local answer generation,
-   Retrieved Sources,
-   Retrieval Details including similarity scores,
-   multiple conversations,
-   New Chat,
-   System Configuration,
-   a small loading indicator while the answer is being generated.

## Running from the CLI

CyberRAG can also be used from the command line.

Normal mode:

``` bat
python main.py
```

Debug mode:

``` bat
python main.py --debug
```

In debug mode, before an answer is generated, the retrieved chunks, their
similarity scores and source file names are displayed. This makes it possible
to observe that the system is not simply sending the question to the LLM but is
actually performing retrieval.

To exit the CLI, type:

``` text
quit
```

or:

``` text
exit
```

## Example Usage

### Standalone question

``` text
What is a SOC?
```

Expected behavior: retrieval of SOC-related chunks, led by
`soc_fundamentals.txt`, and generation of an answer.

### Sysmon question

``` text
What does Sysmon Event ID 3 show?
```

Expected behavior: retrieval of the `sysmon_events.txt` document and an
explanation that Event ID 3 records the network connection event.

### Follow-up question

``` text
What about Event ID 22?
```

The conversation context helps the system understand that this is a follow-up
related to Sysmon; the factual answer is still based on the document content
brought in by retrieval.

Then:

``` text
What is the difference between them?
```

can be used to compare the previously discussed Sysmon Event IDs.

### Question in Turkish

``` text
Sysmon Event ID 3 neyi gösterir?
```

Using the same local knowledge base, CyberRAG can also produce answers in
Turkish.

## Tests

During development the system was tested for the following behaviors:

-   questions whose explicit answer is in a document,
-   questions whose answer is not in the knowledge base,
-   general/ambiguous questions,
-   empty CLI input,
-   consecutive questions,
-   clean exit with `quit` / `exit`,
-   retrieval ranking and similarity scores,
-   source file display,
-   questions in Turkish and English,
-   open follow-up questions,
-   New Chat and switching between conversations.

Example retrieval test:

``` text
What does Sysmon Event ID 3 show?
```

Expected most relevant source:

``` text
sysmon_events.txt
```

To test grounding behavior, you can ask about information that is not in the
knowledge base and verify that CyberRAG does not make up a value.

## Limitations

CyberRAG is an educational, local RAG prototype and has some limitations:

-   The knowledge base is limited to the documents in `documents/`.
-   Retrieval computes brute-force cosine similarity over all chunks instead of
    using a dedicated vector database.
-   Embeddings are stored as JSON text inside SQLite; this is fine for a small
    project but is not designed for large-scale vector search.
-   Because no strict similarity threshold is currently used for Top-K
    retrieval, the nearest chunks may still be returned for questions whose true
    answer is not in the knowledge base.
-   Retrieved Sources shows the files brought in by retrieval; it does not mean
    that every listed source contributes equally to every sentence of the final
    answer.
-   Follow-up resolution uses lightweight, deterministic rules instead of a
    separate query-rewriting model.
-   Local model quality and response time depend on the model used and on the
    computer's hardware.
-   Turkish answer quality also depends on the local chat model used.
-   The application does not pull information from live threat intelligence,
    external SIEM systems or internet sources.
-   The system is designed for defensive knowledge support; it is not an
    autonomous incident response or offensive security tool.

## Possible Future Improvements

-   Adding a similarity threshold for low-confidence retrieval results
-   Caching chunk embeddings in memory for larger knowledge bases
-   More advanced conversational query rewriting
-   Document metadata and more detailed source attribution
-   Support for PDF and additional document formats
-   Using broader, organization-specific cybersecurity knowledge bases
-   Measurable evaluation metrics for retrieval quality and grounded answer
    accuracy
-   More systematic testing of multilingual model performance
-   Model selection from the interface
-   More comprehensive cybersecurity regression tests
-   Integration with defensive data sources while preserving the local-first
    architecture

## Purpose of the Project

CyberRAG aims to demonstrate the end-to-end working logic of a small-scale,
fully local RAG system:

1.  preparing domain-focused documents,
2.  splitting the documents into chunks,
3.  creating and storing embeddings,
4.  finding the context semantically closest to the user's question,
5.  passing the context to the local LLM,
6.  generating a source-grounded answer,
7.  making the system usable through both a CLI and a web interface.

The goal of the project is not to build a general-purpose chatbot, but to
demonstrate, in practice, an explainable and local RAG architecture that works
over a specific cybersecurity knowledge domain.
