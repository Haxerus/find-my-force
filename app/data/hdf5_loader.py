import ast
import random
from collections import defaultdict

import h5py
import numpy as np


class HDF5Loader:
    """
    Loads and indexes the RadComDynamic HDF5 file for fast random IQ sampling.

    On init, builds an in-memory index: (modulation, signal, snr) -> [key_strings]
    """

    def __init__(self, hdf5_path: str):
        self._file = h5py.File(hdf5_path, "r")
        self._index: dict[tuple[str, str, int], list[str]] = defaultdict(list)
        self._build_index()

    def _build_index(self) -> None:
        for key_str in self._file.keys():
            try:
                parsed = ast.literal_eval(key_str)
                mod, sig, snr, _ = parsed
                snr = int(snr)
                self._index[(mod, sig, snr)].append(key_str)
            except (ValueError, SyntaxError):
                continue

    @property
    def available_signals(self) -> set[tuple[str, str]]:
        """Returns set of (modulation, signal) tuples."""
        return {(mod, sig) for (mod, sig, _) in self._index.keys()}

    @property
    def available_snrs(self) -> list[int]:
        return sorted({snr for (_, _, snr) in self._index.keys()})

    def sample_iq(
        self,
        signal_type: str,
        modulation: str,
        target_snr_db: float,
    ) -> np.ndarray:
        """
        Sample a random IQ vector for the given signal type and modulation.
        target_snr_db is snapped to nearest available SNR level.
        Returns numpy float32 array of shape (256,).
        """
        available_snrs = self.available_snrs
        nearest_snr = min(available_snrs, key=lambda s: abs(s - target_snr_db))

        keys = self._index.get((modulation, signal_type, nearest_snr), [])
        if not keys:
            raise ValueError(
                f"No samples for ({modulation}, {signal_type}, {nearest_snr})"
            )

        chosen_key = random.choice(keys)
        return np.array(self._file[chosen_key][:], dtype=np.float32)

    def close(self) -> None:
        self._file.close()
