"""
Spreading Code Optimization using Genetic Algorithm (DS-CDMA)
"""

from .correlation import (
    bipolar,
    periodic_cross_correlation,
    periodic_auto_correlation,
    aperiodic_cross_correlation,
    aperiodic_auto_correlation,
    max_acf_sidelobe,
    compute_family_correlation_matrix,
    integrated_sidelobe_level,
    welch_bound,
    evaluate_family_metrics,
)

from .baselines import (
    generate_lfsr_sequence,
    generate_gold_family,
    generate_kasami_family_small,
    generate_walsh_family,
    generate_random_family,
    select_best_subset,
)

from .ga import SpreadingCodeGA

from .cdma_sim import (
    theoretical_bpsk_ber,
    simulate_cdma_ber,
    sweep_ber_vs_users,
    sweep_ber_vs_snr,
)

__all__ = [
    "bipolar",
    "periodic_cross_correlation",
    "periodic_auto_correlation",
    "aperiodic_cross_correlation",
    "aperiodic_auto_correlation",
    "max_acf_sidelobe",
    "compute_family_correlation_matrix",
    "integrated_sidelobe_level",
    "welch_bound",
    "evaluate_family_metrics",
    "generate_lfsr_sequence",
    "generate_gold_family",
    "generate_kasami_family_small",
    "generate_walsh_family",
    "generate_random_family",
    "select_best_subset",
    "SpreadingCodeGA",
    "theoretical_bpsk_ber",
    "simulate_cdma_ber",
    "sweep_ber_vs_users",
    "sweep_ber_vs_snr",
]
