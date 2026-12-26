"""
ga.py
=====
Genetic Algorithm (GA) optimizer for Spreading Code Families in DS-CDMA.

Features:
- Chromosome representation: M x L binary matrix (whole family).
- Fully vectorized FFT-based correlation evaluation.
- Multi-component fitness: max cross-correlation, max ACF sidelobe,
  RMS correlation, and code balance penalty.
- Operators: Tournament Selection, Elitism, Sequence-swap / Uniform Crossover,
  Bit-flip mutation, and Domain-Specific Cyclic Shift mutation.
- Memetic search: Local hill-climbing on elite individuals.
- Convergence history tracking.
"""

import numpy as np
import time
from .correlation import (
    bipolar,
    compute_family_correlation_matrix,
    integrated_sidelobe_level,
    welch_bound,
    evaluate_family_metrics,
)


class SpreadingCodeGA:
    """
    Genetic Algorithm to evolve a family of M spreading codes of length L.
    """

    def __init__(
        self,
        M=4,
        L=31,
        pop_size=60,
        generations=150,
        crossover_rate=0.85,
        mutation_rate=None,
        shift_mutation_rate=0.20,
        elitism_count=3,
        tournament_size=3,
        weights=None,
        objective_mode="weighted",
        enable_memetic=True,
        memetic_interval=20,
        seed=None,
    ):
        """
        Parameters:
        -----------
        M : int
            Number of spreading sequences in the family.
        L : int
            Length of each spreading sequence.
        pop_size : int
            Number of candidate families in the population.
        generations : int
            Number of evolutionary iterations.
        crossover_rate : float
            Probability of mating two parent families.
        mutation_rate : float
            Probability of bit-flip per chip. Defaults to 1.5 / (M * L).
        shift_mutation_rate : float
            Probability of applying cyclic shift mutation to a sequence.
        elitism_count : int
            Number of top individuals preserved unchanged each generation.
        tournament_size : int
            Size of tournament for parent selection.
        weights : dict, optional
            Weights for objective: 'cross', 'acf', 'rms', 'balance'.
        objective_mode : str
            'weighted' (multi-metric cost) or 'isl' (integrated sidelobe level).
        enable_memetic : bool
            Whether to run local 1-bit flip hill-climb on elite individuals.
        memetic_interval : int
            Run memetic local search every N generations.
        seed : int, optional
            Random seed for reproducibility.
        """
        self.M = M
        self.L = L
        self.pop_size = pop_size
        self.generations = generations
        self.crossover_rate = crossover_rate
        self.mutation_rate = mutation_rate if mutation_rate is not None else 1.5 / (M * L)
        self.shift_mutation_rate = shift_mutation_rate
        self.elitism_count = max(1, elitism_count)
        self.tournament_size = tournament_size
        self.objective_mode = objective_mode
        self.enable_memetic = enable_memetic
        self.memetic_interval = memetic_interval
        self.rng = np.random.default_rng(seed)

        # Default weights
        self.weights = {
            "cross": 1.0,
            "acf": 0.5,
            "rms": 0.25,
            "balance": 0.35,
        }
        if weights is not None:
            self.weights.update(weights)

        # Tracking variables
        self.population = None
        self.costs = None
        self.best_individual = None
        self.best_cost = float("inf")
        self.history = {
            "generation": [],
            "best_cost": [],
            "mean_cost": [],
            "best_max_cross": [],
            "best_max_acf": [],
            "best_isl": [],
        }

    def _init_population(self, seed_family=None):
        """
        Initialize population of (pop_size, M, L) in {-1, +1}.
        Optionally seeds the population with an initial family (e.g. Gold or Walsh).
        """
        # Generate random balanced sequences
        pop = np.empty((self.pop_size, self.M, self.L), dtype=int)
        num_ones = (self.L + 1) // 2
        for p in range(self.pop_size):
            for m in range(self.M):
                seq = np.array([1] * num_ones + [-1] * (self.L - num_ones))
                self.rng.shuffle(seq)
                pop[p, m] = seq

        if seed_family is not None:
            pop[0] = bipolar(seed_family)

        self.population = pop

    def compute_cost(self, family):
        """
        Compute optimization cost for a single family of shape (M, L).
        Lower cost is better.
        """
        corr = compute_family_correlation_matrix(family, normalized=True)
        M, L = self.M, self.L

        # Cross-correlation (off-diagonal)
        mask_cross = ~np.eye(M, dtype=bool)
        cross_vals = np.abs(corr[mask_cross])
        max_cross = float(np.max(cross_vals))
        rms_cross = float(np.sqrt(np.mean(cross_vals ** 2)))

        # Autocorrelation sidelobes (diagonal, lags 1..L-1)
        acf_sidelobes = np.abs(corr[np.arange(M), np.arange(M), 1:])
        max_acf = float(np.max(acf_sidelobes))

        # Balance penalty
        chip_sums = np.sum(family, axis=1) / L
        balance_pen = float(np.mean(chip_sums ** 2))

        if self.objective_mode == "isl":
            # ISL normalized by M(M-1)*L^2
            raw_isl = integrated_sidelobe_level(family)
            cost = raw_isl / (M * (M - 1) * (L ** 2)) + 0.2 * balance_pen
        else:
            w = self.weights
            cost = (
                w["cross"] * max_cross
                + w["acf"] * max_acf
                + w["rms"] * rms_cross
                + w["balance"] * balance_pen
            )

        return cost, max_cross, max_acf

    def _tournament_selection(self):
        """
        Tournament selection: picks tournament_size random candidates and returns the winner.
        """
        candidates = self.rng.integers(0, self.pop_size, size=self.tournament_size)
        cand_costs = [self.costs[i] for i in candidates]
        winner = candidates[int(np.argmin(cand_costs))]
        return winner

    def _crossover(self, parent1, parent2):
        """
        Family crossover: Combines two M x L parents.
        Swaps entire sequence rows or blocks.
        """
        if self.rng.random() > self.crossover_rate:
            return parent1.copy(), parent2.copy()

        child1 = parent1.copy()
        child2 = parent2.copy()

        # Decide crossover type: Row-wise swap vs uniform mask
        if self.rng.random() < 0.6:
            # Row-wise sequence swap: pick random subset of rows to swap
            swap_mask = self.rng.choice([True, False], size=self.M)
            child1[swap_mask] = parent2[swap_mask]
            child2[swap_mask] = parent1[swap_mask]
        else:
            # 2D uniform crossover
            mask = self.rng.random((self.M, self.L)) < 0.5
            child1[mask] = parent2[mask]
            child2[mask] = parent1[mask]

        return child1, child2

    def _mutate(self, family):
        """
        Mutate a candidate family using:
        1. Bit-flip mutation
        2. Domain-specific cyclic shift mutation
        """
        mutated = family.copy()

        # 1. Bit flip
        flip_mask = self.rng.random((self.M, self.L)) < self.mutation_rate
        mutated[flip_mask] *= -1

        # 2. Cyclic shift mutation (rotates a sequence circularly)
        if self.rng.random() < self.shift_mutation_rate:
            seq_idx = self.rng.integers(0, self.M)
            shift_amount = self.rng.integers(1, self.L)
            mutated[seq_idx] = np.roll(mutated[seq_idx], shift_amount)

        return mutated

    def _memetic_local_search(self, individual, max_evals=30):
        """
        Local search hill-climb: flips single chips to escape shallow local minima.
        Focuses on the sequence that participates in the worst cross-correlation.
        """
        best_cand = individual.copy()
        best_cand_cost, _, _ = self.compute_cost(best_cand)

        corr = compute_family_correlation_matrix(best_cand, normalized=True)
        mask_cross = ~np.eye(self.M, dtype=bool)
        # Find which sequence has highest peak cross-correlation
        seq_peak_cross = []
        for i in range(self.M):
            other_indices = [j for j in range(self.M) if j != i]
            seq_peak_cross.append(np.max(np.abs(corr[i, other_indices])))
        
        target_seq = int(np.argmax(seq_peak_cross))

        # Test bit flips on this sequence
        cand_indices = self.rng.choice(self.L, size=min(max_evals, self.L), replace=False)
        for chip_idx in cand_indices:
            trial = best_cand.copy()
            trial[target_seq, chip_idx] *= -1
            trial_cost, _, _ = self.compute_cost(trial)
            if trial_cost < best_cand_cost:
                best_cand = trial
                best_cand_cost = trial_cost

        return best_cand

    def run(self, seed_family=None, verbose=True):
        """
        Execute the Genetic Algorithm optimization.
        
        Returns:
        --------
        best_family : np.ndarray of shape (M, L) in {-1, +1}
        history : dict containing convergence tracking
        """
        start_time = time.time()
        self._init_population(seed_family=seed_family)

        # Evaluate initial population
        self.costs = []
        max_cross_list = []
        max_acf_list = []
        for ind in self.population:
            cost, mc, ma = self.compute_cost(ind)
            self.costs.append(cost)
            max_cross_list.append(mc)
            max_acf_list.append(ma)

        best_idx = int(np.argmin(self.costs))
        self.best_cost = self.costs[best_idx]
        self.best_individual = self.population[best_idx].copy()

        if verbose:
            w_b = welch_bound(self.M, self.L)
            print("=" * 65)
            print(f"Starting Spreading Code GA (M={self.M}, L={self.L})")
            print(f"Population: {self.pop_size} | Generations: {self.generations} | Welch Bound: {w_b:.4f}")
            print("=" * 65)
            print(f"Gen 0 | Best Cost: {self.best_cost:.4f} | Max Cross: {max_cross_list[best_idx]:.4f} | Max ACF: {max_acf_list[best_idx]:.4f}")

        # Evolutionary Loop
        for gen in range(1, self.generations + 1):
            # Sort population by cost (ascending)
            sorted_indices = np.argsort(self.costs)
            elites = [self.population[i].copy() for i in sorted_indices[: self.elitism_count]]

            # Optional memetic upgrade on elite individual
            if self.enable_memetic and (gen % self.memetic_interval == 0 or gen == self.generations):
                elites[0] = self._memetic_local_search(elites[0])

            # Produce next generation
            next_population = list(elites)
            while len(next_population) < self.pop_size:
                p1_idx = self._tournament_selection()
                p2_idx = self._tournament_selection()
                p1 = self.population[p1_idx]
                p2 = self.population[p2_idx]

                c1, c2 = self._crossover(p1, p2)
                c1 = self._mutate(c1)
                c2 = self._mutate(c2)

                next_population.append(c1)
                if len(next_population) < self.pop_size:
                    next_population.append(c2)

            self.population = np.array(next_population)

            # Evaluate new population
            self.costs = []
            max_cross_list = []
            max_acf_list = []
            for ind in self.population:
                cost, mc, ma = self.compute_cost(ind)
                self.costs.append(cost)
                max_cross_list.append(mc)
                max_acf_list.append(ma)

            best_idx = int(np.argmin(self.costs))
            curr_best_cost = self.costs[best_idx]

            if curr_best_cost < self.best_cost:
                self.best_cost = curr_best_cost
                self.best_individual = self.population[best_idx].copy()

            # Record history
            mean_cost = float(np.mean(self.costs))
            best_isl = integrated_sidelobe_level(self.best_individual)
            self.history["generation"].append(gen)
            self.history["best_cost"].append(self.best_cost)
            self.history["mean_cost"].append(mean_cost)
            self.history["best_max_cross"].append(max_cross_list[best_idx])
            self.history["best_max_acf"].append(max_acf_list[best_idx])
            self.history["best_isl"].append(best_isl)

            if verbose and (gen % max(1, self.generations // 10) == 0 or gen == self.generations):
                print(
                    f"Gen {gen:3d}/{self.generations} | Best Cost: {self.best_cost:.4f} | "
                    f"Mean: {mean_cost:.4f} | Max Cross: {max_cross_list[best_idx]:.4f} | "
                    f"Max ACF: {max_acf_list[best_idx]:.4f}"
                )

        elapsed = time.time() - start_time
        if verbose:
            print(f"Optimization completed in {elapsed:.2f} seconds.")
            final_metrics = evaluate_family_metrics(self.best_individual)
            print(f"Final Max Cross: {final_metrics['max_cross_corr']:.4f} (Welch: {final_metrics['welch_bound']:.4f})")
            print(f"Final Max ACF Sidelobe: {final_metrics['max_acf_sidelobe']:.4f} | ISL: {final_metrics['isl']:.0f}")

        return self.best_individual, self.history
