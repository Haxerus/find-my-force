from enum import Enum
from dataclasses import dataclass, field
from typing import Optional
import time


class Affiliation(str, Enum):
    FRIENDLY = "friendly"
    HOSTILE = "hostile"
    CIVILIAN = "civilian"


# Canonical set of known friendly signal types (lowercase for case-insensitive matching).
# Used by both the live scoring engine and the evaluation scorer.
FRIENDLY_SIGNAL_TYPES: frozenset[str] = frozenset(
    {"radar-altimeter", "satcom", "short-range"}
)


class SimulationState(str, Enum):
    STOPPED = "stopped"
    RUNNING = "running"
    PAUSED = "paused"


@dataclass
class Position:
    latitude: float
    longitude: float


@dataclass
class Waypoint:
    position: Position
    speed_mps: float  # Speed to travel TO this waypoint (m/s)


@dataclass
class ReceiverConfig:
    receiver_id: str
    position: Position
    sensitivity_dbm: float
    timing_accuracy_ns: float


@dataclass
class EmitterConfig:
    emitter_id: str
    signal_type: str        # HDF5 signal key, e.g. "Airborne-detection"
    modulation: str         # HDF5 modulation key, e.g. "pulsed"
    affiliation: Affiliation
    transmit_power_dbm: float
    transmit_interval_s: float
    position: Position      # Initial position
    waypoints: list[Waypoint] = field(default_factory=list)
    is_active: bool = True
    augmentation_profile: Optional[str] = None


@dataclass
class EmitterState:
    """Runtime state of an emitter during simulation."""
    config: EmitterConfig
    current_position: Position
    current_waypoint_index: int = 0
    last_transmit_time: float = 0.0
    waypoint_progress: float = 0.0


@dataclass
class Observation:
    observation_id: str
    timestamp: str            # ISO 8601
    receiver_id: str
    rssi_dbm: float
    iq_snapshot: list[float]  # 256 elements
    snr_estimate_db: float
    time_of_arrival_ns: Optional[float]
    # Ground truth (NEVER exposed to teams)
    _emitter_id: str = ""
    _true_signal_type: str = ""
    _true_modulation: str = ""
    _true_affiliation: str = ""
    _true_position_lat: float = 0.0
    _true_position_lon: float = 0.0


@dataclass
class Team:
    team_id: str
    team_name: str
    api_key: str
    created_at: float = field(default_factory=time.time)


@dataclass
class ClassificationSubmission:
    submission_id: str
    team_id: str
    observation_id: str
    classification_label: str
    confidence: float
    estimated_latitude: Optional[float] = None
    estimated_longitude: Optional[float] = None
    submitted_at: float = field(default_factory=time.time)


@dataclass
class PathLossConfig:
    rssi_ref_dbm: float
    d_ref_m: float
    path_loss_exponent: float
    rssi_noise_std_db: float


@dataclass
class Scenario:
    name: str
    description: str
    receivers: list[ReceiverConfig]
    emitters: list[EmitterConfig]
    path_loss: PathLossConfig
    simulation_duration_s: float = 18000.0
    tick_interval_s: float = 2.0
