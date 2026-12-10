import base64
import json

import pytest

import main


class FakeRequest:
    def __init__(self, event):
        data = base64.b64encode(json.dumps(event).encode()).decode()
        self.payload = {"message": {"data": data}}

    def get_json(self, silent=False):
        return self.payload


def test_non_speeding_event_is_acknowledged(monkeypatch):
    monkeypatch.setattr(main.httpx, "post", lambda *args, **kwargs: pytest.fail("No debe enviar correo"))

    assert main.send_speed_alert(FakeRequest({"exceso_velocidad": False})) == ("", 204)


def test_speeding_event_sends_idempotent_email(monkeypatch):
    sent = {}

    class FakeResponse:
        def raise_for_status(self):
            return None

    def fake_post(url, **kwargs):
        sent["url"] = url
        sent.update(kwargs)
        return FakeResponse()

    monkeypatch.setattr(main.httpx, "post", fake_post)
    monkeypatch.setenv("RESEND_API_KEY", "test-key")
    monkeypatch.setenv("ALERT_EMAIL_FROM", "FleetMonitor <alerts@example.com>")
    monkeypatch.setenv("ALERT_EMAIL_TO", "ops@example.com")
    event = {
        "event_id": "event-123",
        "vehiculo_id": "truck-001",
        "marca_tiempo": "2026-12-08T12:00:00+00:00",
        "latitud": 3.45,
        "longitud": -76.52,
        "velocidad_kmh": 95,
        "exceso_velocidad": True,
    }

    assert main.send_speed_alert(FakeRequest(event)) == ("", 204)
    assert sent["headers"]["Idempotency-Key"] == "event-123"
    assert sent["json"]["to"] == ["ops@example.com"]
    assert "95 km/h" in sent["json"]["text"]


def test_email_failure_is_raised_for_pubsub_retry(monkeypatch):
    class FailedResponse:
        def raise_for_status(self):
            raise RuntimeError("Resend no disponible")

    monkeypatch.setattr(main.httpx, "post", lambda *args, **kwargs: FailedResponse())
    monkeypatch.setenv("RESEND_API_KEY", "test-key")
    monkeypatch.setenv("ALERT_EMAIL_FROM", "FleetMonitor <alerts@example.com>")
    monkeypatch.setenv("ALERT_EMAIL_TO", "ops@example.com")
    event = {
        "event_id": "event-123",
        "vehiculo_id": "truck-001",
        "marca_tiempo": "2026-12-08T12:00:00+00:00",
        "latitud": 3.45,
        "longitud": -76.52,
        "velocidad_kmh": 95,
        "exceso_velocidad": True,
    }

    with pytest.raises(RuntimeError, match="Resend no disponible"):
        main.send_speed_alert(FakeRequest(event))
