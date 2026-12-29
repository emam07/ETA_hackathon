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
| Agents | LangGraph orchestrator + RAG + Compliance agent |
| LLM | OpenAI-compatible (NVIDIA NIM + Nemotron default) | Provider-agnostic; LLM_API_KEY/BASE_URL/MODEL env vars, swap providers |
| Embeddings | sentence-transformers `all-MiniLM-L6-v2` (local, 384-dim) |
| Vector DB | PostgreSQL 16 + pgvector (port 5432) |
| Cache / Queue | Redis 7 (port 6379) + Celery worker |
| Infra | Docker Compose (5 services) |

---

## One-Command Setup

```bash
# 1. Configure environment (add your LLM key)
cp .env.example .env
#   then edit .env and set LLM_API_KEY=nvapi-... (free key from build.nvidia.com).
#   Set API_AUTH_SECRET and POSTGRES_PASSWORD to private random values of
#   at least 32 characters. Generate each with:
#   py -c "import secrets; print(secrets.token_urlsafe(48))"
#   The provider is OpenAI-compatible — change LLM_BASE_URL/LLM_MODEL to point
#   at xAI Grok, OpenAI, Ollama, etc. instead. Defaults to NVIDIA NIM + Nemotron.

# 2. Build and start the full stack (postgres, redis, backend, worker, frontend)
docker compose up -d --build

# 3. Run DB migrations (first time only)
docker compose exec backend alembic upgrade head

# 4. Run focused backend regression tests
docker compose exec backend python -m unittest discover -s tests -v

# 5. Seed the demo project + ingest the 7 synthetic documents (169 chunks)
docker compose exec backend python scripts/seed_demo.py

# 6. Open the app
#    http://localhost:3000
```

> On Windows PowerShell use `Copy-Item .env.example .env` instead of `cp`.
>
> **For your team on a fresh pull:** `.env` is gitignored, so you must create
> it from `.env.example` and set `LLM_API_KEY`, `API_AUTH_SECRET`, and
> `POSTGRES_PASSWORD` before step 2 — the
> Copilot's streamed answers and the Compliance findings both need a reachable
> LLM. A free `nvapi-...` key from https://build.nvidia.com works with the
> defaults. Retrieval, citations, and the Dashboard metrics are 100% local and
> render even with no LLM key (compliance/chat generation will show a clear
> "LLM unavailable" message instead). The browser asks for the shared secret
> at sign-in; the backend keeps it in an HttpOnly, SameSite cookie. Never put
> the secret in a `VITE_*` variable or commit it. For HTTPS deployments, set
> `API_AUTH_COOKIE_SECURE=true`. Published app/database ports bind to localhost
> by default; expose them only behind an authenticated TLS reverse proxy.

---

## Verify the Stack

```bash
# Business APIs require a browser session. In the UI, sign in with API_AUTH_SECRET.
# For PowerShell/API checks, create and reuse a cookie session:
$secret = Read-Host "API_AUTH_SECRET"
$session = New-Object Microsoft.PowerShell.Commands.WebRequestSession
Invoke-RestMethod -Uri http://localhost:8000/api/auth/login -Method Post `
  -ContentType "application/json" -Body (@{ secret = $secret } | ConvertTo-Json) `
  -WebSession $session

# Backend health
curl http://localhost:8000/api/health
# -> {"status":"ok","service":"epc-ai"}

# Database readiness (pgvector + tables after migration)
Invoke-RestMethod -Uri http://localhost:8000/api/health/db -WebSession $session
# -> {"status":"ok","pgvector":true,"tables":[...],"migrated":true}

# API docs (interactive Swagger UI)
# http://localhost:8000/docs
```

The Dashboard page at `http://localhost:3000` shows live project health, compliance and schedule metrics with an AI daily briefing.

---

## Using the App

Once the stack is up, migrated and seeded (steps 1–6 above):

| Page | What it does |
|---|---|
| **Dashboard** | Health / compliance / schedule scores, open RFIs, AI daily briefing, top schedule risks |
| **Documents** | Upload PDF/DOCX/XLSX and watch ingestion status (pending → indexing → ready) with live chunk counts |
| **AI Copilot** | Ask project questions — streamed answers grounded in the indexed documents with source citation chips |
| **Compliance** | Pick a spec + a submittal + equipment type → **Run Analysis** → colour-coded findings table (CRITICAL / MAJOR / PASS), compliance score, and **Export Report** (print to PDF) |
| **Schedule Risk** | Activity risk register ranked high → low, with slipped finishes and blocked dependencies |

**Demo flow (the winning moment):** Compliance → Spec `DC-SPEC-UPS-001` + Submittal `Eaton 9395` → UPS → *Run Analysis* → CRITICAL kVA-rating deviation (1000 vs 800). Then run the Cummins generator submittal for an all-PASS contrast.

> **LLM note:** The RAG Copilot's streamed answers, the Compliance Agent's findings, and the AI briefing are generated by a live, provider-agnostic LLM (NVIDIA AI Foundry + Nemotron by default). Set `LLM_API_KEY` in `.env` (free `nvapi-...` key from build.nvidia.com). If the LLM is unreachable, retrieval and citations still work — the Copilot surfaces a clear message, compliance returns a 503, and the Dashboard briefing falls back to a deterministic summary. The LangGraph orchestrator routes every request through `POST /api/orchestrate`; inspect the live DAG at `GET /api/orchestrate/graph`.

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
| **3** | RAG Copilot (cosine search, SSE streaming, citations) | ✅ Done |
| **4** | Compliance Agent (spec vs submittal, findings table) | ✅ Done |
| **5** | Dashboard (health score, AI summary, schedule risk) | ✅ Done |
| **6** | Polish + seed + demo | ✅ Done |
