from decimal import Decimal
from types import SimpleNamespace
from app.services.email_generator import _amounts_validated
import pytest

@pytest.mark.parametrize("text,ok",[
    ("FND-002 ₹12,500",True),
    ("FND-002 INR 12500.00",True),
    ("FND-002 ₹1,25,000",False),
    ("FND-002 ₹12,500 plus ₹9,000",False),
    ("FND-002 ₹12,500 plus 9000",False),
    ("FND-002 ₹12500.01",False),
    ("FND-0023 ₹12,500",False),
    ("FND-002 -₹12500",False),
])
def test_exact_claim(text,ok):
    f=SimpleNamespace(finding_code="FND-002",difference_value=Decimal("12500.00"))
    assert _amounts_validated(text,f) is ok

def test_priority_and_preview(monkeypatch):
    from fastapi.testclient import TestClient
    from app.main import app
    from app.services.gemini_client import GeminiFreeClient
    with TestClient(app) as c:
        h={"Authorization":"Bearer "+c.post("/api/auth/demo-session").json()["access_token"]}
        monkeypatch.setattr(GeminiFreeClient,'configured',property(lambda self: True))
        monkeypatch.setattr(GeminiFreeClient,'generate_json',lambda *a,**k: {
            "selected_tools":["check_pending_refunds","check_pending_refunds","unknown"]})
        assert c.post('/api/demo/load',headers=h).json()['potential_exposure']==31100
        events=c.get('/api/investigations/latest',headers=h).json()['events']
        assert events[3]['tool_name']=='check_pending_refunds'
        assert len(set(e['tool_name'] for e in events))==len(events)==14
        def read():
            return next(f for f in c.get('/api/findings',headers=h).json()['findings'] if f['category']=='duplicate_payment')
        f=read()
        url='/api/recovery/%s/generate-email'%f['recovery_case']['id']
        def draft(amount):
            body=f"{f['supplier']} {f['invoice_reference']} {f['finding_code']} {amount}"
            monkeypatch.setattr(GeminiFreeClient,'generate_json',lambda *a,**k: {"subject":"Review","body":body})
            return c.post(url,json={"use_ai":True},headers=h).json()['generated_by']
        assert draft('₹12,500.00')=='gemini'
        assert draft('₹1,25,000.00')=='local_template_fallback'
        assert read()['recovery_case']['dispute_body']==f['recovery_case']['dispute_body']
