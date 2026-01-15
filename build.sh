#!/bin/bash
# Build and Distribution Script for LocalGEM v2.0
# This script prepares the package for PyPI and Bioconda submission

set -e

echo "========================================="
echo "LocalGEM v2.0 Build Script"
echo "========================================="
echo ""

# Colors
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Function to print colored output
print_success() {
    echo -e "${GREEN}✓ $1${NC}"
}

print_warning() {
    echo -e "${YELLOW}⚠ $1${NC}"
}

# 1. Check Python version
echo "Checking Python version..."
python_version=$(python3 --version 2>&1 | awk '{print $2}')
required_version="3.10"

if [ "$(printf '%s\n' "$required_version" "$python_version" | sort -V | head -n1)" = "$required_version" ]; then
    print_success "Python $python_version (>= $required_version ✓)"
else
    echo "✗ Python $python_version (< $required_version) - Upgrade required"
    exit 1
fi
echo ""

# 2. Check required tools
echo "Checking required tools..."
if command -v hatchling &> /dev/null; then
    print_success "hatchling installed"
else
    echo "Installing hatchling..."
    pip install --upgrade hatchling
fi

if command -v twine &> /dev/null; then
    print_success "twine installed"
else
    echo "Installing twine..."
    pip install --upgrade twine
fi
echo ""

# 3. Run tests
echo "Running tests..."
if [ -d "tests" ]; then
    if pytest tests/ -v --tb=short; then
        print_success "All tests passed"
    else
        echo "✗ Tests failed"
        exit 1
    fi
else
    print_warning "No tests directory found, skipping tests"
fi
echo ""

# 4. Run linting
echo "Running linting..."
if command -v ruff &> /dev/null; then
    if ruff check localgem/; then
        print_success "Linting passed"
    else
        echo "Attempting auto-fix..."
        ruff check --fix localgem/
        if ruff check localgem/; then
            print_success "Linting issues auto-fixed"
        else
            echo "✗ Linting failed (manual fix required)"
            exit 1
        fi
    fi
else
    print_warning "ruff not installed, skipping linting"
fi
echo ""

# 5. Build package
echo "Building package..."
python -m build
if [ $? -eq 0 ]; then
    print_success "Package built successfully"
    echo "  - dist/localgem-2.0.0.tar.gz"
    echo "  - dist/localgem-2.0.0-py3-none-any.whl"
else
    echo "✗ Build failed"
    exit 1
fi
echo ""

# 6. Check package
echo "Checking package..."
twine check dist/*
if [ $? -eq 0 ]; then
    print_success "Package check passed"
else
    echo "✗ Package check failed"
    exit 1
fi
echo ""

# 7. Calculate SHA256 for PyPI
echo "Calculating checksums..."
if command -v sha256sum &> /dev/null; then
    echo ""
    echo "SHA256 checksums:"
    sha256sum dist/localgem-2.0.0.tar.gz
    sha256sum dist/localgem-2.0.0-py3-none-any.whl
    echo ""
fi

# 8. Summary
echo "========================================="
echo "Build Summary"
echo "========================================="
echo ""
echo "Package built successfully!"
echo ""
echo "Files created:"
echo "  - dist/localgem-2.0.0.tar.gz"
echo "  - dist/localgem-2.0.0-py3-none-any.whl"
echo ""
echo "Next steps:"
echo "  1. Test package locally:"
echo "     pip install dist/localgem-2.0.0-py3-none-any.whl"
echo ""
echo "  2. Upload to PyPI (when ready):"
echo "     twine upload dist/*"
echo ""
echo "  3. For Bioconda submission:"
echo "     - Update SHA256 in bioconda-recipes/recipes/localgem/meta.yaml"
echo "     - Submit pull request to bioconda/bioconda-recipes"
echo ""
echo "Documentation:"
echo "  - See PACKAGE_README.md for full details"
echo "  - See docs/ for user guides"
echo ""
print_success "Build completed successfully!"
