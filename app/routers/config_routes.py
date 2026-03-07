from fastapi import APIRouter, Depends, HTTPException, status

from app.auth import get_settings, get_store, require_team_auth
from app.config import Settings
from app.models.domain import Team
from app.models.responses import (
    PathLossResponse,
    ReceiverResponse,
    ReceiversResponse,
)
from app.simulation.engine import SimulationEngine
from app.storage.memory import MemoryStore

router = APIRouter()


def get_engine() -> SimulationEngine:
    from app.main import sim_engine

    assert sim_engine is not None
    return sim_engine


@router.get("/config/receivers", response_model=ReceiversResponse)
async def get_receivers(
    team: Team = Depends(require_team_auth),
    engine: SimulationEngine = Depends(get_engine),
    store: MemoryStore = Depends(get_store),
    settings: Settings = Depends(get_settings),
) -> ReceiversResponse:
    if not store.check_team_rate(
        team.team_id, max_per_minute=settings.rate_limit_per_minute
    ):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded",
        )
    receivers = engine.scenario.receivers
    return ReceiversResponse(
        receivers=[
            ReceiverResponse(
                receiver_id=r.receiver_id,
                latitude=r.position.latitude,
                longitude=r.position.longitude,
                sensitivity_dbm=r.sensitivity_dbm,
                timing_accuracy_ns=r.timing_accuracy_ns,
            )
            for r in receivers
        ]
    )


@router.get("/config/pathloss", response_model=PathLossResponse)
async def get_pathloss(
    team: Team = Depends(require_team_auth),
    engine: SimulationEngine = Depends(get_engine),
    store: MemoryStore = Depends(get_store),
    settings: Settings = Depends(get_settings),
) -> PathLossResponse:
    if not store.check_team_rate(
        team.team_id, max_per_minute=settings.rate_limit_per_minute
    ):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded",
        )
    pl = engine.scenario.path_loss
    return PathLossResponse(
        rssi_ref_dbm=pl.rssi_ref_dbm,
        d_ref_m=pl.d_ref_m,
        path_loss_exponent=pl.path_loss_exponent,
        rssi_noise_std_db=pl.rssi_noise_std_db,
    )
