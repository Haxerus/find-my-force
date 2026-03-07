import asyncio
import time
import uuid
from datetime import datetime, timezone
from typing import Optional

import numpy as np

from app.data.hdf5_loader import HDF5Loader
from app.models.domain import (
    EmitterState,
    Observation,
    Position,
    Scenario,
    SimulationState,
)
from app.simulation.augmentation import AUGMENTATION_PROFILES, augment_iq
from app.simulation.emitters import update_emitter_position
from app.simulation.propagation import (
    can_receiver_detect,
    compute_rssi,
    compute_snr_from_rssi,
    compute_time_of_arrival,
    haversine_distance,
)
from app.storage.memory import MemoryStore


class SimulationEngine:
    def __init__(
        self,
        scenario: Scenario,
        hdf5_loader: HDF5Loader,
        store: MemoryStore,
    ):
        self._scenario = scenario
        self._loader = hdf5_loader
        self._store = store
        self._emitter_states: list[EmitterState] = []
        self._task: Optional[asyncio.Task] = None
        self._state = SimulationState.STOPPED
        self._started_at: Optional[float] = None
        self._tick_count = 0

        self._init_emitter_states()

    def _init_emitter_states(self) -> None:
        self._emitter_states = []
        for cfg in self._scenario.emitters:
            state = EmitterState(
                config=cfg,
                current_position=Position(
                    latitude=cfg.position.latitude,
                    longitude=cfg.position.longitude,
                ),
            )
            self._emitter_states.append(state)

    @property
    def state(self) -> SimulationState:
        return self._state

    @property
    def scenario(self) -> Scenario:
        return self._scenario

    @property
    def status_info(self) -> dict:
        return {
            "state": self._state.value,
            "started_at": (
                datetime.fromtimestamp(
                    self._started_at, tz=timezone.utc
                ).isoformat()
                if self._started_at
                else None
            ),
            "elapsed_seconds": (
                time.time() - self._started_at if self._started_at else 0.0
            ),
            "tick_count": self._tick_count,
            "total_observations_generated": self._store.total_observations,
            "active_emitters": sum(
                1 for s in self._emitter_states if s.config.is_active
            ),
            "active_receivers": len(self._scenario.receivers),
        }

    async def start(self) -> None:
        if self._state == SimulationState.RUNNING:
            return
        self._state = SimulationState.RUNNING
        self._started_at = time.time()
        self._task = asyncio.create_task(self._run_loop())

    async def stop(self) -> None:
        self._state = SimulationState.STOPPED
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    async def reset(self) -> None:
        await self.stop()
        self._tick_count = 0
        self._started_at = None
        self._init_emitter_states()
        self._store.reset_all()

    def update_scenario(self, scenario: Scenario) -> None:
        """Hot-reload scenario (admin feature)."""
        self._scenario = scenario
        self._init_emitter_states()

    async def _run_loop(self) -> None:
        tick_interval = self._scenario.tick_interval_s
        try:
            while self._state == SimulationState.RUNNING:
                tick_start = time.time()
                await self._tick(tick_interval)
                self._tick_count += 1

                elapsed = time.time() - tick_start
                sleep_time = max(0, tick_interval - elapsed)
                await asyncio.sleep(sleep_time)
        except asyncio.CancelledError:
            pass

    async def _tick(self, dt_seconds: float) -> None:
        """
        One simulation tick:
        1. Update emitter positions
        2. Check transmit intervals
        3. Compute detection per receiver
        4. Generate observations with IQ data
        5. Store and broadcast
        """
        now = time.time()
        sim_time = datetime.fromtimestamp(now, tz=timezone.utc)

        for emitter_state in self._emitter_states:
            if not emitter_state.config.is_active:
                continue

            # Update position
            update_emitter_position(emitter_state, dt_seconds)

            # Check transmit interval
            time_since_last_tx = now - emitter_state.last_transmit_time
            if time_since_last_tx < emitter_state.config.transmit_interval_s:
                continue

            emitter_state.last_transmit_time = now
            base_toa_ns = now * 1e9

            for receiver in self._scenario.receivers:
                distance = haversine_distance(
                    emitter_state.current_position, receiver.position
                )

                rssi = compute_rssi(
                    distance,
                    emitter_state.config.transmit_power_dbm,
                    self._scenario.path_loss,
                )

                if not can_receiver_detect(rssi, receiver):
                    continue

                # Sample IQ data
                snr = compute_snr_from_rssi(rssi)
                clamped_snr = max(-20, min(18, snr))

                try:
                    iq_data = self._loader.sample_iq(
                        signal_type=emitter_state.config.signal_type,
                        modulation=emitter_state.config.modulation,
                        target_snr_db=clamped_snr,
                    )
                except ValueError:
                    continue  # Skip if no samples available

                # Apply augmentation
                aug_name = emitter_state.config.augmentation_profile
                if aug_name and aug_name in AUGMENTATION_PROFILES:
                    iq_data = augment_iq(iq_data, AUGMENTATION_PROFILES[aug_name])

                toa = compute_time_of_arrival(
                    distance, receiver, base_toa_ns
                )

                obs = Observation(
                    observation_id=str(uuid.uuid4()),
                    timestamp=sim_time.isoformat(),
                    receiver_id=receiver.receiver_id,
                    rssi_dbm=round(rssi, 2),
                    iq_snapshot=iq_data.tolist(),
                    snr_estimate_db=round(
                        snr + np.random.normal(0, 1.5), 2
                    ),
                    time_of_arrival_ns=round(toa, 2),
                    _emitter_id=emitter_state.config.emitter_id,
                    _true_signal_type=emitter_state.config.signal_type,
                    _true_modulation=emitter_state.config.modulation,
                    _true_affiliation=emitter_state.config.affiliation.value,
                    _true_position_lat=emitter_state.current_position.latitude,
                    _true_position_lon=emitter_state.current_position.longitude,
                )

                self._store.add_observation(obs)
                self._store.broadcast_observation(obs)
