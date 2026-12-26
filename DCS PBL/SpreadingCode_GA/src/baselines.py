"""
baselines.py
============
Generation of classical spreading code families for DS-CDMA:
- m-sequences (Maximal Length Sequences via LFSR)
- Gold Codes (Preferred pairs of m-sequences with 3-valued cross-correlation)
- Kasami Codes (Small set construction for even degrees)
- Walsh-Hadamard Codes (Orthogonal channelization codes)
- Random Binary Codes (Statistical baseline)
"""

import numpy as np
from .correlation import bipolar, evaluate_family_metrics, compute_family_correlation_matrix


def generate_lfsr_sequence(poly_taps, degree, length=None, init_state=None):
    """
    Generate an m-sequence using a Fibonacci Linear Feedback Shift Register (LFSR).
    
    Parameters:
    -----------
    poly_taps : list of int
        Feedback tap positions, e.g. [5, 2] for x^5 + x^2 + 1.
    degree : int
        Degree of the polynomial (n).
    length : int, optional
        Length of output sequence. Defaults to 2^n - 1.
    init_state : list of int, optional
        Initial register state of length degree (non-zero). Defaults to all 1s.
        
    Returns:
    --------
    seq : np.ndarray
        Bipolar {-1, +1} sequence of specified length.
    """
    if length is None:
        length = (1 << degree) - 1

    if init_state is None:
        state = [1] * degree
    else:
        state = list(init_state)

    seq = []
    for _ in range(length):
        out = state[-1]
        feedback = 0
        for tap in poly_taps:
            feedback ^= state[tap - 1]
        state = [feedback] + state[:-1]
        seq.append(out)

    # Convert binary {0, 1} to bipolar {-1, +1}: 0 -> -1, 1 -> +1 (or 1-2*b)
    # Using standard convention: 0 -> +1, 1 -> -1 (or 0 -> -1, 1 -> +1)
    # Here we map 0 -> -1, 1 -> +1 for consistency with bipolar()
    return np.where(np.array(seq) == 1, 1, -1)


# Standard preferred pairs for Gold Code generation
PREFERRED_PAIRS = {
    5: ([5, 2], [5, 4, 3, 2]),          # L = 31, 3-valued: {-9, -1, 7}
    6: ([6, 1], [6, 5, 2, 1]),          # L = 63, 3-valued: {-17, -1, 15}
    7: ([7, 3], [7, 3, 2, 1]),          # L = 127, 3-valued: {-17, -1, 15}
    9: ([9, 4], [9, 6, 4, 3]),          # L = 511, 3-valued: {-33, -1, 31}
    10: ([10, 3], [10, 8, 3, 2]),       # L = 1023, 3-valued: {-65, -1, 63}
}


def generate_gold_family(degree=5, M=None, select_best=True):
    """
    Generate a family of Gold codes for a given degree n (code length L = 2^n - 1).
    Constructed from preferred pairs of m-sequences.
    
    Parameters:
    -----------
    degree : int
        Polynomial degree (e.g. 5 -> L=31, 6 -> L=63, 7 -> L=127).
    M : int, optional
        Number of sequences to return. If None, returns all L + 2 codes.
    select_best : bool
        If M is specified and select_best=True, selects the M codes with the lowest
        mutual cross-correlation / ISL rather than arbitrary slice.
        
    Returns:
    --------
    family : np.ndarray of shape (M, L) in {-1, +1}
    """
    if degree not in PREFERRED_PAIRS:
        raise ValueError(f"No built-in preferred pair for degree {degree}. Supported: {list(PREFERRED_PAIRS.keys())}")

    p1, p2 = PREFERRED_PAIRS[degree]
    L = (1 << degree) - 1

    u = generate_lfsr_sequence(p1, degree, length=L)
    v = generate_lfsr_sequence(p2, degree, length=L)

    # Full Gold family: [u, v] + {u * roll(v, -shift) for shift in 0..L-1}
    codes = [u, v]
    for shift in range(L):
        codes.append(u * np.roll(v, -shift))

    full_family = np.array(codes) # shape (L+2, L)

    if M is None or M >= len(full_family):
        return full_family

    if select_best:
        return select_best_subset(full_family, M)
    else:
        return full_family[:M]


def generate_kasami_family_small(degree=6, M=None):
    """
    Generate small set of Kasami codes for even degree n (code length L = 2^n - 1).
    For degree 6 (L=63), small set size is 2^(n/2) = 8 sequences with very low
    cross-correlation bounded by 2^(n/2) + 1 = 9.
    
    Parameters:
    -----------
    degree : int (must be even)
    M : int, optional
    """
    if degree % 2 != 0:
        raise ValueError(f"Degree for Kasami small set must be even, got {degree}")

    L = (1 << degree) - 1
    poly_map = {
        4: [4, 1],
        6: [6, 1],
        8: [8, 4, 3, 2]
    }
    if degree not in poly_map:
        raise ValueError(f"Degree {degree} not supported for Kasami. Supported: {list(poly_map.keys())}")

    poly = poly_map[degree]
    v = generate_lfsr_sequence(poly, degree, length=L)
    
    w = (1 << (degree // 2)) + 1
    # Decimate v by factor w
    u = np.array([v[(w * k) % L] for k in range(L)])
    
    kasami_size = 1 << (degree // 2)
    codes = [v]
    for shift in range(kasami_size - 1):
        codes.append(v * np.roll(u, -shift))
        
    family = np.array(codes)
    if M is not None and M < len(family):
        return family[:M]
    return family


def generate_walsh_family(length=32, M=None):
    """
    Generate Walsh-Hadamard orthogonal code family of length N (power of 2).
    Uses recursive Sylvester Hadamard matrix construction.
    
    Parameters:
    -----------
    length : int
        Code length, must be a power of 2 (e.g. 16, 32, 64, 128).
    M : int, optional
        Number of sequences to return (M <= length).
    """
    # Check power of 2
    if length <= 0 or (length & (length - 1)) != 0:
        raise ValueError(f"Walsh code length must be a power of 2, got {length}")

    H = np.array([[1]], dtype=int)
    while H.shape[0] < length:
        H = np.block([[H, H], [H, -H]])

    if M is not None:
        # Avoid row 0 (all 1s) if possible for better spectral properties
        if M < length:
            return H[1:M+1]
        return H[:M]
    return H


def generate_random_family(M, L, balanced=True, seed=None):
    """
    Generate random binary code family for statistical comparison.
    
    Parameters:
    -----------
    M : int (number of sequences)
    L : int (code length)
    balanced : bool (whether each code has equal +1 and -1)
    seed : int, optional
    """
    rng = np.random.default_rng(seed)
    if not balanced:
        return rng.choice([-1, 1], size=(M, L))
    
    # Balanced code generation
    family = np.empty((M, L), dtype=int)
    num_ones = (L + 1) // 2
    for i in range(M):
        code = np.array([1] * num_ones + [-1] * (L - num_ones))
        rng.shuffle(code)
        family[i] = code
    return family


def select_best_subset(pool, M, metric='max_cross_corr'):
    """
    Selects the best M codes from a larger pool (e.g. full Gold family)
    using a greedy selection heuristic that minimizes cross-correlation.
    """
    pool = bipolar(pool)
    num_pool, L = pool.shape
    if M >= num_pool:
        return pool

    # Start with code having lowest autocorrelation sidelobes
    acf_sidelobes = []
    for i in range(num_pool):
        acf = np.real(np.fft.ifft(np.abs(np.fft.fft(pool[i])) ** 2)) / L
        acf_sidelobes.append(np.max(np.abs(acf[1:])))
    
    best_start = int(np.argmin(acf_sidelobes))
    selected = [best_start]
    
    # Greedily add codes that minimize max cross-correlation with already selected
    while len(selected) < M:
        candidates = [c for c in range(num_pool) if c not in selected]
        best_candidate = None
        min_candidate_penalty = float('inf')
        
        for cand in candidates:
            # Test prospective family
            test_indices = selected + [cand]
            test_fam = pool[test_indices]
            metrics = evaluate_family_metrics(test_fam)
            penalty = metrics['max_cross_corr'] * 1.0 + metrics['rms_cross_corr'] * 0.2
            
            if penalty < min_candidate_penalty:
                min_candidate_penalty = penalty
                best_candidate = cand
                
        selected.append(best_candidate)
        
    return pool[selected]
