# Benchmarking Guide

LocalGEM provides a unified benchmark suite for systematic evaluation of metabolic model reconstruction pipelines, with publication-ready outputs for papers and supplementary materials.

## Why Benchmarking Matters

Systematic benchmarking is essential for:
- **Validating pipeline reliability** across diverse organisms
- **Quantifying reproducibility** of reconstruction outputs
- **Comparing pipeline performance** (quality, speed, determinism)
- **Providing evidence** for method selection in publications

LocalGEM's benchmark suite generates:
- **Unified CSV tables** (directly importable into papers)
- **Complete JSON data** (for supplementary materials)
- **Individual audit reports** (for detailed inspection)
- **MEMOTE quality scores** (standardized metrics)

## Quick Start

### Basic Reproducibility Benchmark

```bash
localgem benchmark repro \
    --output ./benchmark_results \
    --num-runs 5 \
    --threads 4 \
    --pipelines carveme gapseq
```

This will:
1. Run CarveMe and gapseq on all genomes in `proteomes/`
2. Run each pipeline 5 times per genome
3. Compute Jaccard similarity, hash distribution, growth agreement
4. Generate unified CSV with all metrics
5. Save individual audit reports for each configuration

### Benchmark with MEMOTE

```bash
localgem benchmark repro \
    --output ./benchmark_results \
    --num-runs 5 \
    --pipelines carveme gapseq \
    --memote
```

**Note**: MEMOTE scoring adds ~5-10 minutes per model.

### Skip MEMOTE (Faster)

```bash
localgem benchmark repro \
    --output ./benchmark_results \
    --num-runs 10 \
    --pipelines carveme \
    --no-memote
```

## Benchmark Suite Outputs

### 1. Unified CSV Table

Location: `benchmark_results/unified_reproducibility.csv`

Directly suitable for paper tables:

```csv
genome,pipeline,mode,n_runs,jaccard_mean,jaccard_std,jaccard_min,jaccard_max,objective_cv,num_rxns_mean,num_rxns_std,exact_hash_all_equal,growth_agreement_mean,growth_agreement_min,exchange_sign_agreement_mean,num_diff_reactions,diff_reactions
ecoli_k12,carveme,fast,5,1.0,,1.0,,,,,True,1.0,1.0,1.0,,
pseudomonas_aeruginosa,carveme,fast,5,1.0,,1.0,,,,,True,1.0,1.0,1.0,,
clostridium_botulinum,carveme,fast,3,0.9989,0.0004,0.9986,,0.0,,,False,1.0,1.0,0.9259,,
ecoli_k12,gapseq,default,3,1.0,0.0,1.0,1.0,0.0,3111,0.0,True,1.0,1.0,,0,
```

**Columns**:
- `genome`: Organism identifier
- `pipeline`: Reconstruction tool (carveme, gapseq)
- `mode`: fast, reproducible, or default
- `n_runs`: Number of repeated runs
- `jaccard_mean/std/min/max`: Jaccard similarity statistics
- `objective_cv`: Coefficient of variation of biomass flux
- `num_rxns_mean/std`: Reaction count statistics
- `exact_hash_all_equal`: Whether all content hashes match
- `growth_agreement_mean/min`: Growth prediction agreement
- `exchange_sign_agreement_mean`: Exchange flux sign agreement
- `num_diff_reactions`: Number of reactions that vary
- `diff_reactions`: Semicolon-separated list of varying reactions

### 2. Individual Audit Reports

For each (genome, pipeline, mode) combination:
- `benchmark_results/reproducibility/{genome}/{pipeline}_{mode}/`
  - `audit_report.md`: Publication-ready markdown
  - `audit_results.json`: Complete structured data
  - `audit_summary.csv`: Per-run statistics

### 3. MEMOTE Reports (if enabled)

For each model:
- `benchmark_results/reproducibility/{genome}/{pipeline}_{mode}/memote/`
  - `memote.html`: Interactive HTML report
  - `memote.json`: Structured MEMOTE scores
  - `memote.pdf`: PDF report

### 4. Summary Table

Location: `benchmark_results/summary_table.csv`

Compact table for main paper table:

```csv
genome,pipeline,mode,runs,jaccard_mean,rxn_mean,bit_identical,growth_agreement,memote_score
ecoli_k12,carveme,fast,5,1.0,4270,True,1.0,67.38
pseudomonas_aeruginosa,carveme,fast,5,1.0,3882,True,1.0,67.42
clostridium_botulinum,carveme,fast,3,0.9989,2924,False,1.0,68.0
ecoli_k12,gapseq,default,3,1.0,3111,True,1.0,84.3
pseudomonas_aeruginosa,gapseq,default,3,1.0,2908,True,1.0,84.4
```

## Benchmark Design

### Genome Selection

For publication-grade benchmarks, include:

| Category | Organisms | Rationale |
|----------|-----------|-----------|
| **Reference proteomes** | E. coli K-12, P. aeruginosa, B. subtilis | Well-annotated, high-quality UniProt proteomes |
| **Pathogens** | S. Typhimurium, K. pneumoniae, V. cholerae | Clinical relevance, moderate annotation |
| **Less-annotated** | C. botulinum | Tests stochasticity detection framework |

**Minimum**: 3-5 organisms
**Recommended**: 10-15 organisms across diverse phyla

### Pipeline Configurations

Test multiple modes to assess reproducibility impact:

| Pipeline | Mode | Threads | Description |
|----------|-------|---------|-------------|
| CarveMe | fast | 4 | Default multi-threaded DIAMOND |
| CarveMe | reproducible | 1 | Single-threaded for determinism |
| gapseq | default | 1 | Sequential processing (inherently deterministic) |

### Run Count

**Quick tests**: 3 runs per configuration
**Publication**: 5-10 runs per configuration

More runs provide:
- Better estimate of variance (standard deviation)
- More accurate Jaccard statistics
- More reliable detection of flickering reactions

**Trade-off**: Each CarveMe run takes 2-5 minutes, gapseq takes 90-120 minutes.

## Interpreting Benchmark Results

### Case 1: Perfect Reproducibility (All Organisms)

```markdown
**Results**: All tested organisms achieved perfect reproducibility (Jaccard = 1.000).

| Genome | Pipeline | Jaccard | Bit-Identical | Growth Agree | MEMOTE |
|---------|-----------|----------|---------------|---------------|---------|
| E. coli | CarveMe | 1.000 | Yes | 100% | 67.4% |
| P. aeruginosa | CarveMe | 1.000 | Yes | 100% | 67.4% |
| E. coli | gapseq | 1.000 | Yes | 100% | 84.3% |

**Conclusion**: Both pipelines are deterministic for well-annotated reference proteomes.
```

### Case 2: Mixed Reproducibility (Some Variance)

```markdown
**Results**: CarveMe shows stochasticity for C. botulinum (Jaccard = 0.9986),
but all other organisms achieve perfect reproducibility.

| Genome | Pipeline | Jaccard | Bit-Identical | Growth Agree | MEMOTE |
|---------|-----------|----------|---------------|---------------|---------|
| E. coli | CarveMe | 1.000 | Yes | 100% | 67.4% |
| P. aeruginosa | CarveMe | 1.000 | Yes | 100% | 67.4% |
| C. botulinum | CarveMe | 0.9986 | No | 100% | 68.0% |

**Critical Finding**: Despite structural variance (0.11-0.14%), all C. botulinum variants
predict identical growth phenotypes (100% functional equivalence). Variance is limited to
isoezyme alternatives (ANSN vs ANS2) in tryptophan biosynthesis.

**Interpretation**: Stochasticity is biologically inconsequential for this organism.
Framework successfully detected and quantified reproducibility issue.
```

### Case 3: Pipeline Comparison

```markdown
**Results**: gapseq shows higher MEMOTE scores but significantly longer runtime.

| Metric | CarveMe | gapseq |
|--------|----------|---------|
| Mean MEMOTE | 67.5% | 84.3% |
| Mean runtime | 14s | 6380s |
| Jaccard (fast mode) | 0.9998 | 1.000 |
| Bit-identical | 91.7% | 100% |

**Trade-offs**:
- CarveMe: 30-60x faster, adequate quality for most applications
- gapseq: Perfect determinism, higher MEMOTE, but prohibitively slow

**Recommendation**: Use CarveMe for large-scale studies, gapseq for
critical applications requiring maximal quality and determinism.
```

## Advanced Usage

### Custom Genome List

```bash
localgem benchmark repro \
    --output ./benchmark_results \
    --num-runs 5 \
    --pipelines carveme \
    --proteomes proteomes/ecoli.fasta proteomes/pseudomonas.fasta proteomes/clostridium.fasta
```

### Specific Modes

```bash
# Test only reproducible mode
localgem benchmark repro \
    --output ./benchmark_results \
    --num-runs 5 \
    --modes reproducible \
    --pipelines carveme

# Test only fast mode
localgem benchmark repro \
    --output ./benchmark_results \
    --num-runs 5 \
    --modes fast \
    --pipelines carveme
```

### Parallel Execution

Control concurrent runs:

```bash
localgem benchmark repro \
    --output ./benchmark_results \
    --num-runs 10 \
    --max-concurrent 4 \
    --pipelines carveme
```

Higher concurrency = faster benchmark but higher memory usage.

## Programmatic Benchmarking

```python
from pathlib import Path
from localgem.benchmark.experiment_runner import run_experiment_matrix

# Define genomes
genomes = [
    ("ecoli_k12", Path("proteomes/ecoli.fasta")),
    ("pseudomonas", Path("proteomes/pseudomonas.fasta")),
    ("clostridium", Path("proteomes/clostridium.fasta")),
]

# Run benchmark
results = run_experiment_matrix(
    genomes=genomes,
    output_dir=Path("benchmark_results"),
    carveme_runs=5,
    gapseq_runs=3,
    threads=4,
    pipelines=["carveme", "gapseq"],
    modes=["fast", "reproducible"],
    run_memote=False,  # Skip for faster execution
)

# Analyze results
for result in results:
    print(f"{result.genome_id} - {result.pipeline}")
    print(f"  Jaccard: {result.jaccard_mean:.4f}")
    print(f"  Bit-identical: {result.all_hashes_identical}")
    print(f"  Growth agreement: {result.growth_agreement_mean:.4f}")
```

## Best Practices

1. **Use diverse genome set**
   - Well-annotated reference proteomes
   - Less-annotated genomes
   - Different phyla (Proteobacteria, Firmicutes, etc.)

2. **Report both structural and functional metrics**
   - Structural: Jaccard, unique hashes, reaction counts
   - Functional: Growth agreement, MEMOTE scores

3. **Document configuration**
   - Thread counts
   - Database versions
   - Pipeline versions
   - Run count

4. **Include supplementary materials**
   - Full audit reports (markdown)
   - Individual run data (JSON)
   - MEMOTE HTML reports

5. **Benchmark computational performance**
   - Report runtime per pipeline
   - Compare speed vs. quality trade-offs
   - Provide guidance for tool selection

## Publication Example

```markdown
**Reproducibility Benchmark**

We benchmarked the reproducibility of CarveMe and gapseq using LocalGEM's
stochasticity audit framework. Six genomes were tested across three operational modes:
CarveMe (fast, 4 threads), CarveMe (reproducible, 1 thread), and gapseq
(default).

**Results**

CarveMe achieved perfect reproducibility (Jaccard = 1.000, bit-identical)
for 5/6 tested organisms. For *C. botulinum*, CarveMe showed minor
stochasticity (Jaccard = 0.9986, 0.11% structural variance) in fast mode,
which improved to Jaccard = 0.9993 in reproducible mode. Despite structural
variance, all *C. botulinum* variants predicted identical growth phenotypes
(100% functional agreement).

gapseq showed perfect determinism (Jaccard = 1.000, bit-identical) across
all tested organisms.

**Quality Assessment**

MEMOTE scores were significantly higher for gapseq models (mean 84.3% vs.
67.5% for CarveMe). The ~17 percentage point difference was driven by superior
annotation completeness and SBO term assignment in gapseq.

**Runtime Comparison**

CarveMe completed reconstructions in 14±0.5 seconds (fast mode) and 52±2
seconds (reproducible mode). gapseq required 6380±120 seconds (~90-120x longer).

**Recommendations**

For most applications, CarveMe in fast mode provides adequate reproducibility
(Jaccard ≥ 0.999) with dramatically faster runtime. Use reproducible mode
when bit-identical reproducibility is critical or when benchmarking less-annotated
organisms. Consider gapseq for maximal MEMOTE scores when computational resources
permit.
```

## References

- Machado D, et al. (2018). Fast automated reconstruction of genome-scale metabolic models. *Nucleic Acids Res.*
- Zimmermann J, et al. (2021). gapseq: informed prediction of bacterial metabolic pathways. *Genome Biol.*
- Lieven C, et al. (2020). MEMOTE for standardized genome-scale metabolic model testing. *Nat Biotechnol.*
