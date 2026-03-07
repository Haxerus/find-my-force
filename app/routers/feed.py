import asyncio
import json
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sse_starlette.sse import EventSourceResponse

from app.auth import get_settings, get_store, require_team_auth
from app.config import Settings
from app.models.domain import Observation, Team
from app.models.responses import (
    ObservationResponse,
    ObservationsListResponse,
)
from app.storage.memory import MemoryStore

router = APIRouter()


def _observation_to_response(obs: Observation) -> ObservationResponse:
    """Convert domain Observation to response model, stripping ground truth."""
    return ObservationResponse(
        observation_id=obs.observation_id,
        timestamp=obs.timestamp,
        receiver_id=obs.receiver_id,
        rssi_dbm=obs.rssi_dbm,
        iq_snapshot=obs.iq_snapshot,
        snr_estimate_db=obs.snr_estimate_db,
        time_of_arrival_ns=obs.time_of_arrival_ns,
    )


def _observation_to_dict(obs: Observation) -> dict:
    """Convert domain Observation to dict for SSE, stripping ground truth."""
    return {
        "observation_id": obs.observation_id,
        "timestamp": obs.timestamp,
        "receiver_id": obs.receiver_id,
        "rssi_dbm": obs.rssi_dbm,
        "iq_snapshot": obs.iq_snapshot,
        "snr_estimate_db": obs.snr_estimate_db,
        "time_of_arrival_ns": obs.time_of_arrival_ns,
    }


@router.get("/feed/stream")
async def stream_observations(
    request: Request,
    team: Team = Depends(require_team_auth),
    store: MemoryStore = Depends(get_store),
) -> EventSourceResponse:
    """Server-Sent Events stream of observations."""
    queue: asyncio.Queue = asyncio.Queue(maxsize=500)
    if not store.add_sse_subscriber(queue):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Too many SSE connections",
        )

    async def event_generator():
        try:
            while True:
                if await request.is_disconnected():
                    break
                try:
                    obs = await asyncio.wait_for(queue.get(), timeout=30.0)
                    yield {
                        "event": "observation",
                        "data": json.dumps(_observation_to_dict(obs)),
                    }
                except asyncio.TimeoutError:
                    yield {"event": "keepalive", "data": ""}
        finally:
            store.remove_sse_subscriber(queue)

    return EventSourceResponse(event_generator())


@router.get(
    "/feed/observations", response_model=ObservationsListResponse
)
async def get_observations(
    since: Optional[str] = None,
    limit: int = Query(default=50, ge=1, le=500),
    receiver_id: Optional[str] = None,
    team: Team = Depends(require_team_auth),
    store: MemoryStore = Depends(get_store),
    settings: Settings = Depends(get_settings),
) -> ObservationsListResponse:
    """Polling endpoint: get recent observations."""
    if not store.check_team_rate(
        team.team_id, max_per_minute=settings.rate_limit_per_minute
    ):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded",
        )
    observations, has_more = store.get_observations_since(
        since, limit, receiver_id
    )
    return ObservationsListResponse(
        observations=[
            _observation_to_response(o) for o in observations
        ],
        count=len(observations),
        has_more=has_more,
    )
