-- ---------------------------------------------------------------------------
-- EPC-AI initial schema (reference DDL — spec section 6).
-- The live migration is applied by Alembic:
--   docker compose exec backend alembic upgrade head
-- This file mirrors that migration for reference / manual bootstrap.
-- ---------------------------------------------------------------------------

CREATE EXTENSION IF NOT EXISTS vector;

-- Project workspace
CREATE TABLE IF NOT EXISTS projects (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  name TEXT NOT NULL,
  client TEXT,
  status TEXT DEFAULT 'active',
  created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Document registry
CREATE TABLE IF NOT EXISTS documents (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  project_id UUID REFERENCES projects(id),
  filename TEXT NOT NULL,
  doc_type TEXT,                             -- spec | submittal | rfi | schedule | minutes
  file_path TEXT,
  ingestion_status TEXT DEFAULT 'pending',   -- pending | indexing | ready | error
  uploaded_at TIMESTAMPTZ DEFAULT NOW()
);

-- RAG store — pgvector
CREATE TABLE IF NOT EXISTS chunks (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  document_id UUID REFERENCES documents(id),
  chunk_text TEXT NOT NULL,
  embedding vector(384),                     -- all-MiniLM-L6-v2 output dim
  page_num INTEGER,
  metadata JSONB
);
CREATE INDEX IF NOT EXISTS chunks_embedding_idx
  ON chunks USING ivfflat (embedding vector_cosine_ops) WITH (lists = 100);

-- Non-conformance audit trail
CREATE TABLE IF NOT EXISTS compliance_findings (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  project_id UUID REFERENCES projects(id),
  spec_doc_id UUID REFERENCES documents(id),
  submittal_doc_id UUID REFERENCES documents(id),
  parameter TEXT,
  spec_value TEXT,
  submittal_value TEXT,
  severity TEXT,                             -- CRITICAL | MAJOR | MINOR
  verdict TEXT,                              -- PASS | FAIL | REVIEW
  note TEXT,
  created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Chat history + citation tracking
CREATE TABLE IF NOT EXISTS conversations (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  project_id UUID REFERENCES projects(id),
  role TEXT,                                 -- user | assistant
  content TEXT,
  citations JSONB,
  created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Schedule risk source data
CREATE TABLE IF NOT EXISTS schedule_activities (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  project_id UUID REFERENCES projects(id),
  task_name TEXT,
  planned_start DATE,
  planned_finish DATE,
  actual_finish DATE,
  risk_score FLOAT,
  dependency TEXT
);
