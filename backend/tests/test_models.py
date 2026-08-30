from __future__ import annotations

from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateTable

from app.database.models import (
    Base,
    ChatMessage,
    ChatThread,
    DocumentChunk,
    MessageCitation,
    SourceDocument,
    User,
)


def test_metadata_contains_phase_1_tables() -> None:
    assert set(Base.metadata.tables) == {
        "users",
        "chat_threads",
        "chat_messages",
        "message_citations",
        "source_documents",
        "document_chunks",
    }


def test_source_document_columns() -> None:
    columns = SourceDocument.__table__.c

    assert "ticker" in columns
    assert "company" in columns
    assert "filing_type" in columns
    assert "filing_date" in columns
    assert "fiscal_year" in columns
    assert "accession_number" in columns
    assert "edgar_source_url" in columns
    assert "normalized_markdown" in columns
    assert "content_hash" in columns


def test_document_chunk_columns() -> None:
    columns = DocumentChunk.__table__.c

    assert "document_id" in columns
    assert "chunk_index" in columns
    assert "chunk_text" in columns
    assert "embedding" in columns
    assert "search_vector" in columns
    assert "token_count" in columns
    assert "metadata" in columns


def test_document_chunk_uses_pgvector_and_generated_tsvector() -> None:
    columns = DocumentChunk.__table__.c

    assert columns.embedding.type.dim == 1536
    assert columns.search_vector.computed is not None
    assert "to_tsvector" in str(columns.search_vector.computed.sqltext)


def test_chat_relationships() -> None:
    assert User.threads.property.mapper.class_ is ChatThread
    assert ChatThread.messages.property.mapper.class_ is ChatMessage
    assert ChatMessage.citations.property.mapper.class_ is MessageCitation
    assert MessageCitation.chunk.property.mapper.class_ is DocumentChunk


def test_models_compile_for_postgresql() -> None:
    for table in Base.metadata.sorted_tables:
        sql = str(CreateTable(table).compile(dialect=postgresql.dialect()))

        assert sql.strip().startswith("CREATE TABLE")
