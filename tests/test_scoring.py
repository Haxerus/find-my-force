"""Tests for scoring engine."""
from app.main import store
from app.models.domain import ClassificationSubmission, Observation
from app.scoring.engine import ScoringEngine


def _make_obs(
    obs_id: str,
    signal_type: str = "Radar-Altimeter",
    modulation: str = "fmcw",
    affiliation: str = "friendly",
    lat: float = 49.263,
    lon: float = -123.247,
) -> Observation:
    return Observation(
        observation_id=obs_id,
        timestamp="2026-03-07T10:00:00+00:00",
        receiver_id="RX-01",
        rssi_dbm=-65.0,
        iq_snapshot=[0.1] * 256,
        snr_estimate_db=15.0,
        time_of_arrival_ns=1000.0,
        _emitter_id="EM-01",
        _true_signal_type=signal_type,
        _true_modulation=modulation,
        _true_affiliation=affiliation,
        _true_position_lat=lat,
        _true_position_lon=lon,
    )


def _make_sub(
    obs_id: str,
    team_id: str,
    label: str,
    confidence: float = 0.9,
    lat: float = None,
    lon: float = None,
) -> ClassificationSubmission:
    return ClassificationSubmission(
        submission_id=f"sub-{obs_id}",
        team_id=team_id,
        observation_id=obs_id,
        classification_label=label,
        confidence=confidence,
        estimated_latitude=lat,
        estimated_longitude=lon,
    )


class TestScoringEngine:
    def test_empty_submissions_zero_score(self):
        scorer = ScoringEngine(store)
        result = scorer.compute_team_scores("nonexistent-team")
        assert result["total_score"] == 0.0
        assert result["submissions_count"] == 0

    def test_correct_friendly_classification(self):
        scorer = ScoringEngine(store)
        team = store.register_team("Scorer Test")

        obs = _make_obs("score-1", "Radar-Altimeter", "fmcw", "friendly")
        store.add_observation(obs)
        sub = _make_sub("score-1", team.team_id, "Radar-Altimeter")
        store.add_submission(team.team_id, sub)

        result = scorer.compute_team_scores(team.team_id)
        assert result["classification_score"] > 0
        assert result["correct_classifications"] == 1
        assert result["submissions_count"] == 1

    def test_incorrect_classification(self):
        scorer = ScoringEngine(store)
        team = store.register_team("Wrong Guesser")

        obs = _make_obs("score-2", "Radar-Altimeter", "fmcw", "friendly")
        store.add_observation(obs)
        sub = _make_sub("score-2", team.team_id, "Satcom")
        store.add_submission(team.team_id, sub)

        result = scorer.compute_team_scores(team.team_id)
        assert result["correct_classifications"] == 0

    def test_novelty_detection_correct_flag(self):
        scorer = ScoringEngine(store)
        team = store.register_team("Novelty Detector")

        obs = _make_obs(
            "score-3", "Airborne-detection", "pulsed", "hostile"
        )
        store.add_observation(obs)
        # Team correctly flags as unknown (not a friendly label)
        sub = _make_sub("score-3", team.team_id, "unknown-hostile")
        store.add_submission(team.team_id, sub)

        result = scorer.compute_team_scores(team.team_id)
        assert result["novelty_detection_score"] > 0

    def test_novelty_detection_missed(self):
        scorer = ScoringEngine(store)
        team = store.register_team("Missed Novelty")

        obs = _make_obs(
            "score-4", "Airborne-detection", "pulsed", "hostile"
        )
        store.add_observation(obs)
        # Team incorrectly labels as friendly
        sub = _make_sub("score-4", team.team_id, "Radar-Altimeter")
        store.add_submission(team.team_id, sub)

        result = scorer.compute_team_scores(team.team_id)
        assert result["novelty_detection_score"] == 0.0

    def test_geolocation_close_estimate(self):
        scorer = ScoringEngine(store)
        team = store.register_team("Good Geo")

        obs = _make_obs(
            "score-5", lat=49.2630, lon=-123.2470
        )
        store.add_observation(obs)
        # Very close estimate (same position)
        sub = _make_sub(
            "score-5",
            team.team_id,
            "Radar-Altimeter",
            lat=49.2630,
            lon=-123.2470,
        )
        store.add_submission(team.team_id, sub)

        result = scorer.compute_team_scores(team.team_id)
        assert result["geolocation_score"] > 90.0

    def test_geolocation_far_estimate(self):
        scorer = ScoringEngine(store)
        team = store.register_team("Bad Geo")

        obs = _make_obs(
            "score-6", lat=49.2630, lon=-123.2470
        )
        store.add_observation(obs)
        # Far away estimate (~5km off)
        sub = _make_sub(
            "score-6",
            team.team_id,
            "Radar-Altimeter",
            lat=49.3100,
            lon=-123.2470,
        )
        store.add_submission(team.team_id, sub)

        result = scorer.compute_team_scores(team.team_id)
        assert result["geolocation_score"] < 10.0

    def test_no_geo_submission_zero_geo_score(self):
        scorer = ScoringEngine(store)
        team = store.register_team("No Geo")

        obs = _make_obs("score-7")
        store.add_observation(obs)
        sub = _make_sub(
            "score-7", team.team_id, "Radar-Altimeter"
        )
        store.add_submission(team.team_id, sub)

        result = scorer.compute_team_scores(team.team_id)
        assert result["geolocation_score"] == 0.0
        assert result["average_cep_meters"] is None

    def test_per_class_scores(self):
        scorer = ScoringEngine(store)
        team = store.register_team("Per Class")

        obs1 = _make_obs("pc-1", "Radar-Altimeter")
        obs2 = _make_obs("pc-2", "Satcom", "bpsk")
        store.add_observation(obs1)
        store.add_observation(obs2)

        store.add_submission(
            team.team_id,
            _make_sub("pc-1", team.team_id, "Radar-Altimeter"),
        )
        store.add_submission(
            team.team_id,
            _make_sub("pc-2", team.team_id, "Satcom"),
        )

        result = scorer.compute_team_scores(team.team_id)
        assert len(result["per_class_scores"]) == 2
        for cls_score in result["per_class_scores"]:
            assert cls_score["f1"] == 1.0
            assert cls_score["count"] == 1


class TestScoresEndpoint:
    def test_scores_me_endpoint(self, client, team_headers):
        resp = client.get("/scores/me", headers=team_headers)
        assert resp.status_code == 200
        data = resp.json()
        assert data["total_score"] == 0.0
        assert data["submissions_count"] == 0
