#!/usr/bin/env python3
"""Extract participant training dataset from the augmented HDF5.

Includes ONLY friendly signal types (Radar-Altimeter, Satcom, short-range).
Hostile and civilian signals are excluded — participants must detect those
as novel/unknown during the hackathon.

Outputs:
  - training_data.hdf5: IQ samples with labeled (modulation, signal_type, snr)
  - A summary of what's included printed to stdout

Usage:
    python scripts/extract_training_data.py <source_hdf5> <output_hdf5>

Example:
    python scripts/extract_training_data.py \
        ../RadComDynamic_augmented.hdf5 \
        ../training_data.hdf5
"""

import ast
import sys
from collections import defaultdict

import h5py
import numpy as np

# Only friendly signal types — participants must discover everything else.
FRIENDLY_SIGNALS: set[tuple[str, str]] = {
    ("fmcw", "Radar-Altimeter"),
    ("bpsk", "Satcom"),
    ("ask", "short-range"),
}


def extract_training_data(source_path: str, output_path: str) -> None:
    src = h5py.File(source_path, "r")
    dst = h5py.File(output_path, "w")

    counts: dict[tuple[str, str], int] = defaultdict(int)
    skipped: dict[tuple[str, str], int] = defaultdict(int)
    total_copied = 0

    for key_str in src.keys():
        try:
            mod, sig, snr, sample_idx = ast.literal_eval(key_str)
        except (ValueError, SyntaxError):
            continue

        if (mod, sig) in FRIENDLY_SIGNALS:
            dst.create_dataset(key_str, data=src[key_str][:])
            counts[(mod, sig)] += 1
            total_copied += 1
        else:
            skipped[(mod, sig)] += 1

    src.close()
    dst.close()

    print(f"\n{'='*60}")
    print(f"Training dataset extracted: {output_path}")
    print(f"{'='*60}")
    print(f"\nIncluded (friendly signals only):")
    for (mod, sig), count in sorted(counts.items()):
        print(f"  {mod:10s} / {sig:25s} → {count:,} samples")
    print(f"\n  Total: {total_copied:,} samples")
    print(f"\nExcluded ({len(skipped)} signal types):")
    for (mod, sig), count in sorted(skipped.items()):
        print(f"  {mod:10s} / {sig:25s} → {count:,} samples (hidden)")
    print()


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print(f"Usage: {sys.argv[0]} <source_hdf5> <output_hdf5>")
        sys.exit(1)
    extract_training_data(sys.argv[1], sys.argv[2])
