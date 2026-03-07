import uuid

from fastapi import APIRouter, Depends, HTTPException, status

from app.auth import get_settings, get_store, require_team_auth
from app.config import Settings
from app.models.domain import ClassificationSubmission, Team
from app.models.requests import BatchClassifyRequest, ClassifyRequest
from app.models.responses import (
    BatchClassifyResultResponse,
    ClassifyResultResponse,
)
from app.storage.memory import MemoryStore

router = APIRouter()


@router.post(
    "/submissions/classify", response_model=ClassifyResultResponse
)
async def submit_classification(
    body: ClassifyRequest,
    team: Team = Depends(require_team_auth),
    store: MemoryStore = Depends(get_store),
    settings: Settings = Depends(get_settings),
) -> ClassifyResultResponse:
    # Per-team rate check
    if not store.check_team_rate(
        team.team_id,
        max_per_minute=settings.rate_limit_submissions_per_minute,
    ):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded",
        )

    sub = ClassificationSubmission(
        submission_id=str(uuid.uuid4()),
        team_id=team.team_id,
        observation_id=body.observation_id,
        classification_label=body.classification_label,
        confidence=body.confidence,
        estimated_latitude=body.estimated_latitude,
        estimated_longitude=body.estimated_longitude,
    )
    result = store.add_submission(team.team_id, sub)
    return ClassifyResultResponse(
        submission_id=sub.submission_id,
        observation_id=body.observation_id,
        accepted=(result == "accepted"),
        message=result,
    )


@router.post(
    "/submissions/batch", response_model=BatchClassifyResultResponse
)
async def batch_submit(
    body: BatchClassifyRequest,
    team: Team = Depends(require_team_auth),
    store: MemoryStore = Depends(get_store),
    settings: Settings = Depends(get_settings),
) -> BatchClassifyResultResponse:
    # Rate check: count batch items against the limit
    batch_size = len(body.submissions)
    if not store.check_team_rate(
        team.team_id,
        max_per_minute=settings.rate_limit_submissions_per_minute,
        count=batch_size,
    ):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded",
        )

    results = []
    accepted = 0
    rejected = 0

    for item in body.submissions:
        sub = ClassificationSubmission(
            submission_id=str(uuid.uuid4()),
            team_id=team.team_id,
            observation_id=item.observation_id,
            classification_label=item.classification_label,
            confidence=item.confidence,
            estimated_latitude=item.estimated_latitude,
            estimated_longitude=item.estimated_longitude,
        )
        result = store.add_submission(team.team_id, sub)
        is_accepted = result == "accepted"
        if is_accepted:
            accepted += 1
        else:
            rejected += 1
        results.append(
            ClassifyResultResponse(
                submission_id=sub.submission_id,
                observation_id=item.observation_id,
                accepted=is_accepted,
                message=result,
            )
        )

    return BatchClassifyResultResponse(
        results=results,
        accepted_count=accepted,
        rejected_count=rejected,
    )
