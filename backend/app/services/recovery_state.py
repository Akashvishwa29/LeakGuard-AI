"""Strict Recovery Workflow State Machine for LeakGuard AI.

Prevents invalid transitions (e.g., marking a case recovered before owner approval).
"""
from __future__ import annotations

from typing import Set

ALL_STAGES: Set[str] = {
    "detected",
    "verified",
    "draft_created",
    "owner_approved",
    "submitted",
    "partially_recovered",
    "fully_recovered",
    "closed",
    "rejected",
    "false_positive",
    "awaiting_evidence",
    "cancelled",
}

ALLOWED_TRANSITIONS: dict[str, Set[str]] = {
    "detected": {"verified", "awaiting_evidence", "false_positive", "rejected", "cancelled"},
    "awaiting_evidence": {"verified", "draft_created", "false_positive", "rejected", "cancelled"},
    "verified": {"draft_created", "owner_approved", "awaiting_evidence", "false_positive", "rejected", "cancelled"},
    "draft_created": {"owner_approved", "awaiting_evidence", "false_positive", "rejected", "cancelled"},
    # Backward compatibility alias for existing seeded rows
    "dispute_drafted": {"owner_approved", "draft_created", "awaiting_evidence", "false_positive", "rejected", "cancelled"},
    "approved": {"submitted", "partially_recovered", "fully_recovered", "cancelled"},
    "owner_approved": {"submitted", "partially_recovered", "fully_recovered", "cancelled"},
    "submitted": {"partially_recovered", "fully_recovered", "rejected", "cancelled"},
    "pending_supplier": {"partially_recovered", "fully_recovered", "rejected", "cancelled"},
    "partially_recovered": {"partially_recovered", "fully_recovered", "closed"},
    "fully_recovered": {"closed"},
    "closed": set(),
    "rejected": {"draft_created", "cancelled"},
    "false_positive": set(),
    "cancelled": set(),
}

STAGE_LABELS: dict[str, str] = {
    "detected": "Detected",
    "verified": "Verified",
    "draft_created": "Draft Created",
    "dispute_drafted": "Draft Created",
    "owner_approved": "Owner Approved",
    "approved": "Owner Approved",
    "submitted": "Submitted / Follow-up",
    "pending_supplier": "Submitted / Follow-up",
    "partially_recovered": "Partially Recovered",
    "fully_recovered": "Fully Recovered",
    "recovered": "Fully Recovered",
    "closed": "Closed",
    "rejected": "Rejected",
    "false_positive": "False Positive",
    "awaiting_evidence": "Awaiting Evidence",
    "cancelled": "Cancelled",
}


def can_transition(current_stage: str, target_stage: str) -> bool:
    cur = (current_stage or "").lower()
    tgt = (target_stage or "").lower()
    if cur == tgt:
        return True
    allowed = ALLOWED_TRANSITIONS.get(cur, set())
    return tgt in allowed


def allowed_next_stages(current_stage: str) -> list[str]:
    return sorted(ALLOWED_TRANSITIONS.get((current_stage or "").lower(), set()))
