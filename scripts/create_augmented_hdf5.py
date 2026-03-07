#!/usr/bin/env python3
"""Generate augmented HDF5 with derived signal classes for the hackathon.

Takes the original RadComDynamic.hdf5 and creates new signal classes by
applying consistent augmentation to base class IQ data. Currently creates
one derived class: EW-Jammer (broadband noise jammer derived from AM radio).

Usage:
    python scripts/create_augmented_hdf5.py <source_hdf5> <output_hdf5>
"""

import ast
import shutil
import sys
from dataclasses import dataclass

import h5py
import numpy as np

# ── Augmentation (inlined to avoid import path issues) ──────────────


@dataclass
class AugProfile:
    noise_std: float = 0.0
    phase_rotation_rad: float = 0.0
    amplitude_scale: float = 1.0
    time_shift_samples: int = 0
    frequency_offset_hz: float = 0.0
    sampling_rate_hz: float = 10e6


def augment_iq(iq_vector: np.ndarray, profile: AugProfile) -> np.ndarray:
    iq = iq_vector.copy()
    z = iq[:128] + 1j * iq[128:]

    if profile.phase_rotation_rad != 0.0:
        z *= np.exp(1j * profile.phase_rotation_rad)
    if profile.frequency_offset_hz != 0.0:
        t = np.arange(128) / profile.sampling_rate_hz
        z *= np.exp(1j * 2 * np.pi * profile.frequency_offset_hz * t)
    if profile.amplitude_scale != 1.0:
        z *= profile.amplitude_scale
    if profile.time_shift_samples != 0:
        z = np.roll(z, profile.time_shift_samples)
    if profile.noise_std > 0.0:
        noise = np.random.normal(0, profile.noise_std, 128) + 1j * np.random.normal(
            0, profile.noise_std, 128
        )
        z += noise

    result = np.empty(256, dtype=np.float32)
    result[:128] = z.real.astype(np.float32)
    result[128:] = z.imag.astype(np.float32)
    return result


# ── Derived class definitions ───────────────────────────────────────

DERIVED_CLASSES = [
    # EW-Jammer: broadband noise jammer derived from AM radio.
    # Heavy noise + amplitude boost is appropriate — jammers ARE noisy.
    {
        "new_modulation": "jamming",
        "new_signal": "EW-Jammer",
        "base_modulation": "amdsb",
        "base_signal": "AM radio",
        "augmentation": AugProfile(
            noise_std=0.06,
            amplitude_scale=1.5,
            frequency_offset_hz=80000.0,
        ),
    },
]


def main():
    if len(sys.argv) != 3:
        print(f"Usage: {sys.argv[0]} <source_hdf5> <output_hdf5>")
        sys.exit(1)

    src_path = sys.argv[1]
    dst_path = sys.argv[2]

    print(f"Copying {src_path} → {dst_path} ...")
    shutil.copy2(src_path, dst_path)

    with h5py.File(dst_path, "a") as f:
        # Build index of existing keys
        index: dict[tuple[str, str, int], list[tuple[str, int]]] = {}
        for key_str in f.keys():
            try:
                parsed = ast.literal_eval(key_str)
                mod, sig, snr, sample_idx = parsed
                snr = int(snr)
                bucket = (mod, sig, snr)
                if bucket not in index:
                    index[bucket] = []
                index[bucket].append((key_str, sample_idx))
            except (ValueError, SyntaxError):
                continue

        # Show what's in the original file
        signals = set()
        for mod, sig, snr in index.keys():
            signals.add((mod, sig))
        print(f"\nOriginal signal types ({len(signals)}):")
        for mod, sig in sorted(signals):
            snr_levels = sorted(
                {s for m, sg, s in index.keys() if m == mod and sg == sig}
            )
            sample_count = sum(
                len(index[(mod, sig, s)])
                for s in snr_levels
            )
            print(f"  {mod:15s} / {sig:25s} — {len(snr_levels)} SNR levels, {sample_count} samples")

        # Generate derived classes
        for dc in DERIVED_CLASSES:
            base_mod = dc["base_modulation"]
            base_sig = dc["base_signal"]
            new_mod = dc["new_modulation"]
            new_sig = dc["new_signal"]
            aug = dc["augmentation"]

            # Set deterministic seed per derived class
            class_seed = hash((new_mod, new_sig)) % (2**32)
            np.random.seed(class_seed)

            count = 0
            skipped = 0
            for (mod, sig, snr), entries in sorted(index.items()):
                if mod != base_mod or sig != base_sig:
                    continue
                for key_str, sample_idx in entries:
                    base_iq = np.array(f[key_str][:], dtype=np.float32)
                    augmented_iq = augment_iq(base_iq, aug)
                    new_key = str((new_mod, new_sig, snr, sample_idx))
                    if new_key in f:
                        skipped += 1
                        continue
                    f.create_dataset(new_key, data=augmented_iq)
                    count += 1

            print(f"\n✓ Created {count} samples for {new_sig} ({new_mod})")
            if skipped:
                print(f"  (skipped {skipped} — already exist)")

        # Final summary
        new_signals = set()
        for key_str in f.keys():
            try:
                parsed = ast.literal_eval(key_str)
                mod, sig, snr, _ = parsed
                new_signals.add((mod, sig))
            except (ValueError, SyntaxError):
                continue

        print(f"\n{'='*60}")
        print(f"Total signal types: {len(signals)} original + {len(new_signals) - len(signals)} derived = {len(new_signals)}")
        print(f"Output: {dst_path}")
        print(f"{'='*60}")


if __name__ == "__main__":
    main()
