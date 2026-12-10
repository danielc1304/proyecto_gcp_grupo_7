import json
import logging
import re
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi import Depends, FastAPI, HTTPException, status
from google.auth.exceptions import GoogleAuthError
from google.api_core.exceptions import GoogleAPICallError
from google.cloud import firestore
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.cloud_clients import (
    get_firestore_client,
    get_publisher,
    get_signing_credentials,
    get_storage_client,
)
from app.config import get_settings
from app.database import get_session
from app.models import Assignment, Driver, Vehicle
from app.schemas import (
    AssignmentCreate,
    DriverCreate,
    EvidencePolicyRequest,
    PositionResponse,
    TelemetryCreate,
    VehicleCreate,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("fleetmonitor")
settings = get_settings()
app = FastAPI(title="FleetMonitor API", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        origin.strip()
        for origin in settings.upload_allowed_origins.split(",")
        if origin.strip()
    ],
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type"],
)


@app.get("/healthz", include_in_schema=False)
def healthz():
    return {"status": "ok"}


@app.get("/v1/config")
def public_config():
    return {"speed_limit_kph": settings.speed_limit_kph}


@app.post("/v1/vehicles", status_code=status.HTTP_201_CREATED)
def create_vehicle(payload: VehicleCreate, session: Session = Depends(get_session)):
    vehicle = Vehicle(id=payload.id, plate=payload.plate)
    session.add(vehicle)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="El identificador o la placa ya está registrado",
        ) from exc
    return {"id": vehicle.id, "plate": vehicle.plate}


@app.post("/v1/drivers", status_code=status.HTTP_201_CREATED)
def create_driver(payload: DriverCreate, session: Session = Depends(get_session)):
    driver = Driver(
        id=payload.id,
        full_name=payload.full_name,
        employee_number=payload.employee_number,
    )
    session.add(driver)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="El identificador o número de empleado ya está registrado",
        ) from exc
    return {"id": driver.id, "full_name": driver.full_name}


@app.post("/v1/assignments", status_code=status.HTTP_201_CREATED)
def create_assignment(
    payload: AssignmentCreate, session: Session = Depends(get_session)
):
    assignment = Assignment(
        id=str(payload.id),
        vehicle_id=payload.vehicle_id,
        driver_id=payload.driver_id,
    )
    session.add(assignment)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Camión o chofer inexistente, o ya tiene una asignación activa"
            ),
        ) from exc
    return {
        "id": assignment.id,
        "vehicle_id": assignment.vehicle_id,
        "driver_id": assignment.driver_id,
    }


@app.post("/v1/assignments/{assignment_id}/close")
def close_assignment(assignment_id: str, session: Session = Depends(get_session)):
    assignment = session.get(Assignment, assignment_id)
    if assignment is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No se encontró la asignación",
        )
    if assignment.ended_at is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="La asignación ya está cerrada",
        )

    assignment.ended_at = datetime.now(timezone.utc)
    session.commit()
    return {"id": assignment.id, "ended_at": assignment.ended_at}


@app.post("/v1/telemetry", status_code=status.HTTP_202_ACCEPTED)
def ingest_telemetry(payload: TelemetryCreate):
    recorded_at = payload.recorded_at or datetime.now(timezone.utc)
    event = {
        "event_id": str(payload.event_id),
        "vehicle_id": payload.vehicle_id,
        "latitude": payload.latitude,
        "longitude": payload.longitude,
        "speed_kph": payload.speed_kph,
        "recorded_at": recorded_at.isoformat(),
        "speeding": payload.speed_kph > settings.speed_limit_kph,
    }
    db = get_firestore_client()
    event_ref = db.collection("telemetry_events").document(event["event_id"])
    position_ref = db.collection("latest_positions").document(payload.vehicle_id)
    transaction = db.transaction()

    @firestore.transactional
    def persist(transaction):
        stored_event = event_ref.get(transaction=transaction)
        if stored_event.exists and stored_event.to_dict() != event:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="event_id ya fue usado con datos diferentes",
            )
        current = position_ref.get(transaction=transaction)
        if not stored_event.exists:
            transaction.set(event_ref, event, merge=False)
        if not current.exists or current.to_dict()["recorded_at"] < event["recorded_at"]:
            transaction.set(position_ref, event, merge=False)

    try:
        persist(transaction)
    except (GoogleAPICallError, TimeoutError) as exc:
        logger.exception("No se pudo persistir la telemetría")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="No fue posible guardar la telemetría",
        ) from exc

    analytics_event = {
        "event_id": event["event_id"],
        "vehiculo_id": event["vehicle_id"],
        "marca_tiempo": event["recorded_at"],
        "latitud": event["latitude"],
        "longitud": event["longitude"],
        "velocidad_kmh": event["speed_kph"],
        "exceso_velocidad": event["speeding"],
    }
    try:
        topic_path = get_publisher().topic_path(
            settings.google_cloud_project, settings.telemetry_topic
        )
        get_publisher().publish(
            topic_path,
            json.dumps(analytics_event).encode("utf-8"),
            event_id=event["event_id"],
            speeding=str(event["speeding"]).lower(),
        ).result(timeout=3)
    except (GoogleAPICallError, TimeoutError) as exc:
        logger.exception("Falló la publicación del evento de telemetría")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Telemetría guardada, pero no se pudo publicar el evento",
        ) from exc

    return {"event_id": event["event_id"], "recorded_at": event["recorded_at"]}


@app.get("/v1/positions", response_model=list[PositionResponse])
def list_latest_positions():
    snapshots = get_firestore_client().collection("latest_positions").stream()
    return [snapshot.to_dict() for snapshot in snapshots]


@app.get("/v1/vehicles/{vehicle_id}/position", response_model=PositionResponse)
def get_latest_position(vehicle_id: str):
    snapshot = (
        get_firestore_client().collection("latest_positions").document(vehicle_id).get()
    )
    if not snapshot.exists:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No hay telemetría para ese vehículo",
        )
    data = snapshot.to_dict()
    return {
        "vehicle_id": data["vehicle_id"],
        "latitude": data["latitude"],
        "longitude": data["longitude"],
        "speed_kph": data["speed_kph"],
        "recorded_at": data["recorded_at"],
        "event_id": data["event_id"],
    }


@app.post("/v1/evidence/upload-policy")
def create_evidence_upload_policy(payload: EvidencePolicyRequest):
    if payload.content_length > settings.max_upload_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"El archivo supera {settings.max_upload_bytes} bytes",
        )

    safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", payload.file_name)[:120]
    object_name = f"evidence/{payload.vehicle_id}/{uuid4()}-{safe_name}"
    storage_client = get_storage_client()
    try:
        policy = storage_client.generate_signed_post_policy_v4(
            bucket_name=settings.upload_bucket,
            blob_name=object_name,
            expiration=timedelta(minutes=15),
            fields={"Content-Type": payload.content_type},
            conditions=[
                ["content-length-range", 1, settings.max_upload_bytes],
                ["eq", "$Content-Type", payload.content_type],
                ["eq", "$key", object_name],
            ],
            credentials=get_signing_credentials(),
            scheme="https",
        )
    except (GoogleAPICallError, GoogleAuthError, TimeoutError, ValueError) as exc:
        logger.exception("No se pudo generar la política de carga firmada")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="No fue posible preparar la carga del archivo",
        ) from exc
    return {
        "upload_url": policy["url"],
        "fields": policy["fields"],
        "object_name": object_name,
        "expires_in_seconds": 900,
        "maximum_bytes": settings.max_upload_bytes,
    }
