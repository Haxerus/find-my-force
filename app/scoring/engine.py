import math
from datetime import datetime, timezone

from app.models.domain import FRIENDLY_SIGNAL_TYPES, Position
from app.simulation.propagation import haversine_distance
from app.storage.memory import MemoryStore


class ScoringEngine:
    def __init__(self, store: MemoryStore):
        self._store = store

    def compute_team_scores(self, team_id: str) -> dict:
        """Compute comprehensive scores for a team."""
        submissions = self._store.get_submissions_for_team(team_id)
        team = self._store.get_team_by_id(team_id)
        team_name = team.team_name if team else "unknown"

        if not submissions:
            return self._empty_score(team_id, team_name)

        classification_results = []
        geolocation_errors = []
        novelty_results = []
        last_sub_time = 0.0

        for obs_id, sub in submissions.items():
            obs = self._store.get_observation(obs_id)
            if obs is None:
                continue

            true_signal = obs._true_signal_type
            true_affiliation = obs._true_affiliation
            predicted_label = sub.classification_label.strip()

            # Classification scoring
            is_correct = predicted_label.lower() == true_signal.lower()
            classification_results.append(
                {
                    "predicted": predicted_label,
                    "actual": true_signal,
                    "affiliation": true_affiliation,
                    "correct": is_correct,
                }
            )

            # Novelty detection scoring
            if true_affiliation in ("hostile", "civilian"):
                predicted_is_friendly = (
                    predicted_label.lower() in FRIENDLY_SIGNAL_TYPES
                )
                novelty_results.append(
                    {
                        "true_affiliation": true_affiliation,
                        "true_signal": true_signal,
                        "predicted": predicted_label,
                        "correctly_flagged_non_friendly": not predicted_is_friendly,
                        "exact_match": is_correct,
                    }
                )

            # Geolocation scoring
            if (
                sub.estimated_latitude is not None
                and sub.estimated_longitude is not None
            ):
                est_pos = Position(
                    sub.estimated_latitude, sub.estimated_longitude
                )
                true_pos = Position(
                    obs._true_position_lat, obs._true_position_lon
                )
                error_m = haversine_distance(est_pos, true_pos)
                geolocation_errors.append(error_m)

            last_sub_time = max(last_sub_time, sub.submitted_at)

        classification_score = self._compute_classification_score(
            classification_results
        )
        geolocation_score = self._compute_geolocation_score(
            geolocation_errors
        )
        novelty_score = self._compute_novelty_score(novelty_results)
        per_class = self._compute_per_class_scores(classification_results)

        total = (
            0.40 * classification_score
            + 0.30 * geolocation_score
            + 0.30 * novelty_score
        )

        avg_cep = None
        if geolocation_errors:
            sorted_errors = sorted(geolocation_errors)
            cep_idx = len(sorted_errors) // 2
            avg_cep = sorted_errors[cep_idx]

        return {
            "team_id": team_id,
            "team_name": team_name,
            "total_score": round(total, 4),
            "classification_score": round(classification_score, 4),
            "geolocation_score": round(geolocation_score, 4),
            "novelty_detection_score": round(novelty_score, 4),
            "submissions_count": len(submissions),
            "correct_classifications": sum(
                1 for r in classification_results if r["correct"]
            ),
            "average_cep_meters": (
                round(avg_cep, 2) if avg_cep is not None else None
            ),
            "per_class_scores": per_class,
            "last_submission_at": (
                datetime.fromtimestamp(
                    last_sub_time, tz=timezone.utc
                ).isoformat()
                if last_sub_time > 0
                else None
            ),
        }

    def _compute_classification_score(
        self, results: list[dict]
    ) -> float:
        """Macro-averaged F1 across all classes, scaled to 0-100."""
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

    def _compute_geolocation_score(self, errors_m: list[float]) -> float:
        """
        Score geolocation accuracy: 100 = perfect, exponential decay.
        Scale = 200m means ~37% score at 200m error.
        """
        if not errors_m:
            return 0.0
        scores = [100.0 * math.exp(-e / 200.0) for e in errors_m]
        return sum(scores) / len(scores)

    def _compute_novelty_score(self, results: list[dict]) -> float:
        """
        Score novelty detection:
        - 60% weight: correctly flagging non-friendly signals
        - 40% weight: exactly identifying the hostile signal type
        """
        if not results:
            return 0.0
        flag_correct = sum(
            1 for r in results if r["correctly_flagged_non_friendly"]
        )
        exact_correct = sum(1 for r in results if r["exact_match"])
        flag_rate = flag_correct / len(results)
        exact_rate = exact_correct / len(results)
        return (0.6 * flag_rate + 0.4 * exact_rate) * 100

    def _compute_per_class_scores(
        self, results: list[dict]
    ) -> list[dict]:
        """Compute precision/recall/F1 per class."""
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
            per_class.append(
                {
                    "label": cls,
                    "precision": round(precision, 4),
                    "recall": round(recall, 4),
                    "f1": round(f1, 4),
                    "count": tp + fn,
                }
            )
        return per_class

    def _empty_score(self, team_id: str, team_name: str) -> dict:
        return {
            "team_id": team_id,
            "team_name": team_name,
            "total_score": 0.0,
            "classification_score": 0.0,
            "geolocation_score": 0.0,
            "novelty_detection_score": 0.0,
            "submissions_count": 0,
            "correct_classifications": 0,
            "average_cep_meters": None,
            "per_class_scores": [],
            "last_submission_at": None,
        }
