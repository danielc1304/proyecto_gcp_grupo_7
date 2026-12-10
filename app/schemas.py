from datetime import datetime, timezone
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator

SAFE_ID = r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$"


class VehicleCreate(BaseModel):
    id: str = Field(pattern=SAFE_ID)
    plate: str = Field(min_length=1, max_length=24)


class DriverCreate(BaseModel):
    id: str = Field(pattern=SAFE_ID)
    full_name: str = Field(min_length=1, max_length=160)
    employee_number: str = Field(min_length=1, max_length=64)


class AssignmentCreate(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    vehicle_id: str = Field(pattern=SAFE_ID)
    driver_id: str = Field(pattern=SAFE_ID)


class TelemetryCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    event_id: UUID = Field(default_factory=uuid4)
    vehicle_id: str = Field(pattern=SAFE_ID)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    speed_kph: float = Field(ge=0, le=300)
    recorded_at: datetime | None = None

    @field_validator("recorded_at")
    @classmethod
    def normalize_recorded_at(cls, value: datetime | None) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("recorded_at debe incluir zona horaria")
        return value.astimezone(timezone.utc)


class EvidencePolicyRequest(BaseModel):
    vehicle_id: str = Field(pattern=SAFE_ID)
    file_name: str = Field(min_length=1, max_length=180)
    content_type: str = Field(pattern=r"^image/(jpeg|png|webp)$")
    content_length: int = Field(gt=0)


class PositionResponse(BaseModel):
    vehicle_id: str
    latitude: float
    longitude: float
    speed_kph: float
    recorded_at: datetime
    event_id: str
