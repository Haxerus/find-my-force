import json
from typing import Any

from app.models.domain import (
    Affiliation,
    EmitterConfig,
    PathLossConfig,
    Position,
    ReceiverConfig,
    Scenario,
    Waypoint,
)


def load_scenario(path: str) -> Scenario:
    """Load and validate a scenario from a JSON file."""
    with open(path, "r") as f:
        data = json.load(f)
    return _parse_scenario(data)


def parse_scenario_dict(data: dict[str, Any]) -> Scenario:
    """Parse a scenario from a dict (for admin updates)."""
    return _parse_scenario(data)


def _parse_scenario(data: dict[str, Any]) -> Scenario:
    receivers = [
        ReceiverConfig(
            receiver_id=r["receiver_id"],
            position=Position(
                latitude=r["latitude"], longitude=r["longitude"]
            ),
            sensitivity_dbm=r["sensitivity_dbm"],
            timing_accuracy_ns=r["timing_accuracy_ns"],
        )
        for r in data["receivers"]
    ]

    emitters = [
        EmitterConfig(
            emitter_id=e["emitter_id"],
            signal_type=e["signal_type"],
            modulation=e["modulation"],
            affiliation=Affiliation(e["affiliation"]),
            transmit_power_dbm=e["transmit_power_dbm"],
            transmit_interval_s=e["transmit_interval_s"],
            position=Position(
                latitude=e["latitude"], longitude=e["longitude"]
            ),
            waypoints=[
                Waypoint(
                    position=Position(
                        latitude=w["latitude"], longitude=w["longitude"]
                    ),
                    speed_mps=w["speed_mps"],
                )
                for w in e.get("waypoints", [])
            ],
            is_active=e.get("is_active", True),
            augmentation_profile=e.get("augmentation_profile"),
        )
        for e in data["emitters"]
    ]

    path_loss = PathLossConfig(
        rssi_ref_dbm=data["path_loss"]["rssi_ref_dbm"],
        d_ref_m=data["path_loss"]["d_ref_m"],
        path_loss_exponent=data["path_loss"]["path_loss_exponent"],
        rssi_noise_std_db=data["path_loss"]["rssi_noise_std_db"],
    )

    return Scenario(
        name=data["name"],
        description=data.get("description", ""),
        receivers=receivers,
        emitters=emitters,
        path_loss=path_loss,
        simulation_duration_s=data.get("simulation_duration_s", 18000.0),
        tick_interval_s=data.get("tick_interval_s", 2.0),
    )
