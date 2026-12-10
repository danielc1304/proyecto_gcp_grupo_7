from datetime import datetime, timezone

import pytest
from pydantic import ValidationError
from fastapi.testclient import TestClient

from app.main import app
from app.schemas import EvidencePolicyRequest, TelemetryCreate


def test_healthz_does_not_require_cloud_services():
    response = TestClient(app).get("/healthz")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_public_config_exposes_configured_speed_limit(monkeypatch):
    import app.main as main

    monkeypatch.setattr(main.settings, "speed_limit_kph", 90)
    response = TestClient(app).get("/v1/config")

    assert response.status_code == 200
    assert response.json() == {"speed_limit_kph": 90}


def test_telemetry_publishes_bigquery_schema_and_speed_filter(monkeypatch):
    import json
    import app.main as main

    published = {}

    class Snapshot:
        exists = False

    class Document:
        def get(self, transaction=None):
            return Snapshot()

    class Collection:
        def document(self, _document_id):
            return Document()

    class FakeFirestore:
        def collection(self, _collection_name):
            return Collection()

        def transaction(self):
            return FakeTransaction()

    class FakePublisher:
        def topic_path(self, project, topic):
            return f"{project}/{topic}"

        def publish(self, topic, data, **attributes):
            published["topic"] = topic
            published["event"] = json.loads(data)
            published["attributes"] = attributes

            class Result:
                def result(self, timeout=None):
                    return "message-id"

            return Result()

    class FakeTransaction:
        def set(self, reference, value, merge=False):
            return None

    monkeypatch.setattr(main.firestore, "transactional", lambda handler: handler)
    monkeypatch.setattr(main, "get_firestore_client", FakeFirestore)
    monkeypatch.setattr(main, "get_publisher", FakePublisher)
    monkeypatch.setattr(main.settings, "speed_limit_kph", 80)

    main.ingest_telemetry(
        TelemetryCreate(
            event_id="d9428888-122b-4b9d-aac2-8b5a1f0b557a",
            vehicle_id="truck-001",
            latitude=3.45,
            longitude=-76.52,
            speed_kph=81,
        )
    )

    assert published["event"]["vehiculo_id"] == "truck-001"
    assert published["event"]["velocidad_kmh"] == 81
    assert published["event"]["exceso_velocidad"] is True
    assert published["attributes"]["speeding"] == "true"


def test_evidence_policy_is_signed_and_expires_after_15_minutes(monkeypatch):
    class FakeStorageClient:
        def generate_signed_post_policy_v4(self, **kwargs):
            assert kwargs["bucket_name"] == "test-bucket"
            assert kwargs["scheme"] == "https"
            assert kwargs["expiration"].total_seconds() == 900
            assert ["content-length-range", 1, 5 * 1024 * 1024] in kwargs["conditions"]
            return {"url": "https://storage.example/upload", "fields": {"key": "evidence/test"}}

    import app.main as main

    monkeypatch.setattr(main.settings, "upload_bucket", "test-bucket")
    monkeypatch.setattr(main, "get_storage_client", FakeStorageClient)
    monkeypatch.setattr(main, "get_signing_credentials", lambda: object())

    response = TestClient(app).post(
        "/v1/evidence/upload-policy",
        json={
            "vehicle_id": "truck-1",
            "file_name": "evidence.jpg",
            "content_type": "image/jpeg",
            "content_length": 5 * 1024 * 1024,
        },
    )

    assert response.status_code == 200
    assert response.json()["expires_in_seconds"] == 900
    assert response.json()["maximum_bytes"] == 5 * 1024 * 1024


def test_evidence_policy_rejects_file_over_five_mib():
    response = TestClient(app).post(
        "/v1/evidence/upload-policy",
        json={
            "vehicle_id": "truck-1",
            "file_name": "evidence.jpg",
            "content_type": "image/jpeg",
            "content_length": 5 * 1024 * 1024 + 1,
        },
    )

    assert response.status_code == 413


def test_telemetry_rejects_coordinates_outside_earth():
    with pytest.raises(ValidationError):
        TelemetryCreate(
            vehicle_id="truck-1",
            latitude=91,
            longitude=0,
            speed_kph=40,
        )


def test_telemetry_requires_timezone_for_client_timestamp():
    with pytest.raises(ValidationError):
        TelemetryCreate(
            vehicle_id="truck-1",
            latitude=3.45,
            longitude=-76.52,
            speed_kph=40,
            recorded_at=datetime(2026, 1, 1),
        )


def test_telemetry_normalizes_timestamp_to_utc():
    event = TelemetryCreate(
        vehicle_id="truck-1",
        latitude=3.45,
        longitude=-76.52,
        speed_kph=40,
        recorded_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )
    assert event.recorded_at == datetime(2026, 1, 1, tzinfo=timezone.utc)


def test_evidence_accepts_only_supported_image_types():
    with pytest.raises(ValidationError):
        EvidencePolicyRequest(
            vehicle_id="truck-1",
            file_name="proof.svg",
            content_type="image/svg+xml",
            content_length=100,
        )
