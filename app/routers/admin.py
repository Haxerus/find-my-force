from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status

from app.auth import get_store, require_admin_auth
from app.models.domain import (
    Affiliation,
    EmitterConfig,
    PathLossConfig,
    Position,
    ReceiverConfig,
    Scenario,
    Waypoint,
)
from app.models.requests import RegisterTeamRequest, UpdateScenarioRequest
from app.models.responses import (
    AdminEvalScoreEntry,
    AdminEvalScoresResponse,
    AdminScoreEntry,
    AdminScoresResponse,
    GroundTruthEntry,
    GroundTruthResponse,
    SimulationStatusResponse,
    TeamResponse,
    TeamsListResponse,
)
from app.scoring.engine import ScoringEngine
from app.simulation.engine import SimulationEngine
from app.storage.memory import MemoryStore

router = APIRouter()


def get_engine() -> SimulationEngine:
    from app.main import sim_engine

    assert sim_engine is not None
    return sim_engine


def get_scorer() -> ScoringEngine:
    from app.main import scoring_engine

    assert scoring_engine is not None
    return scoring_engine


# --- Simulation control ---


@router.post("/admin/simulation/start")
async def start_simulation(
    _: bool = Depends(require_admin_auth),
    engine: SimulationEngine = Depends(get_engine),
) -> dict:
    await engine.start()
    return {"status": "started"}


@router.post("/admin/simulation/stop")
async def stop_simulation(
    _: bool = Depends(require_admin_auth),
    engine: SimulationEngine = Depends(get_engine),
) -> dict:
    await engine.stop()
    return {"status": "stopped"}


@router.post("/admin/simulation/reset")
async def reset_simulation(
    _: bool = Depends(require_admin_auth),
    engine: SimulationEngine = Depends(get_engine),
) -> dict:
    await engine.reset()
    return {"status": "reset"}


@router.get(
    "/admin/simulation/status", response_model=SimulationStatusResponse
)
async def simulation_status(
    _: bool = Depends(require_admin_auth),
    engine: SimulationEngine = Depends(get_engine),
) -> SimulationStatusResponse:
    info = engine.status_info
    return SimulationStatusResponse(**info)


# --- Team management ---


@router.post("/admin/teams", response_model=TeamResponse)
async def register_team(
    body: RegisterTeamRequest,
    _: bool = Depends(require_admin_auth),
    store: MemoryStore = Depends(get_store),
) -> TeamResponse:
    team = store.register_team(body.team_name)
    return TeamResponse(
        team_id=team.team_id,
        team_name=team.team_name,
        api_key=team.api_key,
        created_at=datetime.fromtimestamp(
            team.created_at, tz=timezone.utc
        ).isoformat(),
    )


@router.get("/admin/teams", response_model=TeamsListResponse)
async def list_teams(
    _: bool = Depends(require_admin_auth),
    store: MemoryStore = Depends(get_store),
) -> TeamsListResponse:
    teams = store.list_teams()
    return TeamsListResponse(
        teams=[
            TeamResponse(
                team_id=t.team_id,
                team_name=t.team_name,
                api_key=t.api_key,
                created_at=datetime.fromtimestamp(
                    t.created_at, tz=timezone.utc
                ).isoformat(),
            )
            for t in teams
        ]
    )


@router.delete("/admin/teams/{team_id}")
async def delete_team(
    team_id: str,
    _: bool = Depends(require_admin_auth),
    store: MemoryStore = Depends(get_store),
) -> dict:
    success = store.delete_team(team_id)
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Team not found",
        )
    return {"status": "deleted", "team_id": team_id}


# --- Scenario management ---


@router.put("/admin/scenario")
async def update_scenario(
    body: UpdateScenarioRequest,
    _: bool = Depends(require_admin_auth),
    engine: SimulationEngine = Depends(get_engine),
) -> dict:
    current = engine.scenario

    receivers = current.receivers
    if body.receivers is not None:
        receivers = [
            ReceiverConfig(
                receiver_id=r.receiver_id,
                position=Position(
                    latitude=r.latitude, longitude=r.longitude
                ),
                sensitivity_dbm=r.sensitivity_dbm,
                timing_accuracy_ns=r.timing_accuracy_ns,
            )
            for r in body.receivers
        ]

    emitters = current.emitters
    if body.emitters is not None:
        emitters = [
            EmitterConfig(
                emitter_id=e.emitter_id,
                signal_type=e.signal_type,
                modulation=e.modulation,
                affiliation=Affiliation(e.affiliation),
                transmit_power_dbm=e.transmit_power_dbm,
                transmit_interval_s=e.transmit_interval_s,
                position=Position(
                    latitude=e.latitude, longitude=e.longitude
                ),
                waypoints=[
                    Waypoint(
                        position=Position(
                            latitude=w.latitude,
                            longitude=w.longitude,
                        ),
                        speed_mps=w.speed_mps,
                    )
                    for w in e.waypoints
                ],
                is_active=e.is_active,
                augmentation_profile=e.augmentation_profile,
            )
            for e in body.emitters
        ]

    path_loss = current.path_loss
    if body.path_loss is not None:
        path_loss = PathLossConfig(
            rssi_ref_dbm=body.path_loss.rssi_ref_dbm,
            d_ref_m=body.path_loss.d_ref_m,
            path_loss_exponent=body.path_loss.path_loss_exponent,
            rssi_noise_std_db=body.path_loss.rssi_noise_std_db,
        )

    tick = body.tick_interval_s or current.tick_interval_s

    new_scenario = Scenario(
        name=current.name,
        description=current.description,
        receivers=receivers,
        emitters=emitters,
        path_loss=path_loss,
        simulation_duration_s=current.simulation_duration_s,
        tick_interval_s=tick,
    )

    engine.update_scenario(new_scenario)
    return {"status": "updated"}


# --- Evaluation toggle ---


@router.post("/admin/evaluation/enable")
async def enable_evaluation(
    _: bool = Depends(require_admin_auth),
    store: MemoryStore = Depends(get_store),
) -> dict:
    store.set_eval_enabled(True)
    return {"status": "enabled", "evaluation_open": True}


@router.post("/admin/evaluation/disable")
async def disable_evaluation(
    _: bool = Depends(require_admin_auth),
    store: MemoryStore = Depends(get_store),
) -> dict:
    store.set_eval_enabled(False)
    return {"status": "disabled", "evaluation_open": False}


@router.get("/admin/evaluation/status")
async def evaluation_status(
    _: bool = Depends(require_admin_auth),
    store: MemoryStore = Depends(get_store),
) -> dict:
    return {"evaluation_open": store.is_eval_enabled()}


@router.get(
    "/admin/evaluation/scores",
    response_model=AdminEvalScoresResponse,
)
async def admin_eval_scores(
    _: bool = Depends(require_admin_auth),
    store: MemoryStore = Depends(get_store),
) -> AdminEvalScoresResponse:
    all_best = store.get_all_eval_best_scores()
    teams = store.list_teams()
    team_names = {t.team_id: t.team_name for t in teams}

    entries = []
    for team_id, score in all_best.items():
        attempts, _ = store.get_eval_attempt_info(team_id)
        entries.append(
            AdminEvalScoreEntry(
                team_id=team_id,
                team_name=team_names.get(team_id, "unknown"),
                total_score=score["total_score"],
                classification_score=score["classification_score"],
                geolocation_score=score["geolocation_score"],
                novelty_detection_score=score["novelty_detection_score"],
                submissions_count=score["submissions_count"],
                total_observations=score["total_observations"],
                coverage=score["coverage"],
                average_cep_meters=score["average_cep_meters"],
                attempts=attempts,
            )
        )

    entries.sort(key=lambda e: e.total_score, reverse=True)
    return AdminEvalScoresResponse(scores=entries)


# --- Ground truth and scores ---


@router.get(
    "/admin/ground-truth", response_model=GroundTruthResponse
)
async def get_ground_truth(
    _: bool = Depends(require_admin_auth),
    store: MemoryStore = Depends(get_store),
) -> GroundTruthResponse:
    observations = store.get_all_ground_truth()
    return GroundTruthResponse(
        entries=[
            GroundTruthEntry(
                observation_id=o.observation_id,
                emitter_id=o._emitter_id,
                true_signal_type=o._true_signal_type,
                true_modulation=o._true_modulation,
                true_affiliation=o._true_affiliation,
                true_latitude=o._true_position_lat,
                true_longitude=o._true_position_lon,
                timestamp=o.timestamp,
            )
            for o in observations
        ],
        count=len(observations),
    )


@router.get("/admin/scores", response_model=AdminScoresResponse)
async def admin_scores(
    _: bool = Depends(require_admin_auth),
    store: MemoryStore = Depends(get_store),
    scorer: ScoringEngine = Depends(get_scorer),
) -> AdminScoresResponse:
    teams = store.list_teams()
    scores = []
    for t in teams:
        s = scorer.compute_team_scores(t.team_id)
        scores.append(
            AdminScoreEntry(
                team_id=s["team_id"],
                team_name=s["team_name"],
                total_score=s["total_score"],
                classification_score=s["classification_score"],
                geolocation_score=s["geolocation_score"],
                novelty_detection_score=s["novelty_detection_score"],
                submissions_count=s["submissions_count"],
                per_class_scores=s["per_class_scores"],
            )
        )
    return AdminScoresResponse(scores=scores)
