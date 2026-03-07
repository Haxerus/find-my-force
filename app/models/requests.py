from typing import Optional

from pydantic import BaseModel, Field


class ClassifyRequest(BaseModel):
    observation_id: str = Field(..., min_length=1, max_length=64)
    classification_label: str = Field(..., min_length=1, max_length=100)
    confidence: float = Field(..., ge=0.0, le=1.0)
    estimated_latitude: Optional[float] = Field(None, ge=-90.0, le=90.0)
    estimated_longitude: Optional[float] = Field(None, ge=-180.0, le=180.0)


class BatchClassifyRequest(BaseModel):
    submissions: list[ClassifyRequest] = Field(
        ..., min_length=1, max_length=100
    )


class RegisterTeamRequest(BaseModel):
    team_name: str = Field(
        ...,
        min_length=1,
        max_length=100,
        pattern=r"^[a-zA-Z0-9\s\-_]+$",
    )


class WaypointSchema(BaseModel):
    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)
    speed_mps: float = Field(..., ge=0.0, le=100.0)


class ReceiverConfigSchema(BaseModel):
    receiver_id: str = Field(..., min_length=1, max_length=32)
    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)
    sensitivity_dbm: float = Field(..., ge=-150.0, le=0.0)
    timing_accuracy_ns: float = Field(..., ge=0.0, le=1000.0)


class EmitterConfigSchema(BaseModel):
    emitter_id: str = Field(..., min_length=1, max_length=32)
    signal_type: str = Field(..., min_length=1, max_length=50)
    modulation: str = Field(..., min_length=1, max_length=50)
    affiliation: str = Field(..., pattern=r"^(friendly|hostile|civilian)$")
    transmit_power_dbm: float = Field(..., ge=-30.0, le=60.0)
    transmit_interval_s: float = Field(..., gt=0.0, le=300.0)
    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)
    waypoints: list[WaypointSchema] = Field(default_factory=list)
    is_active: bool = True
    augmentation_profile: Optional[str] = None


class PathLossSchema(BaseModel):
    rssi_ref_dbm: float = Field(..., ge=-100.0, le=50.0)
    d_ref_m: float = Field(..., gt=0.0, le=100.0)
    path_loss_exponent: float = Field(..., ge=1.5, le=6.0)
    rssi_noise_std_db: float = Field(..., ge=0.0, le=20.0)


class EvalSubmitItem(BaseModel):
    observation_id: str = Field(..., min_length=1, max_length=64)
    classification_label: str = Field(..., min_length=1, max_length=100)
    confidence: float = Field(..., ge=0.0, le=1.0)
    estimated_latitude: Optional[float] = Field(None, ge=-90.0, le=90.0)
    estimated_longitude: Optional[float] = Field(
        None, ge=-180.0, le=180.0
    )


class EvalSubmitRequest(BaseModel):
    submissions: list[EvalSubmitItem] = Field(
        ..., min_length=1, max_length=200
    )


class UpdateScenarioRequest(BaseModel):
    receivers: Optional[list[ReceiverConfigSchema]] = None
    emitters: Optional[list[EmitterConfigSchema]] = None
    path_loss: Optional[PathLossSchema] = None
    tick_interval_s: Optional[float] = Field(None, gt=0.1, le=30.0)
