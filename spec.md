# EPC-AI Project Intelligence Platform
### Lean Engineering Specification · Hackathon Build
> Version 1.0 · India Data Centre EPC Challenge

---

## 1. What We're Building & Why

India's data centre capacity will triple by 2027 (900 MW → 2,700 MW). Each hyperscale facility involves 15,000–40,000 equipment line items, 200 concurrent contractors, and thousands of commissioning test procedures. Yet **67% of Asia-Pacific EPC projects overrun schedule by 10%+** (Turner & Townsend 2024). The cause is always the same: information lives in silos.

> **CORE PROBLEM:** Specifications, RFIs, vendor submittals, schedules, and change orders exist in disconnected files. Engineers waste hours searching. Deviations reach site. Rework costs millions.

We build a single AI layer that ingests all project documents and answers two questions instantly:
- Does this vendor submittal match the specification? **(Compliance)**
- Where is this project going to fall behind, and what do we do? **(Schedule Risk)**

> **OUR THESIS:** Win the hackathon by going deep on two agents, not shallow on six. A crisp demo of Compliance + RAG beats a half-working 5-agent system every time.

---

## 2. Winning Strategy (Smart Work, Not Hard Work)

### 2.1 Focus: Two Agents, Done Well

| Agent | What It Does | Demo Wow Factor | Build Effort |
|---|---|---|---|
| **RFI Intelligence Copilot** | RAG over all project docs — specs, RFIs, submittals. Ask anything, get cited answers. | HIGH | LOW |
| **Spec Compliance Agent** | Upload vendor submittal → AI compares against spec → flags deviations with severity. | VERY HIGH | MEDIUM |
| **Risk Dashboard** | Health score + open issues + AI summary. Wires the two agents together visually. | HIGH | LOW |

> **SKIP:** Supply chain tracking, commissioning copilot, drawing CV, BIM integrations. These are scope traps that add demo time and subtract polish from what matters.

### 2.2 What Judges Will Look For

- End-to-end working flow — not mockups
- AI responses grounded in real documents with citations
- A clear business problem solved, not a tech demo
- Clean UI that makes the AI output readable
- You can answer: *"what happens when I upload a real project document?"*

---

## 3. Architecture (Minimal, Deployable)

### 3.1 System Overview

Single Docker Compose stack. No Kubernetes, no managed cloud services, no paid APIs beyond Grok.

```
[ React + Vite UI ]
        ↓  REST + SSE
[ FastAPI Backend ]
        ↓  LangGraph Orchestrator
  ┌─────────────────────────────────┐
  │   RAG Agent   │  Compliance Agent │
  └─────────────────────────────────┘
        ↓  Reads / Writes
[ PostgreSQL + pgvector ]   [ Redis ]
[ Uploaded Files (local volume) ]
```

### 3.2 Component Map

| Layer | Technology | Purpose | Free? |
|---|---|---|---|
| UI | React + Vite + Tailwind + shadcn/ui | Document upload, chat, compliance view, dashboard | ✅ Free |
| API | FastAPI (Python 3.11) | REST endpoints, SSE streaming, file handling | ✅ Free |
| Agents | LangGraph + LangChain | Orchestrator, RAG agent, Compliance agent | ✅ Free |
| LLM | xAI Grok API | Document Q&A, compliance reasoning, summaries | ~$5 total |
| Embeddings | sentence-transformers (local) | `all-MiniLM-L6-v2` via HuggingFace — runs in container | ✅ Free |
| Vector DB | pgvector on PostgreSQL | Semantic search over embedded document chunks | ✅ Free |
| Cache | Redis (Alpine) | Session state, task queue, agent memory | ✅ Free |
| Doc Parsing | PyMuPDF + Unstructured | PDF/DOCX/XLSX text extraction and chunking | ✅ Free |
| Infra | Docker Compose (5 containers) | One command brings up the entire stack | ✅ Free |

> **COST:** Total paid dependency: ~$5–15 in Grok API credits for the full hackathon. Everything else is free and self-hosted inside Docker. No AWS, no GCP, no paid vector DB.

### 3.3 Docker Compose Services

| Service | Image / Build | Port | Role |
|---|---|---|---|
| `frontend` | node:20-alpine (Vite build) | 3000 | React SPA served by Nginx |
| `backend` | python:3.11-slim (custom) | 8000 | FastAPI + LangGraph agents |
| `postgres` | pgvector/pgvector:pg16 | 5432 | Documents, embeddings, findings |
| `redis` | redis:7-alpine | 6379 | Cache + Celery broker |
| `worker` | Same as backend | — | Celery worker for async doc ingestion |

---

## 4. Agent Specifications

### 4.1 Agent 1 — RFI Intelligence Copilot (RAG)

**Purpose:** Answer any question about the project in natural language, with source citations pointing to the exact document and page.

#### Ingestion Pipeline

- Accept: PDF, DOCX, XLSX (specs, RFIs, meeting minutes, change orders, schedules)
- Parse with PyMuPDF for PDFs, python-docx for DOCX, openpyxl for XLSX
- Chunk: 500 tokens, 100-token overlap — preserves sentence context
- Embed: `all-MiniLM-L6-v2` via sentence-transformers — runs locally, zero API cost
- Store: chunk text + embedding vector + metadata (doc name, page, type) → pgvector

#### Query Flow

1. User sends natural language question
2. Backend embeds question → cosine similarity search over pgvector → top 8 chunks retrieved
3. Chunks + question assembled into Grok prompt with citation instructions
4. Grok returns answer with inline citations: `[Doc Name, Page X]`
5. Streamed back to UI via SSE — user sees answer building in real time

#### Grok Prompt Pattern

```
System:
"You are an EPC project document assistant. Answer only from the
provided context chunks. For every claim, cite the source document
and page number in [brackets]. If the answer is not in context, say so."

User:
"CONTEXT:
{chunk_1}
{chunk_2}
...

QUESTION: {user_question}"
```

---

### 4.2 Agent 2 — Specification Compliance Agent

**Purpose:** Compare a vendor submittal document against the project specification and output a structured non-conformance report.

#### Input

- Spec document (already indexed) — selected from project document library
- Vendor submittal — fresh upload (PDF/DOCX)
- Equipment category tag — e.g. UPS, Generator, PDU, CRAC, Switchgear

#### Compliance Check Flow

1. Extract key spec requirements from spec chunks (rated capacity, standard compliance, dimensions, certifications)
2. Extract claimed values from vendor submittal
3. Grok compares both sets — structured comparison, not free-form text
4. Output: JSON list of findings with severity, parameter, spec value, submittal value, verdict
5. Severity classification: `CRITICAL` (fail) / `MAJOR` (potential fail) / `MINOR` (advisory)

#### Grok Prompt Pattern — Compliance

```
System:
"You are a QA/QC compliance engineer for data centre construction.
Given specification requirements and a vendor submittal, identify every
parameter that deviates. Return ONLY valid JSON in this schema:
{
  "findings": [
    {
      "parameter": str,
      "spec_value": str,
      "submittal_value": str,
      "severity": "CRITICAL|MAJOR|MINOR",
      "verdict": "PASS|FAIL|REVIEW",
      "note": str
    }
  ]
}"

User:
"SPECIFICATION REQUIREMENTS:
{spec_chunks}

VENDOR SUBMITTAL:
{submittal_chunks}

EQUIPMENT TYPE: {category}"
```

#### Output Rendered in UI

- Color-coded findings table: 🔴 CRITICAL / 🟡 MAJOR / 🟢 PASS
- Overall compliance score (% parameters passed)
- One-click PDF export of non-conformance report
- Finding logged to project audit trail in PostgreSQL

---

### 4.3 LangGraph Orchestrator

Minimal orchestration — routes the user's intent to the right agent:

| User Intent | Routed To | How Detected |
|---|---|---|
| Ask a project question | RAG Agent | Default — all conversational queries |
| Run compliance check | Compliance Agent | User selects 'Run Compliance' action |
| View dashboard / risk summary | Risk Aggregator | Dashboard page load — reads DB, calls Grok for summary |

> **KEEP IT SIMPLE:** LangGraph here is a two-node state machine, not a complex multi-hop reasoner. Orchestrator → Agent → Response. That's enough to call it "multi-agent" and demo it cleanly.

---

## 5. Sample Data Strategy

No real project data needed. Build a synthetic but realistic dataset that makes the demo compelling. Prepare this **before writing a single line of backend code** — the demo data IS your test suite.

### 5.1 Document Set to Create

| Document | Format | Content | Used By |
|---|---|---|---|
| `DC-SPEC-UPS-001.pdf` | PDF | UPS spec: 1000 kVA, double conversion, IEC 62040-3 Class 1, MTBF >200,000h, IP42, 10min backup at full load | Compliance + RAG |
| `SUBMITTAL-UPS-Eaton-9395.pdf` | PDF | Deliberate deviations: **800 kVA** (not 1000), MTBF **150,000h**, no IP rating stated | Compliance Agent |
| `RFI-LOG-2024.xlsx` | XLSX | 50 synthetic RFIs: ID, date, discipline, question, response, status, responsible party | RAG Agent |
| `PROJECT-SCHEDULE-Q1.xlsx` | XLSX | 30 activities: switchgear delivery 3 weeks late, cooling install dependency blocked | Schedule context |
| `MEETING-MINUTES-003.pdf` | PDF | Procurement review — UPS delay, generator approval pending, action items with owners | RAG Agent |
| `DC-SPEC-GENERATOR-001.pdf` | PDF | Generator spec: 2000 kVA, Tier IV compliant, N+1 config, emissions BS3456 | Compliance + RAG |
| `SUBMITTAL-GEN-Cummins-C2000.pdf` | PDF | Generator submittal: compliant on all parameters — the **PASS scenario** | Compliance Agent |

> **PRO TIP:** Build the "bad" UPS submittal first — the compliance demo with CRITICAL deviations is your single most impressive moment. Practice demoing it so it takes under 60 seconds.

### 5.2 Creating the Data

- **UPS/Generator specs:** base on publicly available IEC 62040-3, Uptime Institute Tier IV whitepapers — reword, don't copy
- **RFI log:** generate 50 rows in Excel with Python's `Faker` library — realistic names, dates, disciplines
- **Schedule:** 30-row XLSX with task, planned start, planned finish, actual finish, lag — manually set 3–4 obvious risk rows
- **Meeting minutes:** write a 2-page Word doc from scratch — takes 20 minutes, looks authentic in demo

---

## 6. Database Schema (Minimal)

```sql
-- Project workspace
CREATE TABLE projects (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  name TEXT NOT NULL,
  client TEXT,
  status TEXT DEFAULT 'active',
  created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Document registry
CREATE TABLE documents (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  project_id UUID REFERENCES projects(id),
  filename TEXT NOT NULL,
  doc_type TEXT,          -- spec | submittal | rfi | schedule | minutes
  file_path TEXT,
  ingestion_status TEXT DEFAULT 'pending',  -- pending | indexing | ready | error
  uploaded_at TIMESTAMPTZ DEFAULT NOW()
);

-- RAG store — pgvector
CREATE TABLE chunks (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  document_id UUID REFERENCES documents(id),
  chunk_text TEXT NOT NULL,
  embedding vector(384),  -- all-MiniLM-L6-v2 output dim
  page_num INTEGER,
  metadata JSONB
);
CREATE INDEX ON chunks USING ivfflat (embedding vector_cosine_ops) WITH (lists = 100);

-- Non-conformance audit trail
CREATE TABLE compliance_findings (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  project_id UUID REFERENCES projects(id),
  spec_doc_id UUID REFERENCES documents(id),
  submittal_doc_id UUID REFERENCES documents(id),
  parameter TEXT,
  spec_value TEXT,
  submittal_value TEXT,
  severity TEXT,   -- CRITICAL | MAJOR | MINOR
  verdict TEXT,    -- PASS | FAIL | REVIEW
  note TEXT,
  created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Chat history + citation tracking
CREATE TABLE conversations (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  project_id UUID REFERENCES projects(id),
  role TEXT,       -- user | assistant
  content TEXT,
  citations JSONB,
  created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Schedule risk source data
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
```

---

## 7. API Endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| `POST` | `/api/projects` | Create project workspace |
| `POST` | `/api/documents/upload` | Upload + async ingest doc → Celery task |
| `GET` | `/api/documents/{project_id}` | List ingested documents with status |
| `POST` | `/api/chat` | RAG query → streaming SSE response |
| `POST` | `/api/compliance/run` | Trigger compliance check, return findings JSON |
| `GET` | `/api/compliance/{project_id}` | Get all findings for project |
| `GET` | `/api/dashboard/{project_id}` | Aggregated health score, open issues, AI summary |
| `GET` | `/api/documents/{id}/status` | Ingestion progress polling |

---

## 8. Build Phases (Hackathon Timeline)

> **ASSUMPTION:** 36-hour window. Adjust proportionally for 24h or 48h. Phases 1–4 are non-negotiable. Phases 5–6 only if ahead of schedule.

| Phase | Duration | Deliverable | Priority |
|---|---|---|---|
| **Phase 1: Foundations** | 3h | Docker Compose up, DB migrated, FastAPI health check, React skeleton with routing | MUST |
| **Phase 2: Document Ingestion** | 4h | Upload endpoint, PyMuPDF parsing, chunking, sentence-transformer embedding, pgvector insert. Demo: upload UPS spec → chunks appear in DB | MUST |
| **Phase 3: RAG Copilot** | 5h | Query endpoint, cosine search, Grok prompt assembly, SSE streaming, citation rendering in UI | MUST |
| **Phase 4: Compliance Agent** | 6h | Compliance endpoint, spec vs submittal prompt, JSON response parsing, findings table UI, severity badges | MUST |
| **Phase 5: Dashboard** | 3h | Health score card, open issues list, AI daily summary, schedule risk table from XLSX | SHOULD |
| **Phase 6: Polish + Seed Data** | 4h | Load all synthetic docs, fix edge cases, record demo video, practice flow. **Do not add features here.** | MUST |

### 8.1 Build Order Within Each Phase

- Backend endpoint first — test with `curl` before touching the frontend
- Frontend last — wire to working endpoint, not mocked data
- Grok prompt last — get the data pipeline working with dummy output first
- Never work on UI polish while a backend piece is broken

---

## 9. Frontend Structure

### 9.1 Page Map

| Page | Route | Key Elements |
|---|---|---|
| Dashboard | `/` | Health score gauge, compliance score, schedule risk score, AI daily summary, open issues count |
| Documents | `/documents` | Upload dropzone, document list with status badges (Indexing / Ready), type tags |
| AI Copilot | `/copilot` | Chat interface, message history, citation chips on AI responses, streaming indicator |
| Compliance | `/compliance` | Select spec + submittal, Run Analysis button, findings table with color severity, export PDF |
| Schedule Risk | `/schedule` | Upload XLSX, risk activity table, critical path highlight, AI risk commentary |

> **UI RULE:** Use shadcn/ui components throughout. Never spend time on custom CSS animations or pixel-perfect layouts. The AI output is the product — the UI is a frame around it.

---

## 10. Environment & Configuration

### 10.1 `.env` File

```env
GROK_API_KEY=xai-...
GROK_BASE_URL=https://api.x.ai/v1
DATABASE_URL=postgresql://epc:epc@postgres:5432/epcdb
REDIS_URL=redis://redis:6379/0
EMBEDDING_MODEL=all-MiniLM-L6-v2
CHUNK_SIZE=500
CHUNK_OVERLAP=100
MAX_RETRIEVAL_CHUNKS=8
GROK_MODEL=grok-4
MAX_TOKENS=2048
```

### 10.2 Free API Budget Guide

| Operation | Grok Tokens (est.) | Calls Per Demo | Total Tokens |
|---|---|---|---|
| RAG query (8 chunks + answer) | ~3,000 in + ~500 out | 10 demo queries | ~35,000 |
| Compliance analysis (full) | ~5,000 in + ~1,000 out | 3 compliance runs | ~18,000 |
| Dashboard AI summary | ~500 in + ~300 out | 5 refreshes | ~4,000 |
| **TOTAL** | — | — | **~57,000 tokens ≈ $0.50** |

> **BUDGET NOTE:** Grok at a few $/MTok input means the full hackathon including testing costs under $5. Cache Grok responses during development to avoid burning tokens on repeated tests.

---

## 11. Demo Script (Practice This Exactly)

**Total demo time: 4–5 minutes. No more. Judges see 20+ teams. Be crisp.**

| Step | Action | What Judges See | Time |
|---|---|---|---|
| 1 | Open dashboard — project "DC Mumbai Phase 1" | Health: 72%, Compliance: 68%, 3 critical open issues, AI daily briefing | 30s |
| 2 | Copilot → ask: *"What is the required UPS backup duration per spec?"* | Streaming answer: "10 minutes at full load [DC-SPEC-UPS-001, Page 3]" | 45s |
| 3 | Follow-up: *"Are there any open RFIs related to UPS installation?"* | AI pulls from RFI log: "RFI-031 raised 12 Feb, response pending [RFI-LOG-2024, Row 31]" | 30s |
| 4 | Compliance → select UPS spec + Eaton 9395 submittal → Run Analysis | Loading 5s → findings table: **2 CRITICAL, 1 MAJOR, 4 PASS** | 60s |
| 5 | Expand CRITICAL finding: kVA rating mismatch | Spec: 1000 kVA \| Submittal: 800 kVA \| Verdict: FAIL | 30s |
| 6 | Click "Export Non-Conformance Report" | PDF downloads with all findings, timestamps, project info | 15s |
| 7 | Run Generator (Cummins) compliance → all PASS | Contrast: shows system works in both directions, not just fault-finding | 30s |
| 8 | Return to Dashboard — explain business impact | "67% of projects overrun. This catches deviations before equipment reaches site." | 60s |

> **CRITICAL:** Never do a live document upload in the demo. Pre-load all documents before judging begins. Upload = slow = awkward silence = judges lose interest.

---

## 12. Explicit Cut List — Do Not Build These

Every item below is a scope trap. It adds complexity, reduces polish on what matters, and does not change the winning criteria.

| Feature | Why It's Tempting | Why to Cut It |
|---|---|---|
| User authentication / JWT | Looks "production-ready" | Judges don't log in. Seed a demo user. Skip auth entirely. |
| Supply chain geospatial tracking | Visually impressive | Data sourcing is a rabbit hole. No real shipping APIs are free. |
| Computer vision drawing comparison | Technically complex | Requires CAD files you don't have. Takes 8h minimum. Not in MVP. |
| Commissioning checklist copilot | TIA-942 sounds impressive | Indistinguishable from the RAG agent in a 5-min demo. Cut it. |
| Primavera P6 import | Enterprise-grade | P6 XML parsing is painful. XLSX schedule does the same job. |
| WebSocket real-time updates | Modern architecture | SSE streaming for chat is sufficient. Don't add complexity. |
| Multi-project switching | Platform feel | One demo project demoed well beats three demoed poorly. |

---

## 13. Repository Structure

```
epc-ai/
├── docker-compose.yml
├── .env.example
├── README.md
├── backend/
│   ├── Dockerfile
│   ├── main.py                  # FastAPI app
│   ├── agents/
│   │   ├── orchestrator.py      # LangGraph state machine
│   │   ├── rag_agent.py         # RAG query + Grok
│   │   └── compliance_agent.py
│   ├── services/
│   │   ├── ingestion.py         # Parse + chunk + embed
│   │   ├── vector_store.py      # pgvector CRUD
│   │   └── grok_client.py       # xAI Grok API wrapper (OpenAI-compatible)
│   ├── models/                  # SQLAlchemy ORM
│   ├── api/                     # Route handlers
│   └── tasks.py                 # Celery tasks
├── frontend/
│   ├── Dockerfile
│   ├── src/
│   │   ├── pages/               # Dashboard, Copilot, Compliance, Schedule
│   │   ├── components/          # shadcn wrappers, FindingsTable, ChatMessage
│   │   └── lib/api.ts           # Typed API client
│   └── vite.config.ts
├── data/
│   ├── specs/                   # Synthetic spec PDFs
│   ├── submittals/              # Vendor submittal PDFs
│   └── schedules/               # Schedule XLSX files
└── db/
    └── migrations/              # Alembic SQL migrations
```

---

## 14. One-Command Setup

```bash
# 1. Clone and configure
git clone https://github.com/emam07/epc-ai && cd epc-ai
cp .env.example .env && nano .env   # add GROK_API_KEY

# 2. Start all services
docker compose up --build

# 3. Run DB migrations (first time only)
docker compose exec backend alembic upgrade head

# 4. Seed demo data (pre-ingests all synthetic documents)
docker compose exec backend python scripts/seed_demo.py

# 5. Open app
open http://localhost:3000
```

---

## 15. Definition of Done

- [ ] Documents upload and index successfully — upload UPS spec → query returns cited answer
- [ ] RAG citations point to correct doc + page — manually verify 5 queries against source
- [ ] Compliance agent returns valid JSON findings — log raw Grok response, must parse without error
- [ ] CRITICAL finding shown for kVA mismatch — run Eaton submittal → 2 CRITICAL in findings table
- [ ] PASS shown for Cummins generator submittal — run Cummins → all green
- [ ] Dashboard loads under 2 seconds — verify via browser DevTools Network tab
- [ ] Chat streams token-by-token visibly — SSE working, no full-response delay
- [ ] Demo flows under 5 minutes — timed dry run with stopwatch, do this twice
- [ ] `docker compose up` works on a clean machine — test on a second machine or fresh Docker env

---

## 16. Pre-Submission Checklist

- [ ] All synthetic documents pre-loaded in demo environment
- [ ] Environment variables set and working
- [ ] Demo video recorded (2–3 min) as backup if live demo fails
- [ ] Architecture diagram ready (Excalidraw — 20 min max)
- [ ] Presentation deck: 5 slides — Problem / Solution / Architecture / Demo Screenshots / Business Impact
- [ ] GitHub README with one-command setup instructions
- [ ] Tested `docker compose up` on clean state
- [ ] Practiced demo script 3 times aloud

---

> **Win Condition**
>
> *Upload a bad vendor submittal. Watch AI catch a CRITICAL deviation in 10 seconds.*
>
> That moment — that's your demo. Build everything else to set up that moment.