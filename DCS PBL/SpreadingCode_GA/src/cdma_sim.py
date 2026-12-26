"""
cdma_sim.py
===========
Multi-User Direct-Sequence Code Division Multiple Access (DS-CDMA)
simulation environment.

Models:
- BPSK Data Modulation
- User Spreading via Bipolar Spreading Sequences
- Synchronous and Asynchronous (random chip delay) Multi-User Channel
- Additive White Gaussian Noise (AWGN) channel at specified Eb/N0
- Correlator / Matched-Filter Receiver with bit decision
- BER vs Number of Simultaneous Users and BER vs Eb/N0 analysis
"""

import numpy as np
import pandas as pd
from scipy.special import erfc
from .correlation import bipolar


def theoretical_bpsk_ber(snr_db):
    """
    Theoretical Bit Error Rate for single-user BPSK over AWGN:
    Pb = 0.5 * erfc(sqrt(Eb/N0))
    """
    snr_lin = 10.0 ** (np.asarray(snr_db) / 10.0)
    return 0.5 * erfc(np.sqrt(snr_lin))


def simulate_cdma_ber(
    family,
    num_users,
    snr_db=7.0,
    num_bits=20000,
    async_channel=True,
    target_user=0,
    seed=None,
):
    """
    Simulate Multi-User DS-CDMA transmission and calculate empirical Bit Error Rate (BER).
    
    Parameters:
    -----------
    family : np.ndarray of shape (M, L)
        Spreading code family in {-1, +1}.
    num_users : int
        Number of active simultaneous users (1 <= num_users <= M).
    snr_db : float
        Bit energy to noise spectral density ratio (Eb/N0) in decibels.
    num_bits : int
        Number of Monte Carlo data bits transmitted per user.
    async_channel : bool
        If True, simulates asynchronous CDMA with random chip delays for interfering users.
        If False, simulates synchronous transmission (zero delay offset).
    target_user : int
        Index of the desired user to detect at the receiver (default: 0).
    seed : int, optional
        Random seed for bit generation and noise.
        
    Returns:
    --------
    ber : float
        Empirical Bit Error Rate for the target user.
    """
    family = bipolar(family)
    M, L = family.shape
    if num_users > M:
        raise ValueError(f"Requested {num_users} users, but family only has {M} codes.")

    rng = np.random.default_rng(seed)
    active_codes = family[:num_users]  # shape (num_users, L)

    # 1. Transmitter: Generate random binary data bits {-1, +1}
    # shape: (num_users, num_bits)
    bits = rng.choice([-1, 1], size=(num_users, num_bits))

    # 2. Spreading: Multiply bit by spreading sequence
    # shape: (num_users, num_bits, L)
    spread_signals = bits[:, :, None] * active_codes[:, None, :]

    # 3. Channel: Asynchronous timing offsets
    if async_channel and num_users > 1:
        # Delays in chips: target user is synchronized (delay=0), others random
        delays = rng.integers(0, L, size=num_users)
        delays[target_user] = 0
        for u in range(num_users):
            if delays[u] != 0:
                spread_signals[u] = np.roll(spread_signals[u], delays[u], axis=1)

    # Composite transmitted multi-user signal: shape (num_bits, L)
    composite_tx = np.sum(spread_signals, axis=0)

    # 4. AWGN Noise Generation
    # Bit energy Eb = L (since chips are +/-1).
    # Eb/N0 linear = 10^(snr_db / 10).
    # Noise variance per chip sigma^2 = L / (2 * Eb/N0).
    eb_n0_lin = 10.0 ** (snr_db / 10.0)
    sigma = np.sqrt(L / (2.0 * eb_n0_lin))
    noise = rng.normal(0.0, sigma, size=composite_tx.shape)
    composite_rx = composite_tx + noise

    # 5. Receiver: Correlator / Matched-Filter for target user
    desired_code = active_codes[target_user]
    # Decision statistic: inner product over L chips
    decision_stat = np.sum(composite_rx * desired_code, axis=1)

    # 6. Bit Decision
    detected_bits = np.where(decision_stat >= 0, 1, -1)
    errors = np.sum(detected_bits != bits[target_user])

    return float(errors / num_bits)


def sweep_ber_vs_users(
    families_dict,
    user_counts=None,
    snr_db=7.0,
    num_bits=25000,
    async_channel=True,
    seed=42,
):
    """
    Simulate BER as a function of the number of simultaneous active users.
    
    Parameters:
    -----------
    families_dict : dict
        Mapping from family name (str) to spreading code matrix (M, L).
    user_counts : list of int, optional
        List of user counts to evaluate.
    snr_db : float
        Operating SNR in dB.
    num_bits : int
        Monte Carlo bit iterations per point.
    async_channel : bool
        Synchronous vs Asynchronous multi-user interference.
        
    Returns:
    --------
    df_results : pd.DataFrame
        Columns: ['Users', 'Family', 'BER', 'SNR_dB', 'Channel']
    """
    records = []

    # Determine maximum valid users across families
    min_family_size = min(len(fam) for fam in families_dict.values())
    if user_counts is None:
        user_counts = list(range(1, min_family_size + 1))

    for num_u in user_counts:
        for fam_name, fam_code in families_dict.items():
            if num_u > len(fam_code):
                continue
            ber = simulate_cdma_ber(
                fam_code,
                num_users=num_u,
                snr_db=snr_db,
                num_bits=num_bits,
                async_channel=async_channel,
                seed=seed,
            )
            records.append({
                "Users": num_u,
                "Family": fam_name,
                "BER": ber,
                "SNR_dB": snr_db,
                "Channel": "Asynchronous" if async_channel else "Synchronous",
            })

    return pd.DataFrame(records)


def sweep_ber_vs_snr(
    families_dict,
    num_users=4,
    snr_range_db=None,
    num_bits=25000,
    async_channel=True,
    seed=42,
):
    """
    Simulate BER as a function of SNR (Eb/N0) for a fixed number of users.
    """
    if snr_range_db is None:
        snr_range_db = [0, 2, 4, 6, 8, 10, 12]

    records = []
    for snr in snr_range_db:
        # Theoretical BPSK curve (1 user, no interference)
        records.append({
            "SNR_dB": snr,
            "Family": "Theoretical BPSK (Single User)",
            "BER": theoretical_bpsk_ber(snr),
            "Users": 1,
        })

        for fam_name, fam_code in families_dict.items():
            if num_users > len(fam_code):
                continue
            ber = simulate_cdma_ber(
                fam_code,
                num_users=num_users,
                snr_db=snr,
                num_bits=num_bits,
                async_channel=async_channel,
                seed=seed,
            )
            records.append({
                "SNR_dB": snr,
                "Family": fam_name,
                "BER": ber,
                "Users": num_users,
            })

    return pd.DataFrame(records)
