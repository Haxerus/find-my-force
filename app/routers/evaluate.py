import time
import uuid

from fastapi import APIRouter, Depends, HTTPException, status

from app.auth import get_store, require_team_auth
from app.evaluation import (
    EVAL_COOLDOWN_SECONDS,
    score_eval_submissions,
)
from app.models.domain import ClassificationSubmission, Team
from app.models.requests import EvalSubmitRequest
from app.models.responses import (
    EvalObservationsResponse,
    EvalScoreResponse,
    ObservationResponse,
)
from app.storage.memory import MemoryStore

router = APIRouter(prefix="/evaluate", tags=["Evaluate"])


@router.get("/observations", response_model=EvalObservationsResponse)
async def get_eval_observations(
    team: Team = Depends(require_team_auth),
    store: MemoryStore = Depends(get_store),
):
    """Get the fixed evaluation dataset. Same observations for every team."""
    if not store.is_eval_enabled():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Evaluation is not currently enabled. It will be opened by admins later.",
        )
    eval_obs = store.get_eval_observations()
    if not eval_obs:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Evaluation dataset not yet generated",
        )

    return EvalObservationsResponse(
        observations=[
            ObservationResponse(
                observation_id=obs.observation_id,
                timestamp=obs.timestamp,
                receiver_id=obs.receiver_id,
                rssi_dbm=obs.rssi_dbm,
                iq_snapshot=obs.iq_snapshot,
                snr_estimate_db=obs.snr_estimate_db,
                time_of_arrival_ns=obs.time_of_arrival_ns,
            )
            for obs in eval_obs
        ],
        count=len(eval_obs),
    )


@router.post("/submit", response_model=EvalScoreResponse)
async def submit_eval(
    body: EvalSubmitRequest,
    team: Team = Depends(require_team_auth),
    store: MemoryStore = Depends(get_store),
):
    """Submit classifications for ALL eval observations. Returns scores immediately.

    - 60-second cooldown between attempts.
    - Unsubmitted observations count as wrong.
    - Your best score is tracked across attempts.
    """
    if not store.is_eval_enabled():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Evaluation is not currently enabled. It will be opened by admins later.",
        )
    eval_obs = store.get_eval_observations()
    if not eval_obs:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Evaluation dataset not yet generated",
        )

    # Check cooldown
    attempt_count, last_attempt = store.get_eval_attempt_info(team.team_id)
    now = time.time()
    time_since_last = now - last_attempt
    if last_attempt > 0 and time_since_last < EVAL_COOLDOWN_SECONDS:
        remaining = int(EVAL_COOLDOWN_SECONDS - time_since_last) + 1
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Cooldown active. Try again in {remaining} seconds.",
        )

    # Validate observation IDs
    valid_obs_ids = {obs.observation_id for obs in eval_obs}
    for item in body.submissions:
        if item.observation_id not in valid_obs_ids:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unknown eval observation_id: {item.observation_id}",
            )

    # Check for duplicate observation IDs in submission
    seen_ids = set()
    for item in body.submissions:
        if item.observation_id in seen_ids:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Duplicate observation_id: {item.observation_id}",
            )
        seen_ids.add(item.observation_id)

    # Convert to ClassificationSubmission objects
    submissions_dict: dict[str, ClassificationSubmission] = {}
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
        submissions_dict[item.observation_id] = sub

    # Score against all eval observations
    score_result = score_eval_submissions(eval_obs, submissions_dict)

    # Record attempt
    attempt_number = store.record_eval_attempt(team.team_id)

    # Check if best score
    best = store.get_eval_best_score(team.team_id)
    best_total = best["total_score"] if best else 0.0
    is_best = score_result["total_score"] > best_total
    if is_best:
        store.set_eval_best_score(team.team_id, score_result)
        best_total = score_result["total_score"]

    return EvalScoreResponse(
        total_score=score_result["total_score"],
        classification_score=score_result["classification_score"],
        geolocation_score=score_result["geolocation_score"],
        novelty_detection_score=score_result["novelty_detection_score"],
        total_observations=score_result["total_observations"],
        submissions_count=score_result["submissions_count"],
        correct_classifications=score_result["correct_classifications"],
        coverage=score_result["coverage"],
        average_cep_meters=score_result["average_cep_meters"],
        per_class_scores=score_result["per_class_scores"],
        attempt_number=attempt_number,
        is_best=is_best,
        best_total_score=best_total,
        cooldown_seconds=EVAL_COOLDOWN_SECONDS,
    )
