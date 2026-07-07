"""
Seed the demo project ("DC Mumbai Phase 1") and ingest all 7 synthetic docs.

Phase 2: creates the demo project, copies each synthetic document into the
uploads volume, registers it, triggers the Celery ingest task, and waits for it
to reach "ready" before moving to the next — printing per-document chunk counts.
Schedule activities are also loaded from the XLSX for later dashboard use.

Run inside the backend container (worker must be running):
    docker compose exec backend python scripts/seed_demo.py
"""
from __future__ import annotations

import asyncio
import os
import shutil
import sys

# Ensure the app root (/app) is importable when run as `python scripts/seed_demo.py`
# — Python only puts the script's own dir (/app/scripts) on sys.path by default.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import openpyxl
from sqlalchemy import func, select

from celery_app import celery
from config import settings
from database import AsyncSessionLocal
from models import Chunk, Document, Project, ScheduleActivity

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")

DEMO_PROJECT = {"name": "DC Mumbai Phase 1", "client": "Reliance Data Infrastructure"}

# (filename, doc_type, subdir) — ingested in this exact order.
DOCUMENTS = [
    ("DC-SPEC-UPS-001.pdf", "spec", "specs"),
    ("DC-SPEC-GENERATOR-001.pdf", "spec", "specs"),
    ("SUBMITTAL-UPS-Eaton-9395.pdf", "submittal", "submittals"),
    ("SUBMITTAL-GEN-Cummins-C2000.pdf", "submittal", "submittals"),
    ("RFI-LOG-2024.xlsx", "rfi", "rfi"),
    ("PROJECT-SCHEDULE-Q1.xlsx", "schedule", "schedules"),
    ("MEETING-MINUTES-003.pdf", "minutes", "minutes"),
]

POLL_INTERVAL = 2.0   # seconds between status polls
POLL_TIMEOUT = 600.0  # generous — first run downloads the embedding model


async def _chunk_count(db, document_id) -> int:
    result = await db.execute(
        select(func.count(Chunk.id)).where(Chunk.document_id == document_id)
    )
    return int(result.scalar_one() or 0)


async def _wait_ready(document_id) -> tuple[str, int]:
    """Poll a document's status until ready/error or timeout."""
    waited = 0.0
    while waited < POLL_TIMEOUT:
        async with AsyncSessionLocal() as db:
            doc = await db.get(Document, document_id)
            status = doc.ingestion_status if doc else "error"
            if status in ("ready", "error"):
                return status, await _chunk_count(db, document_id)
        await asyncio.sleep(POLL_INTERVAL)
        waited += POLL_INTERVAL
    return "timeout", 0


async def _get_or_create_project(db) -> Project:
    existing = await db.execute(
        select(Project).where(Project.name == DEMO_PROJECT["name"])
    )
    project = existing.scalar_one_or_none()
    if project is None:
        project = Project(**DEMO_PROJECT)
        db.add(project)
        await db.commit()
        await db.refresh(project)
        print(f"Created project: {project.name} ({project.id})")
    else:
        print(f"Project already exists: {project.name} ({project.id})")
    return project


async def _load_schedule(db, project) -> None:
    sched_path = os.path.join(DATA_DIR, "schedules", "PROJECT-SCHEDULE-Q1.xlsx")
    existing = await db.execute(
        select(ScheduleActivity).where(ScheduleActivity.project_id == project.id)
    )
    if existing.first() is not None or not os.path.exists(sched_path):
        return
    ws = openpyxl.load_workbook(sched_path, data_only=True)["Q1 Schedule"]
    count = 0
    for row in ws.iter_rows(min_row=2, values_only=True):
        _, task_name, p_start, p_finish, a_finish, _lag, risk, dep = row
        if not task_name:
            continue
        db.add(
            ScheduleActivity(
                project_id=project.id,
                task_name=task_name,
                planned_start=p_start.date() if hasattr(p_start, "date") else p_start,
                planned_finish=p_finish.date() if hasattr(p_finish, "date") else p_finish,
                actual_finish=a_finish.date() if hasattr(a_finish, "date") else a_finish,
                risk_score=risk,
                dependency=dep,
            )
        )
        count += 1
    await db.commit()
    print(f"Loaded {count} schedule activities.")


async def seed() -> None:
    async with AsyncSessionLocal() as db:
        project = await _get_or_create_project(db)
        await _load_schedule(db, project)
        project_id = project.id

    total_chunks = 0
    for filename, doc_type, subdir in DOCUMENTS:
        src = os.path.join(DATA_DIR, subdir, filename)
        if not os.path.exists(src):
            print(f"✗ {filename} — source file missing at {src}")
            continue

        async with AsyncSessionLocal() as db:
            found = await db.execute(
                select(Document).where(
                    Document.project_id == project_id, Document.filename == filename
                )
            )
            document = found.scalar_one_or_none()

            # If already ingested, don't redo the work.
            if document is not None and document.ingestion_status == "ready":
                count = await _chunk_count(db, document.id)
                total_chunks += count
                print(f"✓ {filename} — already ready, {count} chunks indexed")
                continue

            # Copy into the uploads volume (mirrors the real upload endpoint).
            dest_dir = os.path.join(settings.uploads_dir, str(project_id))
            os.makedirs(dest_dir, exist_ok=True)
            dest = os.path.join(dest_dir, filename)
            shutil.copyfile(src, dest)

            if document is None:
                document = Document(
                    project_id=project_id,
                    filename=filename,
                    doc_type=doc_type,
                    file_path=dest,
                    ingestion_status="pending",
                )
                db.add(document)
            else:
                document.file_path = dest
                document.ingestion_status = "pending"
            await db.commit()
            await db.refresh(document)
            document_id = document.id

        # Trigger + wait.
        celery.send_task("ingest_document", args=[str(document_id)])
        status, count = await _wait_ready(document_id)
        if status == "ready":
            total_chunks += count
            print(f"✓ {filename} — {count} chunks indexed")
        else:
            print(f"✗ {filename} — ingestion {status}")

    print(f"\nAll documents ready. Total chunks: {total_chunks}")


if __name__ == "__main__":
    asyncio.run(seed())
