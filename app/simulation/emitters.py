from app.models.domain import EmitterState, Position
from app.simulation.propagation import haversine_distance


def interpolate_position(
    start: Position, end: Position, fraction: float
) -> Position:
    """Linear interpolation between two positions."""
    return Position(
        latitude=start.latitude + (end.latitude - start.latitude) * fraction,
        longitude=start.longitude
        + (end.longitude - start.longitude) * fraction,
    )


def update_emitter_position(state: EmitterState, dt_seconds: float) -> None:
    """
    Advance emitter along its waypoint path by dt_seconds.
    Modifies state in-place. If no waypoints, emitter is stationary.
    Loops back to start for continuous patrol.
    """
    waypoints = state.config.waypoints
    if not waypoints:
        return

    if state.current_waypoint_index >= len(waypoints):
        # Loop back to start
        state.current_waypoint_index = 0
        state.waypoint_progress = 0.0
        state.current_position = Position(
            latitude=state.config.position.latitude,
            longitude=state.config.position.longitude,
        )

    target_wp = waypoints[state.current_waypoint_index]
    remaining_distance = haversine_distance(
        state.current_position, target_wp.position
    )

    if remaining_distance < 0.1:
        state.current_position = Position(
            latitude=target_wp.position.latitude,
            longitude=target_wp.position.longitude,
        )
        state.current_waypoint_index += 1
        state.waypoint_progress = 0.0
        return

    distance_this_tick = target_wp.speed_mps * dt_seconds

    if distance_this_tick >= remaining_distance:
        state.current_position = Position(
            latitude=target_wp.position.latitude,
            longitude=target_wp.position.longitude,
        )
        state.current_waypoint_index += 1
        state.waypoint_progress = 0.0
    else:
        fraction = distance_this_tick / remaining_distance
        state.current_position = interpolate_position(
            state.current_position, target_wp.position, fraction
        )
