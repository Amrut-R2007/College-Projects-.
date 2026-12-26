"""
main.py
=======
Main driver and experimentation script for:
Genetic Algorithm Optimization of Spreading-Code Families for Low Cross-Correlation in DS-CDMA Systems.

Workflow:
1. Generate Classical Baselines (Gold Codes, Walsh-Hadamard, Random).
2. Verify 3-Valued Cross-Correlation & Compare against Welch Lower Bound.
3. Run Genetic Algorithm (GA) to evolve an optimized spreading code family.
4. Benchmark GA-evolved codes against Gold codes.
5. Execute Multi-User DS-CDMA Bit Error Rate (BER) simulation over AWGN channel.
6. Export publication-quality figures and summary CSV tables to results/.
"""

import os
import sys
import argparse
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

# Ensure src/ is importable
current_dir = os.path.dirname(os.path.abspath(__file__))
if current_dir not in sys.path:
    sys.path.insert(0, current_dir)

from src.correlation import (
    evaluate_family_metrics,
    welch_bound,
    compute_family_correlation_matrix,
    periodic_cross_correlation,
    periodic_auto_correlation,
)
from src.baselines import (
    generate_gold_family,
    generate_walsh_family,
    generate_random_family,
)
from src.ga import SpreadingCodeGA
from src.cdma_sim import (
    simulate_cdma_ber,
    sweep_ber_vs_users,
    theoretical_bpsk_ber,
)


def ensure_results_dir():
    """Ensure results folder exists (handling case differences)."""
    for folder_name in ["results", "Results"]:
        path = os.path.join(current_dir, folder_name)
        if os.path.exists(path):
            return path
    default_path = os.path.join(current_dir, "results")
    os.makedirs(default_path, exist_ok=True)
    return default_path


def plot_ga_convergence(history, save_path):
    """Plot GA optimization convergence curves."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5))

    gens = history["generation"]

    # Subplot 1: Optimization Cost
    ax1.plot(gens, history["best_cost"], "b-", linewidth=2, label="Best Family Cost")
    ax1.plot(gens, history["mean_cost"], "r--", alpha=0.7, label="Population Mean Cost")
    ax1.set_title("GA Fitness Convergence", fontsize=13, fontweight="bold")
    ax1.set_xlabel("Generation", fontsize=11)
    ax1.set_ylabel("Weighted Cost (Lower is Better)", fontsize=11)
    ax1.grid(True, linestyle=":", alpha=0.6)
    ax1.legend(loc="upper right")

    # Subplot 2: Max Cross-Correlation and Max ACF Sidelobe
    ax2.plot(gens, history["best_max_cross"], "g-", linewidth=2, label=r"Max Cross-Corr ($\rho_{max}^{CC}$)")
    ax2.plot(gens, history["best_max_acf"], "m-.", linewidth=1.8, label=r"Max ACF Sidelobe ($\rho_{max}^{AC}$)")
    ax2.set_title("Correlation Metric Evolution", fontsize=13, fontweight="bold")
    ax2.set_xlabel("Generation", fontsize=11)
    ax2.set_ylabel("Normalized Correlation Magnitude", fontsize=11)
    ax2.grid(True, linestyle=":", alpha=0.6)
    ax2.legend(loc="upper right")

    plt.tight_layout()
    plt.savefig(save_path, dpi=300)
    plt.close()
    print(f"Convergence plot saved to: {save_path}")


def plot_correlation_profiles(ga_family, gold_family, save_path):
    """Plot cross-correlation and autocorrelation profiles for GA vs Gold."""
    L = ga_family.shape[1]
    lags = np.arange(L)

    # Autocorrelation of first sequence
    acf_ga = periodic_auto_correlation(ga_family[0], normalized=True)
    acf_gold = periodic_auto_correlation(gold_family[0], normalized=True)

    # Cross-correlation between sequences 0 and 1
    cc_ga = periodic_cross_correlation(ga_family[0], ga_family[1], normalized=True)
    cc_gold = periodic_cross_correlation(gold_family[0], gold_family[1], normalized=True)

    fig, axes = plt.subplots(2, 2, figsize=(14, 8))

    # Row 1: Autocorrelation
    axes[0, 0].stem(lags, acf_gold, basefmt=" ")
    axes[0, 0].set_title(f"Gold Code Autocorrelation (Seq 0, L={L})", fontweight="bold")
    axes[0, 0].set_xlabel("Lag")
    axes[0, 0].set_ylabel("Normalized ACF")
    axes[0, 0].grid(True, linestyle=":", alpha=0.6)

    axes[0, 1].stem(lags, acf_ga, linefmt="C2-", markerfmt="C2o", basefmt=" ")
    axes[0, 1].set_title(f"GA Evolved Autocorrelation (Seq 0, L={L})", fontweight="bold")
    axes[0, 1].set_xlabel("Lag")
    axes[0, 1].set_ylabel("Normalized ACF")
    axes[0, 1].grid(True, linestyle=":", alpha=0.6)

    # Row 2: Cross-Correlation
    axes[1, 0].stem(lags, cc_gold, basefmt=" ")
    axes[1, 0].set_title(f"Gold Cross-Correlation (Seq 0 vs 1, L={L})", fontweight="bold")
    axes[1, 0].set_xlabel("Lag")
    axes[1, 0].set_ylabel("Normalized Cross-Corr")
    axes[1, 0].grid(True, linestyle=":", alpha=0.6)

    axes[1, 1].stem(lags, cc_ga, linefmt="C2-", markerfmt="C2o", basefmt=" ")
    axes[1, 1].set_title(f"GA Evolved Cross-Correlation (Seq 0 vs 1, L={L})", fontweight="bold")
    axes[1, 1].set_xlabel("Lag")
    axes[1, 1].set_ylabel("Normalized Cross-Corr")
    axes[1, 1].grid(True, linestyle=":", alpha=0.6)

    plt.tight_layout()
    plt.savefig(save_path, dpi=300)
    plt.close()
    print(f"Correlation profiles plot saved to: {save_path}")


def plot_cdma_ber(df_ber, snr_db, save_path):
    """Plot BER vs Number of Users comparing GA codes against Gold and Random."""
    plt.figure(figsize=(9, 6))

    families = df_ber["Family"].unique()
    markers = ["o-", "s--", "^-.", "d:"]

    for i, fam in enumerate(families):
        sub_df = df_ber[df_ber["Family"] == fam].sort_values("Users")
        plt.semilogy(
            sub_df["Users"],
            sub_df["BER"],
            markers[i % len(markers)],
            linewidth=2,
            markersize=7,
            label=fam,
        )

    # Theoretical single-user BPSK benchmark
    bpsk_single = theoretical_bpsk_ber(snr_db)
    plt.axhline(
        bpsk_single,
        color="black",
        linestyle=":",
        label=f"Ideal Single-User BPSK (no MAI, {snr_db} dB)",
    )

    plt.title(f"Multi-User DS-CDMA BER vs Simultaneous Users (Eb/N0 = {snr_db} dB)", fontsize=13, fontweight="bold")
    plt.xlabel("Number of Active Users (K)", fontsize=11)
    plt.ylabel("Bit Error Rate (BER, log scale)", fontsize=11)
    plt.grid(True, which="both", linestyle=":", alpha=0.6)
    plt.legend(loc="best", fontsize=10)
    plt.tight_layout()
    plt.savefig(save_path, dpi=300)
    plt.close()
    print(f"CDMA BER plot saved to: {save_path}")


def main():
    parser = argparse.ArgumentParser(description="Spreading Code GA Optimizer & CDMA Simulator")
    parser.add_argument("--M", type=int, default=4, help="Family size / Number of users (default: 4)")
    parser.add_argument("--L", type=int, default=31, help="Code length (default: 31, degree 5)")
    parser.add_argument("--generations", type=int, default=120, help="GA generations (default: 120)")
    parser.add_argument("--pop_size", type=int, default=60, help="GA population size (default: 60)")
    parser.add_argument("--snr", type=float, default=7.0, help="Operating Eb/N0 in dB for CDMA sim (default: 7.0)")
    parser.add_argument("--bits", type=int, default=25000, help="Monte Carlo bits for CDMA sim (default: 25000)")
    parser.add_argument("--seed", type=int, default=42, help="Random seed for reproducibility")
    args = parser.parse_args()

    results_dir = ensure_results_dir()
    M, L = args.M, args.L
    w_bound = welch_bound(M, L)

    print("\n" + "=" * 70)
    print("      SPREADING CODE OPTIMIZATION FOR DS-CDMA USING GENETIC ALGORITHM")
    print(f"      Configuration: Family Size M = {M} | Code Length L = {L}")
    print(f"      Theoretical Welch Lower Bound rho_Welch = {w_bound:.4f} (I_Welch = {w_bound * L:.2f})")
    print("=" * 70)

    # -------------------------------------------------------------
    # Step 1: Classical Baselines Generation
    # -------------------------------------------------------------
    print("\n[Step 1/5] Generating Classical Baseline Code Families...")

    # Gold Codes (for L=31, degree 5)
    degree_map = {31: 5, 63: 6, 127: 7}
    if L in degree_map:
        deg = degree_map[L]
        gold_family = generate_gold_family(degree=deg, M=M, select_best=True)
    else:
        # Fallback if non-standard length
        print(f"Notice: L={L} is non-standard for Gold codes; using random balanced subset as proxy.")
        gold_family = generate_random_family(M, L, balanced=True, seed=args.seed)

    # Random Binary Codes
    random_family = generate_random_family(M, L, balanced=True, seed=args.seed + 1)

    # -------------------------------------------------------------
    # Step 2: Compute Baseline Metrics
    # -------------------------------------------------------------
    print("\n[Step 2/5] Evaluating Baseline Metrics vs Welch Bound...")
    gold_metrics = evaluate_family_metrics(gold_family)
    rand_metrics = evaluate_family_metrics(random_family)

    table_records = [
        {
            "Code Family": f"Gold Family (degree {degree_map.get(L, '-')})",
            "Max Cross-Corr": f"{gold_metrics['max_cross_corr']:.4f}",
            "Max ACF Sidelobe": f"{gold_metrics['max_acf_sidelobe']:.4f}",
            "RMS Cross-Corr": f"{gold_metrics['rms_cross_corr']:.4f}",
            "ISL": f"{gold_metrics['isl']:.0f}",
            "Welch Bound": f"{gold_metrics['welch_bound']:.4f}",
            "Gap to Welch (%)": f"{gold_metrics['gap_percent']:.1f}%",
        },
        {
            "Code Family": "Random Binary (Balanced)",
            "Max Cross-Corr": f"{rand_metrics['max_cross_corr']:.4f}",
            "Max ACF Sidelobe": f"{rand_metrics['max_acf_sidelobe']:.4f}",
            "RMS Cross-Corr": f"{rand_metrics['rms_cross_corr']:.4f}",
            "ISL": f"{rand_metrics['isl']:.0f}",
            "Welch Bound": f"{rand_metrics['welch_bound']:.4f}",
            "Gap to Welch (%)": f"{rand_metrics['gap_percent']:.1f}%",
        },
    ]

    df_init = pd.DataFrame(table_records)
    print(df_init.to_string(index=False))

    # -------------------------------------------------------------
    # Step 3: Run Genetic Algorithm Optimizer
    # -------------------------------------------------------------
    print("\n[Step 3/5] Launching Genetic Algorithm Optimizer...")
    ga = SpreadingCodeGA(
        M=M,
        L=L,
        pop_size=args.pop_size,
        generations=args.generations,
        crossover_rate=0.85,
        shift_mutation_rate=0.20,
        elitism_count=3,
        tournament_size=3,
        enable_memetic=True,
        memetic_interval=15,
        seed=args.seed,
    )

    best_ga_family, history = ga.run(verbose=True)
    ga_metrics = evaluate_family_metrics(best_ga_family)

    table_records.append({
        "Code Family": "GA Evolved (Our Proposal)",
        "Max Cross-Corr": f"{ga_metrics['max_cross_corr']:.4f}",
        "Max ACF Sidelobe": f"{ga_metrics['max_acf_sidelobe']:.4f}",
        "RMS Cross-Corr": f"{ga_metrics['rms_cross_corr']:.4f}",
        "ISL": f"{ga_metrics['isl']:.0f}",
        "Welch Bound": f"{ga_metrics['welch_bound']:.4f}",
        "Gap to Welch (%)": f"{ga_metrics['gap_percent']:.1f}%",
    })

    df_final = pd.DataFrame(table_records)
    print("\n" + "=" * 70)
    print("FINAL SUMMARY COMPARISON TABLE")
    print("=" * 70)
    print(df_final.to_string(index=False))

    # Save summary table
    summary_csv_path = os.path.join(results_dir, "metrics_comparison.csv")
    df_final.to_csv(summary_csv_path, index=False)
    print(f"\nSaved metrics summary table to: {summary_csv_path}")

    # Save best codes
    codes_csv_path = os.path.join(results_dir, "ga_evolved_codes.csv")
    np.savetxt(codes_csv_path, best_ga_family, fmt="%d", delimiter=",")
    print(f"Saved evolved spreading sequences to: {codes_csv_path}")

    # -------------------------------------------------------------
    # Step 4: Multi-User DS-CDMA BER Simulation
    # -------------------------------------------------------------
    print("\n[Step 4/5] Running Multi-User DS-CDMA BER Simulation (Asynchronous AWGN)...")
    families_dict = {
        "GA Evolved": best_ga_family,
        "Gold Codes": gold_family,
        "Random Binary": random_family,
    }

    user_counts = list(range(1, M + 1))
    df_ber = sweep_ber_vs_users(
        families_dict=families_dict,
        user_counts=user_counts,
        snr_db=args.snr,
        num_bits=args.bits,
        async_channel=True,
        seed=args.seed,
    )

    print("\nBER vs Simultaneous Users Results:")
    ber_pivot = df_ber.pivot(index="Users", columns="Family", values="BER")
    print(ber_pivot.to_string())

    ber_csv_path = os.path.join(results_dir, "ber_results.csv")
    df_ber.to_csv(ber_csv_path, index=False)
    print(f"Saved BER results to: {ber_csv_path}")

    # -------------------------------------------------------------
    # Step 5: Generate and Save Figures
    # -------------------------------------------------------------
    print("\n[Step 5/5] Generating publication-quality figures in results/...")
    conv_plot_path = os.path.join(results_dir, "ga_convergence.png")
    plot_ga_convergence(history, conv_plot_path)

    corr_plot_path = os.path.join(results_dir, "correlation_profiles.png")
    plot_correlation_profiles(best_ga_family, gold_family, corr_plot_path)

    ber_plot_path = os.path.join(results_dir, "cdma_ber_comparison.png")
    plot_cdma_ber(df_ber, snr_db=args.snr, save_path=ber_plot_path)

    print("\n" + "=" * 70)
    print("ALL EXPERIMENTS & ARTIFACTS COMPLETED SUCCESSFULLY!")
    print(f"Check results folder: {results_dir}")
    print("=" * 70)


if __name__ == "__main__":
    main()
