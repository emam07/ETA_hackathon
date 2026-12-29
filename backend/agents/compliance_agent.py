"""
Specification Compliance Agent (spec section 4.2).

Compares a project specification against a vendor submittal and returns a
structured non-conformance report: for every deviating parameter a
{parameter, spec_value, submittal_value, severity, verdict, note} finding.

Flow:
  1. Pull the spec document's chunks and the submittal document's chunks
     (ordered) from pgvector.
  2. Assemble a strict JSON-only Grok prompt.
  3. Parse the JSON response into validated finding dicts.

Grok is instructed to return ONLY JSON; we defensively extract the JSON object
even if the model wraps it in prose or a ```json fence.
"""
from __future__ import annotations

import json
import logging
import re

from sqlalchemy.ext.asyncio import AsyncSession

from services import grok_client
from services.vector_store import get_document_chunks

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = (
    "You are a QA/QC compliance engineer for data centre construction. Given "
    "specification requirements and a vendor submittal, identify every parameter "
    "that deviates or is not addressed. Compare like-for-like (rated capacity, "
    "standards compliance, MTBF, efficiency, ingress protection, dimensions, "
    "certifications, configuration). Return ONLY valid JSON in this exact schema, "
    "with no prose before or after:\n"
    "{\n"
    '  "findings": [\n'
    "    {\n"
    '      "parameter": str,\n'
    '      "spec_value": str,\n'
    '      "submittal_value": str,\n'
    '      "severity": "CRITICAL" | "MAJOR" | "MINOR",\n'
    '      "verdict": "PASS" | "FAIL" | "REVIEW",\n'
    '      "note": str\n'
    "    }\n"
    "  ]\n"
    "}\n"
    "Rules: a value that fails a hard requirement (e.g. lower kVA rating than "
    "specified) is CRITICAL + FAIL. A missing or ambiguous value is MAJOR + "
    "REVIEW. A parameter that meets the spec is MINOR + PASS. Always include the "
    "parameters that PASS as well, so the report is complete. The JSON MUST be "
    "syntactically valid: every array element separated by a comma, every object "
    "and the array closed with the correct bracket, no trailing commas. Do not "
    "emit anything before or after the JSON object."
)

_VALID_SEVERITY = {"CRITICAL", "MAJOR", "MINOR"}
_VALID_VERDICT = {"PASS", "FAIL", "REVIEW"}


def _join_chunks(rows: list[dict], max_chars: int = 8000) -> str:
    # 8000 chars (~2k tokens each) keeps the combined spec+submittal prompt
    # well within the free-tier model's comfortable window and returns fast;
    # larger budgets stall the request. Truncate to the head — spec/submittal
    # front-matter carries the key rated-capacity / standards / MTBF clauses.
    text = "\n".join(r["chunk_text"].strip() for r in rows)
    return text[:max_chars]


def build_messages(spec_text: str, submittal_text: str, category: str) -> list[dict]:
    user = (
        f"EQUIPMENT TYPE: {category}\n\n"
        f"SPECIFICATION REQUIREMENTS:\n{spec_text}\n\n"
        f"VENDOR SUBMITTAL:\n{submittal_text}"
    )
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user},
    ]


def _repair_json(raw: str) -> str:
    """Best-effort repair of the most common LLM JSON mistakes:
      * trailing commas before ``}`` or ``]`` (``",  }`` → ``"}``)
      * missing commas between two string/array/object values or keys
    Only applied when strict ``json.loads`` fails. Keeps repair conservative
    so it never corrupts valid JSON.
    """
    import re

    s = raw
    # 1. trailing commas: ",}" or ",]" (with optional whitespace/newlines)
    s = re.sub(r",(\s*[}\]])", r"\1", s)
    # 2. missing comma between two closing constructs followed by an opening
    #    one, e.g. `} "note"` / `] {` / `"pass"} "next"` — insert a comma.
    s = re.sub(r'("|\}|\])\s+(\{|")', r"\1, \2", s)
    return s


def _extract_json(raw: str) -> dict:
    """Pull the first JSON object out of a model response, fence-tolerant.

    Tries strict ``json.loads`` first; on failure applies a tolerant repair
    pass (trailing commas, missing commas) and retries. Raises ``json.JSONDecodeError``
    if neither succeeds.
    """
    # Fenced ```json ... ``` block, greedy so multi-finding JSON isn't truncated.
    fenced = re.search(r"```(?:json)?\s*(\{.*\})\s*```", raw, re.DOTALL)
    candidate = fenced.group(1) if fenced else None
    if candidate is None:
        start = raw.find("{")
        end = raw.rfind("}")
        candidate = raw[start : end + 1] if start != -1 and end != -1 else raw
    try:
        data = json.loads(candidate)
    except json.JSONDecodeError:
        # tolerate the common LLM JSON slips, then retry once
        repaired = _repair_json(candidate)
        data = json.loads(repaired)
    if not isinstance(data, dict):
        raise ValueError("compliance response must be a JSON object")
    return data


def normalise_findings(data: dict) -> list[dict]:
    """Validate all model findings; never turn malformed output into a passing result."""
    if not isinstance(data, dict) or not isinstance(data.get("findings"), list):
        raise ValueError("compliance response must contain a findings array")
    if not data["findings"]:
        raise ValueError("compliance response contained no findings")

    findings: list[dict] = []
    for index, item in enumerate(data["findings"]):
        if not isinstance(item, dict):
            raise ValueError(f"finding {index + 1} must be an object")

        parameter = item.get("parameter")
        spec_value = item.get("spec_value")
        submittal_value = item.get("submittal_value")
        note = item.get("note", "")
        if not all(
            isinstance(value, str) and value.strip()
            for value in (parameter, spec_value, submittal_value)
        ):
            raise ValueError(f"finding {index + 1} is missing required text values")
        if not isinstance(note, str):
            raise ValueError(f"finding {index + 1} note must be text")

        severity = str(item.get("severity", "")).upper().strip()
        verdict = str(item.get("verdict", "")).upper().strip()
        if severity not in _VALID_SEVERITY:
            raise ValueError(f"finding {index + 1} has an invalid severity")
        if verdict not in _VALID_VERDICT:
            raise ValueError(f"finding {index + 1} has an invalid verdict")
        if (verdict == "PASS" and severity != "MINOR") or (
            verdict == "FAIL" and severity == "MINOR"
        ):
            raise ValueError(f"finding {index + 1} has an inconsistent severity and verdict")

        findings.append(
            {
                "parameter": parameter.strip(),
                "spec_value": spec_value.strip(),
                "submittal_value": submittal_value.strip(),
                "severity": severity,
                "verdict": verdict,
                "note": note.strip(),
            }
        )
    return findings


async def run_check(
    db: AsyncSession,
    spec_doc_id: str,
    submittal_doc_id: str,
    category: str,
) -> list[dict]:
    """Run the spec-vs-submittal comparison and return normalised findings.

    Raises ``grok_client.GrokUnavailable`` if the LLM is unreachable, and
    ``ValueError`` for missing documents or unparseable model output.
    """
    spec_rows = await get_document_chunks(db, spec_doc_id)
    submittal_rows = await get_document_chunks(db, submittal_doc_id)
    if not spec_rows:
        raise ValueError("specification document has no indexed chunks")
    if not submittal_rows:
        raise ValueError("submittal document has no indexed chunks")

    messages = build_messages(
        _join_chunks(spec_rows), _join_chunks(submittal_rows), category
    )

    # grok_client.chat is blocking; run it off the event loop.
    import asyncio
    import functools

    loop = asyncio.get_running_loop()

    # 2048 tokens is too small for a ~16-finding report (~8k chars) — the model
    # gets truncated mid-JSON, which surfaces as a "missing ',' delimiter" parse
    # error. Give it plenty of room so the finding list completes.
    max_tokens = 4096

    def _call():
        return grok_client.chat(messages, temperature=0.0, max_tokens=max_tokens, timeout=180)

    def _parse_or_raise(raw_text: str) -> dict:
        try:
            return _extract_json(raw_text)
        except (json.JSONDecodeError, ValueError) as exc:
            logger.error("Compliance JSON parse failed. Raw response:\n%s", raw_text)
            raise ValueError(f"could not parse compliance findings JSON: {exc}") from exc

    raw = await loop.run_in_executor(None, _call)
    try:
        data = _parse_or_raise(raw)
    except ValueError:
        # Retry once with a stricter "ONLY valid JSON, no prose, no trailing
        # commas" reminder appended to the user message.
        retry_msgs = list(messages)
        retry_msgs.append(
            {
                "role": "user",
                "content": (
                    "Your previous response was not valid JSON. Re-emit ONLY the "
                    "complete findings object as minified JSON — no markdown, no "
                    "commentary, no trailing commas. Ensure every array element is "
                    "separated by a comma and every object is closed."
                ),
            }
        )

        def _retry_call():
            return grok_client.chat(retry_msgs, temperature=0.0, max_tokens=max_tokens, timeout=180)

        raw = await loop.run_in_executor(None, _retry_call)
        data = _parse_or_raise(raw)

    return normalise_findings(data)
