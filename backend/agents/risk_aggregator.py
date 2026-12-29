"""
Risk Aggregator (spec section 4.3) — powers the dashboard's AI daily briefing.

Not a retrieval agent: it reads already-computed project metrics (compliance
findings, open RFIs, schedule risk rows) and asks Grok for a short executive
summary. If Grok is unavailable it falls back to a deterministic template so
the dashboard always renders something useful.
"""
from __future__ import annotations

import logging

from services import grok_client

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = (
    "You are the project controls lead for a data centre EPC project. Write a "
    "concise daily briefing (3-4 sentences, no bullet lists) for the project "
    "director, highlighting the most important compliance deviations, open RFIs, "
    "and schedule risks from the metrics provided. Be direct and specific."
)


def _fallback_summary(metrics: dict) -> str:
    crit = metrics.get("critical_findings", 0)
    open_rfis = metrics.get("open_rfis", 0)
    at_risk = metrics.get("at_risk_activities", 0)
    return (
        f"{crit} critical compliance deviation(s) require attention, "
        f"{open_rfis} RFI(s) remain open, and {at_risk} schedule activity(ies) "
        f"are flagged high-risk. Prioritise closing the critical non-conformances "
        f"before affected equipment reaches site."
    )


def build_briefing(metrics: dict) -> str:
    """Return an AI daily briefing string; falls back to a template on failure."""
    user = (
        "PROJECT METRICS:\n"
        f"- Overall health score: {metrics.get('health_score')}%\n"
        f"- Compliance score: {metrics.get('compliance_score')}%\n"
        f"- Critical findings: {metrics.get('critical_findings')}\n"
        f"- Major findings: {metrics.get('major_findings')}\n"
        f"- Open RFIs: {metrics.get('open_rfis')}\n"
        f"- High-risk schedule activities: {metrics.get('at_risk_activities')}\n"
        f"- Top risks: {metrics.get('top_risks')}\n\n"
        "Write the briefing."
    )
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user},
    ]
    try:
        briefing = grok_client.chat(messages, temperature=0.3, max_tokens=400).strip()
        if briefing:
            return briefing
        logger.warning("Risk briefing provider returned an empty response; using fallback")
    except grok_client.GrokUnavailable as exc:
        logger.info("Risk briefing falling back to template: %s", exc)
    return _fallback_summary(metrics)
