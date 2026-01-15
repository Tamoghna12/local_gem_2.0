"""SHA256 checksum utilities for reproducibility."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import BinaryIO

# Buffer size for reading files in chunks (64KB)
BUFFER_SIZE = 65536


def compute_sha256(file_path: Path | str, *, prefix: bool = True) -> str:
    """Compute SHA256 checksum of a file.

    Args:
        file_path: Path to the file to hash.
        prefix: If True, return with 'sha256:' prefix. Default True.

    Returns:
        Hexadecimal SHA256 hash, optionally prefixed with 'sha256:'.

    Raises:
        FileNotFoundError: If the file does not exist.
        IsADirectoryError: If the path is a directory.
    """
    file_path = Path(file_path)

    if not file_path.exists():
        raise FileNotFoundError(f"File not found: {file_path}")
    if file_path.is_dir():
        raise IsADirectoryError(f"Cannot hash directory: {file_path}")

    sha256_hash = hashlib.sha256()

    with open(file_path, "rb") as f:
        _hash_file_object(f, sha256_hash)

    hex_digest = sha256_hash.hexdigest()
    return f"sha256:{hex_digest}" if prefix else hex_digest


def compute_sha256_string(content: str | bytes, *, prefix: bool = True) -> str:
    """Compute SHA256 checksum of a string or bytes.

    Args:
        content: String or bytes to hash.
        prefix: If True, return with 'sha256:' prefix. Default True.

    Returns:
        Hexadecimal SHA256 hash, optionally prefixed with 'sha256:'.
    """
    if isinstance(content, str):
        content = content.encode("utf-8")

    hex_digest = hashlib.sha256(content).hexdigest()
    return f"sha256:{hex_digest}" if prefix else hex_digest


def verify_checksum(file_path: Path | str, expected: str) -> bool:
    """Verify that a file matches an expected checksum.

    Args:
        file_path: Path to the file to verify.
        expected: Expected checksum (with or without 'sha256:' prefix).

    Returns:
        True if the file matches the expected checksum.

    Raises:
        FileNotFoundError: If the file does not exist.
        ValueError: If the expected checksum format is invalid.
    """
    # Normalize expected checksum
    if expected.startswith("sha256:"):
        expected_hex = expected[7:]
    else:
        expected_hex = expected

    if len(expected_hex) != 64 or not all(c in "0123456789abcdef" for c in expected_hex.lower()):
        raise ValueError(f"Invalid SHA256 checksum format: {expected}")

    actual = compute_sha256(file_path, prefix=False)
    return actual.lower() == expected_hex.lower()


def parse_checksum(checksum: str) -> tuple[str, str]:
    """Parse a checksum string into algorithm and hash.

    Args:
        checksum: Checksum string, e.g., 'sha256:abcd1234...'

    Returns:
        Tuple of (algorithm, hex_digest).

    Raises:
        ValueError: If the checksum format is invalid.
    """
    if ":" not in checksum:
        # Assume SHA256 if no prefix
        return ("sha256", checksum)

    algorithm, hex_digest = checksum.split(":", 1)

    if algorithm.lower() != "sha256":
        raise ValueError(f"Unsupported hash algorithm: {algorithm}")

    return (algorithm.lower(), hex_digest)


def _hash_file_object(f: BinaryIO, hasher: hashlib._Hash) -> None:
    """Hash a file object in chunks."""
    while True:
        data = f.read(BUFFER_SIZE)
        if not data:
            break
        hasher.update(data)


def compute_model_content_hash(model_path: Path | str) -> str:
    """Compute a content-based hash of a metabolic model.

    This function computes a hash based on the semantic content of a model
    (reactions, metabolites, genes, bounds) rather than the raw file content.
    This avoids non-determinism from SBML metadata like timestamps.

    The hash is computed from a sorted, canonical representation of:
    - Reaction IDs, bounds, and stoichiometry
    - Metabolite IDs, formulas, and charges
    - Gene IDs and GPR rules
    - Objective reaction

    Args:
        model_path: Path to SBML or JSON model file.

    Returns:
        SHA256 hash prefixed with 'sha256:'.

    Note:
        This function requires the cobra package to be available.
    """
    try:
        import cobra
    except ImportError:
        raise ImportError("cobra is required for model content hashing")

    model_path = Path(model_path)

    # Load model
    if model_path.suffix.lower() in (".xml", ".sbml"):
        model = cobra.io.read_sbml_model(str(model_path))
    elif model_path.suffix.lower() == ".json":
        model = cobra.io.load_json_model(str(model_path))
    else:
        raise ValueError(f"Unsupported model format: {model_path.suffix}")

    # Build canonical representation
    content_parts = []

    # Reactions (sorted by ID)
    for rxn in sorted(model.reactions, key=lambda r: r.id):
        # Reaction ID and bounds
        rxn_str = f"RXN:{rxn.id}:{rxn.lower_bound}:{rxn.upper_bound}"

        # Stoichiometry (sorted by metabolite ID)
        stoich = sorted(
            [(m.id, coef) for m, coef in rxn.metabolites.items()],
            key=lambda x: x[0]
        )
        stoich_str = ";".join(f"{mid}:{coef}" for mid, coef in stoich)
        rxn_str += f":{stoich_str}"

        # GPR
        gpr = rxn.gene_reaction_rule.strip() if rxn.gene_reaction_rule else ""
        rxn_str += f":{gpr}"

        content_parts.append(rxn_str)

    # Metabolites (sorted by ID)
    for met in sorted(model.metabolites, key=lambda m: m.id):
        met_str = f"MET:{met.id}:{met.formula or ''}:{met.charge or ''}"
        content_parts.append(met_str)

    # Genes (sorted by ID)
    for gene in sorted(model.genes, key=lambda g: g.id):
        content_parts.append(f"GENE:{gene.id}")

    # Objective
    obj_rxns = [v.name for v in model.objective.variables if v.name]
    obj_str = f"OBJ:{','.join(sorted(obj_rxns))}"
    content_parts.append(obj_str)

    # Compute hash
    canonical = "\n".join(content_parts)
    hex_digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return f"sha256:{hex_digest}"


def compute_directory_hash(dir_path: Path | str, *, pattern: str = "*") -> str:
    """Compute a combined hash of all files in a directory.

    Files are sorted by name for deterministic results.

    Args:
        dir_path: Path to the directory.
        pattern: Glob pattern for files to include.

    Returns:
        SHA256 hash of the concatenated file hashes.
    """
    dir_path = Path(dir_path)

    if not dir_path.is_dir():
        raise NotADirectoryError(f"Not a directory: {dir_path}")

    files = sorted(dir_path.glob(pattern))

    combined_hash = hashlib.sha256()
    for file_path in files:
        if file_path.is_file():
            file_hash = compute_sha256(file_path, prefix=False)
            # Include relative path for uniqueness
            rel_path = file_path.relative_to(dir_path)
            combined_hash.update(f"{rel_path}:{file_hash}\n".encode())

    return f"sha256:{combined_hash.hexdigest()}"
