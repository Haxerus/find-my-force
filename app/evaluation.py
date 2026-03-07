"""Evaluation dataset generator and scorer for Find My Force.

Generates a fixed, deterministic set of test observations at startup.
Teams fetch these observations, classify them, and submit for immediate scoring.
Unlike live scoring, ALL eval observations are scored — unsubmitted ones count as wrong.
"""

import math
import random
import uuid

import numpy as np

from app.data.hdf5_loader import HDF5Loader
from app.models.domain import (
    FRIENDLY_SIGNAL_TYPES,
    ClassificationSubmission,
    Observation,
    Position,
    Scenario,
)
from app.simulation.augmentation import AUGMENTATION_PROFILES, augment_iq
from app.simulation.propagation import (
    can_receiver_detect,
    compute_rssi,
    compute_snr_from_rssi,
    compute_time_of_arrival,
    haversine_distance,
)

EVAL_NAMESPACE = uuid.UUID("a1b2c3d4-e5f6-7890-abcd-ef1234567890")
EVAL_COOLDOWN_SECONDS = 60


def generate_eval_dataset(
    scenario: Scenario,
    hdf5_loader: HDF5Loader,
    seed: int = 42,
) -> list[Observation]:
    """Generate a fixed, deterministic evaluation dataset.

    Uses all emitters at their initial positions against all receivers.
    Produces ~50-80 observations depending on detection thresholds.
    Every server restart with the same scenario + HDF5 file yields identical data.
    """
    # Save and override global RNG state for determinism
    old_random_state = random.getstate()
    old_np_state = np.random.get_state()
    random.seed(seed)
    np.random.seed(seed)

    observations = []
    base_toa_ns = 1_000_000_000.0

    try:
        for emitter_cfg in scenario.emitters:
            if not emitter_cfg.is_active:
                continue

            emitter_pos = emitter_cfg.position

            for receiver in scenario.receivers:
                distance = haversine_distance(emitter_pos, receiver.position)
                rssi = compute_rssi(
                    distance,
                    emitter_cfg.transmit_power_dbm,
                    scenario.path_loss,
                )

                if not can_receiver_detect(rssi, receiver):
                    continue

                snr = compute_snr_from_rssi(rssi)
                clamped_snr = max(-20, min(18, snr))

                try:
                    iq_data = hdf5_loader.sample_iq(
                        signal_type=emitter_cfg.signal_type,
                        modulation=emitter_cfg.modulation,
                        target_snr_db=clamped_snr,
                    )
                except ValueError:
                    continue

                aug_name = emitter_cfg.augmentation_profile
                if aug_name and aug_name in AUGMENTATION_PROFILES:
                    iq_data = augment_iq(
                        iq_data, AUGMENTATION_PROFILES[aug_name]
                    )

                toa = compute_time_of_arrival(
                    distance, receiver, base_toa_ns
                )

                obs_id = str(
                    uuid.uuid5(
                        EVAL_NAMESPACE,
                        f"{emitter_cfg.emitter_id}-{receiver.receiver_id}",
                    )
                )

                obs = Observation(
                    observation_id=obs_id,
                    timestamp="2026-03-07T00:00:00+00:00",
                    receiver_id=receiver.receiver_id,
                    rssi_dbm=round(rssi, 2),
                    iq_snapshot=iq_data.tolist(),
                    snr_estimate_db=round(
                        snr + np.random.normal(0, 1.5), 2
                    ),
                    time_of_arrival_ns=round(toa, 2),
                    _emitter_id=emitter_cfg.emitter_id,
                    _true_signal_type=emitter_cfg.signal_type,
                    _true_modulation=emitter_cfg.modulation,
                    _true_affiliation=emitter_cfg.affiliation.value,
                    _true_position_lat=emitter_pos.latitude,
                    _true_position_lon=emitter_pos.longitude,
                )
                observations.append(obs)
    finally:
        # Restore global RNG state
        random.setstate(old_random_state)
        np.random.set_state(old_np_state)

    return observations


def score_eval_submissions(
    eval_observations: list[Observation],
    submissions: dict[str, ClassificationSubmission],
) -> dict:
    """Score eval submissions against ALL eval observations.

    Key difference from live scoring: every eval observation that
    is NOT submitted counts as wrong (0 score contribution).
    """
    total_obs = len(eval_observations)
    if total_obs == 0:
        return _empty_eval_score()

    classification_results = []
    geo_scores = []
    novelty_results = []

    for obs in eval_observations:
        sub = submissions.get(obs.observation_id)
        true_signal = obs._true_signal_type
        true_affiliation = obs._true_affiliation

        if sub:
            predicted = sub.classification_label.strip()
            is_correct = predicted.lower() == true_signal.lower()
        else:
            predicted = ""
            is_correct = False

        classification_results.append(
            {
                "predicted": predicted,
                "actual": true_signal,
                "correct": is_correct,
                "submitted": sub is not None,
            }
        )

        # Geolocation: 0 if not submitted or no coords
        if (
            sub
            and sub.estimated_latitude is not None
            and sub.estimated_longitude is not None
        ):
            est_pos = Position(
                sub.estimated_latitude, sub.estimated_longitude
            )
            true_pos = Position(
                obs._true_position_lat, obs._true_position_lon
            )
            error_m = haversine_distance(est_pos, true_pos)
            geo_scores.append(100.0 * math.exp(-error_m / 200.0))
        else:
            geo_scores.append(0.0)

        # Novelty detection
        if true_affiliation in ("hostile", "civilian"):
            if sub:
                predicted_is_friendly = (
                    predicted.lower() in FRIENDLY_SIGNAL_TYPES
                )
                novelty_results.append(
                    {
                        "correctly_flagged": not predicted_is_friendly,
                        "exact_match": is_correct,
                    }
                )
            else:
                novelty_results.append(
                    {
                        "correctly_flagged": False,
                        "exact_match": False,
                    }
                )

    classification_score = _compute_classification_f1(
        classification_results
    )
    geolocation_score = (
        sum(geo_scores) / len(geo_scores) if geo_scores else 0.0
    )
    novelty_score = _compute_novelty_score(novelty_results)

    total = (
        0.40 * classification_score
        + 0.30 * geolocation_score
        + 0.30 * novelty_score
    )

    submitted_count = sum(
        1 for r in classification_results if r["submitted"]
    )
    correct_count = sum(
        1 for r in classification_results if r["correct"]
    )
    per_class = _compute_per_class(classification_results)

    geo_errors = []
    for obs, gs in zip(eval_observations, geo_scores):
        sub = submissions.get(obs.observation_id)
        if sub and sub.estimated_latitude is not None:
            est_pos = Position(
                sub.estimated_latitude, sub.estimated_longitude
            )
            true_pos = Position(
                obs._true_position_lat, obs._true_position_lon
            )
            geo_errors.append(haversine_distance(est_pos, true_pos))

    avg_cep = None
    if geo_errors:
        sorted_errors = sorted(geo_errors)
        avg_cep = sorted_errors[len(sorted_errors) // 2]

    return {
        "total_score": round(total, 4),
        "classification_score": round(classification_score, 4),
        "geolocation_score": round(geolocation_score, 4),
        "novelty_detection_score": round(novelty_score, 4),
        "total_observations": total_obs,
        "submissions_count": submitted_count,
        "correct_classifications": correct_count,
        "coverage": (
            round(submitted_count / total_obs * 100, 1)
            if total_obs > 0
            else 0.0
        ),
        "average_cep_meters": (
            round(avg_cep, 2) if avg_cep is not None else None
        ),
        "per_class_scores": per_class,
    }


def _compute_classification_f1(results: list[dict]) -> float:
    """Macro-averaged F1 across all classes, scaled 0-100.

    Unsubmitted observations contribute to FN for their true class.
    """
    if not results:
        return 0.0

    classes = set(r["actual"] for r in results)
    per_class_f1 = []

    for cls in classes:
        tp = sum(
            1 for r in results if r["actual"] == cls and r["correct"]
        )
        fp = sum(
            1
            for r in results
            if r["actual"] != cls
            and r["submitted"]
            and r["predicted"].lower() == cls.lower()
        )
        fn = sum(
            1
            for r in results
            if r["actual"] == cls and not r["correct"]
        )
        precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = (
            2 * precision * recall / (precision + recall)
            if (precision + recall) > 0
            else 0.0
        )
        per_class_f1.append(f1)

    return (
        (sum(per_class_f1) / len(per_class_f1)) * 100
        if per_class_f1
        else 0.0
    )


def _compute_novelty_score(results: list[dict]) -> float:
    """60% flagging non-friendly + 40% exact type identification."""
    if not results:
        return 0.0
    flag_correct = sum(1 for r in results if r["correctly_flagged"])
    exact_correct = sum(1 for r in results if r["exact_match"])
    flag_rate = flag_correct / len(results)
    exact_rate = exact_correct / len(results)
    return (0.6 * flag_rate + 0.4 * exact_rate) * 100


def _compute_per_class(results: list[dict]) -> list[dict]:
    """Per-class precision/recall/F1 breakdown."""
    classes = set(r["actual"] for r in results)
    per_class = []
    for cls in sorted(classes):
        tp = sum(
            1 for r in results if r["actual"] == cls and r["correct"]
        )
        fp = sum(
            1
            for r in results
            if r["actual"] != cls
            and r["submitted"]
            and r["predicted"].lower() == cls.lower()
        )
        fn = sum(
            1
            for r in results
            if r["actual"] == cls and not r["correct"]
        )
        precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = (
            2 * precision * recall / (precision + recall)
            if (precision + recall) > 0
            else 0.0
        )
        total_actual = tp + fn
        per_class.append(
            {
                "label": cls,
                "precision": round(precision, 4),
                "recall": round(recall, 4),
                "f1": round(f1, 4),
                "count": total_actual,
            }
        )
    return per_class


def _empty_eval_score() -> dict:
    return {
        "total_score": 0.0,
        "classification_score": 0.0,
        "geolocation_score": 0.0,
        "novelty_detection_score": 0.0,
        "total_observations": 0,
        "submissions_count": 0,
        "correct_classifications": 0,
        "coverage": 0.0,
        "average_cep_meters": None,
        "per_class_scores": [],
    }
