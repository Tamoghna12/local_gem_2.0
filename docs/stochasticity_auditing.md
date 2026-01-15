# Stochasticity Auditing Guide

LocalGEM v2.0 includes a production-ready stochasticity detection framework that quantifies reproducibility of metabolic model reconstruction pipelines.

## Why Stochasticity Auditing Matters

Many GEM reconstruction pipelines contain hidden sources of non-determinism:
- Multi-threaded alignment (DIAMOND) with non-deterministic scheduling
- Database update differences
- Floating-point rounding variations
- Algorithm tie-breaking (e.g., choosing between isoenzyme alternatives)

Without auditing, users may unknowingly generate different models from the same input, leading to:
- **Irreproducible results** that cannot be verified
- **Hidden biological variance** in pathway predictions
- **Loss of scientific credibility** in published models

## Quick Start

### Basic Audit

Run 10 reconstructions and analyze reproducibility:

```bash
localgem audit \
    --proteins proteome.faa \
    --pipeline carveme \
    --runs 10 \
    --output audit_results/
```

This will:
1. Run CarveMe 10 times on the same input
2. Compute content-based hashes for each model
3. Calculate Jaccard similarity between all model pairs
4. Test growth predictions on multiple carbon sources
5. Generate audit reports (CSV, JSON, Markdown)

### Audit with Reproducible Mode

Use single-threaded DIAMOND for deterministic alignment:

```bash
localgem audit \
    --proteins proteome.faa \
    --pipeline carveme \
    --reproducible \
    --runs 10 \
    --output audit_results/
```

**Trade-offs**:
- **Reproducible mode**: Bit-identical or near-identical (Jaccard ≥ 0.999)
- **Fast mode**: May show stochasticity for less-annotated genomes (Jaccard 0.998-0.999)
- **Runtime**: Reproducible mode is ~2-4x slower (single-threaded)

## Understanding Audit Reports

### Report Files

Each audit generates:

| File | Format | Description |
|------|---------|-------------|
| `audit_report.md` | Markdown | Publication-ready prose with tables |
| `audit_results.json` | JSON | Complete structured data |
| `audit_summary.csv` | CSV | Per-run statistics |

### Key Metrics

#### 1. Jaccard Similarity

Measures overlap between reaction sets: `|A ∩ B| / |A ∪ B|`

| Score | Interpretation |
|-------|----------------|
| 1.000 | Perfect reproducibility (identical reaction sets) |
| ≥ 0.999 | Excellent (minimal variance, likely isoenzymes) |
| ≥ 0.995 | Good (minor variance) |
| ≥ 0.990 | Moderate (notable variance) |
| < 0.990 | Poor (significant variance) |

#### 2. Unique Hashes

Number of distinct models produced:
- **1**: Bit-identical across all runs
- **>1**: Structural variance detected

#### 3. Core vs. Flickering Reactions

- **Core reactions**: Present in ALL runs (stable backbone)
- **Flickering reactions**: Present in SOME runs (non-deterministic selection)

High flickering percentage indicates stochasticity:
- **< 0.1%**: Typically acceptable (1-2 reactions out of 2000+)
- **0.1-1%**: Minor stochasticity, investigate further
- **> 1%**: Significant stochasticity, problematic

#### 4. Phenotype Impact

Whether growth predictions vary across runs:

- **No phenotype impact**: Structural variance is biologically inconsequential
  - Example: Isoenzyme alternatives (ANSN vs ANS2)
- **Phenotype impact detected**: Structural variance affects biological conclusions
  - Example: Different growth on specific carbon sources

## Real-World Findings

Our audit framework detected genuine stochasticity in CarveMe:

### *Clostridium botulinum* + CarveMe

```
Fast mode (4 threads):
  Jaccard: 0.9986-0.9989
  Unique hashes: Multiple
  Flickering reactions: 1-2 out of ~2900 (0.07-0.14%)
  Growth agreement: 100% (identical on all tested carbon sources)

Reproducible mode (1 thread):
  Jaccard: 0.9993-0.9995
  Unique hashes: Multiple (still not fully deterministic)
  Growth agreement: 100%
```

**Root cause**: DIAMOND alignment scoring ties for isoenzyme alternatives in tryptophan biosynthesis (ANSN vs ANS2)

**Key insight**: Despite structural variance, all variants predict identical growth phenotypes. This demonstrates the framework's ability to detect biologically inconsequential stochasticity.

### Well-Annotated Genomes + CarveMe

For reference proteomes (E. coli K-12, P. aeruginosa, etc.):

```
Fast mode (4 threads):
  Jaccard: 1.000
  Unique hashes: 1 (bit-identical)
  Growth agreement: 100%

Reproducible mode (1 thread):
  Jaccard: 1.000
  Unique hashes: 1
```

**Interpretation**: Well-annotated reference proteomes show perfect determinism even in fast mode.

### gapseq

All tested organisms show perfect determinism:

```
Jaccard: 1.000
Unique hashes: 1
Growth agreement: 100%
```

**Trade-off**: gapseq requires 30-60x longer runtime than CarveMe.

## Interpreting Results

### Case 1: Perfect Reproducibility (Jaccard = 1.0)

```markdown
**DETERMINISTIC**: All runs produced identical models (same content hash).
```

**Action**: No concerns. Pipeline is fully reproducible for this input.

### Case 2: High Reproducibility (Jaccard ≥ 0.999)

```markdown
**NON-DETERMINISTIC**: 3 unique models produced from 10 runs.
Jaccard: 0.9992
Flickering reactions: 2 out of 2900 (0.07%)

### Structural Variance is Biologically Neutral

While the model structure varies (flickering reactions), these differences
**did not** affect growth predictions on the tested media panel.
The variation is likely in redundant pathways or isoenzymes.
```

**Action**: Accept for most applications. Use reproducible mode if bit-identical reproducibility is critical.

### Case 3: Moderate Reproducibility (Jaccard 0.990-0.999)

```markdown
**NON-DETERMINISTIC**: 5 unique models produced from 10 runs.
Jaccard: 0.9950
Flickering reactions: 15 out of 2900 (0.52%)

### CRITICAL: Phenotypic Instability Detected

Growth predictions vary across runs for the following media:
| Media | Variation |
|-------|-----------|
| Glucose | Flickers (Growth/No-Growth) |
| Acetate | Flickers (Growth/No-Growth) |
```

**Action**: Investigate further. Try reproducible mode. Consider alternative pipeline.

### Case 4: Poor Reproducibility (Jaccard < 0.990)

```markdown
**NON-DETERMINISTIC**: 8 unique models produced from 10 runs.
Jaccard: 0.9850
Flickering reactions: 40+ out of 2900 (>1%)
```

**Action**: Do not use results. Pipeline is unreliable for this input. Investigate:
- Input FASTA quality (contamination, assembly errors)
- Database version consistency
- Pipeline configuration

## Advanced Usage

### Audit Existing Models

If you already have multiple model outputs:

```bash
localgem audit-analyze \
    --runs-dir existing_runs/ \
    --output analysis_report/
```

Expected directory structure:
```
existing_runs/
├── run_001/
│   └── model.xml
├── run_002/
│   └── model.xml
└── ...
```

### Custom Media Panel

Test growth on specific carbon sources:

```python
from localgem.audit import AuditRunner

custom_media = {
    "Glucose": {"EX_glc__D_e": -10.0},
    "Xylose": {"EX_xyl__D_e": -10.0},
    "Arabinose": {"EX_arab__L_e": -10.0},
}

runner = AuditRunner(
    pipeline="carveme",
    num_runs=10,
    media_panel=custom_media
)

result = runner.run(
    input_file="proteome.faa",
    output_dir="audit_results/"
)
```

### Concurrent Execution

Speed up audits by running multiple reconstructions in parallel:

```bash
localgem audit \
    --proteins proteome.faa \
    --pipeline carveme \
    --runs 20 \
    --max-concurrent 4 \
    --output audit_results/
```

**Note**: Higher concurrency increases memory usage.

## Best Practices

1. **Always run audits for publication-grade models**
   - Minimum 5 runs for quick checks
   - 10-20 runs for comprehensive analysis

2. **Report both structural and functional metrics**
   - Structural: Jaccard similarity, unique hashes
   - Functional: Growth prediction agreement

3. **Check phenotype impact**
   - Structural variance is acceptable if functional equivalence is 100%
   - Investigate further if growth predictions flicker

4. **Use reproducible mode for critical applications**
   - Single-threaded DIAMOND reduces stochasticity
   - Accept longer runtime for bit-identical reproducibility

5. **Document audit results in publications**
   - Include Jaccard similarity
   - List flickering reactions
   - Report growth agreement
   - Describe reproducibility controls (threads, database versions)

## Publication Example

```markdown
**Reproducibility Assessment**

We assessed the reproducibility of CarveMe using LocalGEM's stochasticity audit framework.
For *E. coli K-12*, we ran CarveMe 10 times on the same UniProt proteome (UP000000625).

All 10 runs produced bit-identical models (Jaccard = 1.000, unique hashes = 1),
indicating perfect reproducibility for well-annotated reference proteomes.

For *C. botulinum*, CarveMe showed minor stochasticity (Jaccard = 0.9986, 3 unique hashes).
However, all models predicted identical growth phenotypes on all tested carbon sources (glucose,
acetate, glycerol, succinate, lactate), indicating structural variance was limited to isoenzyme
alternatives. The flickering reactions (ANSN vs ANS2) catalyze the same step in tryptophan
biosynthesis.

When using single-threaded DIAMOND alignment (--reproducible), Jaccard improved to 0.9993
for *C. botulinum*, though bit-identical reproducibility was not achieved due to alignment
scoring ties.
```

## References

- Machado D, et al. (2018). Fast automated reconstruction of genome-scale metabolic models. *Nucleic Acids Res.*
- Zimmermann J, et al. (2021). gapseq: informed prediction of bacterial metabolic pathways. *Genome Biol.*
- Lieven C, et al. (2020). MEMOTE for standardized genome-scale metabolic model testing. *Nat Biotechnol.*
