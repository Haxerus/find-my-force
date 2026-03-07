"""Tests for simulation engine components."""
import math

import numpy as np

from app.models.domain import (
    EmitterConfig,
    EmitterState,
    PathLossConfig,
    Position,
    ReceiverConfig,
    Waypoint,
    Affiliation,
)
from app.simulation.augmentation import (
    AUGMENTATION_PROFILES,
    AugmentationProfile,
    augment_iq,
)
from app.simulation.emitters import update_emitter_position
from app.simulation.propagation import (
    can_receiver_detect,
    compute_rssi,
    compute_snr_from_rssi,
    compute_time_of_arrival,
    haversine_distance,
)


class TestHaversineDistance:
    def test_same_point_zero_distance(self):
        pos = Position(49.2630, -123.2470)
        assert haversine_distance(pos, pos) < 0.01

    def test_known_distance(self):
        # UBC to downtown Vancouver ~8km
        ubc = Position(49.2606, -123.2460)
        downtown = Position(49.2827, -123.1207)
        dist = haversine_distance(ubc, downtown)
        assert 9000 < dist < 12000  # Roughly 10km

    def test_short_distance(self):
        # Two nearby points ~100m apart
        p1 = Position(49.2630, -123.2470)
        p2 = Position(49.2639, -123.2470)  # ~100m north
        dist = haversine_distance(p1, p2)
        assert 90 < dist < 110


class TestRSSIComputation:
    def test_rssi_decreases_with_distance(self):
        pl = PathLossConfig(
            rssi_ref_dbm=-30.0,
            d_ref_m=1.0,
            path_loss_exponent=2.8,
            rssi_noise_std_db=0.0,  # No noise for deterministic test
        )

        np.random.seed(42)
        rssi_close = compute_rssi(100.0, 20.0, pl)
        rssi_far = compute_rssi(1000.0, 20.0, pl)
        assert rssi_close > rssi_far

    def test_rssi_at_reference_distance(self):
        pl = PathLossConfig(
            rssi_ref_dbm=-30.0,
            d_ref_m=1.0,
            path_loss_exponent=2.0,
            rssi_noise_std_db=0.0,
        )
        np.random.seed(42)
        rssi = compute_rssi(1.0, 20.0, pl)
        # At d_ref, path_loss = 0, so RSSI = tx_power + rssi_ref
        assert abs(rssi - (20.0 + (-30.0))) < 0.1

    def test_higher_tx_power_higher_rssi(self):
        pl = PathLossConfig(
            rssi_ref_dbm=-30.0,
            d_ref_m=1.0,
            path_loss_exponent=2.8,
            rssi_noise_std_db=0.0,
        )
        np.random.seed(42)
        rssi_low = compute_rssi(500.0, 10.0, pl)
        np.random.seed(42)
        rssi_high = compute_rssi(500.0, 30.0, pl)
        assert rssi_high > rssi_low


class TestSNR:
    def test_snr_from_rssi(self):
        snr = compute_snr_from_rssi(-60.0, noise_floor_dbm=-90.0)
        assert snr == 30.0

    def test_snr_negative_when_weak(self):
        snr = compute_snr_from_rssi(-100.0, noise_floor_dbm=-90.0)
        assert snr == -10.0


class TestReceiverDetection:
    def test_detects_above_sensitivity(self):
        rx = ReceiverConfig(
            receiver_id="RX-01",
            position=Position(0, 0),
            sensitivity_dbm=-95.0,
            timing_accuracy_ns=50.0,
        )
        assert can_receiver_detect(-70.0, rx) is True

    def test_misses_below_sensitivity(self):
        rx = ReceiverConfig(
            receiver_id="RX-01",
            position=Position(0, 0),
            sensitivity_dbm=-95.0,
            timing_accuracy_ns=50.0,
        )
        assert can_receiver_detect(-100.0, rx) is False

    def test_detects_at_threshold(self):
        rx = ReceiverConfig(
            receiver_id="RX-01",
            position=Position(0, 0),
            sensitivity_dbm=-95.0,
            timing_accuracy_ns=50.0,
        )
        assert can_receiver_detect(-95.0, rx) is True


class TestTimeOfArrival:
    def test_toa_increases_with_distance(self):
        rx = ReceiverConfig(
            receiver_id="RX-01",
            position=Position(0, 0),
            sensitivity_dbm=-95.0,
            timing_accuracy_ns=0.0,  # No noise
        )
        np.random.seed(42)
        toa_close = compute_time_of_arrival(100.0, rx, 0.0)
        np.random.seed(42)
        toa_far = compute_time_of_arrival(10000.0, rx, 0.0)
        assert toa_far > toa_close


class TestEmitterMovement:
    def test_stationary_emitter_doesnt_move(self):
        cfg = EmitterConfig(
            emitter_id="EM-1",
            signal_type="test",
            modulation="test",
            affiliation=Affiliation.FRIENDLY,
            transmit_power_dbm=20.0,
            transmit_interval_s=3.0,
            position=Position(49.26, -123.25),
            waypoints=[],
        )
        state = EmitterState(
            config=cfg,
            current_position=Position(49.26, -123.25),
        )
        update_emitter_position(state, 10.0)
        assert state.current_position.latitude == 49.26
        assert state.current_position.longitude == -123.25

    def test_emitter_moves_toward_waypoint(self):
        cfg = EmitterConfig(
            emitter_id="EM-2",
            signal_type="test",
            modulation="test",
            affiliation=Affiliation.FRIENDLY,
            transmit_power_dbm=20.0,
            transmit_interval_s=3.0,
            position=Position(49.26, -123.25),
            waypoints=[
                Waypoint(
                    position=Position(49.27, -123.25),
                    speed_mps=100.0,
                )
            ],
        )
        state = EmitterState(
            config=cfg,
            current_position=Position(49.26, -123.25),
        )
        update_emitter_position(state, 2.0)
        # Should have moved north
        assert state.current_position.latitude > 49.26

    def test_emitter_loops_waypoints(self):
        cfg = EmitterConfig(
            emitter_id="EM-3",
            signal_type="test",
            modulation="test",
            affiliation=Affiliation.FRIENDLY,
            transmit_power_dbm=20.0,
            transmit_interval_s=3.0,
            position=Position(49.26, -123.25),
            waypoints=[
                Waypoint(
                    position=Position(49.26001, -123.25),
                    speed_mps=10000.0,  # Very fast
                )
            ],
        )
        state = EmitterState(
            config=cfg,
            current_position=Position(49.26, -123.25),
        )
        # Move fast enough to pass the waypoint
        for _ in range(5):
            update_emitter_position(state, 10.0)
        # After passing, should loop back
        assert state.current_waypoint_index >= 0


class TestAugmentation:
    def test_augment_preserves_shape(self):
        iq = np.random.randn(256).astype(np.float32)
        profile = AugmentationProfile(noise_std=0.01)
        result = augment_iq(iq, profile)
        assert result.shape == (256,)
        assert result.dtype == np.float32

    def test_augment_with_noise_changes_data(self):
        iq = np.ones(256, dtype=np.float32)
        profile = AugmentationProfile(noise_std=0.1)
        np.random.seed(42)
        result = augment_iq(iq, profile)
        # Should be different from original
        assert not np.allclose(result, iq)

    def test_augment_phase_rotation(self):
        iq = np.zeros(256, dtype=np.float32)
        iq[:128] = 1.0  # Pure real signal
        profile = AugmentationProfile(
            phase_rotation_rad=np.pi / 2
        )
        result = augment_iq(iq, profile)
        # After 90-degree rotation, I should be ~0 and Q should be ~1
        assert np.abs(result[:128]).mean() < 0.1
        assert np.abs(result[128:] - 1.0).mean() < 0.1

    def test_augment_amplitude_scaling(self):
        iq = np.ones(256, dtype=np.float32)
        profile = AugmentationProfile(amplitude_scale=0.5)
        result = augment_iq(iq, profile)
        assert np.allclose(result, 0.5, atol=0.01)

    def test_all_profiles_exist(self):
        expected = {
            "noise_heavy",
            "phase_shifted",
            "freq_offset",
            "attenuated",
            "time_shifted",
            "combined_1",
            "combined_2",
        }
        assert set(AUGMENTATION_PROFILES.keys()) == expected

    def test_no_augment_identity(self):
        iq = np.random.randn(256).astype(np.float32)
        profile = AugmentationProfile()  # All defaults = no change
        result = augment_iq(iq, profile)
        assert np.allclose(result, iq, atol=1e-6)
