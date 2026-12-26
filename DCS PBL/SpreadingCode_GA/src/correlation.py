"""
correlation.py
==============
Correlation engine for Spreading Code Optimization (DS-CDMA).
Implements fast periodic and aperiodic cross-correlation, autocorrelation,
Integrated Sidelobe Level (ISL), and theoretical bounds (Welch Bound).

Optimized using NumPy vectorization and FFT-based circular convolution.
"""

import numpy as np


def bipolar(seq):
    """
    Ensure a binary sequence or matrix is in bipolar representation {-1, +1}.
    Converts unipolar {0, 1} to {-1, +1} (0 -> -1, 1 -> +1).
    """
    arr = np.asarray(seq, dtype=float)
    unique_vals = np.unique(arr)
    # If values are in {0, 1}, map 0 -> -1, 1 -> +1
    if set(unique_vals).issubset({0.0, 1.0}):
        return np.where(arr == 1.0, 1, -1).astype(int)
    # If already {-1, 1}
    return np.where(arr >= 0, 1, -1).astype(int)


def periodic_cross_correlation(x, y, normalized=True):
    """
    Compute periodic (circular) cross-correlation between length-L sequences x and y.
    R_xy(k) = sum_{m=0}^{L-1} x_m * y_{(m+k) mod L} for k in 0..L-1.
    
    If normalized=True, divides by sequence length L so peak auto-corr is 1.0.
    """
    x = bipolar(x)
    y = bipolar(y)
    L = len(x)
    if len(y) != L:
        raise ValueError(f"Sequences must have equal length, got {len(x)} and {len(y)}")

    # Fast FFT-based circular cross-correlation
    X = np.fft.fft(x)
    Y = np.fft.fft(y)
    corr = np.real(np.fft.ifft(np.conj(X) * Y))
    corr = np.round(corr).astype(float)
    
    return corr / L if normalized else corr


def periodic_auto_correlation(x, normalized=True):
    """
    Compute periodic autocorrelation of sequence x.
    Peak occurs at lag 0 (R_xx(0) = L, or 1.0 if normalized).
    """
    return periodic_cross_correlation(x, x, normalized=normalized)


def aperiodic_cross_correlation(x, y, normalized=True):
    """
    Compute full aperiodic cross-correlation between sequences x and y.
    Returns array of length (2L - 1) for lags k in [-(L-1), ..., 0, ..., L-1].
    """
    x = bipolar(x)
    y = bipolar(y)
    L = len(x)
    corr = np.correlate(x, y, mode='full').astype(float)
    return corr / L if normalized else corr


def aperiodic_auto_correlation(x, normalized=True):
    """
    Compute full aperiodic autocorrelation of sequence x.
    """
    return aperiodic_cross_correlation(x, x, normalized=normalized)


def max_acf_sidelobe(acf, is_periodic=True):
    """
    Find maximum absolute sidelobe of an autocorrelation function.
    Excludes the zero-lag mainlobe.
    
    - For periodic ACF (length L): zero-lag is at index 0, sidelobes are at indices 1..L-1.
    - For aperiodic ACF (length 2L-1): zero-lag is at index L-1 (center).
    """
    acf = np.asarray(acf)
    if is_periodic:
        if len(acf) <= 1:
            return 0.0
        return float(np.max(np.abs(acf[1:])))
    else:
        mid = len(acf) // 2
        sidelobes = np.concatenate((acf[:mid], acf[mid + 1:]))
        return float(np.max(np.abs(sidelobes))) if len(sidelobes) > 0 else 0.0


def compute_family_correlation_matrix(family, normalized=True):
    """
    Fast vectorized periodic cross- and auto-correlation for an entire code family.
    
    Parameters:
    -----------
    family : np.ndarray of shape (M, L)
        M sequences each of length L with values in {-1, +1}.
    normalized : bool
        Whether to normalize correlations by code length L.
        
    Returns:
    --------
    corr_matrix : np.ndarray of shape (M, M, L)
        corr_matrix[i, j, k] is the correlation R_{i, j}(k) at lag k.
        - Diagonal corr_matrix[i, i, :] is periodic ACF of code i.
        - Off-diagonal corr_matrix[i, j, :] is cross-correlation between codes i and j.
    """
    family = bipolar(family)
    M, L = family.shape

    # FFT along rows (length L)
    F = np.fft.fft(family, axis=1) # shape (M, L)
    
    # Pairwise conjugate product: shape (M, M, L)
    # conj(F[i]) * F[j] corresponds to R_{i, j}(k)
    pairwise_fft = np.conj(F[:, None, :]) * F[None, :, :]
    
    # IFFT across lag dimension (axis 2)
    corr_matrix = np.real(np.fft.ifft(pairwise_fft, axis=2))
    corr_matrix = np.round(corr_matrix).astype(float)
    
    if normalized:
        corr_matrix /= L
        
    return corr_matrix


def integrated_sidelobe_level(family):
    """
    Computes Integrated Sidelobe Level (ISL) as defined in:
    'Binary Sequence Set Optimization for CDMA Applications via MIQP' (Yang et al., Stanford 2023).
    
    f(X) = sum_{i=0}^{K-1} sum_{j=i}^{K-1} sum_{k=0}^{L-1} (X_i * X_j)_k^2 * 1{i != j or k != 0}
    
    Note: Unnormalized chip-level correlation squared.
    """
    family = bipolar(family)
    M, L = family.shape
    raw_corr = compute_family_correlation_matrix(family, normalized=False)
    
    isl = 0.0
    for i in range(M):
        for j in range(i, M):
            for k in range(L):
                if i == j and k == 0:
                    continue # zero-shift autocorrelation mainlobe excluded
                isl += raw_corr[i, j, k] ** 2
                
    return float(isl)


def welch_bound(M, L):
    """
    Computes theoretical Welch Lower Bound for maximum cross-correlation
    of M binary sequences of length L.
    
    rho_Welch = sqrt((M - 1) / (M * L - 1))  [Normalized]
    I_Welch   = L * rho_Welch               [Unnormalized]
    """
    if M <= 1 or L <= 1:
        return 0.0
    val = (M - 1.0) / (M * L - 1.0)
    norm_bound = np.sqrt(max(0.0, val))
    return float(norm_bound)


def evaluate_family_metrics(family):
    """
    Comprehensive evaluation of a spreading code family.
    
    Returns a dictionary of:
    - max_cross_corr (normalized)
    - max_acf_sidelobe (normalized)
    - rms_cross_corr (normalized)
    - mean_abs_cross_corr (normalized)
    - isl (unnormalized integrated sidelobe level)
    - balance_penalty (mean deviation from 0 chip sum)
    - welch_bound (theoretical minimum max cross-correlation)
    - gap_to_welch (difference max_cross_corr - welch_bound)
    """
    family = bipolar(family)
    M, L = family.shape
    
    corr_norm = compute_family_correlation_matrix(family, normalized=True)
    
    # Cross correlation values: off-diagonal elements
    mask_cross = ~np.eye(M, dtype=bool)
    cross_vals = np.abs(corr_norm[mask_cross]) # shape (M*(M-1), L)
    
    max_cross = float(np.max(cross_vals)) if cross_vals.size > 0 else 0.0
    rms_cross = float(np.sqrt(np.mean(cross_vals ** 2))) if cross_vals.size > 0 else 0.0
    mean_cross = float(np.mean(cross_vals)) if cross_vals.size > 0 else 0.0
    
    # Autocorrelation sidelobes: diagonal elements, lags 1..L-1
    acf_sidelobes = np.abs(corr_norm[np.arange(M), np.arange(M), 1:])
    max_acf = float(np.max(acf_sidelobes)) if acf_sidelobes.size > 0 else 0.0
    rms_acf = float(np.sqrt(np.mean(acf_sidelobes ** 2))) if acf_sidelobes.size > 0 else 0.0
    
    # Balance penalty: sum of chips should be near 0
    chip_sums = np.sum(family, axis=1) / L
    balance_penalty = float(np.mean(chip_sums ** 2))
    
    isl_val = integrated_sidelobe_level(family)
    w_bound = welch_bound(M, L)
    
    return {
        "family_size_M": M,
        "code_length_L": L,
        "max_cross_corr": max_cross,
        "max_acf_sidelobe": max_acf,
        "rms_cross_corr": rms_cross,
        "mean_cross_corr": mean_cross,
        "rms_acf_sidelobe": rms_acf,
        "isl": isl_val,
        "balance_penalty": balance_penalty,
        "welch_bound": w_bound,
        "gap_to_welch": max_cross - w_bound,
        "gap_percent": ((max_cross - w_bound) / w_bound * 100.0) if w_bound > 0 else 0.0
    }
