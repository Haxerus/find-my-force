from typing import Optional

from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: str
    simulation_state: str
    evaluation_open: bool
    timestamp: str


class ReceiverResponse(BaseModel):
    receiver_id: str
    latitude: float
    longitude: float
    sensitivity_dbm: float
    timing_accuracy_ns: float


class ReceiversResponse(BaseModel):
    receivers: list[ReceiverResponse]


class PathLossResponse(BaseModel):
    rssi_ref_dbm: float
    d_ref_m: float
    path_loss_exponent: float
    rssi_noise_std_db: float


class ObservationResponse(BaseModel):
    observation_id: str
    timestamp: str
    receiver_id: str
    rssi_dbm: float
    iq_snapshot: list[float]
    snr_estimate_db: float
    time_of_arrival_ns: Optional[float]


class ObservationsListResponse(BaseModel):
    observations: list[ObservationResponse]
    count: int
    has_more: bool


class ClassifyResultResponse(BaseModel):
    submission_id: str
    observation_id: str
    accepted: bool
    message: str


class BatchClassifyResultResponse(BaseModel):
    results: list[ClassifyResultResponse]
    accepted_count: int
    rejected_count: int


class ClassScoreDetail(BaseModel):
    label: str
    precision: float
    recall: float
    f1: float
    count: int


class TeamScoreResponse(BaseModel):
    team_id: str
    team_name: str
    total_score: float
    classification_score: float
    geolocation_score: float
    novelty_detection_score: float
    submissions_count: int
    correct_classifications: int
    average_cep_meters: Optional[float]
    per_class_scores: list[ClassScoreDetail]
    last_submission_at: Optional[str]


class TeamResponse(BaseModel):
    team_id: str
    team_name: str
    api_key: str
    created_at: str


class TeamsListResponse(BaseModel):
    teams: list[TeamResponse]


class SimulationStatusResponse(BaseModel):
    state: str
    started_at: Optional[str]
    elapsed_seconds: float
    tick_count: int
    total_observations_generated: int
    active_emitters: int
    active_receivers: int


class GroundTruthEntry(BaseModel):
    observation_id: str
    emitter_id: str
    true_signal_type: str
    true_modulation: str
    true_affiliation: str
    true_latitude: float
    true_longitude: float
    timestamp: str


class GroundTruthResponse(BaseModel):
    entries: list[GroundTruthEntry]
    count: int


class AdminScoreEntry(BaseModel):
    team_id: str
    team_name: str
    total_score: float
    classification_score: float
    geolocation_score: float
    novelty_detection_score: float
    submissions_count: int
    per_class_scores: list[ClassScoreDetail]


class AdminScoresResponse(BaseModel):
    scores: list[AdminScoreEntry]


class AdminEvalScoreEntry(BaseModel):
    team_id: str
    team_name: str
    total_score: float
    classification_score: float
    geolocation_score: float
    novelty_detection_score: float
    submissions_count: int
    total_observations: int
    coverage: float
    average_cep_meters: Optional[float]
    attempts: int


class AdminEvalScoresResponse(BaseModel):
    scores: list[AdminEvalScoreEntry]


class EvalObservationsResponse(BaseModel):
    observations: list[ObservationResponse]
    count: int


class EvalScoreResponse(BaseModel):
    total_score: float
    classification_score: float
    geolocation_score: float
    novelty_detection_score: float
    total_observations: int
    submissions_count: int
    correct_classifications: int
    coverage: float
    average_cep_meters: Optional[float]
    per_class_scores: list[ClassScoreDetail]
    attempt_number: int
    is_best: bool
    best_total_score: float
    cooldown_seconds: int
