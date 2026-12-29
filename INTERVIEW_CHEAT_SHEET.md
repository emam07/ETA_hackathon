# EPC Data Center AI — Interview Cheat Sheet

This sheet is based only on the repository implementation. It does not treat README/spec claims as facts unless the code also implements them.

## 1. PROJECT OVERVIEW

### Problem solved
- EPC project documents are scattered across PDFs and spreadsheets. Engineers need fast answers and source citations.
- It checks whether vendor submittals match specifications and flags compliance deviations.
- It aggregates schedule, RFI, compliance, and health metrics into a project dashboard.

### Tech stack
- Frontend: React 18.3.1, React DOM 18.3.1, Vite 6.0.5, TypeScript 5.7.2, Tailwind CSS 3.4.17, shadcn-style Radix UI 1.1.1, React Router 6.28.0. Exact package versions: `frontend/package.json`.
- Backend: Python 3.11, FastAPI 0.115.6, Uvicorn 0.34.0, Pydantic 2.10.4 / 2.10.4, Pydantic Settings 2.7.1.
- Database: PostgreSQL 16 with pgvector via `pgvector/pgvector:pg16`. Async SQLAlchemy 2.0.36, asyncpg 0.30.0, psycopg2-binary 2.9.10, Alembic 1.14.0, pgvector Python package 0.3.6.
- Queue/cache: Redis 7 + Celery 5.4.0, Redis Python package 5.2.1.
- LLM: Provider-agnostic OpenAI-compatible API, OpenAI Python SDK 1.59.6. Default base URL `https://integrate.api.nvidia.com/v1`; default model `nvidia/nemotron-3.5-lightning-30b-a3b`. Legacy Grok fallback: `grok-4` via `https://api.x.ai/v1`. Exact settings: `backend/config.py`, `backend/services/grok_client.py`.
- Embeddings: `sentence-transformers==3.3.1`, model `all-MiniLM-L6-v2`, local 384 dimensions.
- Agents/framework: LangGraph 0.2.60, LangChain 0.3.14, LangChain Core 0.3.29.
- Document parsing: PyMuPDF 1.25.1, python-docx 1.1.2, openpyxl 3.1.5, tiktoken 0.8.0.
- Infrastructure: Docker Compose with frontend, backend, Celery worker, PostgreSQL, Redis.

## 2. RAG PIPELINE END-TO-END

### Ingestion
- Accepted file types: `.pdf`, `.docx`, `.xlsx` in `backend/services/ingestion.py` and `/api/documents/upload`.
- PDF parser: PyMuPDF, imported as `fitz`.
- DOCX parser: `python-docx`.
- XLSX parser: `openpyxl`.
- Uploads are saved under `{uploads_dir}/{project_id}/{filename}`.

### Chunking
- Exact chunk size: 500 tokens.
- Exact overlap: 100 tokens.
- Splitter name: custom sentence-preserving chunker in `chunk_text()`; it is **not** `RecursiveCharacterTextSplitter`.
- Tokenizer: `tiktoken` encoding `cl100k_base`.
- PDF: text extracted page by page, boilerplate repeated on more than half the pages is removed, then chunks are created per page.
- DOCX: paragraphs are joined in reading order and heading context is stored.
- XLSX: one chunk per data row, with headers prefixed as `column: value`, and sheet name in metadata.
- Why 500/100: the code comments say it preserves sentence context while keeping chunks compact and uses the overlap to retain context; the exact business reason is not experimentally documented beyond the implementation.

### Embeddings
- Model: `all-MiniLM-L6-v2`.
- Dimensions: 384.
- Storage format: normalized vectors, so dot product equals cosine similarity.
- API/local: local Hugging Face/SentenceTransformers model; no embedding API is used.
- Implementation: `backend/services/embeddings.py`.

### Vector storage
- Table: `chunks`; key fields: `id`, `document_id`, `chunk_text`, `embedding vector(384)`, `page_num`, `metadata JSONB`.
- Project/document tables and compliance/conversation/schedule tables are in `backend/alembic/versions/0001_initial_schema.py`.
- Index: HNSW, not IVFFlat.
- HNSW opclass: `vector_cosine_ops`.
- Distance metric: cosine distance (`<=>`), converted to similarity with `1 - distance`.
- Index and schema implementation: `backend/alembic/versions/0001_initial_schema.py`.
- Re-ingestion deletes existing chunks for a document before inserting new ones: `backend/tasks.py`.

### Retrieval
- Default top-K: 8 chunks, configured as `max_retrieval_chunks`.
- Manual ingestion test top-K: 5 in `backend/scripts/test_ingestion.py`.
- Fixed similarity threshold: **Not implemented in code**. Retrieval returns top-K without filtering by similarity.
- Metadata filtering: project ID filtering is implemented in `similarity_search()`. It also joins `documents` to return filename/doc type. Doc-type and page metadata filters are **Not implemented**.
- Reranking: **Not implemented in code**.
- The test script checks the expected top 3 for one UPS query with similarity `> 0.6`, but this is test acceptance logic, not production retrieval filtering.

### Generation
- Exact default model: `nvidia/nemotron-3.5-lightning-30b-a3b`, configurable through environment variables.
- RAG temperature: 0.2.
- Compliance temperature: 0.0.
- Dashboard briefing temperature: 0.3.
- RAG system prompt: EPC assistant; answer only from context; cite each factual claim using `[Filename, Page X]`; say plainly if the answer is absent.
- Compliance system prompt: QA/QC engineer; compare spec and submittal like-for-like; return strict JSON; classify CRITICAL/MAJOR/MINOR and PASS/FAIL/REVIEW.
- Dashboard system prompt: project controls lead; 3-4-sentence executive briefing using supplied metrics.
- Citations: retrieved rows are rendered with filename, page, sheet, or section labels, and sent to the model plus a separate citation payload for frontend chips. Source: `backend/agents/rag_agent.py`.
- Hallucination reduction: context-only prompt, explicit “not in context” instruction, numbered source-labelled context, low RAG temperature, separate deterministic dashboard fallback, and compliance JSON validation/retry.
- No automated claim-level verification or factuality scoring is implemented.

## 3. LANGGRAPH / AGENTS

### Graph nodes
- `orchestrator` / `classify_node`: detects intent from keywords when no intent is supplied.
- `rag_agent`: embeds the question, retrieves pgvector chunks, and prepares an async SSE answer stream.
- `compliance_agent`: retrieves full spec/submittal chunks, calls the LLM, validates JSON, and returns findings.
- `risk_aggregator`: converts dashboard metrics into an executive briefing, with template fallback.
- `END`: terminates one of the three routed agent branches.

Implementation: `backend/agents/orchestrator.py` and the agent modules.

### State and flow
- State schema: `OrchestratorState(TypedDict)`, `intent`, `db`, `project_id`, `question`, `spec_doc_id`, `submittal_doc_id`, `category`, `metrics`, `response`, `error`.
- `START -> orchestrator`.
- `orchestrator` conditionally routes to `rag_agent`, `compliance_agent`, or `risk_aggregator`.
- Each agent branch ends at `END`.
- The RAG node stores the async-generator object in state, and the API drains it for SSE streaming.

### Why LangGraph
- It provides explicit state, a conditional router, named nodes, compiled graph inspection, and a clean place to add future loops.
- The code does not demonstrate LangGraph-dependent state/loop behavior beyond intent routing; plain sequential function calls could handle the current thin agents. This is an honest interview point.

### Routing / loops / HITL
- Keyword conditional routing: compliance words, dashboard/risk words, otherwise RAG.
- The graph has no loop or retry loop.
- Human-in-the-loop: **Not implemented in code**.
- Compliance one automatic JSON retry is implemented inside `compliance_agent.run_check()`, not in LangGraph.

## 4. PYTHON + ANALYTICS

### Pandas / NumPy / SQL
- Pandas: **Not implemented in code**.
- NumPy: no direct project analytics code; SentenceTransformers internally converts embeddings to NumPy in `embed_texts(..., convert_to_numpy=True)`.
- openpyxl is used for XLSX ingestion and schedule seeding.
- SQLAlchemy async/sync ORM and raw SQL are used for projects, documents, chunks, findings, conversations, and schedule activities.
- Analytics examples:
  - Compliance score: `passed / total * 100` in `_score_findings()`.
  - Health score: `0.6 * compliance_score + 0.4 * schedule_score`.
  - Schedule health: `100 * (1 - average_risk)`.
  - Open RFI count: SQL text search for status Open/Pending.
  - Schedule risk threshold: `risk_score >= 0.6`.
  - Schedule loading: `backend/scripts/seed_demo.py`.

### FastAPI endpoints
- `GET /api/health`
- `GET /api/health/db`
- `POST /api/projects`
- `GET /api/projects`
- `POST /api/documents/upload`
- `GET /api/documents/{project_id}`
- `GET /api/documents/{document_id}/status`
- `POST /api/chat`
- `POST /api/compliance/run`
- `GET /api/compliance/{project_id}`
- `GET /api/schedule/{project_id}`
- `GET /api/dashboard/{project_id}`
- `GET /api/orchestrate/graph`
- `POST /api/orchestrate`
- Interactive Swagger: `/docs`.

Exact definitions: `backend/api/routes.py` and `backend/main.py`.

### Async, background work, error handling
- FastAPI async endpoints use async SQLAlchemy and asyncpg sessions.
- CPU-bound embedding runs in `run_in_executor`.
- Blocking OpenAI SDK calls run in worker threads for RAG, compliance, and dashboard.
- Upload writes file bytes synchronously; heavy parsing/embedding runs in Celery.
- Document ingestion status flow: `pending -> indexing -> ready/error`.
- Celery broker/backend: Redis; task: `ingest_document`.
- RAG stream emits citations, tokens, errors, and done events.
- LLM provider failures become `503` in compliance/orchestrator and clear SSE error messages in RAG.
- Dashboard uses deterministic summary fallback.
- Persistent chat-turn logging is best-effort and cannot break the stream.
- Health endpoints catch DB/setup failures and return clear 503/details.

## 5. INTERVIEW ANSWERS

### Tell me about this project
"It is an EPC project intelligence platform for data-center construction. It brings specifications, submittals, RFIs, schedules, and meeting minutes into one PostgreSQL and pgvector system. The RAG copilot answers project questions with document citations, and the compliance agent compares a specification with a vendor submittal and produces severity-coded findings. A FastAPI and LangGraph backend drives a React dashboard. The embeddings and retrieval are local, and the code uses an OpenAI-compatible LLM for answer generation."

### Explain your RAG pipeline end-to-end
"When a PDF, DOCX, or XLSX is uploaded, FastAPI registers it and sends a Celery task. The task parses the file, creates 500-token chunks with 100-token overlap, embeds them locally with all-MiniLM-L6-v2 into 384-dimensional vectors, and stores them in pgvector. A question is embedded with the same model and searched against pgvector using cosine similarity, with the project ID filter. The top eight chunks are added to a strict context-only prompt, and an OpenAI-compatible model streams the answer back through SSE with filename, page, or sheet citations."

### Why pgvector and not Pinecone/FAISS/Chroma?
"I chose pgvector because it keeps documents, chunks, metadata, findings, conversations, and schedule records in one PostgreSQL database. That avoids another managed service and lets SQL and vector search use the same transaction system and project filtering. PostgreSQL 16 with pgvector is in Docker, and HNSW gives cosine search without separate cluster training. Pinecone would be more managed, while FAISS or Chroma would add another storage system and extra operational complexity. This project is demo/small scale, so the integrated design is simpler."

### How do you handle hallucination?
"The RAG prompt allows only provided context and requires citations. If no chunks are retrieved, the system says to ingest documents rather than inventing an answer. The model uses low temperature and source-labelled chunks, and the UI receives live citation objects separately from the generated text. Compliance uses 0 temperature and validates/repairs JSON, while dashboard text falls back to a deterministic summary. There is no post-generation factuality verifier, so I would be honest that the current system reduces hallucination but does not mathematically eliminate it."

### What was the biggest technical challenge and how did you solve it?
"The biggest implemented challenge was keeping JSON compliance output reliable while handling streaming and blocking SDK calls. The compliance prompt is strict, but models can wrap JSON in prose or make delimiter mistakes. I added JSON fence extraction, conservative repair for trailing/missing commas, enum normalization, and one strict retry. I also moved blocking LLM calls off the FastAPI event loop and gave the RAG stream a worker-thread-to-async-queue bridge, so the API remains responsive."

### How will you scale this for 10,000 PDFs?
"I would keep the existing asynchronous pattern but make it stronger: partition ingestion workers, use a retry/dead-letter strategy, and batch or queue 10,000 documents instead of one seed loop. I would add ingestion idempotency and document/revision IDs, monitor queue depth and failures, and index HNSW after bulk loading or tune the index and PostgreSQL. Retrieval should add similarity thresholds, metadata and tenant filters, reranking, and query caching. I would move local embeddings and worker replicas to dedicated resources, and the LLM calls to rate-limited providers. At much larger scale, I would shard or move to a managed vector store if PostgreSQL/pgvector stops meeting latency and recall requirements."

## 6. WEAK POINTS

### 1. No similarity threshold
- Weakness: the current RAG returns top eight chunks even if none is relevant.
- Honest answer: "The implementation does not filter by a similarity threshold. It always returns top-K, and the one 0.6 check exists only in the ingestion test. I would add a configurable threshold and a fallback message for low-confidence retrieval."

### 2. No reranking
- Weakness: cosine search is the only retrieval stage.
- Honest answer: "There is no cross-encoder reranking in this code. Top-K cosine search is suitable for the demo, but for larger corpora I would add a cross-encoder or late retrieval reranker before generation."

### 3. PDF chunk size lacks exact empirical validation
- Weakness: 500/100 is configured but no benchmark shows it is optimal.
- Honest answer: "The chunk size was chosen to preserve context and keep prompts manageable. It has no retrieval benchmark in production code. I would tune it against labeled EPC questions and chunk-level recall."

### 4. LangGraph is relatively thin
- Weakness: it mainly routes to existing agents; no multi-hop loop or agent memory.
- Honest answer: "LangGraph is a real compiled state graph on the request path, but the current graph is intentionally minimal. It does not have reflection loops or human approval. I would add loops only if retrieval or compliance needed corrective steps."

### 5. No human-in-the-loop approval
- Weakness: compliance findings are generated directly and persisted.
- Honest answer: "There is no approval workflow. The UI shows findings, but a reviewer cannot formally approve or reject them in the current schema."

### 6. No authentication or authorization
- Weakness: endpoints accept project IDs and do not enforce user roles or tenant isolation.
- Honest answer: "The demo has no authentication. Before production, I would add JWT/OIDC, project-level authorization, and tenant-aware database filters."

### 7. No conversation memory beyond persisted turns
- Weakness: chat does not load prior conversations into the RAG prompt. `conversations` records turns but the chat endpoint only sends the current question.
- Honest answer: "It persists conversation history, but the RAG path is stateless. It does not use prior turns for context or query rewriting. I would add bounded chat history or a separate memory query."

### 8. Compliance uses full document chunks, not vector retrieval
- Weakness: compliance fetches up to 60 chunks per document and truncates joined text to 8,000 characters per document.
- Honest answer: "Compliance is not chunk-search based. It uses ordered document chunks and sends the head of each document, limited to 8,000 characters. It can miss requirements that appear later, so I would add targeted parameter retrieval and evidence-preserving chunk selection."

### 9. Pandas analytics is absent
- Weakness: Excel analytics is done with openpyxl and SQL; there is no Pandas/NumPy analytical pipeline.
- Honest answer: "Pandas and NumPy are not core dependencies. openpyxl loads schedule rows and SQL computes dashboard metrics. For larger analytics, I would add Pandas or a warehouse and state that separately."

### 10. No automated full test suite
- Weakness: only `backend/scripts/test_ingestion.py` is present as a repository test script. No pytest suite or unit tests are implemented.
- Honest answer: "There is a retrieval acceptance script, but no full automated test suite. I would add tests for parsers, chunk overlap, vector search, JSON repair, API failures, and graph routing."

### 11. Redis cache/session state is not used
- Weakness: Redis is configured as Celery broker/backend, but no application cache or agent session memory is implemented.
- Honest answer: "Redis is used for Celery, not as an application cache or conversational memory. The implementation does not cache embeddings or dashboard queries."

### 12. Production concerns
- Weakness: frontend is served in Vite development mode, backend reload is enabled, local volumes store uploads, no API key auth, and no horizontal worker autoscaling.
- Honest answer: "This is a Docker Compose hackathon deployment. I would add a built frontend/Nginx image, production Uvicorn settings, object storage, TLS, secrets management, backups, observability, and autoscaling for a real production deployment."
