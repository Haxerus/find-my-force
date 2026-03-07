from app.models.domain import ReceiverConfig
from app.simulation.propagation import can_receiver_detect, compute_rssi


def receiver_can_detect_emitter(
    rssi_dbm: float, receiver: ReceiverConfig
) -> bool:
    """Check if a receiver can detect a signal at the given RSSI."""
    return can_receiver_detect(rssi_dbm, receiver)
