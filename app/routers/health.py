from datetime import datetime, timezone

from fastapi import APIRouter, Depends

from app.auth import get_store
from app.models.responses import HealthResponse
from app.simulation.engine import SimulationEngine
from app.storage.memory import MemoryStore

router = APIRouter()


def get_engine() -> SimulationEngine:
    from app.main import sim_engine

    assert sim_engine is not None
    return sim_engine


@router.get("/health", response_model=HealthResponse)
async def health_check(
    engine: SimulationEngine = Depends(get_engine),
    store: MemoryStore = Depends(get_store),
) -> HealthResponse:
    return HealthResponse(
        status="ok",
        simulation_state=engine.state.value,
        evaluation_open=store.is_eval_enabled(),
        timestamp=datetime.now(timezone.utc).isoformat(),
    )
