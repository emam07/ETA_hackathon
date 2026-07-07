# EPC-AI · Project Intelligence Platform

An AI layer for data-centre EPC projects that ingests all project documents and answers two questions instantly:

- **Compliance** — does this vendor submittal match the specification?
- **Schedule Risk** — where is this project going to fall behind, and what do we do?

Built for the India Data Centre EPC hackathon. Two agents done well: an **RFI Intelligence Copilot** (RAG with citations) and a **Specification Compliance Agent** (spec vs submittal deviation detection).

---

## Stack

| Layer | Tech |
|---|---|
| Frontend | React + Vite + Tailwind + shadcn/ui (port 3000) |
| Backend | FastAPI · Python 3.11 (port 8000) |
| Agents | LangGraph + LangChain + xAI Grok |
| Embeddings | sentence-transformers `all-MiniLM-L6-v2` (local, 384-dim) |
| Vector DB | PostgreSQL 16 + pgvector (port 5432) |
| Cache / Queue | Redis 7 (port 6379) + Celery worker |
| Infra | Docker Compose (5 services) |

---

## One-Command Setup

```bash
# 1. Configure environment (add your GROK_API_KEY)
cp .env.example .env
#   then edit .env and set GROK_API_KEY=xai-...

# 2. Build and start the full stack (postgres, redis, backend, worker, frontend)
docker compose up --build

# 3. Run DB migrations (first time only, in a second terminal)
docker compose exec backend alembic upgrade head

# 4. Seed the demo project + register synthetic documents
docker compose exec backend python scripts/seed_demo.py

# 5. Open the app
#    http://localhost:3000
```

> On Windows PowerShell use `Copy-Item .env.example .env` instead of `cp`.

---

## Verify the Stack

```bash
# Backend health
curl http://localhost:8000/api/health
# -> {"status":"ok","service":"epc-ai"}

# Database readiness (pgvector + tables after migration)
curl http://localhost:8000/api/health/db
# -> {"status":"ok","pgvector":true,"tables":[...],"migrated":true}

# API docs (interactive Swagger UI)
# http://localhost:8000/docs
```

The Dashboard page at `http://localhost:3000` shows live project health, compliance and schedule metrics with an AI daily briefing.

---

## Using the App

Once the stack is up, migrated and seeded (steps 1–5 above):

| Page | What it does |
|---|---|
| **Dashboard** | Health / compliance / schedule scores, open RFIs, AI daily briefing, top schedule risks |
| **Documents** | Upload PDF/DOCX/XLSX and watch ingestion status (pending → indexing → ready) with live chunk counts |
| **AI Copilot** | Ask project questions — streamed answers grounded in the indexed documents with source citation chips |
| **Compliance** | Pick a spec + a submittal + equipment type → **Run Analysis** → colour-coded findings table (CRITICAL / MAJOR / PASS), compliance score, and **Export Report** (print to PDF) |
| **Schedule Risk** | Activity risk register ranked high → low, with slipped finishes and blocked dependencies |

**Demo flow (the winning moment):** Compliance → Spec `DC-SPEC-UPS-001` + Submittal `Eaton 9395` → UPS → *Run Analysis* → CRITICAL kVA-rating deviation (1000 vs 800). Then run the Cummins generator submittal for an all-PASS contrast.

> **LLM note:** The RAG Copilot, Compliance Agent, and AI briefing call the xAI Grok API. If the team has no credits (HTTP 403), retrieval and citations still work — the Copilot surfaces a clear message, and the Dashboard briefing falls back to a deterministic summary. Add credits and retry to enable full generation.

---

## Synthetic Demo Data (Phase 0)

Realistic project documents are generated into `data/`:

| File | Type | Purpose |
|---|---|---|
| `data/specs/DC-SPEC-UPS-001.pdf` | UPS spec | 1000 kVA, IEC 62040-3, MTBF >200,000h, IP42, 10 min backup |
| `data/specs/DC-SPEC-GENERATOR-001.pdf` | Generator spec | 2000 kVA, Tier IV, N+1, BS 3456 |
| `data/submittals/SUBMITTAL-UPS-Eaton-9395.pdf` | Submittal | **Deliberate deviations** — 800 kVA, MTBF 150,000h, no IP, 94% |
| `data/submittals/SUBMITTAL-GEN-Cummins-C2000.pdf` | Submittal | Fully compliant — the PASS scenario |
| `data/schedules/PROJECT-SCHEDULE-Q1.xlsx` | Schedule | 30 activities, 4 flagged delays |
| `data/rfi/RFI-LOG-2024.xlsx` | RFI log | 50 RFIs incl. RFI-031 (UPS clearance, OPEN) |
| `data/minutes/MEETING-MINUTES-003.pdf` | Minutes | Procurement review, 15 Jan 2024, action items |

Regenerate them any time:

```bash
py scripts/generate_data.py     # Windows (py launcher)
python scripts/generate_data.py # macOS/Linux
```

Requires `reportlab`, `openpyxl`, `Faker` (`pip install reportlab openpyxl Faker`).

---

## Repository Structure

```
epc-ai/
├── docker-compose.yml
├── .env.example
├── README.md
├── backend/
│   ├── Dockerfile
│   ├── main.py                  # FastAPI app + /api/health
│   ├── config.py                # settings via python-dotenv / pydantic
│   ├── database.py              # async SQLAlchemy engine + session
│   ├── celery_app.py            # Celery app (Redis broker)
│   ├── tasks.py                 # Celery tasks (ingestion — Phase 2)
│   ├── alembic.ini
│   ├── alembic/                 # migration env + versions
│   ├── agents/                  # orchestrator, rag_agent, compliance_agent
│   ├── services/                # ingestion, vector_store, grok_client
│   ├── models/                  # SQLAlchemy ORM (6 tables)
│   ├── api/                     # route handlers
│   └── scripts/seed_demo.py     # demo seeding
├── frontend/
│   ├── Dockerfile
│   ├── package.json
│   ├── vite.config.ts
│   └── src/
│       ├── pages/               # Dashboard, Documents, Copilot, Compliance, Schedule
│       ├── components/          # Sidebar + shadcn/ui wrappers
│       └── lib/api.ts           # typed API client
├── data/
│   ├── specs/  submittals/  schedules/  rfi/  minutes/
├── scripts/generate_data.py     # Phase 0 synthetic data generator
└── db/migrations/               # reference SQL (Alembic is source of truth)
```

---

## Build Phases

| Phase | Deliverable | Status |
|---|---|---|
| **0** | Synthetic demo data | ✅ Done |
| **1** | Docker Compose up, DB migrated, health check, React skeleton + routing | ✅ Done |
| **2** | Document ingestion (parse → chunk → embed → pgvector) | ✅ Done |
| **3** | RAG Copilot (cosine search, Grok, SSE streaming, citations) | ✅ Done |
| **4** | Compliance Agent (spec vs submittal, findings table) | ✅ Done |
| **5** | Dashboard (health score, AI summary, schedule risk) | ✅ Done |
| **6** | Polish + seed + demo | ✅ Done |
