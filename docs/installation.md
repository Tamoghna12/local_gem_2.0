# LocalGEM v2.0 Installation Guide

This guide covers installation of LocalGEM v2.0 and its external dependencies.

## System Requirements

- **Operating System**: Linux (required for CarveMe/gapseq)
  - Tested on: Ubuntu 20.04+, Debian 11+, CentOS 8+
  - WSL2 on Windows is supported
- **Python**: 3.10 or higher
- **RAM**: Minimum 4GB, 8GB+ recommended for large genomes
- **Disk**: 500MB+ for tool dependencies, additional space for models

## Quick Installation

### PyPI Installation

```bash
pip install localgem
```

### Bioconda Installation

```bash
conda install -c bioconda localgem
```

### Installation with Optional Dependencies

```bash
# For MEMOTE quality control
pip install "localgem[memote]"

# For PDF report generation
pip install "localgem[report]"

# For all features
pip install "localgem[all]"
```

## External Dependencies

LocalGEM wraps external reconstruction pipelines that must be installed separately.

### CarveMe Installation

CarveMe is recommended for most use cases (fast, well-maintained).

```bash
# Install via pip
pip install carveme

# Verify installation
carveme --version
```

**CarveMe Dependencies:**
- Python 3.8+
- DIAMOND (installed automatically)
- CPLEX or GLPK (optional, for gapfilling)

### gapseq Installation

gapseq provides higher MEMOTE scores but has longer runtime.

```bash
# Clone from GitHub
git clone https://github.com/jjdelab/gapseq.git
cd gapseq

# Install (requires root/sudo)
make install
```

**gapseq Dependencies:**
- Perl 5
- HMMER3
- DIAMOND
- BWA
- mmseqs2

Verify installation:

```bash
localgem doctor
```

## Development Installation

For contributors or those wanting to modify LocalGEM:

```bash
# Clone repository
git clone https://github.com/localgem/localgem.git
cd localgem

# Create virtual environment (recommended)
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install in development mode with dev dependencies
pip install -e ".[dev]"

# Verify installation
localgem --version
```

## Verification

After installation, verify all dependencies:

```bash
localgem doctor
```

Expected output:

```
✓ Python 3.10+
✓ COBRApy installed
✓ CarveMe installed (optional)
✓ gapseq installed (optional)
✓ MEMOTE installed (optional)
```

## Troubleshooting

### CarveMe Not Found

**Problem**: `carveme: command not found`

**Solutions**:
1. Reinstall CarveMe: `pip install --force-reinstall carveme`
2. Check Python path: `which carveme`
3. Use virtual environment: `source venv/bin/activate`

### gapseq Installation Fails

**Problem**: `make install` fails

**Solutions**:
1. Install build dependencies: `sudo apt-get build-dep`
2. Ensure HMMER3 and DIAMOND are in PATH
3. Check Perl version: `perl --version` (must be 5.x)

### Permission Errors

**Problem**: `Permission denied` during installation

**Solution**:
```bash
# Use --user flag (installs to ~/.local/)
pip install --user localgem

# Or use virtual environment
python -m venv venv
source venv/bin/activate
pip install localgem
```

### DIAMOND Issues

**Problem**: DIAMOND alignment fails or crashes

**Solutions**:
1. Use reproducible mode: `localgem build --reproducible ...`
2. Limit threads: `--threads 2`
3. Update DIAMOND: `pip install --upgrade carveme`

### MEMOTE Not Available

**Problem**: `memote: command not found`

**Solution**:
```bash
pip install "localgem[memote]"
# or
pip install memote
```

## Uninstallation

### Uninstall LocalGEM

```bash
pip uninstall localgem
```

### Uninstall External Dependencies

```bash
# CarveMe
pip uninstall carveme

# gapseq (if installed from source)
cd gapseq
make uninstall
```

## Next Steps

After successful installation:

1. **Verify installation**: `localgem doctor`
2. **Read quick start**: See [README.md](README.md#quick-start)
3. **Check examples**: See [examples/](examples/)
4. **Run first audit**: See [Stochasticity Auditing Guide](docs/stochasticity_auditing.md)

## Getting Help

- **Documentation**: [Full documentation](https://github.com/localgem/localgem#readme)
- **GitHub Issues**: [Report bugs](https://github.com/localgem/localgem/issues)
- **Email**: localgem@github.com
