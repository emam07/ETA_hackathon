"""
Document ingestion pipeline (spec section 4.1).

Parse (PyMuPDF / python-docx / openpyxl) -> chunk (500 tokens, 100 overlap,
sentence-preserving, tiktoken cl100k_base) -> records ready to embed + insert.

This module is pure/parsing logic only — embedding and DB writes live in
services/embeddings.py and tasks.py so each piece stays independently testable.
Each produced record is a dict:
    {"text": str, "page_num": int | None, "extra": dict}
where ``extra`` carries any parser-specific metadata (sheet, row, section).
"""
from __future__ import annotations

import logging
import os
import re

from config import settings

logger = logging.getLogger(__name__)

_SUPPORTED = {".pdf", ".docx", ".xlsx"}

# cl100k_base encoding, loaded lazily on first token count so that merely
# importing this module (e.g. for is_supported in the API) never triggers
# tiktoken's one-time vocab download.
_encoding = None


def _get_encoding():
    global _encoding
    if _encoding is None:
        import tiktoken

        _encoding = tiktoken.get_encoding("cl100k_base")
    return _encoding


def get_chunk_params() -> dict[str, int]:
    return {"chunk_size": settings.chunk_size, "chunk_overlap": settings.chunk_overlap}


def count_tokens(text: str) -> int:
    return len(_get_encoding().encode(text))


def _log_extraction(source: str, raw_text: str) -> int:
    """
    Debug aid for the chunker: log the raw extracted text size (characters +
    tokens) BEFORE chunking, and warn loudly if the whole document is under
    the 500-token chunk size — a document that small can only ever yield one
    or two chunks, which almost always means the source file is too thin
    (e.g. a synthetic PDF that needs more content), not that the chunker is
    broken. Returns the token count so callers can reuse it.
    """
    tokens = count_tokens(raw_text)
    name = os.path.basename(source)
    logger.info(
        "ingestion: %s raw extracted text = %d chars, %d words, %d tokens "
        "(before chunking)",
        name, len(raw_text), len(raw_text.split()), tokens,
    )
    if tokens < settings.chunk_size:
        logger.warning(
            "ingestion: %s is only %d tokens (< chunk_size=%d) — the whole "
            "document fits in a single chunk. The source document is too "
            "short; add more content to produce multiple chunks.",
            name, tokens, settings.chunk_size,
        )
    return tokens


# --------------------------------------------------------------------------- #
# Sentence-preserving token chunker (PDF / DOCX text)
# --------------------------------------------------------------------------- #
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+")


def _split_sentences(text: str) -> list[str]:
    """Split into sentences on ., ! or ? boundaries. Never splits mid-sentence."""
    text = text.strip()
    if not text:
        return []
    parts: list[str] = []
    # Split paragraphs first so newlines don't glue unrelated sentences.
    for para in re.split(r"\n{2,}", text):
        para = para.strip()
        if not para:
            continue
        for sent in _SENTENCE_SPLIT.split(para):
            sent = sent.strip()
            if sent:
                parts.append(sent)
    return parts


def chunk_text(
    text: str,
    chunk_size: int | None = None,
    overlap: int | None = None,
) -> list[str]:
    """
    Group whole sentences into ~chunk_size-token chunks with ~overlap-token
    overlap. Sentence boundaries are always preserved — a sentence is never
    split, even if it alone exceeds chunk_size (it becomes its own chunk).
    """
    chunk_size = chunk_size or settings.chunk_size
    overlap = overlap or settings.chunk_overlap

    sentences = _split_sentences(text)
    if not sentences:
        return []

    chunks: list[str] = []
    current: list[str] = []
    current_tokens = 0

    for sent in sentences:
        sent_tokens = count_tokens(sent)
        if current and current_tokens + sent_tokens > chunk_size:
            chunks.append(" ".join(current))
            # Carry back trailing sentences up to `overlap` tokens for context.
            overlap_sents: list[str] = []
            overlap_tokens = 0
            for prev in reversed(current):
                prev_tokens = count_tokens(prev)
                if overlap_tokens + prev_tokens > overlap:
                    break
                overlap_sents.insert(0, prev)
                overlap_tokens += prev_tokens
            current = overlap_sents
            current_tokens = overlap_tokens
        current.append(sent)
        current_tokens += sent_tokens

    if current:
        chunks.append(" ".join(current))
    return chunks


# --------------------------------------------------------------------------- #
# Parsers → list of {"text", "page_num", "extra"} records
# --------------------------------------------------------------------------- #
def _strip_boilerplate(pages: list[str]) -> list[str]:
    """
    Drop running header/footer lines that repeat on (nearly) every page — the
    brand band, consultant strap-line, confidentiality notice, "Page N", etc.
    These add no retrieval signal and dilute every chunk's embedding. A line is
    treated as boilerplate if its normalised form appears on more than half of
    the pages — for a 2-page doc that means on both pages. Single-page docs
    carry no repetition signal, so they are left untouched.
    """
    if len(pages) < 2:
        return pages

    from collections import Counter

    # Normalise "Page 1"/"Page 12" so pagination lines collapse to one key.
    def _norm(line: str) -> str:
        return re.sub(r"\bpage\s+\d+\b", "page N", line.strip().lower())

    counts: Counter[str] = Counter()
    for page in pages:
        for line in {_norm(l) for l in page.splitlines() if l.strip()}:
            counts[line] += 1

    threshold = len(pages) / 2
    boiler = {line for line, n in counts.items() if n > threshold}
    if not boiler:
        return pages

    cleaned: list[str] = []
    for page in pages:
        kept = [l for l in page.splitlines() if _norm(l) not in boiler]
        cleaned.append("\n".join(kept))
    return cleaned


def _parse_pdf(file_path: str) -> list[dict]:
    """PyMuPDF: extract text page by page, chunk each page, preserve page_num."""
    import fitz  # PyMuPDF

    with fitz.open(file_path) as pdf:
        raw_pages = [
            pdf.load_page(i).get_text("text") for i in range(pdf.page_count)
        ]

    pages = _strip_boilerplate(raw_pages)

    _log_extraction(file_path, "\n".join(pages))

    records: list[dict] = []
    for page_index, text in enumerate(pages):
        page_num = page_index + 1  # 1-based, human-facing
        text = text.strip()
        if not text:
            continue
        for chunk in chunk_text(text):
            records.append({"text": chunk, "page_num": page_num, "extra": {}})
    return records


def _parse_docx(file_path: str) -> list[dict]:
    """
    python-docx: extract paragraphs, tracking the most recent heading as
    section context. Chunked as one continuous stream (DOCX has no pages).
    """
    import docx

    document = docx.Document(file_path)
    current_section = ""
    blocks: list[str] = []
    section_of_block: list[str] = []

    for para in document.paragraphs:
        text = para.text.strip()
        if not text:
            continue
        style = (para.style.name or "").lower() if para.style else ""
        if "heading" in style or "title" in style:
            current_section = text
        blocks.append(text)
        section_of_block.append(current_section)

    full_text = "\n\n".join(blocks)
    if not full_text.strip():
        return []

    _log_extraction(file_path, full_text)

    # Chunk the whole document; attach the dominant section as context.
    records: list[dict] = []
    for chunk in chunk_text(full_text):
        # Best-effort section: first block whose text appears in this chunk.
        section = ""
        for block, sect in zip(blocks, section_of_block):
            if block[:40] and block[:40] in chunk:
                section = sect
                break
        extra = {"section": section} if section else {}
        records.append({"text": chunk, "page_num": None, "extra": extra})
    return records


def _cell_to_str(value) -> str:
    if value is None:
        return ""
    if hasattr(value, "isoformat"):  # date / datetime
        try:
            return value.strftime("%d %b %Y")
        except Exception:  # pragma: no cover
            return str(value)
    return str(value)


def _parse_xlsx(file_path: str) -> list[dict]:
    """
    openpyxl: each data row becomes ONE chunk, with the column headers prefixed
    as context, e.g.:
        "RFI ID: RFI-031 | Date: 12 Feb 2024 | Discipline: Electrical | ..."
    All sheets are processed; the first non-empty row of each sheet is the header.
    """
    import openpyxl

    wb = openpyxl.load_workbook(file_path, data_only=True, read_only=True)
    records: list[dict] = []
    try:
        for ws in wb.worksheets:
            rows = ws.iter_rows(values_only=True)
            headers: list[str] | None = None
            for raw in rows:
                values = list(raw)
                if headers is None:
                    if not any(v is not None and str(v).strip() for v in values):
                        continue  # skip leading blank rows
                    headers = [_cell_to_str(v).strip() or f"col{i+1}"
                               for i, v in enumerate(values)]
                    continue
                if not any(v is not None and str(v).strip() for v in values):
                    continue  # skip blank data rows
                pairs = []
                for header, value in zip(headers, values):
                    cell = _cell_to_str(value).strip()
                    if cell:
                        pairs.append(f"{header}: {cell}")
                if not pairs:
                    continue
                text = " | ".join(pairs)
                records.append(
                    {
                        "text": text,
                        "page_num": None,
                        "extra": {"sheet": ws.title},
                    }
                )
    finally:
        wb.close()
    return records


def parse_document(file_path: str) -> list[dict]:
    """Dispatch on extension → list of chunk records (text + page_num + extra)."""
    ext = os.path.splitext(file_path)[1].lower()
    if ext == ".pdf":
        return _parse_pdf(file_path)
    if ext == ".docx":
        return _parse_docx(file_path)
    if ext == ".xlsx":
        return _parse_xlsx(file_path)
    raise ValueError(f"Unsupported file type '{ext}'. Supported: {sorted(_SUPPORTED)}")


def is_supported(filename: str) -> bool:
    return os.path.splitext(filename)[1].lower() in _SUPPORTED


def build_chunk_records(
    file_path: str,
    *,
    document_id: str,
    filename: str,
    doc_type: str | None,
) -> list[dict]:
    """
    Parse + chunk a document and attach the full per-chunk metadata bundle
    required by spec section 4.1:
        {doc_id, filename, page_num, doc_type, chunk_index, total_chunks}

    Returns records shaped for insertion:
        {"text", "page_num", "metadata"}
    """
    parsed = parse_document(file_path)
    total = len(parsed)
    records: list[dict] = []
    for index, rec in enumerate(parsed):
        metadata = {
            "doc_id": document_id,
            "filename": filename,
            "page_num": rec["page_num"],
            "doc_type": doc_type,
            "chunk_index": index,
            "total_chunks": total,
        }
        metadata.update(rec.get("extra") or {})
        records.append(
            {"text": rec["text"], "page_num": rec["page_num"], "metadata": metadata}
        )
    return records
