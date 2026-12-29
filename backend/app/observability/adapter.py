"""Future AGI Cloud OTLP/HTTP. Investigation events remain in business-scoped SQL."""
from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import timezone
from typing import Any
from uuid import uuid4

import httpx

from app.core.config import get_settings

ENDPOINT = "https://api.futureagi.com/tracer/v1/traces"


def ns(dt):
    if dt.tzinfo is None:  # SQLite stores UTC without timezone offsets
        dt = dt.replace(tzinfo=timezone.utc)
    return int(dt.timestamp() * 1_000_000_000)


def attr(name, value):
    return {"key": name, "value": {"stringValue": str(value)}}


def make_batch(inv, project):
    """One root per run. Deliberately exclude prompts, summaries, amounts and identifiers."""
    start = ns(inv.started_at)
    end = max(start + 1, ns(inv.completed_at))
    root = {
        "traceId": inv.trace_id, "spanId": uuid4().hex[:16],
        "name": "leakguard.investigation", "kind": 1,
        "startTimeUnixNano": str(start), "endTimeUnixNano": str(end),
        "attributes": [attr("investigation.status", inv.status)],
    }
    spans = [root]
    for event in inv.events:
        stop = min(end, max(start + 1, ns(event.timestamp)))
        begin = max(start, stop - max(1, event.duration_ms * 1_000_000))
        spans.append({
            "traceId": inv.trace_id, "spanId": uuid4().hex[:16],
            "parentSpanId": root["spanId"], "name": "tool." + event.tool_name,
            "kind": 1, "startTimeUnixNano": str(begin), "endTimeUnixNano": str(stop),
            "attributes": [attr("tool.status", event.status)],
            "status": {"code": 2 if event.status == "error" else 0},
        })
    return {"resourceSpans": [{
        "resource": {"attributes": [attr("project_name", project),
                                    attr("project_type", "observe"),
                                    attr("service.name", "leakguard-ai")]},
        "scopeSpans": [{"scope": {"name": "leakguard"}, "spans": spans}],
    }]}


class FutureAGIObserver:
    def __init__(self):
        self.settings = get_settings()

    def health_status(self, inv=None):
        s = self.settings
        present = bool(s.fi_api_key.strip() and s.fi_secret_key.strip())
        result = (inv.checkpoint_json or {}).get("otlp", {}) if inv else {}
        ready = s.future_agi_enabled and present
        if not present:
            status = "Awaiting Future AGI credentials"
        elif not ready:
            status = "Tracing disabled"
        elif result.get("project") == s.fi_project_name:
            status = result["status"]
        else:
            status = "Configured — run an investigation"
        ok = status == "Trace accepted"
        return dict(active_backend="FutureAGIObserver" if ok else "LocalObserver",
                    future_agi_enabled=s.future_agi_enabled, future_agi_status=status,
                    project=s.fi_project_name, credentials_present=present,
                    verified_connection=ok, redaction_enabled=True,
                    last_trace_id=inv.trace_id if ok else None)

    def export(self, inv):
        s = self.settings
        state = self.health_status()
        if not (state["credentials_present"] and s.future_agi_enabled):
            return
        try:
            response = httpx.post(
                ENDPOINT, json=make_batch(inv, s.fi_project_name),
                headers={"X-Api-Key": s.fi_api_key.strip(), "X-Secret-Key": s.fi_secret_key.strip()},
                timeout=10, follow_redirects=False, trust_env=False,
                proxy=s.fi_https_proxy.strip() or None,
            )
            if response.status_code != 200:
                status = f"Trace rejected (HTTP {response.status_code})"
            else:
                ack = response.json() if response.content.strip() else {}
                if not isinstance(ack, dict) or set(ack) - {"partialSuccess"}:
                    raise ValueError("Unexpected acknowledgment")
                partial = ack.get("partialSuccess", {})
                status = ("Trace incomplete" if int(partial.get("rejectedSpans", 0))
                          or partial.get("errorMessage") else "Trace accepted")
        except (httpx.HTTPError, ValueError, TypeError, AttributeError, OverflowError):
            status = "Trace delivery unconfirmed"
        inv.checkpoint_json = {**(inv.checkpoint_json or {}),
                               "otlp": {"project": s.fi_project_name, "status": status}}
        if status == "Trace accepted":
            inv.observer_backend = "FutureAGIObserver"


def get_observer():
    return FutureAGIObserver()


class BaseEvaluator(ABC):
    name: str

    @abstractmethod
    def evaluate_cases(self, results: list[dict[str, Any]]) -> dict[str, Any]:
        ...


class LocalEvaluator(BaseEvaluator):
    """Deterministic local evaluator computing genuine IR & accuracy metrics."""

    name = "LocalEvaluator"

    def evaluate_cases(self, results: list[dict[str, Any]]) -> dict[str, Any]:
        tp = fp = fn = tn = 0
        calc_total = calc_ok = 0
        cite_total = cite_ok = 0
        unsupported = 0
        latencies: list[float] = []

        for r in results:
            expected_flag = bool(r["expected_flagged"])
            actual_flag = bool(r["actual_flagged"])
            if expected_flag and actual_flag:
                tp += 1
            elif not expected_flag and actual_flag:
                fp += 1
            elif expected_flag and not actual_flag:
                fn += 1
            else:
                tn += 1

            if r.get("expected_amount") is not None:
                calc_total += 1
                if r.get("amount_match", False):
                    calc_ok += 1

            if actual_flag:
                cite_total += 1
                if r.get("has_citation", False):
                    cite_ok += 1
                if not r.get("has_citation", False) or r.get("unsupported_claim", False):
                    unsupported += 1

            latencies.append(float(r.get("latency_ms", 0.0)))

        precision = tp / (tp + fp) if (tp + fp) else 0.0
        recall = tp / (tp + fn) if (tp + fn) else 0.0
        f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0
        fpr = fp / (fp + tn) if (fp + tn) else 0.0
        calc_acc = calc_ok / calc_total if calc_total else 1.0
        cite_acc = cite_ok / cite_total if cite_total else 1.0
        unsupported_rate = unsupported / cite_total if cite_total else 0.0
        avg_latency = sum(latencies) / len(latencies) if latencies else 0.0

        return {
            "evaluator_backend": self.name,
            "dataset_size": len(results),
            "tp": tp,
            "fp": fp,
            "fn": fn,
            "tn": tn,
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1_score": round(f1, 4),
            "false_positive_rate": round(fpr, 4),
            "financial_calc_accuracy": round(calc_acc, 4),
            "evidence_citation_accuracy": round(cite_acc, 4),
            "unsupported_claim_rate": round(unsupported_rate, 4),
            "avg_latency_ms": round(avg_latency, 2),
        }


def get_evaluator() -> BaseEvaluator:
    return LocalEvaluator()
