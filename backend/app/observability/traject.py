"""Redacted TrajectDB outbox. Keys and ledger evidence never enter spans."""
from datetime import datetime, timezone
from uuid import uuid4
from urllib.parse import urlsplit

import httpx

from app.core.config import get_settings
from app.db.models import TraceDelivery
from app.observability.adapter import attr, ns, make_batch


def enqueue(db, bid, payload):
    db.add(TraceDelivery(business_id=bid, payload=payload))
    db.flush()
    if get_settings().trajectdb_url:
        sync(db, bid, 2)


def investigation(db, inv, suppressed):
    batch = make_batch(inv, "leakguard-ai")
    spans = batch["resourceSpans"][0]["scopeSpans"][0]["spans"]
    spans[0]["attributes"].extend([attr("learning.exclusions", suppressed),
                                   attr("finding.count", inv.findings_count)])
    enqueue(db, inv.business_id, batch)


def feedback(db, row):
    now = ns(datetime.now(timezone.utc))
    span = {"traceId": row.trace_id or uuid4().hex, "spanId": uuid4().hex[:16],
            "name": "learning." + row.state, "kind": 1, "startTimeUnixNano": str(now),
            "endTimeUnixNano": str(now + 1), "attributes": [
                attr("correction.category", row.category), attr("correction.reason", row.reason),
                attr("control.safe", row.evaluation.get("safe", False))]}
    enqueue(db, row.business_id, {"resourceSpans": [{
        "resource": {"attributes": [attr("service.name", "leakguard-ai")]},
        "scopeSpans": [{"scope": {"name": "leakguard"}, "spans": [span]}]}]})


def sync(db, bid, limit=10):
    try:
        _deliver(db, bid, limit)
    except (httpx.HTTPError, httpx.InvalidURL, ValueError, UnicodeError):
        # Invalid proxy, endpoint or header configuration must not break a run.
        return


def _deliver(db, bid, limit):
    settings = get_settings()
    url = settings.trajectdb_url.rstrip("/")
    if not url:
        return
    parts = urlsplit(url)
    if parts.scheme != "https" and not (parts.scheme == "http" and
            parts.hostname in {"127.0.0.1", "localhost", "::1"}):
        return
    key = settings.trajectdb_api_key
    headers = {"Authorization": "Bearer " + key} if key else {}
    rows = db.query(TraceDelivery).filter_by(business_id=bid, delivered=False).order_by(
        TraceDelivery.id).limit(limit).all()
    with httpx.Client(timeout=2, trust_env=False, follow_redirects=False) as client:
        for item in rows:
            try:
                response = client.post(url + "/v1/traces", json=item.payload, headers=headers)
                ack = response.raise_for_status().json()
                size = len(item.payload["resourceSpans"][0]["scopeSpans"][0]["spans"])
                if ack.get("acceptedSpans") != size or ack.get("partialSuccess"):
                    break
            except (httpx.HTTPError, ValueError, AttributeError):
                break
            item.delivered = True
    db.flush()
