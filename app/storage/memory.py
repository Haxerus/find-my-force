import asyncio
import secrets
import threading
import time
import uuid
from collections import OrderedDict, defaultdict
from typing import Optional

from app.models.domain import (
    ClassificationSubmission,
    Observation,
    SimulationState,
    Team,
)


class MemoryStore:
    def __init__(self, max_observations: int = 50000):
        self._lock = threading.Lock()
        self._max_observations = max_observations

        # Teams
        self._teams_by_key: dict[str, Team] = {}
        self._teams_by_id: dict[str, Team] = {}

        # Observations (OrderedDict for FIFO eviction)
        self._observations: OrderedDict[str, Observation] = OrderedDict()

        # Submissions: team_id -> {observation_id -> submission}
        self._submissions: dict[str, dict[str, ClassificationSubmission]] = defaultdict(dict)

        # SSE subscriber queues: list of asyncio.Queue
        self._sse_queues: list[asyncio.Queue] = []
        self._sse_lock = threading.Lock()

        # Simulation stats
        self._total_observations: int = 0

        # Per-team rate limiting: team_id -> list of timestamps
        self._team_request_times: dict[str, list[float]] = defaultdict(list)

        # Evaluation system
        self._eval_enabled: bool = False
        self._eval_observations: list[Observation] = []
        self._eval_best_scores: dict[str, dict] = {}
        self._eval_attempt_count: dict[str, int] = defaultdict(int)
        self._eval_last_attempt: dict[str, float] = defaultdict(float)

    # --- Team methods ---

    def register_team(self, team_name: str) -> Team:
        team_id = str(uuid.uuid4())[:8]
        api_key = secrets.token_urlsafe(32)
        team = Team(
            team_id=team_id,
            team_name=team_name,
            api_key=api_key,
        )
        with self._lock:
            self._teams_by_key[api_key] = team
            self._teams_by_id[team_id] = team
        return team

    def get_team_by_api_key(self, api_key: str) -> Optional[Team]:
        with self._lock:
            return self._teams_by_key.get(api_key)

    def get_team_by_id(self, team_id: str) -> Optional[Team]:
        with self._lock:
            return self._teams_by_id.get(team_id)

    def list_teams(self) -> list[Team]:
        with self._lock:
            return list(self._teams_by_id.values())

    def delete_team(self, team_id: str) -> bool:
        with self._lock:
            team = self._teams_by_id.pop(team_id, None)
            if team is None:
                return False
            self._teams_by_key.pop(team.api_key, None)
            self._submissions.pop(team_id, None)
            self._team_request_times.pop(team_id, None)
            return True

    # --- Observation methods ---

    def add_observation(self, obs: Observation) -> None:
        with self._lock:
            self._observations[obs.observation_id] = obs
            self._total_observations += 1
            while len(self._observations) > self._max_observations:
                self._observations.popitem(last=False)

    def get_observation(self, obs_id: str) -> Optional[Observation]:
        with self._lock:
            return self._observations.get(obs_id)

    def get_observations_since(
        self,
        since_timestamp: Optional[str],
        limit: int,
        receiver_id: Optional[str] = None,
    ) -> tuple[list[Observation], bool]:
        with self._lock:
            obs_list = list(self._observations.values())

        if since_timestamp:
            obs_list = [o for o in obs_list if o.timestamp > since_timestamp]

        if receiver_id:
            obs_list = [o for o in obs_list if o.receiver_id == receiver_id]

        has_more = len(obs_list) > limit
        return obs_list[:limit], has_more

    # --- Submission methods ---

    def add_submission(
        self, team_id: str, sub: ClassificationSubmission
    ) -> str:
        """Returns 'accepted', 'duplicate', or 'observation_not_found'."""
        with self._lock:
            if sub.observation_id not in self._observations:
                return "observation_not_found"
            if sub.observation_id in self._submissions[team_id]:
                return "duplicate"
            self._submissions[team_id][sub.observation_id] = sub
            return "accepted"

    def get_submissions_for_team(
        self, team_id: str
    ) -> dict[str, ClassificationSubmission]:
        with self._lock:
            return dict(self._submissions.get(team_id, {}))

    # --- SSE methods ---

    MAX_SSE_CONNECTIONS = 55  # 11 teams * 5 members max

    def add_sse_subscriber(self, queue: asyncio.Queue) -> bool:
        """Add subscriber. Returns False if at connection limit."""
        with self._sse_lock:
            if len(self._sse_queues) >= self.MAX_SSE_CONNECTIONS:
                return False
            self._sse_queues.append(queue)
            return True

    def remove_sse_subscriber(self, queue: asyncio.Queue) -> None:
        with self._sse_lock:
            try:
                self._sse_queues.remove(queue)
            except ValueError:
                pass

    def broadcast_observation(self, obs: Observation) -> None:
        with self._sse_lock:
            for queue in self._sse_queues:
                try:
                    queue.put_nowait(obs)
                except asyncio.QueueFull:
                    pass  # Drop for slow consumers

    # --- Rate limiting ---

    def check_team_rate(
        self, team_id: str, max_per_minute: int, count: int = 1
    ) -> bool:
        """Returns True if within rate limit. count allows batch operations."""
        now = time.time()
        cutoff = now - 60.0
        with self._lock:
            times = self._team_request_times[team_id]
            self._team_request_times[team_id] = [
                t for t in times if t > cutoff
            ]
            if (
                len(self._team_request_times[team_id]) + count
                > max_per_minute
            ):
                return False
            self._team_request_times[team_id].extend(
                [now] * count
            )
            return True

    # --- Admin methods ---

    def reset_all(self) -> None:
        """Clear observations, submissions, and stats. Keep teams."""
        with self._lock:
            self._observations.clear()
            self._submissions.clear()
            self._total_observations = 0
            self._team_request_times.clear()

    def get_all_ground_truth(self) -> list[Observation]:
        with self._lock:
            return list(self._observations.values())

    @property
    def total_observations(self) -> int:
        return self._total_observations

    # --- Evaluation toggle ---

    def is_eval_enabled(self) -> bool:
        with self._lock:
            return self._eval_enabled

    def set_eval_enabled(self, enabled: bool) -> None:
        with self._lock:
            self._eval_enabled = enabled

    # --- Evaluation methods ---

    def set_eval_observations(self, observations: list[Observation]) -> None:
        with self._lock:
            self._eval_observations = list(observations)

    def get_eval_observations(self) -> list[Observation]:
        with self._lock:
            return list(self._eval_observations)

    def get_eval_best_score(self, team_id: str) -> Optional[dict]:
        with self._lock:
            return self._eval_best_scores.get(team_id)

    def get_all_eval_best_scores(self) -> dict[str, dict]:
        with self._lock:
            return dict(self._eval_best_scores)

    def set_eval_best_score(self, team_id: str, score: dict) -> None:
        with self._lock:
            self._eval_best_scores[team_id] = score

    def get_eval_attempt_info(self, team_id: str) -> tuple[int, float]:
        """Returns (attempt_count, last_attempt_timestamp)."""
        with self._lock:
            return (
                self._eval_attempt_count[team_id],
                self._eval_last_attempt[team_id],
            )

    def record_eval_attempt(self, team_id: str) -> int:
        """Record an eval attempt. Returns the new attempt number."""
        with self._lock:
            self._eval_attempt_count[team_id] += 1
            self._eval_last_attempt[team_id] = time.time()
            return self._eval_attempt_count[team_id]
