"""
database.py — all SQLite access for the knowledge base.

Why a separate file: ingest.py needs to WRITE chunks+embeddings, and
retrieval.py needs to READ them back. Keeping the SQL in one place means
both use the exact same table schema and there's only one spot to fix
if the schema changes.

Schema (one table, "chunks"):
    id          INTEGER  primary key, auto-incrementing
    source      TEXT     the filename this chunk came from, e.g. "faq.txt"
    chunk_text  TEXT     the actual text of the chunk
    embedding   TEXT     the embedding vector, stored as a JSON array string

We store the embedding as a JSON string (not a special vector type)
because plain SQLite has no native vector column — for a small
educational project, JSON-encoding a Python list of floats and decoding
it back with json.loads() is simple, transparent, and fast enough.
"""

import json
import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).parent / "data" / "knowledge.db"


def get_connection(db_path: Path = DB_PATH) -> sqlite3.Connection:
    """Open a connection to the knowledge base, creating the file/folder if needed."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    return sqlite3.connect(db_path)


def init_db(conn: sqlite3.Connection) -> None:
    """Create the chunks table if it doesn't already exist."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS chunks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source TEXT NOT NULL,
            chunk_text TEXT NOT NULL,
            embedding TEXT NOT NULL
        )
        """
    )
    conn.commit()


def clear_chunks(conn: sqlite3.Connection) -> None:
    """Delete all existing chunks. Called at the start of each ingestion run.

    We rebuild from scratch on every ingestion run rather than trying to
    figure out which documents changed — for a small "documents" folder,
    re-ingesting everything is simple and fast. This does NOT mean
    embeddings are regenerated on every question; ingest.py (the
    embedding step) is a separate, deliberate step from asking questions.
    """
    conn.execute("DELETE FROM chunks")
    conn.commit()


def insert_chunk(
    conn: sqlite3.Connection, source: str, chunk_text: str, embedding: list[float]
) -> None:
    """Store one chunk with its source filename and embedding vector."""
    conn.execute(
        "INSERT INTO chunks (source, chunk_text, embedding) VALUES (?, ?, ?)",
        (source, chunk_text, json.dumps(embedding)),
    )
    conn.commit()


def insert_chunks_batch(
    conn: sqlite3.Connection, rows: list[tuple[str, str, list[float]]]
) -> None:
    """Store many chunks at once: rows is a list of (source, chunk_text, embedding)."""
    conn.executemany(
        "INSERT INTO chunks (source, chunk_text, embedding) VALUES (?, ?, ?)",
        [(source, text, json.dumps(emb)) for source, text, emb in rows],
    )
    conn.commit()


def get_all_chunks(conn: sqlite3.Connection) -> list[dict]:
    """Load every stored chunk, with the embedding decoded back into a list of floats."""
    cursor = conn.execute("SELECT id, source, chunk_text, embedding FROM chunks")
    return [
        {
            "id": row[0],
            "source": row[1],
            "chunk_text": row[2],
            "embedding": json.loads(row[3]),
        }
        for row in cursor.fetchall()
    ]


def count_chunks(conn: sqlite3.Connection) -> int:
    """Return how many chunks are currently stored (useful for sanity checks)."""
    return conn.execute("SELECT COUNT(*) FROM chunks").fetchone()[0]
