# LocalGEM v2.0 Tests

This directory contains the test suite for LocalGEM.

## Running Tests

### All Tests

```bash
pytest tests/
```

### Specific Test File

```bash
pytest tests/test_audit.py
```

### With Coverage Report

```bash
pytest tests/ --cov=localgem --cov-report=html
```

### Verbose Output

```bash
pytest tests/ -v
```

### Skip Slow Tests

```bash
pytest tests/ -m "not slow"
```

## Test Structure

- `test_audit.py`: Tests for stochasticity audit framework
  - Jaccard similarity computation
  - AuditResult dataclass
  - Result analysis

- `conftest.py`: pytest configuration and fixtures

## Adding Tests

1. Create test file: `tests/test_<module>.py`
2. Import from localgem modules
3. Use pytest fixtures and assertions
4. Run: `pytest tests/test_<module>.py`

## Test Categories

- **Unit tests**: Fast, test individual functions
- **Integration tests**: Slower, test complete workflows
- **Slow tests**: Very slow, marked with `@pytest.mark.slow`
