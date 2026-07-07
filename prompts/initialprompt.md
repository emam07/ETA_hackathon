Phase 2 — Document ingestion pipeline.

Full spec context is above. Build the complete document ingestion system:

BACKEND — Ingestion pipeline:
1. POST /api/projects — create project, returns project UUID
   Body: {"name": "DC Mumbai Phase 1", "client": "Reliance Data Infrastructure"}

2. POST /api/documents/upload — multipart file upload endpoint
   - Accepts PDF, DOCX, XLSX
   - Saves file to local volume: /app/uploads/{project_id}/{filename}
   - Creates document record in DB with status "pending"
   - Triggers Celery async task: ingest_document(document_id)
   - Returns: {"document_id": uuid, "status": "pending"}

3. GET /api/documents/{project_id} — list all documents with ingestion status

4. GET /api/documents/{document_id}/status — poll ingestion progress
   Returns: {"status": "pending|indexing|ready|error", "chunk_count": int}

CELERY TASK — ingest_document(document_id):
Step 1 — Parse file based on type:
   - PDF: PyMuPDF (fitz) — extract text page by page, preserve page numbers
   - DOCX: python-docx — extract paragraphs with section context
   - XLSX: openpyxl — extract row by row, each row becomes one chunk, 
     include column headers as context prefix for every row
     Example chunk: "RFI ID: RFI-031 | Date: 12 Feb 2024 | Discipline: 
     Electrical | Question: UPS installation clearance requirements..."

Step 2 — Chunk text:
   - PDF/DOCX: 500 token chunks, 100 token overlap
   - Use tiktoken for token counting (cl100k_base encoding)
   - Preserve sentence boundaries — never split mid-sentence
   - Each chunk carries metadata: {doc_id, filename, page_num, doc_type, 
     chunk_index, total_chunks}

Step 3 — Embed chunks:
   - Model: sentence-transformers all-MiniLM-L6-v2
   - Load model once at worker startup, not per task
   - Batch embed all chunks from one document together
   - Output: list of 384-dim float vectors

Step 4 — Store in pgvector:
   - Insert each chunk: chunk_text, embedding, page_num, metadata (JSONB)
   - Update document status to "ready" on success, "error" on failure
   - Log chunk count to document record

VALIDATION SCRIPT — scripts/test_ingestion.py:
After ingestion, run a manual similarity search to verify retrieval works:
   - Connect to pgvector directly
   - Embed query: "What is the required UPS backup duration?"
   - Run cosine similarity search: top 5 chunks
   - Print results: chunk_text + page_num + similarity score
   Expected: chunk from DC-SPEC-UPS-001 about "10 minutes at full load" 
   must appear in top 3 results with similarity > 0.6

Also run:
   - Query: "What is the UPS rated capacity in kVA?"
   - Query: "What RFIs are open for UPS installation?"
   - Query: "Which activities are delayed in the schedule?"
   Print all results so I can manually verify correct chunks are returned.

SEED SCRIPT — scripts/seed_demo.py:
   - Create project "DC Mumbai Phase 1"
   - Upload and ingest all 7 documents from data/ folder in this order:
     1. DC-SPEC-UPS-001.pdf (doc_type: spec)
     2. DC-SPEC-GENERATOR-001.pdf (doc_type: spec)
     3. SUBMITTAL-UPS-Eaton-9395.pdf (doc_type: submittal)
     4. SUBMITTAL-GEN-Cummins-C2000.pdf (doc_type: submittal)
     5. RFI-LOG-2024.xlsx (doc_type: rfi)
     6. PROJECT-SCHEDULE-Q1.xlsx (doc_type: schedule)
     7. MEETING-MINUTES-003.pdf (doc_type: minutes)
   - Wait for each document to reach "ready" status before ingesting next
   - Print progress: "✓ DC-SPEC-UPS-001.pdf — 47 chunks indexed"
   - At end print total: "All documents ready. Total chunks: X"

Dependencies to add to requirements.txt:
   pymupdf, python-docx, openpyxl, tiktoken, 
   sentence-transformers, celery, pgvector, 
   sqlalchemy[asyncio], asyncpg, python-multipart