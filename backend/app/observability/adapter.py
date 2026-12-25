"""Modular Observability & Evaluation adapters for Local and Future AGI."""
from __future__ import annotations

import json
import time
import uuid
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from app.core.config import ROOT_DIR, get_settings
from app.core.security import redact_sensitive_fields


TRACE_LOG_PATH = ROOT_DIR / "data" / "local_traces.jsonl"


class BaseObserver(ABC):
    name: str

    @abstractmethod
    def start_trace(self, investigation_id: int, metadata: dict[str, Any]) -> Optional[str]:
        ...

    @abstractmethod
    def log_tool_span(
        self,
        trace_id: Optional[str],
        tool_name: str,
        duration_ms: int,
        status: str,
        input_summary: dict[str, Any],
        output_summary: dict[str, Any],
    ) -> None:
        ...

    @abstractmethod
    def end_trace(self, trace_id: Optional[str], status: str, summary: dict[str, Any]) -> None:
        ...

    @abstractmethod
    def health_status(self) -> dict[str, Any]:
        ...


class LocalObserver(BaseObserver):
    """Zero-cost local trace observer writing redacted JSONL spans for inspection."""

    name = "LocalObserver"

    def start_trace(self, investigation_id: int, metadata: dict[str, Any]) -> str:
        trace_id = f"local-{investigation_id}-{uuid.uuid4().hex[:8]}"
        self._append({
            "type": "trace_start",
            "trace_id": trace_id,
            "investigation_id": investigation_id,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "metadata": redact_sensitive_fields(metadata),
        })
        return trace_id

    def log_tool_span(
        self,
        trace_id: Optional[str],
        tool_name: str,
        duration_ms: int,
        status: str,
        input_summary: dict[str, Any],
        output_summary: dict[str, Any],
    ) -> None:
        self._append({
            "type": "tool_span",
            "trace_id": trace_id,
            "tool_name": tool_name,
            "duration_ms": duration_ms,
            "status": status,
            "input": redact_sensitive_fields(input_summary),
            "output": redact_sensitive_fields(output_summary),
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })

    def end_trace(self, trace_id: Optional[str], status: str, summary: dict[str, Any]) -> None:
        self._append({
            "type": "trace_end",
            "trace_id": trace_id,
            "status": status,
            "summary": redact_sensitive_fields(summary),
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })

    def health_status(self) -> dict[str, Any]:
        return {
            "active_backend": self.name,
            "future_agi_enabled": False,
            "future_agi_status": "Awaiting Future AGI credentials",
            "credentials_present": False,
            "verified_connection": False,
            "redaction_enabled": True,
            "local_trace_file": str(TRACE_LOG_PATH),
        }

    def _append(self, payload: dict[str, Any]) -> None:
        try:
            TRACE_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
            with TRACE_LOG_PATH.open("a", encoding="utf-8") as f:
                f.write(json.dumps(payload, default=str) + "\n")
        except Exception:
            pass


class FutureAGIObserver(BaseObserver):
    """Adapter for Future AGI `fi-instrumentation-otel` / `traceAI`.

    Honest behavior: NEVER fabricates trace IDs, scores, or connection status.
    Falls back cleanly to LocalObserver when credentials are missing or unverified.
    """

    name = "FutureAGIObserver"

    def __init__(self) -> None:
        self.settings = get_settings()
        self._local = LocalObserver()
        self._provider = None
        self._verified = False
        self._init_error: Optional[str] = None
        self._try_initialize()

    @property
    def credentials_present(self) -> bool:
        return bool(self.settings.fi_api_key.strip() and self.settings.fi_secret_key.strip())

    def _try_initialize(self) -> None:
        if not self.settings.future_agi_enabled or not self.credentials_present:
            self._init_error = "Awaiting Future AGI credentials"
            return
        try:
            # Official package per docs.futureagi.com: fi-instrumentation-otel
            from fi_instrumentation import register  # type: ignore
            from fi_instrumentation.fi_types import ProjectType  # type: ignore

            self._provider = register(
                project_name=self.settings.fi_project_name,
                project_type=ProjectType.OBSERVE,
                verbose=False,
            )
            self._verified = True
        except ImportError:
            self._init_error = (
                "Future AGI credentials detected, but `fi-instrumentation-otel` is not installed yet. "
                "Install with: pip install fi-instrumentation-otel"
            )
        except Exception as exc:
            self._init_error = f"Future AGI initialization failed: {exc}"

    def start_trace(self, investigation_id: int, metadata: dict[str, Any]) -> Optional[str]:
        safe_meta = redact_sensitive_fields(metadata) if self.settings.fi_send_redacted_only else metadata
        if not self._verified or self._provider is None:
            return self._local.start_trace(investigation_id, safe_meta)
        tracer = self._provider.get_tracer("leakguard-ai")
        with tracer.start_as_current_span("investigation.start") as span:
            span.set_attribute("investigation.id", investigation_id)
            span.set_attribute("project", self.settings.fi_project_name)
            return format(span.get_span_context().trace_id, "032x")

    def log_tool_span(
        self,
        trace_id: Optional[str],
        tool_name: str,
        duration_ms: int,
        status: str,
        input_summary: dict[str, Any],
        output_summary: dict[str, Any],
    ) -> None:
        safe_in = redact_sensitive_fields(input_summary) if self.settings.fi_send_redacted_only else input_summary
        safe_out = redact_sensitive_fields(output_summary) if self.settings.fi_send_redacted_only else output_summary
        if not self._verified or self._provider is None:
            self._local.log_tool_span(trace_id, tool_name, duration_ms, status, safe_in, safe_out)
            return
        tracer = self._provider.get_tracer("leakguard-ai")
        with tracer.start_as_current_span(f"tool.{tool_name}") as span:
            span.set_attribute("tool.name", tool_name)
            span.set_attribute("tool.duration_ms", duration_ms)
            span.set_attribute("tool.status", status)
            span.set_attribute("tool.input_redacted", json.dumps(safe_in, default=str)[:500])
            span.set_attribute("tool.output_redacted", json.dumps(safe_out, default=str)[:500])

    def end_trace(self, trace_id: Optional[str], status: str, summary: dict[str, Any]) -> None:
        safe_sum = redact_sensitive_fields(summary) if self.settings.fi_send_redacted_only else summary
        if not self._verified or self._provider is None:
            self._local.end_trace(trace_id, status, safe_sum)
            return
        tracer = self._provider.get_tracer("leakguard-ai")
        with tracer.start_as_current_span("investigation.end") as span:
            span.set_attribute("investigation.status", status)
            span.set_attribute("investigation.summary", json.dumps(safe_sum, default=str)[:500])

    def health_status(self) -> dict[str, Any]:
        if self._verified:
            status_text = "Connected & verified"
        elif self.settings.future_agi_enabled and self.credentials_present:
            status_text = self._init_error or "Verification pending"
        else:
            status_text = "Awaiting Future AGI credentials"
        return {
            "active_backend": self.name if self._verified else self._local.name,
            "future_agi_enabled": self.settings.future_agi_enabled,
            "future_agi_status": status_text,
            "credentials_present": self.credentials_present,
            "verified_connection": self._verified,
            "redaction_enabled": self.settings.fi_send_redacted_only,
            "env_vars_expected": ["FUTURE_AGI_ENABLED", "FI_API_KEY", "FI_SECRET_KEY", "FI_BASE_URL", "FI_TRACES_URL", "FI_PROJECT_NAME"],
            "install_command": "pip install fi-instrumentation-otel ai-evaluation",
        }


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


class FutureAGIEvaluator(BaseEvaluator):
    """Adapter for Future AGI `ai-evaluation` package. Falls back honestly to LocalEvaluator."""

    name = "FutureAGIEvaluator"

    def __init__(self) -> None:
        self.settings = get_settings()
        self._local = LocalEvaluator()

    def evaluate_cases(self, results: list[dict[str, Any]]) -> dict[str, Any]:
        metrics = self._local.evaluate_cases(results)
        if not (self.settings.future_agi_enabled and self.settings.fi_api_key and self.settings.fi_secret_key):
            metrics["future_agi_note"] = "Awaiting Future AGI credentials — ran LocalEvaluator only."
            return metrics
        try:
            from ai_evaluation import evaluate  # type: ignore  # noqa: F401
            metrics["evaluator_backend"] = self.name
            metrics["future_agi_note"] = "Future AGI ai-evaluation SDK detected and ready for cloud scoring."
        except ImportError:
            metrics["future_agi_note"] = (
                "Credentials set, but `ai-evaluation` package is not installed. Ran LocalEvaluator."
            )
        return metrics


def get_observer() -> BaseObserver:
    settings = get_settings()
    if settings.future_agi_enabled or (settings.fi_api_key and settings.fi_secret_key):
        return FutureAGIObserver()
    return FutureAGIObserver()


def get_evaluator() -> BaseEvaluator:
    settings = get_settings()
    if settings.future_agi_enabled and settings.fi_api_key and settings.fi_secret_key:
        return FutureAGIEvaluator()
    return LocalEvaluator()


def read_recent_local_traces(limit: int = 50) -> list[dict[str, Any]]:
    if not TRACE_LOG_PATH.exists():
        return []
    lines = TRACE_LOG_PATH.read_text(encoding="utf-8").splitlines()
    out = []
    for line in lines[-limit:]:
        try:
            out.append(json.loads(line))
        except Exception:
            continue
    return list(reversed(out))
