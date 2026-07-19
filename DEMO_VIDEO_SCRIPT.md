# EPC-AI · 10-Minute Demo Video Script (read line-by-line)

> A presenter script for recording a ~10-minute demo video of the EPC-AI
> Project Intelligence Platform. Each numbered block is one spoken beat with the
> matching on-screen action in **bold**. Timing targets are shown in brackets.
> Speak the unindented lines; italicized notes are cues for you, not spoken.
> Everything in here was verified working on the live system.

---

## [0:00–0:45] — Opening hook: the $15 billion problem

**[On screen: a blank title card → reveal the line "India: 900 MW → 2,700 MW by 2027"]**

> India's data-centre capacity is tripling — from about 900 megawatts today to
> over 2,700 megawatts by 2027. That is fifteen billion dollars of construction,
> and a single hyperscale facility can carry fifteen to forty thousand equipment
> line items across two hundred concurrent contractors.

> Yet sixty-seven percent of Asia-Pacific data-centre EPC projects overrun their
> schedule by more than ten percent. The cause is always the same: information
> lives in silos. Specifications, RFIs, vendor submittals, schedules, change
> orders — all disconnected. Deviations reach site. Rework costs millions.

**[Reveal the title: "EPC-AI · Project Intelligence Platform"]**

> We built a single AI layer that ingests all of those project documents and
> answers two questions instantly: does this vendor submittal match the
> specification — that's compliance — and where is this project going to fall
> behind — that's schedule risk. This ten minutes shows it working, end to end,
> on a real project.

---

## [0:45–1:45] — The thesis: two agents, done well

**[On screen: a simple diagram — 5 doc icons → "Ingest" → two boxes: "RAG Copilot" + "Compliance Agent" → "Dashboard" wrapped around them]**

> A common mistake at a hackathon is to build six agents shallowly. Our thesis
> was the opposite: go deep on two agents, because a crisp demo of compliance and
> RAG beats a half-working five-agent system every time.

> So the architecture is deliberately minimal. On the left we ingest every
> project document — specs, submittals, RFI logs, schedules, meeting minutes —
> into a vector database. In the middle sit two agents: an RAG Copilot that
> answers any question with citations, and a Specification Compliance Agent that
> compares a vendor submittal against the spec and returns a colour-coded
> non-conformance report. A Dashboard wraps them together.

> Everything runs in one Docker Compose stack — five containers — no cloud
> services, no paid vector database. And we connect it to a live LLM so the
> answers you'll see are generated in real time, not mocked.

---

## [1:45–2:45] — The stack and why each piece

**[On screen: a table — React/Vite/SSE · FastAPI · LangGraph · pgvector · sentence-transformers · NVIDIA NIM/Mistral · Celery + Redis]**

> A quick word on the stack, because each choice was deliberate.

> **Frontend** is React plus Vite with Server-Sent Events for the streaming
> chat — simple, no websockets.

> **Backend** is FastAPI in Python.

> **Vector store** is pgvector on top of Postgres — embeddings live beside the
> project's relational data, so one database holds everything.

> **Embeddings** are all-MiniLM-L6-v2 from sentence-transformers, running locally
> inside the container — three hundred eighty-four dimensions, zero API cost.
> This is important: retrieval is fully local and always works, even if the LLM
> is unreachable.

> For the LLM we made the client **provider-agnostic**. It speaks the
> OpenAI-compatible protocol, so by changing three environment variables we can
> point at any provider. Today it's the **NVIDIA AI Foundry free tier** running
> Mistral Small 119 billion — we measured it at under a second to first token
> and it returns clean JSON for the compliance findings.

> And **LangGraph** provides the multi-agent orchestrator — more on that in a
> moment.

**[On screen: bullet list appears one at a time as you say them]**

---

## [2:45–3:30] — The synthetic data IS the test suite

**[On screen: the data/ folder listing — 7 files]**

> Before writing backend code, we built the demo data, because the data is the
> test suite. There are seven documents.

> Two specifications: a UPS spec and a generator spec. The UPS spec states one
> thousand kVA, an MTBF above two hundred thousand hours, IP42 ingress
> protection, and over ninety-six percent efficiency.

**[Highlight SUBMITTAL-UPS-Eaton-9395.pdf]**

> Here's the important file — the Eaton UPS submittal. It carries **deliberate
> deviations**: eight hundred kVA instead of one thousand, an MTBF of one
> hundred fifty thousand hours, no IP rating stated, and only ninety-four percent
> efficiency. This is the bad submittal the compliance demo will catch.

> The Cummins generator submittal, by contrast, is fully compliant — the control
> case, to prove the system works in both directions.

> There's also an RFI log of fifty rows — eight of them open — a thirty-row
> project schedule with ten high-risk activities, and meeting minutes. We end up
> with one hundred sixty-nine indexed chunks across the seven docs.

---

## [3:30–4:15] — The ingestion pipeline (why 169 chunks matters)

**[On screen: PDF → [Extract] → [Chunk 500 tokens, 100 overlap, sentence-safe] → [Embed MiniLM 384-d] → [pgvector]]**

> When you upload a document, this is what happens. PDFs parse with PyMuPDF,
> page by page, so the page number survives. Excel files become one chunk per
> row, with the column headers prefixed — so an RFI row reads "RFI-031, date
> twelfth of February, discipline electrical, question UPS clearance, response
> pending." That row-structure is why the copilot can later answer an RFI question.

> Text is chunked at five hundred tokens with a one-hundred-token overlap, and
> crucially **we never split mid-sentence** — sentence boundaries are preserved
> so embeddings capture complete thoughts, not fragments.

> Every chunk is embedded locally and stored in pgvector with its metadata:
> document, page, type, chunk index. That metadata is what lets the copilot cite
> "DC-SPEC-UPS, Page five" later.

**[On screen: browser → Documents page showing 7 docs, statuses Ready, chunk counts 30/11/16/15/50/37/10]**

> Here's the Documents page — seven documents, all indexed, one hundred
> sixty-nine chunks total. Ingestion is verified working.

---

## [4:15–5:15] — Demo 1: the RAG Copilot

**[On screen: browser → AI Copilot page]**

> Now the first agent. Let me ask it a question.

**[Type into the Copilot: "What is the required UPS backup duration per spec?" and press Ask]**

> *Pause as the chips appear, then as the answer streams.*

> Watch what happens. First, the citation chips appear — these are the source
> documents retrieved by cosine similarity. The top hit is the UPS spec, page
> five, at point-seven-seven similarity. **Retrieval is live, local, instant.**

> Now the answer streams in — token by token — and it's grounded: "ten minutes
> at full rated load," cited to the UPS spec page five. This is not a generic
> model answer — it is built only from the retrieved context chunks.

**[Ask a second question: "Are there any open RFIs related to UPS installation?"]**

> Crucially it reads the spreadsheet too — it pulls RFI-031, open, response
> pending, from the RFI log. The same agent answers across all document types
> because everything is one vector store.

> The key engineering point: **if the LLM were down, the citation chips would
> still render** — we separated retrieval from generation so the system degrades
> gracefully. But today the LLM is live, so we get the streamed answer.

---

## [5:15–6:45] — Demo 2: the Compliance Agent (the winning moment)

**[On screen: browser → Compliance page]**

> This is the headline demo.

**[Select Specification: DC-SPEC-UPS-001.pdf, Submittal: SUBMITTAL-UPS-Eaton-9395.pdf, Equipment Type: UPS, click Run Analysis]**

> *Pause ~5 seconds for the analysis to run.*

> I pick the UPS spec, the Eaton submittal, equipment type UPS, and Run Analysis.
> Behind the scenes the agent pulls both documents' chunks in reading order,
> assembles a strict JSON-only prompt — "return ONLY valid JSON in this schema" —
> and the LLM compares the submittal's declared values against the spec.

**[Point to the score cards: Critical 3, Major 2, Passed 11/16, Compliance Score 69%]**

> And here it is — a colour-coded non-conformance report. **Three CRITICAL
> findings, two MAJOR, eleven pass. Compliance score sixty-nine percent.**

**[Point at rows one by one]**

> Rated capacity: one thousand kVA in the spec, eight hundred in the submittal —
> CRITICAL, FAIL, twenty percent below requirement. That is the moment.
> Efficiency: over ninety-six percent specified, over ninety-four percent offered
> — CRITICAL. MTBF: over two hundred thousand hours specified, one hundred fifty
> thousand declared — CRITICAL.

> And look at the reviews — ingress protection shows "not stated," so it's not a
> hard fail but it needs clarification — that's MAJOR, REVIEW. This is exactly
> the kind of nuanced call a senior QA engineer makes.

> Every finding is persisted to an audit-trail table in Postgres, and the
> Export button prints this to a PDF non-conformance report.

---

## [6:45–7:30] — Demo 3: the contrast — all green

**[Change Submittal to SUBMITTAL-GEN-Cummins-C2000.pdf, Specification to DC-SPEC-GENERATOR-001.pdf, Equipment Type Generator, Run Analysis]**

> To prove the system isn't just a fault-finder, let's run the good submittal.
> Generator spec versus the Cummins submittal.

**[Point to the result: 0 Critical, mostly PASS, ~78%]**

> Zero critical findings. Almost everything passes — MTBF exceeds the spec at
> one hundred eighty-five thousand hours, start time under twelve seconds beats
> the fifteen-second requirement. The only items flagged are "not explicitly
> stated, clarification required" — correct REVIEW calls, not failures.

> So the same agent catches a bad submittal and rewards a good one. Two-sided,
> which is what makes the demo honest.

---

## [7:30–8:15] — The Dashboard + Schedule Risk

**[On screen: browser → Dashboard]**

> The Dashboard wires the agents together. Health score is a weighted blend —
> sixty percent compliance, forty percent schedule. Schedule risk comes straight
> from the XLSX: ten activities are high-risk, the top one — main LV switchboard
> delivery — at ninety-two percent risk. Eight open RFIs. And an AI daily briefing
> summarises the state of the project in plain language for a project director.

**[On screen: Schedule risk page — top rows ranked by risk]**

> The Schedule page ranks every activity by risk score and shows the blocking
> dependency chain, so you can see not just *what* is late but *why*.

---

## [8:15–9:00] — Why LangGraph: the multi-agent orchestrator

**[On screen: terminal → curl localhost:8000/api/orchestrate/graph, show the JSON nodes/edges]**

> Now, the architecture decision worth explaining — the LangGraph orchestrator.
> Earlier versions had a stub that other code never actually called. We replaced
> it with a **real compiled state graph**, because the spec explicitly calls for
> multi-agent routing and we didn't want that claim to be hollow.

**[On screen: the DAG — orchestrator → conditional edge → rag_agent / compliance_agent / risk_aggregator]**

> Here it is. One node classifies the intent, a conditional edge routes to one of
> three agent nodes, and each agent produces the response. This is genuinely on
> the request path — there's a unified `/api/orchestrate` endpoint that calls
> `graph.ainvoke`, and if you delete the routing edge, the endpoint stops working.

> The interesting engineering problem was that the RAG agent **streams** — SSE,
> token by token — and a graph node normally returns a single value. Our solution:
> the RAG node stores the **live async generator in state without iterating it**.
> The graph routes; the endpoint drains the stream. So we get real multi-agent
> orchestration *and* token streaming. That's the kind of detail that separates
> "calls itself multi-agent" from "actually is."

---

## [9:00–9:30] — Honest look: the loose ends

**[On screen: titled "Where it's still rough"]**

> I want to be honest about what's loose.

> First, the compliance findings are occasionally **over-inclusive** — run the
> same comparison twice and you might get sixteen findings one time and forty-
> eight another, and a stray reference from the wrong document can occasionally
> leak in. We hardened JSON parsing significantly — tolerant repair, a retry
> pass, larger token budget — but the precision of the finding list is still
> sensitive to the prompt. Tightening the prompt to "compare only parameters
> present in both documents" is the next refinement.

> Second, it's a **single demo project** — multi-tenant and auth are deliberately
> cut; judges don't log in. Third, the LLM is a free-tier model — for very large
> compliance prompts it can hit a timeout, which we mitigated but didn't eliminate.

---

## [9:30–10:00] — The future + close

**[On screen: roadmap bullets]**

> Where we'd take it next: a Purge of the prompt precision I mentioned; a
> computer-vision drawing comparison; a supply-chain geospatial agent; a
> commissioning copilot on TIA-942; and predictive schedule risk that models
> mitigation options, not just labels them. Each of those maps to a node in the
> same LangGraph — the orchestrator is built to grow.

> But the core is done, and it works. Today you watched an AI ingest seven
> project documents, answer cited questions about them in real time, and catch a
> critical specification deviation in under ten seconds — before a single piece
> of equipment reaches site. That is the moment we built everything else to set
> up.

> Sixty-seven percent of these projects overrun. This catches the deviations
> that cause it. Thank you.

---

## Presenter cues (not on camera)

- **Pacing target:** ~10 min. Each major section above has a bracketed timebox; if you're running long, cut the Schedule page section (7:30–8:15) and the contrast run is still complete.
- **Pre-load everything before recording** — never do a live document upload on camera. The seven docs should already be indexed (Documents page shows 169 chunks).
- **Have the two compliance runs ready to compare** — keep the UPS/Eaton result tab open so you can switch to the Generator/Cummins run without re-typing. Re-running the UPS one live is fine if you want to show the ~5s analysis time.
- **If the LLM stalls mid-compliance** (free-tier timeout): fall back to describing the result you already have open; do not wait silently. The audit-trail findings persist, so a previous run's table is real data you can narrate.
- **Demo the LangGraph graph endpoint from a second terminal** pre-typed — it's faster than typing curl live.
- **Two-line elevator pitch if asked "why not six agents":** "Two agents done well demo better than six done shallow. Compliance and RAG are the moments judges remember; the orchestrator means we can add the others without re-architecting."

---

## Quick reference: the facts you can cite (all verified live)

| Claim | Verified value |
|---|---|
| Stack | 5 Docker containers; React+Vite+SSE, FastAPI, LangGraph, pgvector, sentence-transformers, NVIDIA NIM/Mistral |
| Demo project | "DC Mumbai Phase 1", client Reliance Data Infrastructure |
| Indexed chunks | 169 total (UPS spec 30 / gen spec 11 / Eaton 16 / Cummins 15 / RFI 50 / schedule 37 / minutes 10) |
| Embedding | all-MiniLM-L6-v2, 384-dim, local |
| Chunking | 500 tokens, 100 overlap, sentence-preserving |
| RAG retrieval | cosine top-8; top hit UPS spec Page 5 at ~0.77 similarity |
| Compliance — bad submittal | UPS-spec vs Eaton 9395 → CRITICAL on kVA (1000 vs 800), efficiency (>96 vs >94%), MTBF (>200k vs 150k hs); ~3 CRITICAL, score ~69% |
| Compliance — good submittal | Gen-spec vs Cummins C2000 → 0 CRITICAL, mostly PASS, ~78% |
| Schedule | 10 high-risk activities; top = "Main LV switchboard delivery" (risk 0.92) |
| RFI | 50 total, 8 open (first open = RFI-007 mechanical/condensate) |
| LLM latency | NVIDIA NIM + Mistral Small 119B → ~0.6s to first token |
| Orchestrator | real compiled langgraph StateGraph; `/api/orchestrate` + `/api/orchestrate/graph` |

## Quick reference: moves that always work on camera

1. Open Dashboard → metrics + briefing show immediately (local, instant).
2. Copilot → "What is the required UPS backup duration per spec?" → citations then streamed answer.
3. Compliance → UPS spec + Eaton + UPS → Run → CRITICAL kVA finding.
4. Compliance → Gen spec + Cummins + Generator → Run → all/mostly PASS.
5. Terminal → `curl localhost:8000/api/orchestrate/graph` → show the DAG JSON.

> Each of these was verified working on the live system this session. If one
> misbehaves on the day, skip to the next — the remaining four still tell the
> whole story.
