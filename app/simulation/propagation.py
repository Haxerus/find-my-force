import math

import numpy as np

from app.models.domain import PathLossConfig, Position, ReceiverConfig

EARTH_RADIUS_M = 6_371_000.0
SPEED_OF_LIGHT = 299_792_458.0


def haversine_distance(pos1: Position, pos2: Position) -> float:
    """Compute distance in meters between two lat/lon positions."""
    lat1 = math.radians(pos1.latitude)
    lat2 = math.radians(pos2.latitude)
    dlat = math.radians(pos2.latitude - pos1.latitude)
    dlon = math.radians(pos2.longitude - pos1.longitude)
    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    )
    return 2 * EARTH_RADIUS_M * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def compute_rssi(
    distance_m: float,
    transmit_power_dbm: float,
    path_loss: PathLossConfig,
) -> float:
    """
    Compute received signal strength using log-distance path-loss model.
    RSSI = transmit_power + rssi_ref - 10 * n * log10(d / d_ref) + noise
    """
    if distance_m <= 0:
        distance_m = 0.1

    path_loss_db = 10 * path_loss.path_loss_exponent * math.log10(
        distance_m / path_loss.d_ref_m
    )
    rssi = transmit_power_dbm + path_loss.rssi_ref_dbm - path_loss_db
    noise = np.random.normal(0, path_loss.rssi_noise_std_db)
    return rssi + noise


def compute_snr_from_rssi(
    rssi_dbm: float, noise_floor_dbm: float = -90.0
) -> float:
    """Estimate SNR from RSSI and receiver noise floor."""
    return rssi_dbm - noise_floor_dbm


def compute_time_of_arrival(
    distance_m: float,
    receiver: ReceiverConfig,
    base_time_ns: float = 0.0,
) -> float:
    """
    Compute time of arrival in nanoseconds.
    ToA = base_time + distance/c + noise
    """
    propagation_ns = (distance_m / SPEED_OF_LIGHT) * 1e9
    noise = np.random.normal(0, receiver.timing_accuracy_ns)
    return base_time_ns + propagation_ns + noise


def can_receiver_detect(rssi_dbm: float, receiver: ReceiverConfig) -> bool:
    """Check if RSSI exceeds receiver sensitivity threshold."""
    return rssi_dbm >= receiver.sensitivity_dbm
