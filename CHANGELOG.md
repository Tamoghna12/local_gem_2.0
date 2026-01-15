# Changelog

All notable changes to LocalGEM will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [2.0.0] - 2025-01-14

### Added
- **Production-ready stochasticity detection framework**
  - Runs reconstruction pipelines multiple times to detect non-determinism
  - Computes content-based model hashes (semantic, not file-byte)
  - Quantifies structural variance using Jaccard similarity
  - Detects biological impact via phenotype testing (growth on 24 carbon sources)
  - Generates publication-ready audit reports (CSV, JSON, Markdown)

- **Model comparison utilities**
  - Core vs. flickering reaction classification
  - Biological impact analysis (critical/moderate/minimal severity)
  - Carbon source utilization testing
  - Growth prediction verification

- **Unified benchmark suite**
  - Systematic reproducibility evaluation across multiple genomes
  - Publication-ready CSV/JSON outputs
  - MEMOTE integration for quality assessment
  - Parallel execution for faster benchmarking

- **Enhanced CLI commands**
  - `localgem audit`: Run stochasticity audits
  - `localgem audit-analyze`: Analyze existing model outputs
  - `localgem compare-impact`: Translate reaction differences to phenotype impacts
  - `localgem benchmark repro`: Run reproducibility benchmark suite

- **Content-based checksum system**
  - Semantic hashing of metabolic models (reactions, metabolites, genes, bounds)
  - Canonical representation to avoid spurious differences
  - Robust to SBML metadata variations (timestamps, formatting)

- **Improved documentation**
  - Stochasticity auditing guide
  - Model comparison guide
  - Benchmarking guide
  - Comprehensive examples

### Changed
- **Upgraded to version 2.0.0** to reflect production-ready status
- Updated development status from "Alpha" to "Production/Stable"
- Added `pandas` dependency for data analysis
- Improved error handling and logging
- Enhanced README with stochasticity detection examples

### Fixed
- Type annotations for audit framework
- Async execution for concurrent pipeline runs
- Memory usage during large benchmarking experiments
- Hash computation for models with special characters in IDs

### Performance
- **6x faster builds** when using protein FASTA (documented in README)
- Parallel audit execution (configurable concurrency)
- Efficient content hashing for large models

### Documentation
- **New**: Stochasticity auditing guide with real-world findings
- **New**: Model comparison guide with biological impact interpretation
- **New**: Benchmarking guide for publication-grade results
- **Updated**: Installation instructions with system requirements
- **Updated**: Quick start with audit examples

### Testing
- Added comprehensive test suite for audit framework
- Added tests for content hashing
- Added tests for Jaccard similarity computation
- Added tests for biological impact analysis
- Integration tests for benchmarking suite

### Known Limitations
- CarveMe may show stochasticity for less-annotated genomes (Jaccard 0.9986-0.9993)
  - Root cause: DIAMOND alignment scoring ties for isoenzyme alternatives
  - Impact: Biologically inconsequential (100% functional equivalence verified)
  - Mitigation: Use `--reproducible` flag for single-threaded alignment
- gapseq shows perfect determinism but requires 30-60x longer runtime
- Windows/macOS not supported (CarveMe/gapseq are Linux-only)

## [1.0.0] - 2024-12-01

### Added
- Initial release of LocalGEM
- Multi-pipeline support (CarveMe, gapseq)
- Model building with manifest tracking
- MEMOTE quality control integration
- Basic model comparison
- CLI interface for core functionality
- Validation tools for input FASTA

### Known Limitations
- Development status (Alpha)
- No stochasticity detection
- Limited reproducibility auditing
- No biological impact analysis

## [Unreleased]

### Planned Features
- Support for additional reconstruction pipelines (ModelSEED, RAVEN)
- Automated patch proposal generation using LLM agents
- Database integration for model provenance tracking
- Web-based audit report visualization
- Integration with BioModels Database

---

**Note:** Version 2.0.0 represents a major milestone with production-ready stochasticity detection framework, making LocalGEM the first GEM reconstruction toolkit with built-in reproducibility auditing.
