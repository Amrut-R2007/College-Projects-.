# Spreading Code Optimization for DS-CDMA using Genetic Algorithms

> **PBL Project 13 · 5-Week Implementation**  
> Evolve families of binary spreading sequences ($M \times L$) with minimum cross-correlation and autocorrelation sidelobes, benchmark against classical Gold/Kasami/Walsh codes and the theoretical Welch lower bound, and validate communication performance through multi-user DS-CDMA Bit Error Rate (BER) simulation.

---

## 📁 Project Directory Structure

```text
SpreadingCode_GA/
│
├── src/
│   ├── __init__.py           # Package exports
│   ├── correlation.py        # Periodic & aperiodic correlation engine (FFT vectorized, Welch bound, ISL)
│   ├── baselines.py          # Classical families: Gold, Kasami (small set), Walsh-Hadamard, Random
│   ├── ga.py                 # Genetic Algorithm optimizer (tournament, elitism, cyclic shift, memetic search)
│   └── cdma_sim.py           # Multi-user DS-CDMA transceiver (BPSK, asynchronous AWGN, matched-filter receiver)
│
├── results/                  # Generated plots (.png) and summary tables (.csv)
│   ├── metrics_comparison.csv
│   ├── ga_evolved_codes.csv
│   ├── ber_results.csv
│   ├── ga_convergence.png
│   ├── correlation_profiles.png
│   └── cdma_ber_comparison.png
│
├── notebooks/                # Interactive experiments & Jupyter notebooks
│   └── demo_experiments.ipynb
│
├── main.py                   # Automated end-to-end experiment pipeline
├── requirements.txt          # Python dependencies
└── README.md
```

---

## ⚡ Quick Start in VS Code

### 1. Open Project Folder
In VS Code, select **File → Open Folder** and navigate to:
```text
C:\Users\Amrut\OneDrive\Documents\ECE_Python\SpreadingCode_GA
```

### 2. Install Dependencies
Open the VS Code Terminal (`Ctrl + ~`) and run:
```bash
pip install -r requirements.txt
```

### 3. Run the Full Experiment Pipeline
Run the driver script with one command:
```bash
python main.py
```
This will automatically:
1. Verify the exact **3-valued cross-correlation** $\{-9, -1, 7\}$ of a length-31 Gold code family.
2. Calculate the theoretical **Welch Bound** ($\rho_{Welch} = \sqrt{\frac{M-1}{ML-1}}$).
3. Execute the **Genetic Algorithm** to evolve a custom $M=4, L=31$ spreading code family.
4. Run a Monte Carlo **Multi-User DS-CDMA simulation** over an asynchronous AWGN channel.
5. Export all publication-quality figures and CSV tables to the `results/` folder.

---

## 🛠️ CLI Options

You can customize parameters directly from the command line:

```bash
# Example: Evolve M=4 sequences of length L=31 with 150 generations
python main.py --M 4 --L 31 --generations 150 --pop_size 60

# Example: Scale to M=8 users at L=63
python main.py --M 8 --L 63 --generations 200 --pop_size 80

# Example: Increase Monte Carlo bits for high-precision BER curves
python main.py --snr 8.0 --bits 50000
```

---

## 📊 Modules & Mathematical Formulations

### 1. `src/correlation.py`
- **Periodic Cross-Correlation**:
  $$R_{xy}(k) = \sum_{m=0}^{L-1} x_m y_{(m+k) \bmod L}$$
  Evaluated across all sequence pairs simultaneously using vectorized FFT:
  $$\mathbf{R} = \text{Re}\left(\text{IFFT}\left(\mathbf{F}^* \otimes \mathbf{F}\right)\right)$$
- **Integrated Sidelobe Level (ISL)**:
  $$f(X) = \sum_{i=0}^{K-1} \sum_{j=i}^{K-1} \sum_{k=0}^{L-1} (X_i \star X_j)_k^2 \cdot \mathbf{1}\{i \neq j \text{ or } k \neq 0\}$$
- **Theoretical Welch Lower Bound**:
  $$\rho_{Welch} = \sqrt{\frac{M-1}{M \cdot L - 1}}$$

### 2. `src/baselines.py`
- **m-sequences**: Generated via Fibonacci LFSR with primitive polynomials.
- **Gold Codes**: Constructed from preferred pairs of m-sequences. For degree $n=5$ ($L=31$), reproduces the exact three values: $\{-9, -1, 7\}$.
- **Kasami Codes (Small Set)**: Generated for even $n$ (e.g. $L=63, M=8$) with cross-correlation bounded by $2^{n/2}+1 = 9$.
- **Walsh-Hadamard**: Recursive Sylvester construction ($H_{2N} = \begin{bmatrix} H_N & H_N \\ H_N & -H_N \end{bmatrix}$). Zero cross-correlation at lag 0 (synchronous), but degrades under asynchronous shifts.

### 3. `src/ga.py`
- **Chromosome**: $M \times L$ binary matrix in $\{-1, +1\}$.
- **Fitness / Cost**:
  $$\text{Cost} = w_{cross} \cdot \rho_{max}^{CC} + w_{acf} \cdot \rho_{max}^{AC} + w_{rms} \cdot \rho_{rms}^{CC} + w_{bal} \cdot \text{BalancePenalty}$$
- **Operators**:
  - Tournament Selection ($k=3$) with Elitism.
  - Row-wise sequence swap & 2D uniform crossover.
  - Bit-flip mutation + **Cyclic Shift mutation** (circular shifts explore cross-correlation space without altering internal autocorrelation).
  - **Memetic Local Search**: 1-bit flip hill-climb on elite individuals to escape shallow local minima.

### 4. `src/cdma_sim.py`
- Simulates transmitter (BPSK data modulation + code spreading), asynchronous multi-user channel (random chip timing delays $\tau_k \in [0, L-1]$ + AWGN at $E_b/N_0$), and matched-filter correlator receiver for User 0.
- Compares empirical Bit Error Rate (BER) across active users against theoretical single-user BPSK:
  $$P_b = \frac{1}{2} \text{erfc}\left(\sqrt{\frac{E_b}{N_0}}\right)$$

---

## 👥 Team Work Distribution (3 Members)

| Member | Primary Ownership | Deliverables |
|:---|:---|:---|
| **Member A** | Theory, Classical Baselines & Correlation Engine | `src/correlation.py`, `src/baselines.py`, Welch bound verification, 3-valued Gold code test |
| **Member B** | Genetic Algorithm Core & Hyperparameter Tuning | `src/ga.py`, selection/crossover/mutation operators, memetic search, convergence curves |
| **Member C** | CDMA Multi-User Simulation & Result Presentation | `src/cdma_sim.py`, `main.py`, BER plots, figures & tables in `results/`, final report |
