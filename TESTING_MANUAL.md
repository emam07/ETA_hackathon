# EPC-AI · Manual Testing & System Walkthrough

> How to bring the system up, what each file does, what each page should show,
> and exactly what answers/numbers to expect so you can verify the system is
> working by hand in the browser. Every expected value below was read from the
> actual source documents and from a live run of the stack.

---

## 0. What this system is (30-second orientation)

The platform ingests the documents of a data-centre EPC project, chunks them,
embeds them into a vector database, and then answers two questions:

1. **RAG Copilot** — "Ask any question about the project" → answers grounded in
   the indexed docs, with source citations like `[DC-SPEC-UPS-001.pdf, Page 5]`.
2. **Spec Compliance Agent** — "Pick a spec + a vendor submittal → Run Analysis"
   → a colour-coded non-conformance report (CRITICAL / MAJOR / PASS).

A **Dashboard** wires both together (health score, compliance score, schedule
risk, open RFIs, AI daily briefing). There is one demo project:
**"DC Mumbai Phase 1"** (client: Reliance Data Infrastructure).

The AI text generation (answers, compliance findings, briefing) is supplied by
an **OpenAI-compatible LLM — provider-agnostic**. The default deployment uses the
**NVIDIA AI Foundry** (base `https://integrate.api.nvidia.com/v1`, key
`nvapi-...` from build.nvidia.com) with model **`nvidia/nemotron-3.5-lightning-30b-a3b`**.
Swap providers with three env
vars in `.env`: `LLM_API_KEY`, `LLM_BASE_URL`, `LLM_MODEL` (xAI Grok, OpenAI,
Ollama, etc. all work). Legacy `GROK_*` vars are a fallback when `LLM_API_KEY`
is empty. Retrieval, citations, metrics and the schedule/risk tables are 100%
local and work with or without the LLM. A **real LangGraph orchestrator** routes
each request to the RAG, Compliance, or Dashboard agent.

---

## 0b. Sign in before testing API/UI features

The browser and all business API routes require a shared-secret session. Set
`API_AUTH_SECRET` in `.env` to a private value of at least 32 characters; do not
put it in a `VITE_*` setting or commit it. The browser presents a sign-in form
and keeps the resulting session in an HttpOnly, SameSite cookie. The liveness
endpoint `/api/health` remains public; other `/api` routes require that cookie.
For automated regression checks run:

```powershell
docker compose exec backend python -m unittest discover -s tests -v
```

Uploads are limited to 25 MB, checked against their declared format, and Office
archives are bounded before parsing. The PDF/DOCX/XLSX type field accepts only
the documented values.

---

## 1. The 7 synthetic demo documents

All live in `data/`. They are the entire test suite — the demo IS these files.

### Specs (the source of truth the compliance agent compares against)

| File | Type | Pages | Key facts it states | Role |
|---|---|---|---|---|
| `data/specs/DC-SPEC-UPS-001.pdf` | spec | 13 | **Rated capacity 1000 kVA** (kVA = kW); **MTBF > 200,000 h**; **Ingress protection IP42**; **Overall efficiency > 96%** at 100% load (double-conversion); **10 minutes backup at full rated load**; N+1 redundant; IEC 62040-3. | Compliance + RAG. This is the **"good" spec**. |
| `data/specs/DC-SPEC-GENERATOR-001.pdf` | spec | 6 | **Rated capacity 2000 kVA** (prime/standby); **MTBF > 180,000 h**; **US EPA Tier IV** emissions; **N+1** redundancy; BSS 3456. | Compliance + RAG. |

### Submittals (vendor proposals the compliance agent judges)

| File | Type | Pages | Declared values | Role |
|---|---|---|---|---|
| `data/submittals/SUBMITTAL-UPS-Eaton-9395.pdf` | submittal | 7 | **800 kVA** (offered — note 1); **> 94% efficiency** at 100% load (note 2); **MTBF 150,000 h** (note 3); **Ingress protection: "Not stated (dev.)"** — the IP42 cell is empty. The submittal *acknowledges* the spec on every line but its **Declared Value** column deviates. | The **"bad" submittal** — the compliance demo's winning moment. |
| `data/submittals/SUBMITTAL-GEN-Cummins-C2000.pdf` | submittal | 7 | 2000 kVA **Compliant**; US EPA Tier IV **Compliant**; N+1 **Compliant**; MTBF exceeding > 180,000 h based on installed fleet — **Compliant on all parameters**. | The **all-PASS contrast** submittal. |

### The other docs (RAG context only)

| File | Type | Rows/pp | Contents | Role |
|---|---|---|---|---|
| `data/rfi/RFI-LOG-2024.xlsx` | rfi | 50 rows | Columns: `rfi_id, date_raised, discipline, question, response, status, responsible_party, due_date`. **8 of the 50 are OPEN/Pending.** First open = **RFI-007** (Mechanical, condensate drain routing for cooling unit 2, response pending, owner Schneider CRAC, due 2 Feb 2024). RFI-031 (UPS installation clearance) is also relevant. | RAG — proves the copilot reads spreadsheets row-by-row. |
| `data/schedules/PROJECT-SCHEDULE-Q1.xlsx` | schedule | 30 rows, sheet "Q1 Schedule" | Columns: `task_id, task_name, planned_start, planned_finish, actual_finish, lag_days, risk_score, dependency`. **10 activities have risk ≥ 0.6.** Top 5: Switchboard delivery **0.92**, CRAC install **0.85**, UPS procurement & delivery **0.78**, Generator vendor approval **0.74**, Generator commissioning **0.60**. | Dashboard schedule-risk table + `/api/schedule`. |
| `data/minutes/MEETING-MINUTES-003.pdf` | minutes | 5 pp | Procurement review dated 15 Jan 2024 — UPS delay, generator approval pending, action items with owners. | RAG — narrative Q&A context. |

### What ingestion turns each file into

- **PDF / DOCX** → chunks of ≤500 tokens, 100-token overlap, **sentence-preserving**,
  per-page (so `page_num` survives). Boilerplate headers/footers stripped on 2+ pp docs.
- **XLSX** → **one chunk per data row**, with the column headers prefixed, e.g.
  `"rfi_id: RFI-007 | date_raised: 19 Jan 2024 | discipline: Mechanical | question: Advise condensate drain routing…"`.
  All sheets processed; first non-empty row is the header.
- Every chunk is embedded locally with `all-MiniLM-L6-v2` (384-dim) and stored in **pgvector**.

### Expected chunk counts (verbatim from a live seed run)

```
DC-SPEC-UPS-001.pdf          30 chunks
DC-SPEC-GENERATOR-001.pdf    11 chunks
SUBMITTAL-UPS-Eaton-9395.pdf 16 chunks
SUBMITTAL-GEN-Cummins-C2000  15 chunks
RFI-LOG-2024.xlsx            50 chunks
PROJECT-SCHEDULE-Q1.xlsx    37 chunks
MEETING-MINUTES-003.pdf     10 chunks
                            -------
TOTAL                       169 chunks
```

If your Documents page shows these counts per file, ingestion is healthy.

---

## 2. Bring the stack up (one command)

```powershell
# 1. Configure env (the .env already exists with an LLM key set)
Copy-Item .env.example .env    # only if .env is missing

# 2. Start everything
docker compose up -d --build

# 3. (first run only) apply DB migrations
docker compose exec backend alembic upgrade head

# 4. (first run only) ingest all 7 demo docs + 30 schedule rows
docker compose exec backend python scripts/seed_demo.py

# 5. open the app
#    http://localhost:3000
```

On first open, sign in with the `API_AUTH_SECRET` from your local `.env`.
`API_AUTH_COOKIE_SECURE=true` is required when the app is served over HTTPS.

Expected from `seed_demo.py` (the last line tells you the system is ready):
```
✓ DC-SPEC-UPS-001.pdf — 30 chunks indexed
✓ DC-SPEC-GENERATOR-001.pdf — 11 chunks indexed
✓ SUBMITTAL-UPS-Eaton-9395.pdf — 16 chunks indexed
✓ SUBMITTAL-GEN-Cummins-C2000.pdf — 15 chunks indexed
✓ RFI-LOG-2024.xlsx — 50 chunks indexed
✓ PROJECT-SCHEDULE-Q1.xlsx — 37 chunks indexed
✓ MEETING-MINUTES-003.pdf — 10 chunks indexed
All documents ready. Total chunks: 169
```

> If Docker Desktop is not running, `docker compose` will say "cannot find the
> file dockerDesktopLinuxEngine". Start Docker Desktop, wait, retry.

---

## 3. Verify the stack before touching the UI

The API examples below require a signed-in session except for `/api/health`.
Sign in through the browser first, or use an authenticated PowerShell web
session for direct API calls.

Open a PowerShell and run these. Every one has an expected value to compare against.

```powershell
# Plain health
curl http://localhost:8000/api/health
#  EXPECT: {"status":"ok","service":"epc-ai"}

# DB + pgvector + required tables
curl http://localhost:8000/api/health/db
#  EXPECT: status ok, "pgvector":true, "migrated":true,
#          tables include: chunks, compliance_findings, conversations,
#          documents, projects, schedule_activities

# Demo project exists (one project: DC Mumbai Phase 1)
curl http://localhost:8000/api/projects
#  EXPECT: one object, name "DC Mumbai Phase 1", client "Reliance Data Infrastructure"

# 7 documents indexed
curl http://localhost:8000/api/documents/<PROJECT_ID>
#  EXPECT: seven rows; statuses all "ready"; chunk counts as in §1.

# Dashboard aggregates (retrieval + metrics, all local)
curl http://localhost:8000/api/dashboard/<PROJECT_ID>
#  EXPECT (with NO compliance run yet):
#    health_score       82      (0.6*compliance 100 + 0.4*schedule 55)
#    compliance_score   100      (no findings yet = neutral 100)
#    schedule_score     55      (avg risk ~0.45 → 100*(1-0.45))
#    open_rfis          8
#    at_risk_activities 10
#    top_risk_activities[0].task_name = "Main LV switchboard delivery" (risk 0.92)
#    briefing           either AI text (if LLM up) or a deterministic fallback
#                        paragraph starting "0 critical compliance deviation(s)…"

# RAG retrieval + citations (local half ALWAYS works)
curl -N -X POST http://localhost:8000/api/chat `
  -H "Content-Type: application/json" `
  -d '{\"project_id\":\"<PROJECT_ID>\",\"question\":\"What is the required UPS backup duration per spec?\"}'
#  EXPECT: first SSE event {"type":"citations",...} whose top hit is
#          "DC-SPEC-UPS-001.pdf, Page 5" with similarity ≈ 0.768.
#          Then {"type":"token",...} streaming the answer (if LLM up), OR
#          {"type":"error",...} if the LLM key has no credits —
#          citations are still returned either way.
```

> Replace `<PROJECT_ID>` with the `id` from `/api/projects` (it is stable across
> runs; the demo project is `ee602050-3962-4f40-8a48-3f17a14cc64c` on this machine).

---

## 4. Page-by-page browser walkthrough

Open **http://localhost:3000**. The sidebar has 5 pages.

### 4.1 Dashboard `/`

What you should see:

- **Health Score 82%** (amber) — weighted 0.6×compliance + 0.4×schedule.
- **Compliance Score 100%** (amber/emerald) — until you run a compliance check
  there are 0 critical / 0 major, so the score sits at 100.
- **Schedule Health 55%** (amber) — 10 activities at risk.
- **Documents 7** — 8 open RFIs as the sub-line.
- **AI Daily Briefing** — a short paragraph. If the LLM is reachable it is
  generated; if blocked, the deterministic template reads
  *"0 critical compliance deviation(s) require attention, 8 RFI(s) remain open,
  and 10 schedule activity(ies) are flagged high-risk…"*.
- **Top Schedule Risks** table — five rows, highest risk first:
  1. Main LV switchboard delivery — 92%
  2. Cooling install (CRAC units) — 85%
  3. UPS procurement & delivery — 78%
  4. Generator vendor approval — 74%
  5. IST / handover row (≈60–65%)

**Manual checks:** do the four metric tiles match the numbers in §3? Is the top
risk "Main LV switchboard delivery"? Does the briefing mention critical deviations,
open RFIs and schedule risks?

### 4.2 Documents `/documents`

What you should see:
- Seven rows with type tags (spec ×2, submittal ×2, rfi, schedule, minutes),
  all status **Ready** (green), and the chunk counts from §1 (30/11/16/15/50/37/10).

What you can do here:
- **Upload a new file** (PDF/DOCX/XLSX, ≤ the supported types). Pick a doc type
  from the dropdown, drop the file, watch the row flip
  `pending → indexing → ready` with a live chunk count.
- Compare the resulting chunk count to §1 expectations — if you re-upload one of
  the demo files you should get roughly the same count (the task deletes prior
  chunks for that doc first, so re-ingest is safe).

**Manual check:** upload a fresh copy of `MEETING-MINUTES-003.pdf` as type
`minutes`; expect ~10 chunks and a final Ready badge.

### 4.3 AI Copilot `/copilot`

Ask questions; answers stream in token-by-token; every assistant message carries
**citation chips** (filename + page) with a tooltip showing similarity.

**Try these four questions and verify the answers against the source docs:**

| Question | Expected top citation | Expected answer / source |
|---|---|---|
| *What is the required UPS backup duration per spec?* | `DC-SPEC-UPS-001.pdf, Page 5` (sim ≈ 0.768) | "10 minutes at full rated load" — Clause 11 of the UPS spec. |
| *Are there any open RFIs related to UPS installation?* | `RFI-LOG-2024.xlsx` rows | Mentions the open UPS-installation RFI(s) (RFI-031 / clearance) with response pending. |
| *What MTBF does the UPS specification require?* | `DC-SPEC-UPS-001.pdf` (Clause 10) | "> 200,000 hours" demonstrated MTBF. |
| *Summarise the key action items from the procurement review.* | `MEETING-MINUTES-003.pdf` | UPS delay, generator approval pending, owners from the 15 Jan 2024 minutes. |

**Manual checks:**
- Citations appear *before* the answer streams (the `citations` event is sent first).
- Hover a chip → tooltip shows a similarity number.
- Ask a question the docs can't answer (e.g. *"What is the capital of France?"*)
  → the assistant should say the answer is not in the context, not invent one.
- If the LLM key is blocked: the answer bubble shows an amber error banner, but
  **the citation chips are still rendered** — that proves retrieval works.

### 4.4 Compliance `/compliance`

This is the headline demo.

**The "bad" submittal run (should show CRITICAL):**
1. Specification = `DC-SPEC-UPS-001.pdf`
2. Submittal = `SUBMITTAL-UPS-Eaton-9395.pdf`
3. Equipment Type = `UPS`
4. Click **Run Analysis**.

Expected findings (the agent compares the submittal's **Declared Value** to the
spec; the submittal itself acknowledges the spec on each line, so the comparison
is Declared-vs-spec):

| Parameter | Spec value | Submittal value | Severity | Verdict |
|---|---|---|---|---|
| Rated capacity | 1000 kVA | 800 kVA | **CRITICAL** | **FAIL** |
| Reliability (MTBF) | > 200,000 h | 150,000 h | CRITICAL or MAJOR | FAIL/REVIEW |
| Overall efficiency | > 96% at 100% load | > 94% at 100% load | MAJOR | FAIL/REVIEW |
| Ingress protection | IP42 (stated) | not stated | MAJOR | REVIEW |
| Backup / autonomy | 10 min at full load | (matches) | MINOR | PASS |
| Topology / N+1 | online double conv, N+1 | (matches) | MINOR | PASS |
| … | … | … | … | … |

Plus "Compliance Score" tile = % parameters with verdict PASS, and
**Critical / Major / Passed** count tiles.

**The "good" submittal run (should be all green):**
1. Specification = `DC-SPEC-GENERATOR-001.pdf`
2. Submittal = `SUBMITTAL-GEN-Cummins-C2000.pdf`
3. Equipment Type = `Generator`
4. Run Analysis.

Expected: every parameter **PASS** — 2000 kVA Compliant, US EPA Tier IV Compliant,
N+1 Compliant, MTBF exceeding > 180,000 h. Compliance Score should be high
(90–100%) with 0 critical.

**Manual checks:**
- The findings table renders with 🔴/🟡/🟢 severity badges and PASS/FAIL/REVIEW verdict chips.
- The "Compliance Score" equals `PASS / total × 100`.
- **Export Report** button → opens the browser print dialog; choosing "Save as
  PDF" downloads the non-conformance report (the controls are `print:hidden`).
- Re-running the same pair **replaces** the prior findings (deletes old rows for
  that spec+submittal pair first), it does not duplicate.
- The findings are persisted: refresh the page and `/compliance` re-loads them
  (`GET /api/compliance/{pid}`).

### 4.5 Schedule Risk `/schedule`

What you should see: the 30 schedule activities ranked by `risk_score` descending.
The top rows are the 10 high-risk ones (≥ 0.6): switchboard delivery 0.92, CRAC
install 0.85, UPS procurement 0.78, generator vendor approval 0.74, generator
commissioning 0.60, busway 0.65, BMS integration 0.65, IST 0.65, handover 0.65,
containment 0.60. Each row shows planned/actual finish and its blocking dependency.

**Manual checks:** is the highest-risk row "Main LV switchboard delivery"? Are
the dependencies populated (e.g. CRAC install depends on "Chilled water piping")?

---

## 5. API endpoints reference (what each does)

| Method | Endpoint | Purpose | Verify with |
|---|---|---|---|
| GET | `/api/health` | Process alive | curl in §3 |
| POST | `/api/auth/login` | Exchange the shared secret for an HttpOnly session cookie | Browser sign-in |
| GET | `/api/auth/session` | Check whether the session is valid | Browser startup |
| POST | `/api/auth/logout` | Clear the session cookie | Sidebar sign-out |
| GET | `/api/health/db` | DB + pgvector + all tables migrated | curl in §3 |
| POST | `/api/projects` | Create a project workspace | seed_demo creates the demo project |
| GET | `/api/projects` | List projects (UI uses first as demo project) | curl in §3 |
| POST | `/api/documents/upload` | Multipart upload: `project_id`, optional `doc_type`, `file`. Saves to `uploads/{pid}/{filename}`, registers `pending` doc, fires Celery `ingest_document` task. | Documents page upload |
| GET | `/api/documents/{project_id}` | List docs with status + chunk count | Documents page |
| GET | `/api/documents/{id}/status` | Ingestion progress polling (`pending\|indexing\|ready\|error`, chunk_count) | UI 2s polling |
| POST | `/api/chat` | RAG query → **SSE stream**: `citations` first, then `token` deltas, then `done`; `error` if LLM unreachable. Conversation logged after stream. | Copilot page |
| POST | `/api/compliance/run` | Spec-vs-submittal → JSON findings; persists (replaces prior pair) + summary score. 503 if LLM blocked. | Compliance page |
| GET | `/api/compliance/{project_id}` | All persisted findings for a project, newest first | Compliance page on load |
| GET | `/api/schedule/{project_id}` | Schedule activities, highest risk first | Schedule page |
| GET | `/api/dashboard/{project_id}` | Aggregated health: compliance score, schedule score, open RFIs, top risks, AI briefing (falls back to template if LLM blocked) | Dashboard page |
| POST | `/api/orchestrate` | **Unified LangGraph entrypoint.** Body `{project_id, intent?, question?, spec_doc_id?, submittal_doc_id?, category?, metrics?}`. Intent auto-detected if absent. `intent=rag` → SSE stream identical to `/api/chat`; `intent=compliance` → `{findings, summary}`; `intent=dashboard` → `{briefing}`. The real multi-agent graph routes the request. | New — demo this to show multi-agent routing |
| GET | `/api/orchestrate/graph` | Returns the compiled graph's nodes + edges (debug), so you can SEE the multi-agent DAG. | curl `http://localhost:8000/api/orchestrate/graph` |

---

## 6. How answers are built (so you know what to trust)

**RAG Copilot flow** (`backend/agents/rag_agent.py`):
1. Embed the question locally (`services/embeddings.py`, runs in a thread).
2. Cosine search pgvector for the top-8 chunks (`services/vector_store.py`).
3. Emit them as `citations` immediately.
4. Build a prompt: "Answer ONLY from context, cite as `[Filename, Page X]`".
5. Stream the LLM answer token-by-token (LLM offloaded to a worker thread so
   the event loop never blocks). If the LLM errors, emit one `error` event and
   stop — citations already sent remain visible.

So: **citations are always real and local; only the prose answer depends on the
LLM.** If you see citation chips but an amber error banner, retrieval is working
and the only thing missing is text generation.

**Compliance flow** (`backend/agents/compliance_agent.py`):
1. Pull the spec doc's chunks and the submittal doc's chunks in reading order
   (`get_document_chunks`, ordered by `chunk_index`).
2. Assemble a strict JSON-only prompt ("Return ONLY valid JSON in this schema").
3. Parse defensively — `_extract_json` handles ```json fences and stray prose.
4. `normalise_findings` clamps severity/verdict to the known enums and drops
   malformed rows. **PASS parameters are included too**, so the report is complete.
5. Persists findings, computes `compliance_score = PASS / total × 100`.

**Dashboard** (`GET /api/dashboard`): reads compliance findings + schedule
activities + counts `chunks` whose text contains `status: open`/`pending` (that
is how "open RFIs" = 8 is computed from the RFI XLSX). Blends
`0.6×compliance + 0.4×schedule`.

---

## 6b. Multi-agent orchestrator — how routing works now

The `langgraph` dependency (pinned in `requirements.txt`, previously unused) is
now a **real compiled `StateGraph`** in `backend/agents/orchestrator.py`:

```
START → orchestrator(classify intent) ──conditional edge──┐
        │                                                 │
        ├─→ rag_agent        ──→ END   (returns the live SSE async generator)
        ├─→ compliance_agent ──→ END   (returns findings list)
        └─→ risk_aggregator  ──→ END   (returns briefing string)
```

The new unified entrypoint `POST /api/orchestrate` calls `graph.ainvoke(state)`,
so the response is genuinely derived from the conditional edge — delete the edge
and the endpoint stops routing. The existing `/api/chat`, `/api/compliance/run`,
and `/api/dashboard` endpoints keep working unchanged (direct agent calls) as a
fallback, so the frontend does not need to change.

### Manual checks for the orchestrator

```powershell
# 1) SEE the DAG (nodes + edges + routing note)
curl http://localhost:8000/api/orchestrate/graph
#  EXPECT: JSON with framework "langgraph", nodes [orchestrator, rag_agent,
#           compliance_agent, risk_aggregator], and the conditional routing.

# 2) Auto-detected RAG (intent omitted → a bare question routes to rag_agent)
curl -N -X POST http://localhost:8000/api/orchestrate `
  -H "Content-Type: application/json" `
  -d '{\"project_id\":\"<PROJECT_ID>\",\"question\":\"What is the required UPS backup duration per spec?\"}'
#  EXPECT: same SSE stream as /api/chat — citations then tokens.

# 3) Explicit compliance through the graph
curl -X POST http://localhost:8000/api/orchestrate `
  -H "Content-Type: application/json" `
  -d '{\"project_id\":\"<PROJECT_ID>\",\"intent\":\"compliance\",\"spec_doc_id\":\"<UPS_SPEC_ID>\",\"submittal_doc_id\":\"<EATON_ID>\",\"category\":\"UPS\"}'
#  EXPECT: {\"findings\":[...],\"summary\":{...}} — a CRITICAL 1000-vs-800 kVA finding.
```

The CSV-style intent detection (no LLM, never blocks): keywords `compliance /
submittal / deviation / compare / spec` → compliance; `dashboard / risk /
summary / briefing / health` → dashboard; otherwise → RAG.

---

- **Dashboard shows 0 docs / "No project found"** → seeding didn't run or failed.
  Re-run `docker compose exec backend python scripts/seed_demo.py`.
- **Documents page empty / upload disabled** → backend is serving stale code.
  `docker restart epc-backend epc-worker`, then refresh. (`getDefaultProject`
  silently swallows a 405 on `/api/projects` when the server is stale.)
- **Ingestion stuck on "pending" forever** → worker not running or didn't pick up
  the task. `docker compose logs worker --tail 50` and `docker compose restart worker`.
- **Copilot shows citation chips but an amber "LLM unavailable" banner** → the
  LLM key has no credits / is blocked / wrong base URL. Retrieval is fine; only
  generation is down. Fix `LLM_API_KEY` / `LLM_BASE_URL` / `LLM_MODEL` in `.env`
  and restart the backend.
- **Compliance returns a 503 with the "no credits" message** → same LLM block as
  above. The compliance findings cannot be generated without a reachable LLM.
- **Slow/hanging answers** → check that the configured model is available for
  your NVIDIA API key, or switch `LLM_BASE_URL` and `LLM_MODEL` to another
  OpenAI-compatible provider/model.
- **"Pending migration" on Dashboard** → migrations weren't applied:
  `docker compose exec backend alembic upgrade head`.
- **Chunk counts lower than §1** → a doc was re-ingested while stale or the source
  file is short. `TRUNCATE chunks CASCADE;` then re-run seed_demo.
- **After editing backend Python, nothing changed** → `--reload` doesn't pick up
  host edits reliably on Windows/WSL2. `docker restart epc-backend` (and `worker`
  if ingestion code changed).

---

## 8. One-shot live verification (paste into PowerShell)

Run this block end-to-end; it prints PASS/FAIL for each layer:

```powershell
$API="http://localhost:8000"
$h  = (Invoke-WebRequest "$API/api/health" | ConvertFrom-Json).status
$db = (Invoke-WebRequest "$API/api/health/db" | ConvertFrom-Json)
$pid= (Invoke-WebRequest "$API/api/projects" | ConvertFrom-Json)[0].id
$docs=Invoke-WebRequest "$API/api/documents/$pid" | ConvertFrom-Json
$dash=Invoke-WebRequest "$API/api/dashboard/$pid" | ConvertFrom-Json

Write-Host "health ok?         $($_ = ($h -eq 'ok'); $_)"
Write-Host "pgvector+migrated? $($_ = ($db.pgvector -and $db.migrated); $_)"
Write-Host "7 docs ready?      $(($docs | Where-Object {$_.status -eq 'ready'}).Count)"
Write-Host "169 chunks total?   $(($docs | Measure-Object chunk_count -Sum).Sum -eq 169)"
Write-Host "open RFIs = 8?     $($dash.open_rfis -eq 8)"
Write-Host "at-risk = 10?      $($dash.at_risk_activities -eq 10)"
Write-Host "top risk switchbd? $($dash.top_risk_activities[0].task_name -like '*switchboard*')"
```

If every line prints `True`, the whole local pipeline (ingestion, embedding,
retrieval, aggregation) is verified. The only layer NOT covered by this block is
**LLM text generation**, which you verify separately by:
- Copilot → ask *"UPS backup duration?"* → expect a streaming prose answer (not
  an amber error).
- Compliance → UPS-spec vs Eaton → expect a CRITICAL kVA finding in the table.
- Dashboard → expect a generated (not template) daily briefing.

If those three work, the LLM is wired and the entire system is live end-to-end.
