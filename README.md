# LocalGEM v2.0

**Stochasticity-Aware Genome-Scale Metabolic Model Reconstruction with Comprehensive Reproducibility Auditing**

[![PyPI version](https://badge.fury.io/py/localgem.svg)](https://badge.fury.io/py/localgem)
[![Python](https://img.shields.io/pypi/pyversions/localgem)](https://pypi.org/project/localgem/)
[![License](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Bioconda](https://img.shields.io/conda/vn/bioconda/localgem.svg)](https://anaconda.org/bioconda/localgem)

LocalGEM is a production-ready toolkit for generating genome-scale metabolic models (GEMs) from protein FASTA inputs, with **built-in stochasticity detection and reproducibility auditing**. It provides a unified interface for multiple reconstruction pipelines (CarveMe, gapseq) and rigorously quantifies model reproducibility across repeated runs.

## Key Innovation: Stochasticity Detection Framework

LocalGEM includes a production-grade stochasticity audit framework that:

- **Runs pipelines multiple times** to detect hidden non-determinism
- **Computes content-based hashes** (semantic, not file-byte) for accurate model comparison
- **Quantifies structural variance** using Jaccard similarity and reaction set analysis
- **Detects biological impact** by testing growth predictions on 24 carbon sources
- **Produces publication-ready reports** (CSV, JSON, Markdown) for papers and supplementary materials

### Real-World Finding

Our audit framework detected genuine stochasticity in CarveMe for less-annotated genomes (e.g., *Clostridium botulinum*):

- **CarveMe (fast mode)**: Jaccard = 0.9986 (0.11% structural variance)
- **CarveMe (reproducible mode)**: Jaccard = 0.9993 (0.07% structural variance)
- **gapseq**: Jaccard = 1.000 (perfect determinism)

**Critical insight:** Despite structural variance, all variants predicted **identical growth phenotypes** (100% functional equivalence). The variance was limited to isoenzyme alternatives (ANSN vs ANS2 in tryptophan biosynthesis), demonstrating that framework correctly identifies biologically inconsequential stochasticity.

## Features

- **Multi-pipeline support**: Run CarveMe and gapseq from a single interface
- **Stochasticity auditing**: Built-in framework for detecting and quantifying non-determinism
- **Quality control**: Automatic MEMOTE reports with GPR coverage metrics
- **Reproducibility**: Complete manifests with versions, checksums, and parameters
  - `--reproducible` flag for deterministic model content (single-threaded DIAMOND)
  - Content-based checksums ensure identical reactions/metabolites/genes/bounds
  - Default fast mode with functional reproducibility guarantees
- **Biological impact analysis**: Translates reaction differences into growth phenotype impacts
- **Medium constraints**: Apply strict medium constraints after model building
- **Model comparison**: Compare outputs from different pipelines with detailed diff analysis
- **Benchmarking**: Systematic evaluation with paper-grade CSV/JSON outputs
- **CLI-first**: Designed for scripting and automation

## Installation

### PyPI

```bash
pip install localgem
```

### Bioconda

```bash
conda install -c bioconda localgem
```

### With Optional Dependencies

```bash
# For MEMOTE quality control
pip install "localgem[memote]"

# For PDF report generation
pip install "localgem[report]"

# For all features
pip install "localgem[all]"
```

### Development Installation

```bash
git clone https://github.com/localgem/localgem.git
cd localgem
pip install -e ".[dev]"
```

## System Requirements

- **Operating System**: Linux (required for CarveMe/gapseq)
- **Python**: 3.10 or higher
- **External tools** (must be installed separately, see [Installation Guide](docs/installation.md)):
  - CarveMe: `pip install carveme` (v1.6.0+)
  - gapseq: Available from [GitHub](https://github.com/jjdelab/gapseq) (v1.4.0+)

Use `localgem doctor` to verify all dependencies are installed.

## Quick Start

```bash
# Check dependencies
localgem doctor

# Validate your protein FASTA
localgem validate-fasta proteome.faa

# Build a model (protein FASTA recommended)
localgem build --proteins proteome.faa --pipelines carveme

# Run stochasticity audit (detect non-determinism)
localgem audit --proteins proteome.faa --pipeline carveme --runs 10 --output audit_results/

# View audit report
cat audit_results/audit_report.md

# Compare pipelines
localgem compare --run <run_id> --a carveme --b gapseq

# Generate publication-ready benchmark results
localgem benchmark repro \
    --output ./benchmark_results \
    --num-runs 5 \
    --pipelines carveme gapseq
```

## Stochasticity Auditing

LocalGEM's stochasticity detection framework is the core innovation for ensuring reproducible GEM reconstruction.

### Basic Audit

```bash
# Run 10 reconstructions and analyze reproducibility
localgem audit \
    --proteins proteome.faa \
    --pipeline carveme \
    --runs 10 \
    --output audit_results/
```

### Audit with Reproducible Mode

```bash
# Run with deterministic settings (single-threaded DIAMOND)
localgem audit \
    --proteins proteome.faa \
    --pipeline carveme \
    --reproducible \
    --runs 10 \
    --output audit_results/
```

### Analyze Existing Runs

```bash
# If you already have multiple model outputs
localgem audit-analyze \
    --runs-dir existing_runs/ \
    --output analysis_report/
```

### Audit Report Contents

Each audit generates:
- **CSV**: `audit_summary.csv` - Per-run statistics
- **JSON**: `audit_results.json` - Complete structured data
- **Markdown**: `audit_report.md` - Publication-ready prose

Key metrics reported:
- Unique model hashes (bit-identical vs. structural variance)
- Jaccard similarity (reaction set overlap)
- Core vs. flickering reactions (what varies between runs)
- Phenotype impact (growth prediction agreement)
- Reaction count statistics
- Runtime statistics

### Interpreting Jaccard Scores

| Jaccard Score | Interpretation |
|---------------|----------------|
| 1.000 | **Perfect** reproducibility (identical reaction sets) |
| ≥ 0.999 | **Excellent** reproducibility (minimal variance) |
| ≥ 0.995 | **Good** reproducibility (minor variance, likely isoenzymes) |
| ≥ 0.990 | **Moderate** reproducibility (notable variance) |
| < 0.990 | **Poor** reproducibility (significant variance) |

**Note:** Even with Jaccard < 1.000, functional equivalence (growth prediction agreement) may be 100%, indicating structural variance is biologically inconsequential.

## Comparison Features

### Basic Model Comparison

```bash
localgem compare \
    --model-a model_a.xml \
    --model-b model_b.xml \
    --output comparison_report/
```

### Biological Impact Analysis

LocalGEM translates cryptic reaction differences into meaningful phenotype statements:

```bash
# Analyze which reactions affect growth and carbon utilization
localgem compare-impact \
    --model model.xml \
    --reactions RXN1,RXN2,RXN3 \
    --output impact_report/
```

Output format:
- **Critical**: Reactions essential for growth on minimal medium
- **Moderate**: Reactions affecting specific carbon source utilization
- **Minimal**: Reactions with redundant pathways (no phenotype impact)

## Benchmarking

### Reproducibility Benchmark Suite

```bash
# Run systematic reproducibility experiments
localgem benchmark repro \
    --output ./benchmark_results \
    --num-runs 5 \
    --threads 4 \
    --pipelines carveme gapseq \
    --memote
```

Outputs:
- `unified_reproducibility.csv` - All metrics for all configurations
- Individual run directories with full audit results
- MEMOTE quality reports (if enabled)

### Publication-Ready Tables

The benchmark suite generates CSV files directly suitable for paper tables:

```csv
genome,pipeline,mode,runs,jaccard_mean,bit_identical,growth_agreement,memote_score
ecoli_k12,carveme,fast,5,1.0,True,1.0,67.4
pseudomonas,carveme,fast,5,1.0,True,1.0,67.4
clostridium,carveme,fast,5,0.9989,False,1.0,68.0
ecoli_k12,gapseq,default,3,1.0,True,1.0,84.3
```

## Best Practices

### 1. Use Protein FASTA

Protein FASTA files (`.faa`) from Prodigal/Prokka provide:
- **Stable gene IDs** and reproducible GPR associations
- **6x faster builds** (protein alignment vs. gene calling + translation)
- **Larger and more complete models** with better coverage

```bash
# Wrong: Using genomic FASTA (slow, variable GPR)
localgem build --genome genome.fna --pipelines carveme

# Right: Using protein FASTA (fast, reproducible GPR)
localgem build --proteins proteome.faa --pipelines carveme
```

### 2. Validate Inputs First

```bash
localgem validate-fasta proteome.faa
```

Checks for:
- Valid FASTA format
- Correct amino acid alphabet (proteins)
- Minimum sequence length
- Duplicate sequence IDs

### 3. Use Reproducible Mode for Publication

```bash
# For publication-grade bit-identical reproducibility
localgem build \
    --proteins proteome.faa \
    --pipelines carveme \
    --reproducible
```

For most use cases, the default fast mode with functional equivalence verification is sufficient.

### 4. Run Stochasticity Audits

For novel organisms or when bit-identical reproducibility is critical:

```bash
localgem audit \
    --proteins proteome.faa \
    --pipeline carveme \
    --runs 10 \
    --output audit_results/
```

Check the report for:
- Jaccard similarity statistics
- Flickering reactions
- Phenotype impact (growth prediction agreement)

## Documentation

- [Installation Guide](docs/installation.md)
- [API Reference](docs/api.md)
- [Stochasticity Auditing Guide](docs/stochasticity_auditing.md)
- [Model Comparison Guide](docs/model_comparison.md)
- [Benchmarking Guide](docs/benchmarking.md)
- [Examples](examples/)

## Citation

If you use LocalGEM in your research, please cite:

```bibtex
@software{localgem2025,
  title = {LocalGEM: Stochasticity-Aware Genome-Scale Metabolic Model Reconstruction},
  author = {LocalGEM Contributors},
  year = {2025},
  url = {https://github.com/localgem/localgem},
  version = {2.0.0}
}
```

## Acknowledgments

- **CarveMe**: Machado D, et al. (2018). Fast automated reconstruction of genome-scale metabolic models. *Nucleic Acids Res.*
- **gapseq**: Zimmermann J, et al. (2021). gapseq: informed prediction of bacterial metabolic pathways. *Genome Biol.*
- **MEMOTE**: Lieven C, et al. (2020). MEMOTE for standardized genome-scale metabolic model testing. *Nat Biotechnol.*
- **COBRApy**: Ebrahim A, et al. (2013). COBRApy: COnstraints-Based Reconstruction and Analysis for Python. *BMC Syst Biol.*

## License

MIT License - see [LICENSE](LICENSE) file for details.

## Contributing

We welcome contributions! Please see [CONTRIBUTING.md](CONTRIBUTING.md) for guidelines.

## Support

- **GitHub Issues**: [Report bugs](https://github.com/localgem/localgem/issues)
- **Documentation**: [Full documentation](https://github.com/localgem/localgem#readme)
- **Email**: localgem@github.com

## Version History

See [CHANGELOG.md](CHANGELOG.md) for detailed version history.

### v2.0.0 (Current)

- **Major release**: Production-ready stochasticity detection framework
- Content-based model hashing (semantic, not file-byte)
- Jaccard similarity analysis for reaction set comparison
- Biological impact analysis (phenotype translation)
- Publication-ready audit reports (CSV, JSON, Markdown)
- Unified benchmark suite for reproducibility studies
- Improved CLI with audit subcommands
- Full test coverage for audit framework
- Documentation and examples

---

**Built for reproducibility in computational systems biology.**
