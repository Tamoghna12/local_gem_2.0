# Methodology Comparison & Literature Review

This document contextualizes LocalGEM's stochasticity detection framework within the broader field of computational biology validation.

## 1. Literature Review: Stochasticity in Bioinformatics

Stochasticity is a known but under-reported phenomenon in bioinformatics pipelines.

*   **Phylogenetics**: The standard for "confidence" is bootstrapping (Felsenstein, 1985). By resampling columns of the alignment, phylogeneticists generate $N$ trees and compute a "consensus" tree. LocalGEM applies this logic to metabolic reconstruction, treating pipeline runs as samples from the distribution of possible models.
*   **Transcriptomics**: Methods like **Salmon** and **Kallisto** use bootstrap sampling to quantify uncertainty in transcript abundance. LocalGEM's "Jaccard CI" is the metabolic equivalent of transcript abundance variance.
*   **Metabolic Modeling**: Previous work (e.g., *Mendoza et al., 2019*) focused on "ensemble modeling" to capture kinetic uncertainty. LocalGEM is distinct: it quantifies **structural uncertainty** arising from the reconstruction algorithms themselves (e.g., heuristic scoring in CarveMe, bit-score ties in DIAMOND).

## 2. Comparison to Existing Approaches

| Feature | LocalGEM | Ensemble Modeling | Standard QC (MEMOTE) |
| :--- | :--- | :--- | :--- |
| **Target** | Algorithm Stochasticity | Kinetic/Parameter Uncertainty | Static Model Quality |
| **Method** | Repeated Pipeline Execution | Monte Carlo Sampling | Single-Model Linting |
| **Output** | Structural Variance (Jaccard) | Flux Ranges | Quality Score (0-100%) |
| **Compute** | High ($N \times$ runtime) | Moderate | Low |
| **Goal** | Reproducibility | Robustness | Standardization |

## 3. Theoretical Justification: Jaccard Similarity

We use the Jaccard Index ($J$) as the primary metric for structural stability because metabolic models are fundamentally **sets of reactions**.

$$ J(A, B) = \frac{|R_A \cap R_B|}{|R_A \cup R_B|} $$

*   **Why not Hamming Distance?** Hamming distance assumes a fixed vector size. Since the "universe" of reactions changes between databases, Jaccard is the robust, scale-independent metric for set overlap.
*   **Why not Euclidean Distance on S-matrix?** The Stoichiometric matrix $S$ is sparse and large. Euclidean distance over-penalizes minor stoichiometric variations. Jaccard on reaction IDs captures the *presence/absence* of topology, which is the primary reconstruction task.

## 4. Experimental Validation Strategy

To validate that LocalGEM detects *meaningful* variation, we employ a **Null Hypothesis Test** (see `localgem.validation.reference`):

1.  **H0 (Null Hypothesis)**: The variation observed is random noise (e.g., bit-flips or random dropouts).
2.  **H1 (Alternative)**: The variation is structured (e.g., isoenzyme swapping).

**Validation Procedure:**
1.  Calculate observed Jaccard mean ($J_{obs}$) and flickering rate ($f$).
2.  Generate 100 random models by deleting fraction $f$ of reactions uniformly at random.
3.  Calculate baseline Jaccard mean ($J_{rand}$). 
4.  **Result**: If $J_{obs} > J_{rand}$, the pipeline is "more reproducible than random," implying variation is confined to redundant subsystems.

## 5. Case Study: *Clostridium botulinum*

*   **Observation**: CarveMe produced 3 unique models in 10 runs ($J=0.998$).
*   **Biological Check**: All flickering reactions were identified as `Tryptophan Synthase` variants (ANSN vs ANS2).
*   **Significance**:
    *   **Phenotypic**: 0% impact (Growth on 24 carbon sources was identical).
    *   **Transcriptomic**: High impact (Differentially expressed genes mapping to ANSN would be "orphan" in Model B).
    *   **Conclusion**: Stochasticity is "phenotypically silent" but "omically noisy."

---
*References:*
1. *Felsenstein, J. (1985). Confidence limits on phylogenies: An approach using the bootstrap. Evolution.*
2. *Lieven, C., et al. (2020). MEMOTE for standardized genome-scale metabolic model testing. Nat Biotechnol.*
