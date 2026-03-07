from dataclasses import dataclass

import numpy as np


@dataclass
class AugmentationProfile:
    """Defines augmentation parameters for a hostile signal variant."""
    noise_std: float = 0.0
    phase_rotation_rad: float = 0.0
    amplitude_scale: float = 1.0
    time_shift_samples: int = 0
    frequency_offset_hz: float = 0.0
    sampling_rate_hz: float = 10e6


AUGMENTATION_PROFILES: dict[str, AugmentationProfile] = {
    "noise_heavy": AugmentationProfile(noise_std=0.05, amplitude_scale=0.8),
    "phase_shifted": AugmentationProfile(
        phase_rotation_rad=np.pi / 4, noise_std=0.02
    ),
    "freq_offset": AugmentationProfile(
        frequency_offset_hz=50000.0, noise_std=0.01
    ),
    "attenuated": AugmentationProfile(amplitude_scale=0.3, noise_std=0.03),
    "time_shifted": AugmentationProfile(
        time_shift_samples=10, noise_std=0.02
    ),
    "combined_1": AugmentationProfile(
        noise_std=0.04,
        phase_rotation_rad=np.pi / 6,
        amplitude_scale=0.6,
        frequency_offset_hz=25000.0,
    ),
    "combined_2": AugmentationProfile(
        noise_std=0.03,
        phase_rotation_rad=-np.pi / 3,
        amplitude_scale=1.2,
        time_shift_samples=5,
    ),
}


def augment_iq(
    iq_vector: np.ndarray,
    profile: AugmentationProfile,
) -> np.ndarray:
    """
    Apply augmentation transforms to a 256-element IQ vector.
    Input: [I_0..I_127, Q_0..Q_127] float32
    Output: augmented [I_0..I_127, Q_0..Q_127] float32
    """
    iq = iq_vector.copy()
    i_data = iq[:128]
    q_data = iq[128:]

    # Work in complex domain
    z = i_data + 1j * q_data

    # Phase rotation
    if profile.phase_rotation_rad != 0.0:
        z *= np.exp(1j * profile.phase_rotation_rad)

    # Frequency offset
    if profile.frequency_offset_hz != 0.0:
        t = np.arange(128) / profile.sampling_rate_hz
        z *= np.exp(1j * 2 * np.pi * profile.frequency_offset_hz * t)

    # Amplitude scaling
    if profile.amplitude_scale != 1.0:
        z *= profile.amplitude_scale

    # Time shift (circular)
    if profile.time_shift_samples != 0:
        z = np.roll(z, profile.time_shift_samples)

    # Additive Gaussian noise
    if profile.noise_std > 0.0:
        noise = np.random.normal(0, profile.noise_std, 128) + 1j * np.random.normal(
            0, profile.noise_std, 128
        )
        z += noise

    result = np.empty(256, dtype=np.float32)
    result[:128] = z.real.astype(np.float32)
    result[128:] = z.imag.astype(np.float32)
    return result
