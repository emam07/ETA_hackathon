"""
Aggregated API router.

Phase 1 provided the health/DB-readiness surface. Phase 2 implements the
document ingestion endpoints (create project, upload + async ingest, list,
status polling). Chat / compliance / dashboard land in Phases 3-5.
"""
from __future__ import annotations

import json
import logging
import os
import re
import tempfile
import uuid
import zipfile
from collections.abc import AsyncIterator
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy import func, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from sse_starlette.sse import EventSourceResponse

from agents import compliance_agent, orchestrator, rag_agent, risk_aggregator
from agents.orchestrator import Intent, OrchestratorState, get_graph
from celery_app import celery
from config import settings
from database import AsyncSessionLocal, get_db
from models import (
    Chunk,
    ComplianceFinding,
    Conversation,
    Document,
    Project,
    ScheduleActivity,
)
from services import grok_client
from services.ingestion import is_supported

router = APIRouter()
logger = logging.getLogger(__name__)

MAX_UPLOAD_BYTES = 25 * 1024 * 1024
MAX_ARCHIVE_ENTRIES = 1000
MAX_UNCOMPRESSED_BYTES = 100 * 1024 * 1024
DocumentType = Literal["spec", "submittal", "rfi", "schedule", "minutes"]


@router.get("/health/db")
async def health_db(db: AsyncSession = Depends(get_db)) -> dict:
    """Verify DB connectivity, the pgvector extension, and expected tables."""
    try:
        await db.execute(text("SELECT 1"))

        ext = await db.execute(
            text("SELECT 1 FROM pg_extension WHERE extname = 'vector'")
        )
        has_vector = ext.first() is not None

        tables_result = await db.execute(
            text(
                "SELECT table_name FROM information_schema.tables "
                "WHERE table_schema = 'public' ORDER BY table_name"
            )
        )
        tables = [r[0] for r in tables_result.fetchall()]
    except Exception as exc:  # pragma: no cover - surfaced to caller
        raise HTTPException(status_code=503, detail=f"database not ready: {exc}") from exc

    expected = {
        "projects",
        "documents",
        "chunks",
        "compliance_findings",
        "conversations",
        "schedule_activities",
    }
    return {
        "status": "ok",
        "pgvector": has_vector,
        "tables": tables,
        "migrated": expected.issubset(set(tables)),
    }


# ---------------------------------------------------------------------------
# Projects
# ---------------------------------------------------------------------------
class ProjectCreate(BaseModel):
    name: str
    client: str | None = None


class ProjectOut(BaseModel):
    id: uuid.UUID
    name: str
    client: str | None = None
    status: str


@router.post("/projects", status_code=201, response_model=ProjectOut)
async def create_project(
    payload: ProjectCreate, db: AsyncSession = Depends(get_db)
) -> ProjectOut:
    """Create a project workspace and return its UUID."""
    project = Project(name=payload.name, client=payload.client)
    db.add(project)
    await db.commit()
    await db.refresh(project)
    return ProjectOut(
        id=project.id, name=project.name, client=project.client, status=project.status
    )


@router.get("/projects", response_model=list[ProjectOut])
async def list_projects(db: AsyncSession = Depends(get_db)) -> list[ProjectOut]:
    """List all project workspaces (the UI uses the first as the demo project)."""
    result = await db.execute(select(Project).order_by(Project.created_at))
    return [
        ProjectOut(id=p.id, name=p.name, client=p.client, status=p.status)
        for p in result.scalars().all()
    ]


# ---------------------------------------------------------------------------
# Documents
# ---------------------------------------------------------------------------
async def _get_project_or_404(db: AsyncSession, project_id: str) -> Project:
    try:
        pid = uuid.UUID(project_id)
    except (ValueError, AttributeError):
        raise HTTPException(status_code=400, detail="invalid project_id")
    project = await db.get(Project, pid)
    if project is None:
        raise HTTPException(status_code=404, detail="project not found")
    return project


def _validate_upload_file(path: str, extension: str) -> None:
    if extension == ".pdf":
        with open(path, "rb") as uploaded:
            if uploaded.read(5) != b"%PDF-":
                raise HTTPException(status_code=415, detail="file content is not a PDF")
        return

    try:
        with zipfile.ZipFile(path) as archive:
            entries = archive.infolist()
            if len(entries) > MAX_ARCHIVE_ENTRIES:
                raise HTTPException(status_code=413, detail="archive contains too many entries")
            if sum(entry.file_size for entry in entries) > MAX_UNCOMPRESSED_BYTES:
                raise HTTPException(status_code=413, detail="expanded document is too large")
            if any(entry.flag_bits & 0x1 for entry in entries):
                raise HTTPException(status_code=415, detail="encrypted documents are not supported")
            names = {entry.filename for entry in entries}
            required = (
                "word/document.xml"
                if extension == ".docx"
                else "xl/workbook.xml"
            )
            if "[Content_Types].xml" not in names or required not in names:
                raise HTTPException(
                    status_code=415,
                    detail=f"file content does not match {extension}",
                )
    except zipfile.BadZipFile as exc:
        raise HTTPException(status_code=415, detail="file is not a valid Office document") from exc


async def _store_upload(file: UploadFile, destination: str, extension: str) -> None:
    directory = os.path.dirname(destination)
    os.makedirs(directory, exist_ok=True)
    fd, temporary_path = tempfile.mkstemp(prefix=".upload-", dir=directory)
    total_bytes = 0
    try:
        with os.fdopen(fd, "wb") as target:
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                total_bytes += len(chunk)
                if total_bytes > MAX_UPLOAD_BYTES:
                    raise HTTPException(
                        status_code=413,
                        detail=f"file exceeds the {MAX_UPLOAD_BYTES // (1024 * 1024)} MB upload limit",
                    )
                target.write(chunk)
        if total_bytes == 0:
            raise HTTPException(status_code=400, detail="uploaded file is empty")
        _validate_upload_file(temporary_path, extension)
        os.replace(temporary_path, destination)
    finally:
        await file.close()
        if os.path.exists(temporary_path):
            os.remove(temporary_path)


async def _validate_compliance_documents(
    db: AsyncSession,
    project_id: uuid.UUID,
    spec_id: uuid.UUID,
    submittal_id: uuid.UUID,
) -> None:
    if spec_id == submittal_id:
        raise HTTPException(status_code=422, detail="spec and submittal must be different documents")

    result = await db.execute(
        select(Document).where(Document.id.in_((spec_id, submittal_id)))
    )
    documents = {document.id: document for document in result.scalars().all()}
    spec = documents.get(spec_id)
    submittal = documents.get(submittal_id)
    if (
        spec is None
        or submittal is None
        or spec.project_id != project_id
        or submittal.project_id != project_id
    ):
        raise HTTPException(status_code=404, detail="compliance documents not found for project")
    if spec.doc_type != "spec" or submittal.doc_type != "submittal":
        raise HTTPException(
            status_code=422,
            detail="compliance requires a spec document and a submittal document",
        )
    if spec.ingestion_status != "ready" or submittal.ingestion_status != "ready":
        raise HTTPException(status_code=409, detail="both documents must finish indexing first")


@router.post("/documents/upload", status_code=201)
async def upload_document(
    project_id: str = Form(...),
    doc_type: DocumentType | None = Form(None),
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """
    Accept a PDF/DOCX/XLSX upload, persist it to the local volume at
    {uploads_dir}/{project_id}/{filename}, register a 'pending' document, and
    trigger the async Celery ingest task.
    """
    await _get_project_or_404(db, project_id)

    filename = (file.filename or "").replace("\\", "/").rsplit("/", 1)[-1].strip()
    if not filename or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._ -]{0,179}", filename):
        raise HTTPException(status_code=400, detail="missing filename")
    if not is_supported(filename):
        raise HTTPException(
            status_code=415,
            detail="unsupported file type — accepted: .pdf, .docx, .xlsx",
        )

    project_uuid = uuid.UUID(project_id)
    document_id = uuid.uuid4()
    dest_dir = os.path.join(settings.uploads_dir, str(project_uuid))
    dest_path = os.path.join(dest_dir, f"{document_id.hex}_{filename}")
    extension = os.path.splitext(filename)[1].lower()
    await _store_upload(file, dest_path, extension)

    document = Document(
        id=document_id,
        project_id=project_uuid,
        filename=filename,
        doc_type=doc_type,
        file_path=dest_path,
        ingestion_status="pending",
    )
    db.add(document)
    try:
        await db.commit()
        await db.refresh(document)
    except SQLAlchemyError as exc:
        await db.rollback()
        if os.path.exists(dest_path):
            os.remove(dest_path)
        logger.exception("Could not register uploaded document %s", filename)
        raise HTTPException(status_code=503, detail="could not register uploaded document") from exc

    # Fire the async ingest task by name — keeps the heavy embedding deps out
    # of the API process.
    try:
        celery.send_task("ingest_document", args=[str(document.id)])
    except Exception as exc:
        logger.exception("Could not enqueue ingestion for document %s", document.id)
        document.ingestion_status = "error"
        await db.commit()
        raise HTTPException(
            status_code=503,
            detail="document saved but ingestion could not be queued; retry the upload",
        ) from exc

    return {"document_id": str(document.id), "status": document.ingestion_status}


@router.get("/documents/{project_id}")
async def list_documents(
    project_id: str, db: AsyncSession = Depends(get_db)
) -> list[dict]:
    """List all documents for a project with their ingestion status + chunk count."""
    await _get_project_or_404(db, project_id)

    counts_subq = (
        select(Chunk.document_id, func.count(Chunk.id).label("chunk_count"))
        .group_by(Chunk.document_id)
        .subquery()
    )
    result = await db.execute(
        select(Document, counts_subq.c.chunk_count)
        .outerjoin(counts_subq, Document.id == counts_subq.c.document_id)
        .where(Document.project_id == uuid.UUID(project_id))
        .order_by(Document.uploaded_at)
    )
    rows = result.all()
    return [
        {
            "document_id": str(doc.id),
            "filename": doc.filename,
            "doc_type": doc.doc_type,
            "status": doc.ingestion_status,
            "chunk_count": int(chunk_count or 0),
            "uploaded_at": doc.uploaded_at.isoformat() if doc.uploaded_at else None,
        }
        for doc, chunk_count in rows
    ]


@router.get("/documents/{document_id}/status")
async def document_status(
    document_id: str, db: AsyncSession = Depends(get_db)
) -> dict:
    """Poll ingestion progress for a single document."""
    try:
        did = uuid.UUID(document_id)
    except (ValueError, AttributeError):
        raise HTTPException(status_code=400, detail="invalid document_id")

    document = await db.get(Document, did)
    if document is None:
        raise HTTPException(status_code=404, detail="document not found")

    count_result = await db.execute(
        select(func.count(Chunk.id)).where(Chunk.document_id == did)
    )
    chunk_count = int(count_result.scalar_one() or 0)

    return {"status": document.ingestion_status, "chunk_count": chunk_count}


# ---------------------------------------------------------------------------
# Phase 3 — RAG Copilot (chat over documents, SSE streaming)
# ---------------------------------------------------------------------------
class ChatRequest(BaseModel):
    project_id: str
    question: str


async def _persist_turn(
    project_id: uuid.UUID, question: str, answer: str, citations: list[dict]
) -> None:
    """Log the user question and assistant answer to the conversation history."""
    async with AsyncSessionLocal() as db:
        db.add(Conversation(project_id=project_id, role="user", content=question))
        db.add(
            Conversation(
                project_id=project_id,
                role="assistant",
                content=answer,
                citations={"citations": citations},
            )
        )
        await db.commit()


@router.post("/chat")
async def chat(payload: ChatRequest):
    """RAG query → Server-Sent-Events stream of citations, then answer tokens."""
    try:
        pid = uuid.UUID(payload.project_id)
    except (ValueError, AttributeError):
        raise HTTPException(status_code=400, detail="invalid project_id")
    if not payload.question.strip():
        raise HTTPException(status_code=400, detail="empty question")

    async def event_generator():
        citations: list[dict] = []
        answer = ""
        # Own the DB session for the full life of the stream — do not rely on a
        # request-scoped dependency staying open during a streaming response.
        async with AsyncSessionLocal() as db:
            async for event in rag_agent.answer_stream(db, payload.question, str(pid)):
                if event["type"] == "citations":
                    citations = event["citations"]
                elif event["type"] == "done":
                    answer = event["answer"]
                yield {"data": json.dumps(event)}
        # Persist the turn after the stream completes (best-effort).
        try:
            await _persist_turn(pid, payload.question, answer, citations)
        except Exception:  # noqa: BLE001 - history logging must not break the stream
            pass

    return EventSourceResponse(event_generator())


# ---------------------------------------------------------------------------
# Phase 4 — Compliance Agent
# ---------------------------------------------------------------------------
class ComplianceRequest(BaseModel):
    project_id: str
    spec_doc_id: str
    submittal_doc_id: str
    category: str = "Equipment"


def _finding_out(f) -> dict:
    return {
        "id": str(f.id),
        "parameter": f.parameter,
        "spec_value": f.spec_value,
        "submittal_value": f.submittal_value,
        "severity": f.severity,
        "verdict": f.verdict,
        "note": f.note,
        "spec_doc_id": str(f.spec_doc_id) if f.spec_doc_id else None,
        "submittal_doc_id": str(f.submittal_doc_id) if f.submittal_doc_id else None,
        "created_at": f.created_at.isoformat() if f.created_at else None,
    }


@router.post("/compliance/run")
async def run_compliance(
    payload: ComplianceRequest, db: AsyncSession = Depends(get_db)
) -> dict:
    """Compare a spec against a submittal, persist findings, return them."""
    project = await _get_project_or_404(db, payload.project_id)
    try:
        spec_id = str(uuid.UUID(payload.spec_doc_id))
        submittal_id = str(uuid.UUID(payload.submittal_doc_id))
    except (ValueError, AttributeError):
        raise HTTPException(status_code=400, detail="invalid document id")

    spec_uuid, submittal_uuid = uuid.UUID(spec_id), uuid.UUID(submittal_id)
    await _validate_compliance_documents(db, project.id, spec_uuid, submittal_uuid)

    try:
        findings = await compliance_agent.run_check(
            db, spec_id, submittal_id, payload.category
        )
    except grok_client.GrokUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    # Replace any prior findings for this exact spec+submittal pair.
    await db.execute(
        ComplianceFinding.__table__.delete().where(
            (ComplianceFinding.spec_doc_id == spec_uuid)
            & (ComplianceFinding.submittal_doc_id == submittal_uuid)
        )
    )
    persisted = []
    for f in findings:
        row = ComplianceFinding(
            project_id=project.id,
            spec_doc_id=spec_uuid,
            submittal_doc_id=submittal_uuid,
            parameter=f["parameter"],
            spec_value=f["spec_value"],
            submittal_value=f["submittal_value"],
            severity=f["severity"],
            verdict=f["verdict"],
            note=f["note"],
        )
        db.add(row)
        persisted.append(row)
    await db.commit()
    for row in persisted:
        await db.refresh(row)

    out = [_finding_out(r) for r in persisted]
    summary = _score_findings(out)
    return {"findings": out, "summary": summary}


def _score_findings(findings: list[dict]) -> dict:
    total = len(findings)
    passed = sum(1 for f in findings if f["verdict"] == "PASS")
    critical = sum(1 for f in findings if f["severity"] == "CRITICAL")
    major = sum(1 for f in findings if f["severity"] == "MAJOR")
    score = round(100.0 * passed / total) if total else None
    return {
        "total": total,
        "passed": passed,
        "critical": critical,
        "major": major,
        "compliance_score": score,
    }


@router.get("/compliance/{project_id}")
async def get_compliance(
    project_id: str, db: AsyncSession = Depends(get_db)
) -> dict:
    """Return all persisted findings for a project, newest first."""
    await _get_project_or_404(db, project_id)
    result = await db.execute(
        select(ComplianceFinding)
        .where(ComplianceFinding.project_id == uuid.UUID(project_id))
        .order_by(ComplianceFinding.created_at.desc())
    )
    findings = [_finding_out(f) for f in result.scalars().all()]
    return {"findings": findings, "summary": _score_findings(findings)}


# ---------------------------------------------------------------------------
# Phase 5 — Dashboard aggregation + Schedule risk
# ---------------------------------------------------------------------------
def _activity_out(a) -> dict:
    return {
        "id": str(a.id),
        "task_name": a.task_name,
        "planned_start": a.planned_start.isoformat() if a.planned_start else None,
        "planned_finish": a.planned_finish.isoformat() if a.planned_finish else None,
        "actual_finish": a.actual_finish.isoformat() if a.actual_finish else None,
        "risk_score": a.risk_score,
        "dependency": a.dependency,
    }


@router.get("/schedule/{project_id}")
async def get_schedule(
    project_id: str, db: AsyncSession = Depends(get_db)
) -> dict:
    """Schedule activities for a project, highest risk first."""
    await _get_project_or_404(db, project_id)
    result = await db.execute(
        select(ScheduleActivity)
        .where(ScheduleActivity.project_id == uuid.UUID(project_id))
        .order_by(ScheduleActivity.risk_score.desc().nullslast())
    )
    return {"activities": [_activity_out(a) for a in result.scalars().all()]}


@router.get("/dashboard/{project_id}")
async def dashboard(project_id: str, db: AsyncSession = Depends(get_db)) -> dict:
    """Aggregated project health: compliance, schedule risk, open RFIs, AI briefing."""
    project = await _get_project_or_404(db, project_id)
    pid = uuid.UUID(project_id)

    # Compliance metrics
    findings_result = await db.execute(
        select(ComplianceFinding).where(ComplianceFinding.project_id == pid)
    )
    findings = [_finding_out(f) for f in findings_result.scalars().all()]
    comp = _score_findings(findings)

    # Documents
    docs_result = await db.execute(
        select(func.count(Document.id)).where(Document.project_id == pid)
    )
    doc_count = int(docs_result.scalar_one() or 0)

    # Open RFIs — chunks from rfi docs whose row text marks status Open/Pending.
    rfi_result = await db.execute(
        text(
            "SELECT COUNT(*) FROM chunks c JOIN documents d ON d.id = c.document_id "
            "WHERE d.project_id = :pid AND d.doc_type = 'rfi' "
            "AND (c.chunk_text ILIKE '%status: open%' "
            "OR c.chunk_text ILIKE '%status: pending%')"
        ),
        {"pid": str(pid)},
    )
    open_rfis = int(rfi_result.scalar_one() or 0)

    # Schedule risk
    sched_result = await db.execute(
        select(ScheduleActivity)
        .where(ScheduleActivity.project_id == pid)
        .order_by(ScheduleActivity.risk_score.desc().nullslast())
    )
    activities = [_activity_out(a) for a in sched_result.scalars().all()]
    at_risk = [a for a in activities if (a["risk_score"] or 0) >= 0.6]
    avg_risk = (
        sum(a["risk_score"] or 0 for a in activities) / len(activities)
        if activities
        else 0.0
    )
    schedule_score = round(100 * (1 - avg_risk)) if activities else None

    # Health is unknown until both contributing metrics have been evaluated.
    if comp["compliance_score"] is not None and schedule_score is not None:
        health_score = round(0.6 * comp["compliance_score"] + 0.4 * schedule_score)
    else:
        health_score = None

    metrics = {
        "health_score": health_score,
        "compliance_score": comp["compliance_score"],
        "critical_findings": comp["critical"],
        "major_findings": comp["major"],
        "open_rfis": open_rfis,
        "at_risk_activities": len(at_risk),
        "top_risks": [a["task_name"] for a in at_risk[:3]],
    }
    # build_briefing may call Grok (blocking) — run it off the event loop.
    import asyncio

    briefing = await asyncio.get_running_loop().run_in_executor(
        None, risk_aggregator.build_briefing, metrics
    )

    return {
        "project": {"id": str(project.id), "name": project.name, "client": project.client},
        "health_score": health_score,
        "compliance_score": comp["compliance_score"],
        "schedule_score": schedule_score,
        "document_count": doc_count,
        "critical_findings": comp["critical"],
        "major_findings": comp["major"],
        "open_rfis": open_rfis,
        "at_risk_activities": len(at_risk),
        "briefing": briefing,
        "top_risk_activities": at_risk[:5],
    }


# ---------------------------------------------------------------------------
# Phase 4.3 — LangGraph orchestrator (unified multi-agent entrypoint)
# ---------------------------------------------------------------------------
class OrchestrateRequest(BaseModel):
    project_id: str
    intent: str | None = None          # "rag" | "compliance" | "dashboard" ; auto-detected if absent
    question: str | None = None        # rag / intent detection
    spec_doc_id: str | None = None     # compliance
    submittal_doc_id: str | None = None
    category: str = "Equipment"
    metrics: dict | None = None        # dashboard briefing inputs


def _coerce_intent(value: str | None) -> Intent | None:
    if not value:
        return None
    try:
        return Intent(value.lower())
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail="intent must be one of: rag, compliance, dashboard",
        )


def _validate_dashboard_metrics(metrics: dict | None) -> None:
    required = {
        "health_score",
        "compliance_score",
        "critical_findings",
        "major_findings",
        "open_rfis",
        "at_risk_activities",
        "top_risks",
    }
    if not isinstance(metrics, dict):
        raise HTTPException(status_code=422, detail="dashboard intent requires a metrics object")

    missing = required - set(metrics)
    if missing:
        raise HTTPException(
            status_code=422,
            detail=f"dashboard intent is missing metrics: {', '.join(sorted(missing))}",
        )

    for key in ("health_score", "compliance_score"):
        value = metrics[key]
        if value is not None and (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not 0 <= value <= 100
        ):
            raise HTTPException(status_code=422, detail=f"{key} must be between 0 and 100")

    for key in ("critical_findings", "major_findings", "open_rfis", "at_risk_activities"):
        value = metrics[key]
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise HTTPException(status_code=422, detail=f"{key} must be a non-negative integer")

    if not isinstance(metrics["top_risks"], list) or not all(
        isinstance(risk, str) for risk in metrics["top_risks"]
    ):
        raise HTTPException(status_code=422, detail="top_risks must be a list of strings")


@router.get("/orchestrate/graph")
async def orchestrate_graph() -> dict:
    """Return the compiled LangGraph DAG (nodes + edges) so the multi-agent
    routing is inspectable in the demo."""
    return orchestrator.describe_graph()


@router.post("/orchestrate")
async def orchestrate(payload: OrchestrateRequest):
    """Unified multi-agent entrypoint: the LangGraph orchestrator classifies the
    intent and routes to the RAG, Compliance, or Dashboard agent.

    - intent=rag (or a bare question): returns an SSE stream identical to
      /api/chat (citations → tokens → done).
    - intent=compliance: returns {"findings": [...], "summary": {...}}, same
      shape as /api/compliance/run.
    - intent=dashboard: returns {"briefing": "..."} via the risk aggregator.

    The graph is genuinely on the request path: the response is reproducibly
    derived from the conditional edge.
    """
    intent = _coerce_intent(payload.intent)
    try:
        project_uuid = uuid.UUID(payload.project_id)
    except (ValueError, AttributeError):
        raise HTTPException(status_code=400, detail="invalid project_id")

    if intent is None:
        if payload.spec_doc_id or payload.submittal_doc_id:
            if not payload.spec_doc_id or not payload.submittal_doc_id:
                raise HTTPException(
                    status_code=400,
                    detail="compliance needs both spec_doc_id and submittal_doc_id",
                )
            intent = Intent.COMPLIANCE
        else:
            detected = orchestrator._detect_intent(payload.question or "")
            if detected is Intent.DASHBOARD and payload.metrics is None:
                intent = Intent.RAG
            elif detected is Intent.COMPLIANCE:
                intent = Intent.RAG
            else:
                intent = detected

    if intent is Intent.DASHBOARD:
        _validate_dashboard_metrics(payload.metrics)

    graph = get_graph()
    state: OrchestratorState = {
        "intent": intent,
        "project_id": payload.project_id,
        "question": payload.question,
        "spec_doc_id": payload.spec_doc_id,
        "submittal_doc_id": payload.submittal_doc_id,
        "category": payload.category,
        "metrics": payload.metrics,
    }

    if intent is Intent.COMPLIANCE:
        try:
            spec_uuid = uuid.UUID(payload.spec_doc_id or "")
            submittal_uuid = uuid.UUID(payload.submittal_doc_id or "")
        except (ValueError, AttributeError):
            raise HTTPException(
                status_code=400, detail="compliance needs valid spec_doc_id + submittal_doc_id"
            )

    # Compliance + dashboard fully execute inside the graph (they return values).
    if intent in (Intent.COMPLIANCE, Intent.DASHBOARD):
        async with AsyncSessionLocal() as db:
            project = await _get_project_or_404(db, str(project_uuid))
            if intent is Intent.COMPLIANCE:
                await _validate_compliance_documents(
                    db, project.id, spec_uuid, submittal_uuid
                )
            state["db"] = db
            result = await graph.ainvoke(state)
        if state_err := result.get("error"):
            if state_err.startswith("503:"):
                raise HTTPException(status_code=503, detail=state_err[4:])
            raise HTTPException(status_code=422, detail=state_err)
        if intent is Intent.COMPLIANCE:
            findings = result.get("response") or []
            return {"findings": findings, "summary": _score_findings(findings)}
        return {"briefing": result.get("response")}

    # RAG (or auto-detected): the graph stores the live async generator in
    # state['response']; we drain it as an SSE stream exactly like /api/chat.
    pid = project_uuid
    if not (payload.question or "").strip():
        raise HTTPException(status_code=400, detail="empty question")

    async def event_generator():
        citations: list[dict] = []
        answer = ""
        # Own the DB session for the full life of the stream — the async generator
        # stored in state reads from it, so it must stay open until the stream ends.
        async with AsyncSessionLocal() as db:
            await _get_project_or_404(db, str(pid))
            state["db"] = db
            result = await graph.ainvoke(state)
            stream: AsyncIterator[dict] | None = result.get("response")
            if stream is None:
                yield {"data": json.dumps({"type": "error", "message": "orchestrator returned no RAG stream"})}
                yield {"data": json.dumps({"type": "done", "answer": ""})}
                return
            async for event in stream:
                if event["type"] == "citations":
                    citations = event["citations"]
                elif event["type"] == "done":
                    answer = event["answer"]
                yield {"data": json.dumps(event)}
        try:
            await _persist_turn(pid, payload.question or "", answer, citations)
        except Exception:  # noqa: BLE001 - history logging must not break the stream
            pass

    return EventSourceResponse(event_generator())
