# Contributing to LocalGEM

Thank you for your interest in contributing to LocalGEM! This document provides guidelines for contributing.

## Code of Conduct

Be respectful, inclusive, and constructive. Harassment or discrimination will not be tolerated.

## Getting Started

### 1. Fork and Clone

```bash
git clone https://github.com/YOUR_USERNAME/localgem.git
cd localgem
```

### 2. Set Up Development Environment

```bash
python -m venv venv
source venv/bin/activate
pip install -e ".[dev]"
```

### 3. Run Tests

```bash
pytest tests/
```

## Development Workflow

### 1. Create Branch

```bash
git checkout -b feature/your-feature-name
# or
git checkout -b fix/your-bug-fix
```

### 2. Make Changes

- Follow existing code style (Ruff formatting)
- Add type hints for all functions
- Write tests for new functionality
- Update documentation

### 3. Run Tests and Linting

```bash
# Run tests
pytest tests/

# Run linting
ruff check localgem/

# Auto-fix linting issues
ruff check --fix localgem/

# Type checking
mypy localgem/
```

### 4. Commit Changes

```bash
git add .
git commit -m "Add feature: description of your changes"
```

Commit message format:
```
<type>: <subject>

<body>

<footer>
```

Types:
- `feat`: New feature
- `fix`: Bug fix
- `docs`: Documentation changes
- `style`: Code style changes (formatting)
- `refactor`: Code refactoring
- `test`: Adding or updating tests
- `chore`: Maintenance tasks

### 5. Push and Create Pull Request

```bash
git push origin feature/your-feature-name
```

Then create a pull request on GitHub.

## Coding Standards

### Python Style

- Use Python 3.10+ type hints
- Follow PEP 8 (enforced by Ruff)
- Maximum line length: 100 characters
- Use descriptive variable names
- Write docstrings for all public functions (Google style)

```python
def compute_jaccard(set_a: set, set_b: set) -> float:
    """Compute Jaccard similarity between two sets.

    Args:
        set_a: First set
        set_b: Second set

    Returns:
        Jaccard similarity in range [0, 1].
    """
    # Implementation
    pass
```

### Type Annotations

All functions must have type hints:

```python
def process_model(model_path: Path, output_dir: Path | None = None) -> AuditResult:
    ...
```

### Error Handling

Use specific exceptions:

```python
# Good
raise ValueError("Invalid pipeline: {pipeline}")

# Bad
raise Exception("Something went wrong")
```

## Testing

### Test Coverage

- Aim for >80% coverage
- New features must have tests
- Bug fixes must include regression tests

### Test Organization

```python
class TestModuleName:
    """Tests for ModuleName."""

    def test_specific_function(self):
        """Test specific behavior."""
        assert ...

    @pytest.mark.slow
    def test_slow_operation(self):
        """Test slow operation."""
        ...
```

### Fixtures

Use fixtures for common test data:

```python
@pytest.fixture
def sample_model():
    """Fixture providing sample COBRA model."""
    from cobra import Model
    return Model("test")
```

## Documentation

### Docstrings

Use Google style:

```python
def build_model(
    fasta_file: Path,
    output_dir: Path,
    media: str = "M9",
) -> BuildResult:
    """Build a metabolic model from FASTA input.

    Args:
        fasta_file: Path to input FASTA file.
        output_dir: Directory for output files.
        media: Growth medium for gap-filling.

    Returns:
        BuildResult with model path and statistics.

    Raises:
        FileNotFoundError: If FASTA file does not exist.
        RuntimeError: If pipeline is not installed.
    """
    pass
```

### Updating Documentation

- Update README.md for user-facing changes
- Update relevant guide in `docs/`
- Update CHANGELOG.md
- Add examples to `examples/` if useful

## Project Structure

```
localgem_2.0/
├── localgem/           # Package source code
│   ├── audit/          # Stochasticity detection
│   ├── benchmark/       # Benchmarking suite
│   ├── cli/            # Command-line interface
│   ├── compare/        # Model comparison
│   ├── core/           # Core utilities
│   ├── pipelines/       # Reconstruction pipelines
│   └── validation/     # Model validation
├── tests/              # Test suite
├── docs/               # Documentation
├── examples/           # Example scripts
├── README.md           # Main README
├── CHANGELOG.md        # Version history
├── LICENSE            # MIT License
└── pyproject.toml     # Package configuration
```

## Review Process

### What We Look For

1. **Functionality**: Does it solve the problem?
2. **Code quality**: Is it well-written and tested?
3. **Documentation**: Is it documented?
4. **Compatibility**: Does it work on Linux?

### Review Checklist

- [ ] Tests pass
- [ ] Linting passes (Ruff)
- [ ] Type checking passes (mypy)
- [ ] Documentation updated
- [ ] CHANGELOG.md updated
- [ ] Commit messages follow format

## Getting Help

- **GitHub Issues**: For bugs or feature requests
- **GitHub Discussions**: For questions
- **Email**: localgem@github.com

## License

By contributing, you agree that your contributions will be licensed under the MIT License.
