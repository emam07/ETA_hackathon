"""
LangGraph orchestrator — a minimal two-node state machine that routes a user
intent to the RAG agent or the Compliance agent (spec section 4.3).

Phase 1: interface stub. Wired to real agents in Phases 3-4.
"""
from __future__ import annotations

from enum import Enum


class Intent(str, Enum):
    RAG = "rag"                 # default — conversational project questions
    COMPLIANCE = "compliance"   # explicit "Run Compliance" action
    DASHBOARD = "dashboard"     # risk aggregator on dashboard load


def route(intent: Intent) -> str:
    """Return the agent name that should handle the given intent."""
    return {
        Intent.RAG: "rag_agent",
        Intent.COMPLIANCE: "compliance_agent",
        Intent.DASHBOARD: "risk_aggregator",
    }[intent]
