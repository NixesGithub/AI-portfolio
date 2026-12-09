from dataclasses import replace

from fastapi.testclient import TestClient

from app.main import WEBHOOK_PATH, create_app
from app.twilio_client import compute_signature, valid_signature

from .conftest import PHONE

TOKEN = "s3cret"
BASE = "https://bot.example.com"


def test_firma_coincide_con_el_ejemplo_de_la_doc_de_twilio():
    # Vector de https://www.twilio.com/docs/usage/security
    params = {
        "CallSid": "CA1234567890ABCDE", "Caller": "+12349013030", "Digits": "1234",
        "From": "+12349013030", "To": "+18005551212",
    }
    url = "https://mycompany.com/myapp.php?foo=1&bar=2"
    assert compute_signature("12345", url, params) == "0/KCTR6DLpKmkAf8muzZqo1nDgQ="
    assert not valid_signature("12345", url, params, "otra")


def client_for(make, **kw):
    h = make()
    cfg = replace(h.cfg, twilio_auth_token=TOKEN, public_base_url=BASE, **kw)
    return h, TestClient(create_app(cfg, h.bot))


def post(client, params, sign=True):
    headers = {}
    if sign:
        headers["X-Twilio-Signature"] = compute_signature(TOKEN, BASE + WEBHOOK_PATH, params)
    return client.post(WEBHOOK_PATH, data=params, headers=headers)


def test_webhook_procesa_y_deduplica(make):
    h, client = client_for(make)
    params = {"From": PHONE, "Body": "hola", "MessageSid": "SM1", "NumMedia": "0"}
    with client:
        r = post(client, params)
        assert r.status_code == 200 and "<Response>" in r.text
        post(client, params)  # reintento de Twilio
    assert len(h.sent) == 1 and "Bolt" in h.sent[0][1]


def test_webhook_rechaza_firma_invalida(make):
    h, client = client_for(make)
    with client:
        r = post(client, {"From": PHONE, "Body": "hola", "MessageSid": "SM2"}, sign=False)
    assert r.status_code == 403 and h.sent == []


def test_webhook_pasa_los_adjuntos(make):
    h, client = client_for(make)
    h.to_docs()
    params = {
        "From": PHONE, "Body": "", "MessageSid": "SM3", "NumMedia": "1",
        "MediaUrl0": "https://api.twilio.com/x/Media/ME1", "MediaContentType0": "image/jpeg",
    }
    with client:
        post(client, params)
    assert "carnet de conducir" in h.sent[-1][1]


def test_admin_cerrado_sin_token(make):
    h, client = client_for(make, admin_token="adm")
    with client:
        assert client.get("/admin/leads").status_code == 404
        assert client.get("/admin/leads", headers={"X-Admin-Token": "adm"}).json() == []
