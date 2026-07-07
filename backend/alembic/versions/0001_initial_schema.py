"""initial schema — projects, documents, chunks(vector 384), findings, conversations, schedule

Revision ID: 0001_initial
Revises:
Create Date: 2024-01-10 00:00:00
"""
from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0001_initial"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # pgvector extension (image is pgvector/pgvector:pg16, extension available)
    op.execute("CREATE EXTENSION IF NOT EXISTS vector;")

    op.execute(
        """
        CREATE TABLE projects (
          id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
          name TEXT NOT NULL,
          client TEXT,
          status TEXT DEFAULT 'active',
          created_at TIMESTAMPTZ DEFAULT NOW()
        );
        """
    )

    op.execute(
        """
        CREATE TABLE documents (
          id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
          project_id UUID REFERENCES projects(id),
          filename TEXT NOT NULL,
          doc_type TEXT,
          file_path TEXT,
          ingestion_status TEXT DEFAULT 'pending',
          uploaded_at TIMESTAMPTZ DEFAULT NOW()
        );
        """
    )

    op.execute(
        """
        CREATE TABLE chunks (
          id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
          document_id UUID REFERENCES documents(id),
          chunk_text TEXT NOT NULL,
          embedding vector(384),
          page_num INTEGER,
          metadata JSONB
        );
        """
    )
    # HNSW rather than ivfflat: this index is created on an empty table, and an
    # ivfflat index built before any rows exist has degenerate (untrained)
    # cluster centroids, so with the default probes=1 most queries land in an
    # empty list and return nothing. HNSW needs no training, builds its graph
    # incrementally as rows are inserted, and gives high recall out of the box —
    # the right choice for this demo-scale corpus.
    op.execute(
        "CREATE INDEX chunks_embedding_idx ON chunks "
        "USING hnsw (embedding vector_cosine_ops);"
    )

    op.execute(
        """
        CREATE TABLE compliance_findings (
          id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
          project_id UUID REFERENCES projects(id),
          spec_doc_id UUID REFERENCES documents(id),
          submittal_doc_id UUID REFERENCES documents(id),
          parameter TEXT,
          spec_value TEXT,
          submittal_value TEXT,
          severity TEXT,
          verdict TEXT,
          note TEXT,
          created_at TIMESTAMPTZ DEFAULT NOW()
        );
        """
    )

    op.execute(
        """
        CREATE TABLE conversations (
          id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
          project_id UUID REFERENCES projects(id),
          role TEXT,
          content TEXT,
          citations JSONB,
          created_at TIMESTAMPTZ DEFAULT NOW()
        );
        """
    )

    op.execute(
        """
        CREATE TABLE schedule_activities (
          id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
          project_id UUID REFERENCES projects(id),
          task_name TEXT,
          planned_start DATE,
          planned_finish DATE,
          actual_finish DATE,
          risk_score FLOAT,
          dependency TEXT
        );
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS schedule_activities CASCADE;")
    op.execute("DROP TABLE IF EXISTS conversations CASCADE;")
    op.execute("DROP TABLE IF EXISTS compliance_findings CASCADE;")
    op.execute("DROP INDEX IF EXISTS chunks_embedding_idx;")
    op.execute("DROP TABLE IF EXISTS chunks CASCADE;")
    op.execute("DROP TABLE IF EXISTS documents CASCADE;")
    op.execute("DROP TABLE IF EXISTS projects CASCADE;")
