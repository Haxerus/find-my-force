#!/usr/bin/env python3
"""Interactive HDF5 dataset browser for Find My Force.

Browse signal types, compare original vs augmented classes, and verify
IQ data quality across SNR levels.

Usage:
    streamlit run scripts/browse_hdf5.py -- <hdf5_path> [<augmented_hdf5_path>]

    # Browse single file:
    streamlit run scripts/browse_hdf5.py -- ../RadComDynamic.hdf5

    # Compare original vs augmented:
    streamlit run scripts/browse_hdf5.py -- ../RadComDynamic.hdf5 ../RadComDynamic_augmented.hdf5
"""

import ast
import sys
from collections import defaultdict

import h5py
import matplotlib.pyplot as plt
import numpy as np
import streamlit as st

# ── Page config ──────────────────────────────────────────────────────

st.set_page_config(
    page_title="HDF5 Dataset Browser",
    page_icon="📡",
    layout="wide",
)

# ── Derived class metadata ───────────────────────────────────────────

DERIVED_CLASSES = {
    ("jamming", "EW-Jammer"): ("amdsb", "AM radio"),
}

AFFILIATION_MAP = {
    "Radar-Altimeter": "Friendly",
    "Satcom": "Friendly",
    "short-range": "Friendly",
    "Airborne-detection": "Hostile",
    "Airborne-range": "Hostile",
    "Air-Ground-MTI": "Hostile",
    "Ground mapping": "Hostile",
    "EW-Jammer": "Hostile",
    "AM radio": "Civilian",
}

AFFILIATION_COLORS = {
    "Friendly": "#10b981",
    "Hostile": "#ef4444",
    "Civilian": "#f59e0b",
}


# ── Data loading ─────────────────────────────────────────────────────


@st.cache_resource
def load_hdf5(path: str):
    """Load and index an HDF5 file."""
    f = h5py.File(path, "r")
    index = defaultdict(list)
    for key_str in f.keys():
        try:
            parsed = ast.literal_eval(key_str)
            mod, sig, snr, sample_idx = parsed
            snr = int(snr)
            index[(mod, sig, snr)].append(key_str)
        except (ValueError, SyntaxError):
            continue
    return f, dict(index)


def get_signals(index):
    """Get sorted list of (modulation, signal_type) tuples."""
    return sorted({(mod, sig) for (mod, sig, _) in index.keys()})


def get_snrs(index, mod, sig):
    """Get sorted SNR levels for a signal."""
    return sorted({snr for (m, s, snr) in index.keys() if m == mod and s == sig})


def sample_iq(f, index, mod, sig, snr, n=1):
    """Sample n IQ vectors."""
    keys = index.get((mod, sig, snr), [])
    if not keys:
        return []
    chosen = np.random.choice(keys, min(n, len(keys)), replace=False)
    return [np.array(f[k][:], dtype=np.float32) for k in chosen]


# ── Plotting helpers ─────────────────────────────────────────────────


def plot_iq_time(iq, title="", ax=None):
    """Plot I and Q components over time."""
    if ax is None:
        fig, ax = plt.subplots()
    i_data = iq[:128]
    q_data = iq[128:]
    t = np.arange(128)
    ax.plot(t, i_data, color="#60a5fa", alpha=0.8, linewidth=0.8, label="I")
    ax.plot(t, q_data, color="#f472b6", alpha=0.8, linewidth=0.8, label="Q")
    ax.set_xlabel("Sample", fontsize=8)
    ax.set_ylabel("Amplitude", fontsize=8)
    ax.set_title(title, fontsize=9, fontweight="bold")
    ax.legend(fontsize=7, loc="upper right")
    ax.tick_params(labelsize=7)
    ax.grid(True, alpha=0.2)


def plot_constellation(iq, title="", ax=None):
    """Plot IQ constellation diagram."""
    if ax is None:
        fig, ax = plt.subplots()
    i_data = iq[:128]
    q_data = iq[128:]
    ax.scatter(i_data, q_data, s=3, alpha=0.6, c="#a78bfa", edgecolors="none")
    ax.set_xlabel("I", fontsize=8)
    ax.set_ylabel("Q", fontsize=8)
    ax.set_title(title, fontsize=9, fontweight="bold")
    ax.tick_params(labelsize=7)
    ax.set_aspect("equal")
    ax.grid(True, alpha=0.2)


def plot_fft(iq, title="", ax=None):
    """Plot FFT magnitude spectrum."""
    if ax is None:
        fig, ax = plt.subplots()
    z = iq[:128] + 1j * iq[128:]
    fft = np.fft.fftshift(np.fft.fft(z))
    mag_db = 20 * np.log10(np.abs(fft) + 1e-12)
    freqs = np.fft.fftshift(np.fft.fftfreq(128, d=1 / 10e6)) / 1e6
    ax.plot(freqs, mag_db, color="#34d399", linewidth=0.8)
    ax.set_xlabel("Frequency (MHz)", fontsize=8)
    ax.set_ylabel("Magnitude (dB)", fontsize=8)
    ax.set_title(title, fontsize=9, fontweight="bold")
    ax.tick_params(labelsize=7)
    ax.grid(True, alpha=0.2)


def plot_spectrogram_multi(iq_samples, title="", ax=None):
    """Overlay amplitude envelopes of multiple samples."""
    if ax is None:
        fig, ax = plt.subplots()
    for i, iq in enumerate(iq_samples):
        z = iq[:128] + 1j * iq[128:]
        env = np.abs(z)
        ax.plot(env, alpha=0.4, linewidth=0.6, color=plt.cm.viridis(i / max(len(iq_samples) - 1, 1)))
    ax.set_xlabel("Sample", fontsize=8)
    ax.set_ylabel("|IQ| Amplitude", fontsize=8)
    ax.set_title(title, fontsize=9, fontweight="bold")
    ax.tick_params(labelsize=7)
    ax.grid(True, alpha=0.2)


# ── Parse CLI args ───────────────────────────────────────────────────

# Streamlit passes args after "--"
args = sys.argv[1:]
# Filter out streamlit internal args
hdf5_paths = [a for a in args if not a.startswith("-") and a.endswith(".hdf5")]

if not hdf5_paths:
    st.error("No HDF5 file specified. Run with: `streamlit run scripts/browse_hdf5.py -- <path.hdf5>`")
    st.stop()

primary_path = hdf5_paths[0]
compare_path = hdf5_paths[1] if len(hdf5_paths) > 1 else None

# ── Load data ────────────────────────────────────────────────────────

f_primary, idx_primary = load_hdf5(primary_path)
signals_primary = get_signals(idx_primary)

if compare_path:
    f_compare, idx_compare = load_hdf5(compare_path)
    signals_compare = get_signals(idx_compare)
    new_signals = [s for s in signals_compare if s not in signals_primary]
else:
    f_compare, idx_compare = None, None
    signals_compare = signals_primary
    new_signals = []

# ── Sidebar ──────────────────────────────────────────────────────────

st.sidebar.title("📡 HDF5 Browser")
st.sidebar.caption(f"Primary: `{primary_path.split('/')[-1]}`")
if compare_path:
    st.sidebar.caption(f"Compare: `{compare_path.split('/')[-1]}`")

# Choose which file to browse
active_f = f_compare if f_compare else f_primary
active_idx = idx_compare if idx_compare else idx_primary
active_signals = signals_compare if signals_compare else signals_primary

mode = st.sidebar.radio(
    "Mode",
    ["Browse Signals", "Compare Base vs Derived", "SNR Sweep", "Dataset Overview"],
    index=3,
)

# ── Dataset Overview ─────────────────────────────────────────────────

if mode == "Dataset Overview":
    st.title("Dataset Overview")

    # Summary table
    rows = []
    for mod, sig in active_signals:
        snrs = get_snrs(active_idx, mod, sig)
        total = sum(len(active_idx.get((mod, sig, s), [])) for s in snrs)
        aff = AFFILIATION_MAP.get(sig, "Unknown")
        is_derived = (mod, sig) in DERIVED_CLASSES
        base = DERIVED_CLASSES.get((mod, sig))
        rows.append({
            "Signal Type": sig,
            "Modulation": mod,
            "Affiliation": aff,
            "SNR Levels": len(snrs),
            "Total Samples": total,
            "Derived": f"from {base[1]}/{base[0]}" if base else "Original",
        })

    st.dataframe(
        rows,
        use_container_width=True,
        column_config={
            "Affiliation": st.column_config.TextColumn(width="small"),
            "Derived": st.column_config.TextColumn(width="medium"),
        },
    )

    # Count summary
    col1, col2, col3, col4 = st.columns(4)
    total_samples = sum(r["Total Samples"] for r in rows)
    col1.metric("Signal Types", len(rows))
    col2.metric("Total Samples", f"{total_samples:,}")
    col3.metric("Original Types", sum(1 for r in rows if r["Derived"] == "Original"))
    col4.metric("Derived Types", sum(1 for r in rows if r["Derived"] != "Original"))

    # Affiliation breakdown
    st.subheader("By Affiliation")
    for aff in ["Friendly", "Hostile", "Civilian"]:
        aff_rows = [r for r in rows if r["Affiliation"] == aff]
        if aff_rows:
            color = AFFILIATION_COLORS.get(aff, "#888")
            st.markdown(f"**:{aff.lower()}[{aff}]** — {len(aff_rows)} types, {sum(r['Total Samples'] for r in aff_rows):,} samples")
            for r in aff_rows:
                tag = f" *(derived from {r['Derived'].replace('from ', '')})*" if r["Derived"] != "Original" else ""
                st.markdown(f"- `{r['Signal Type']}` / {r['Modulation']} — {r['Total Samples']:,} samples{tag}")

    # Quick visual: one sample per signal at SNR=10
    st.subheader("Sample IQ at SNR 10 dB")
    n_signals = len(active_signals)
    fig, axes = plt.subplots(2, (n_signals + 1) // 2, figsize=(3.5 * ((n_signals + 1) // 2), 6))
    axes = axes.flatten()
    for i, (mod, sig) in enumerate(active_signals):
        samples = sample_iq(active_f, active_idx, mod, sig, 10, n=1)
        if samples:
            aff = AFFILIATION_MAP.get(sig, "?")
            plot_constellation(samples[0], f"{sig}\n({aff})", ax=axes[i])
    # Hide unused axes
    for j in range(i + 1, len(axes)):
        axes[j].set_visible(False)
    plt.tight_layout()
    st.pyplot(fig)
    plt.close()


# ── Browse Signals ───────────────────────────────────────────────────

elif mode == "Browse Signals":
    st.title("Browse Signals")

    # Signal selector
    signal_labels = [f"{sig} ({mod}) — {AFFILIATION_MAP.get(sig, '?')}" for mod, sig in active_signals]
    selected_idx = st.sidebar.selectbox("Signal", range(len(signal_labels)), format_func=lambda i: signal_labels[i])
    mod, sig = active_signals[selected_idx]

    snrs = get_snrs(active_idx, mod, sig)
    selected_snr = st.sidebar.select_slider("SNR (dB)", options=snrs, value=snrs[len(snrs) // 2])
    n_samples = st.sidebar.slider("Samples to show", 1, 8, 3)

    # Header
    aff = AFFILIATION_MAP.get(sig, "Unknown")
    color = AFFILIATION_COLORS.get(aff, "#888")
    st.markdown(f"### {sig} <span style='color:{color}'>({aff})</span> — {mod} @ {selected_snr} dB", unsafe_allow_html=True)

    total_at_snr = len(active_idx.get((mod, sig, selected_snr), []))
    st.caption(f"{total_at_snr} samples available at this SNR level")

    if (mod, sig) in DERIVED_CLASSES:
        base_mod, base_sig = DERIVED_CLASSES[(mod, sig)]
        st.info(f"📝 Derived class — base: **{base_sig}** / {base_mod}")

    # Sample and plot
    samples = sample_iq(active_f, active_idx, mod, sig, selected_snr, n=n_samples)

    for i, iq in enumerate(samples):
        st.markdown(f"**Sample {i + 1}**")
        fig, (ax1, ax2, ax3) = plt.subplots(1, 3, figsize=(14, 3.5))
        plot_iq_time(iq, "I/Q Time Series", ax=ax1)
        plot_constellation(iq, "Constellation", ax=ax2)
        plot_fft(iq, "FFT Spectrum", ax=ax3)
        plt.tight_layout()
        st.pyplot(fig)
        plt.close()

    # Amplitude envelope overlay
    if len(samples) > 1:
        st.markdown("**Amplitude Envelope Overlay**")
        fig, ax = plt.subplots(figsize=(14, 3))
        plot_spectrogram_multi(samples, f"{sig} — {n_samples} samples @ {selected_snr} dB", ax=ax)
        plt.tight_layout()
        st.pyplot(fig)
        plt.close()

    # Stats
    if samples:
        all_iq = np.stack(samples)
        i_data = all_iq[:, :128]
        q_data = all_iq[:, 128:]
        z = i_data + 1j * q_data

        col1, col2, col3, col4 = st.columns(4)
        col1.metric("Mean |IQ|", f"{np.mean(np.abs(z)):.4f}")
        col2.metric("Std |IQ|", f"{np.std(np.abs(z)):.4f}")
        col3.metric("Peak |IQ|", f"{np.max(np.abs(z)):.4f}")
        col4.metric("I/Q Correlation", f"{np.corrcoef(i_data.flatten(), q_data.flatten())[0, 1]:.3f}")


# ── Compare Base vs Derived ──────────────────────────────────────────

elif mode == "Compare Base vs Derived":
    st.title("Compare Base vs Derived")

    if not DERIVED_CLASSES:
        st.warning("No derived classes found.")
        st.stop()

    derived_labels = [f"{sig} ({mod}) ← {base_sig}/{base_mod}" for (mod, sig), (base_mod, base_sig) in DERIVED_CLASSES.items()]
    derived_keys = list(DERIVED_CLASSES.keys())
    selected_derived = st.sidebar.selectbox("Derived Class", range(len(derived_labels)), format_func=lambda i: derived_labels[i])

    d_mod, d_sig = derived_keys[selected_derived]
    b_mod, b_sig = DERIVED_CLASSES[(d_mod, d_sig)]

    # Get common SNR
    d_snrs = get_snrs(active_idx, d_mod, d_sig)
    b_snrs = get_snrs(active_idx, b_mod, b_sig)
    common_snrs = sorted(set(d_snrs) & set(b_snrs))

    if not common_snrs:
        st.error("No common SNR levels found.")
        st.stop()

    selected_snr = st.sidebar.select_slider("SNR (dB)", options=common_snrs, value=common_snrs[len(common_snrs) // 2])

    st.markdown(f"### Comparing at SNR = {selected_snr} dB")

    # Sample from both
    np.random.seed(42)  # Same samples for fair comparison
    base_samples = sample_iq(active_f, active_idx, b_mod, b_sig, selected_snr, n=3)
    np.random.seed(42)
    derived_samples = sample_iq(active_f, active_idx, d_mod, d_sig, selected_snr, n=3)

    if not base_samples or not derived_samples:
        st.error("Could not load samples.")
        st.stop()

    # Side-by-side comparison
    for i in range(min(len(base_samples), len(derived_samples))):
        st.markdown(f"**Sample {i + 1}**")
        fig, axes = plt.subplots(2, 3, figsize=(14, 7))

        plot_iq_time(base_samples[i], f"Base: {b_sig} — I/Q", ax=axes[0, 0])
        plot_constellation(base_samples[i], f"Base: {b_sig} — Constellation", ax=axes[0, 1])
        plot_fft(base_samples[i], f"Base: {b_sig} — FFT", ax=axes[0, 2])

        plot_iq_time(derived_samples[i], f"Derived: {d_sig} — I/Q", ax=axes[1, 0])
        plot_constellation(derived_samples[i], f"Derived: {d_sig} — Constellation", ax=axes[1, 1])
        plot_fft(derived_samples[i], f"Derived: {d_sig} — FFT", ax=axes[1, 2])

        plt.tight_layout()
        st.pyplot(fig)
        plt.close()

    # Statistical comparison
    st.subheader("Statistical Comparison")
    base_all = np.stack(base_samples)
    derived_all = np.stack(derived_samples)

    b_z = base_all[:, :128] + 1j * base_all[:, 128:]
    d_z = derived_all[:, :128] + 1j * derived_all[:, 128:]

    metrics = {
        "Metric": ["Mean |IQ|", "Std |IQ|", "Peak |IQ|", "Mean Phase (rad)", "Phase Std (rad)", "Mean I", "Mean Q"],
        f"Base ({b_sig})": [
            f"{np.mean(np.abs(b_z)):.4f}",
            f"{np.std(np.abs(b_z)):.4f}",
            f"{np.max(np.abs(b_z)):.4f}",
            f"{np.mean(np.angle(b_z)):.4f}",
            f"{np.std(np.angle(b_z)):.4f}",
            f"{np.mean(base_all[:, :128]):.4f}",
            f"{np.mean(base_all[:, 128:]):.4f}",
        ],
        f"Derived ({d_sig})": [
            f"{np.mean(np.abs(d_z)):.4f}",
            f"{np.std(np.abs(d_z)):.4f}",
            f"{np.max(np.abs(d_z)):.4f}",
            f"{np.mean(np.angle(d_z)):.4f}",
            f"{np.std(np.angle(d_z)):.4f}",
            f"{np.mean(derived_all[:, :128]):.4f}",
            f"{np.mean(derived_all[:, 128:]):.4f}",
        ],
    }
    st.table(metrics)


# ── SNR Sweep ────────────────────────────────────────────────────────

elif mode == "SNR Sweep":
    st.title("SNR Sweep")
    st.caption("Visualize how signal quality changes across SNR levels")

    signal_labels = [f"{sig} ({mod}) — {AFFILIATION_MAP.get(sig, '?')}" for mod, sig in active_signals]
    selected_idx = st.sidebar.selectbox("Signal", range(len(signal_labels)), format_func=lambda i: signal_labels[i])
    mod, sig = active_signals[selected_idx]

    snrs = get_snrs(active_idx, mod, sig)

    # Pick subset of SNRs to show
    step = max(1, len(snrs) // 6)
    display_snrs = snrs[::step]
    if snrs[-1] not in display_snrs:
        display_snrs.append(snrs[-1])

    st.markdown(f"### {sig} ({mod}) — SNR sweep")

    # Constellation sweep
    fig, axes = plt.subplots(2, len(display_snrs), figsize=(3 * len(display_snrs), 6))
    if len(display_snrs) == 1:
        axes = axes.reshape(-1, 1)

    for i, snr in enumerate(display_snrs):
        samples = sample_iq(active_f, active_idx, mod, sig, snr, n=1)
        if samples:
            plot_constellation(samples[0], f"SNR {snr} dB", ax=axes[0, i])
            plot_fft(samples[0], f"SNR {snr} dB", ax=axes[1, i])

    plt.tight_layout()
    st.pyplot(fig)
    plt.close()

    # Amplitude stats across SNR
    st.subheader("Amplitude Statistics vs SNR")
    means, stds, peaks = [], [], []
    for snr in snrs:
        samples = sample_iq(active_f, active_idx, mod, sig, snr, n=5)
        if samples:
            all_z = np.stack(samples)
            z = all_z[:, :128] + 1j * all_z[:, 128:]
            means.append(np.mean(np.abs(z)))
            stds.append(np.std(np.abs(z)))
            peaks.append(np.max(np.abs(z)))
        else:
            means.append(0)
            stds.append(0)
            peaks.append(0)

    fig, ax = plt.subplots(figsize=(10, 4))
    ax.plot(snrs, means, "o-", color="#60a5fa", label="Mean |IQ|", markersize=4)
    ax.fill_between(snrs, [m - s for m, s in zip(means, stds)], [m + s for m, s in zip(means, stds)], alpha=0.2, color="#60a5fa")
    ax.plot(snrs, peaks, "s--", color="#f472b6", label="Peak |IQ|", markersize=4)
    ax.set_xlabel("SNR (dB)")
    ax.set_ylabel("Amplitude")
    ax.set_title(f"{sig} — Amplitude vs SNR")
    ax.legend()
    ax.grid(True, alpha=0.2)
    plt.tight_layout()
    st.pyplot(fig)
    plt.close()
