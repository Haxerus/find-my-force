from fastapi import APIRouter, Depends, HTTPException, status

from app.auth import get_settings, get_store, require_team_auth
from app.config import Settings
from app.models.domain import Team
from app.models.responses import TeamScoreResponse
from app.scoring.engine import ScoringEngine
from app.storage.memory import MemoryStore

router = APIRouter()


def get_scorer() -> ScoringEngine:
    from app.main import scoring_engine

    assert scoring_engine is not None
    return scoring_engine


@router.get("/scores/me", response_model=TeamScoreResponse)
async def my_scores(
    team: Team = Depends(require_team_auth),
    scorer: ScoringEngine = Depends(get_scorer),
    store: MemoryStore = Depends(get_store),
    settings: Settings = Depends(get_settings),
) -> TeamScoreResponse:
    if not store.check_team_rate(
        team.team_id, max_per_minute=settings.rate_limit_per_minute
    ):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded",
        )
    scores = scorer.compute_team_scores(team.team_id)
    return TeamScoreResponse(**scores)
