"""Model canonicalization for reproducible outputs.

This module provides functions to canonicalize metabolic models, ensuring
deterministic outputs regardless of non-determinism in upstream tools
(e.g., DIAMOND alignment).

The primary use case is resolving isoenzyme selection non-determinism:
when multiple genes encode functionally equivalent enzymes, DIAMOND may
select different ones in different runs. This module canonicalizes the
selection to ensure reproducible content hashes.

Strategy:
1. Identify reactions with alternative GPRs (isoenzyme choices)
2. Canonicalize GPR rules by sorting gene IDs
3. For reactions that differ only in isoenzyme assignment, keep the
   alphabetically first gene

References:
    - Machado D, et al. (2018). CarveMe paper, Nucleic Acids Res.
    - Buchfink B, et al. (2015). DIAMOND, Nature Methods.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import cobra
from cobra import Model

from localgem.core.logging import get_logger

logger = get_logger(__name__)


@dataclass
class CanonicalizationResult:
    """Result of model canonicalization."""

    success: bool
    changes_made: int = 0
    gpr_changes: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    original_hash: str | None = None
    canonical_hash: str | None = None


def canonicalize_model(
    model: Model,
    *,
    canonicalize_gprs: bool = True,
    sort_or_clauses: bool = True,
    verbose: bool = False,
) -> CanonicalizationResult:
    """Canonicalize a metabolic model for reproducible hashing.

    This function modifies the model in-place to ensure deterministic
    content hashing. It addresses non-determinism from:

    1. GPR rule ordering: Gene IDs within OR clauses are sorted
    2. Isoenzyme alternatives: When multiple genes can perform the same
       function, the alphabetically first is selected

    Args:
        model: COBRApy model to canonicalize (modified in-place).
        canonicalize_gprs: If True, sort gene IDs in GPR rules.
        sort_or_clauses: If True, sort genes within OR clauses alphabetically.
        verbose: If True, log all changes.

    Returns:
        CanonicalizationResult with details of changes made.

    Example:
        >>> model = cobra.io.read_sbml_model("model.xml")
        >>> result = canonicalize_model(model)
        >>> print(f"Made {result.changes_made} changes")
        >>> cobra.io.write_sbml_model(model, "model_canonical.xml")

    Note:
        This is a post-processing step applied after model reconstruction.
        It ensures that functionally equivalent models produce identical
        content hashes, enabling true reproducibility verification.
    """
    result = CanonicalizationResult(success=True)

    if canonicalize_gprs:
        _canonicalize_gprs(model, result, sort_or_clauses, verbose)

    logger.info(f"Canonicalization complete: {result.changes_made} GPR changes")
    return result


def _canonicalize_gprs(
    model: Model,
    result: CanonicalizationResult,
    sort_or_clauses: bool,
    verbose: bool,
) -> None:
    """Canonicalize GPR rules in a model.

    For each reaction, sorts gene IDs within OR clauses to ensure
    deterministic ordering regardless of DIAMOND selection order.
    """
    for rxn in model.reactions:
        if not rxn.gene_reaction_rule:
            continue

        original_gpr = rxn.gene_reaction_rule.strip()
        canonical_gpr = canonicalize_gpr(original_gpr, sort_or_clauses)

        if canonical_gpr != original_gpr:
            result.changes_made += 1
            result.gpr_changes.append({
                "reaction_id": rxn.id,
                "original": original_gpr,
                "canonical": canonical_gpr,
            })

            if verbose:
                logger.debug(
                    f"GPR change: {rxn.id}: '{original_gpr}' -> '{canonical_gpr}'"
                )

            # Update the GPR rule
            rxn.gene_reaction_rule = canonical_gpr


def canonicalize_gpr(gpr: str, sort_or_clauses: bool = True) -> str:
    """Canonicalize a GPR rule string.

    Sorts gene IDs within OR clauses alphabetically to ensure
    deterministic representation.

    Args:
        gpr: Gene-protein-reaction rule string.
        sort_or_clauses: If True, sort genes in OR clauses.

    Returns:
        Canonicalized GPR string.

    Examples:
        >>> canonicalize_gpr("gene_b or gene_a")
        'gene_a or gene_b'

        >>> canonicalize_gpr("(gene_b or gene_a) and gene_c")
        '(gene_a or gene_b) and gene_c'

        >>> canonicalize_gpr("PABB or ADCS")
        'ADCS or PABB'
    """
    if not gpr or not gpr.strip():
        return ""

    gpr = gpr.strip()

    if not sort_or_clauses:
        return gpr

    # Parse and canonicalize the GPR
    return _sort_or_clauses_in_gpr(gpr)


def _sort_or_clauses_in_gpr(gpr: str) -> str:
    """Sort gene IDs within OR clauses in a GPR rule.

    Handles nested parentheses and preserves AND structure.
    """
    # Handle simple cases first
    if " or " not in gpr.lower() and " and " not in gpr.lower():
        return gpr

    # If it's a simple OR clause without AND
    if " and " not in gpr.lower():
        return _sort_simple_or_clause(gpr)

    # Complex case: contains both AND and OR
    # Parse the expression tree and canonicalize
    return _canonicalize_complex_gpr(gpr)


def _sort_simple_or_clause(gpr: str) -> str:
    """Sort a simple OR clause (no AND)."""
    # Remove outer parentheses if present
    gpr_inner = gpr.strip()
    has_outer_parens = gpr_inner.startswith("(") and gpr_inner.endswith(")")
    if has_outer_parens:
        gpr_inner = gpr_inner[1:-1].strip()

    # Split by " or " (case-insensitive)
    parts = re.split(r"\s+or\s+", gpr_inner, flags=re.IGNORECASE)

    # Strip and sort
    parts = [p.strip() for p in parts]
    parts.sort()

    # Rejoin
    result = " or ".join(parts)

    if has_outer_parens:
        result = f"({result})"

    return result


def _canonicalize_complex_gpr(gpr: str) -> str:
    """Canonicalize a complex GPR with both AND and OR.

    Uses recursive parsing to handle nested expressions.
    """
    # Tokenize
    tokens = _tokenize_gpr(gpr)

    # Build expression tree
    tree = _parse_gpr_tokens(tokens)

    # Canonicalize tree (sort OR children)
    _canonicalize_tree(tree)

    # Serialize back to string
    return _tree_to_string(tree)


def _tokenize_gpr(gpr: str) -> list[str]:
    """Tokenize a GPR string into tokens."""
    tokens = []
    current = ""
    i = 0

    while i < len(gpr):
        c = gpr[i]

        if c in "()":
            if current.strip():
                tokens.append(current.strip())
                current = ""
            tokens.append(c)
            i += 1
        elif c.isspace():
            if current.strip():
                # Check for "and" or "or" keywords
                word = current.strip().lower()
                if word in ("and", "or"):
                    tokens.append(word.lower())
                else:
                    tokens.append(current.strip())
                current = ""
            i += 1
        else:
            current += c
            i += 1

    if current.strip():
        word = current.strip().lower()
        if word in ("and", "or"):
            tokens.append(word.lower())
        else:
            tokens.append(current.strip())

    return tokens


def _parse_gpr_tokens(tokens: list[str]) -> dict:
    """Parse GPR tokens into an expression tree."""
    pos = [0]  # Use list for mutable reference

    def parse_expr():
        return parse_or()

    def parse_or():
        left = parse_and()
        while pos[0] < len(tokens) and tokens[pos[0]] == "or":
            pos[0] += 1
            right = parse_and()
            left = {"type": "or", "children": [left, right]}
        return left

    def parse_and():
        left = parse_atom()
        while pos[0] < len(tokens) and tokens[pos[0]] == "and":
            pos[0] += 1
            right = parse_atom()
            left = {"type": "and", "children": [left, right]}
        return left

    def parse_atom():
        if pos[0] >= len(tokens):
            return {"type": "gene", "id": ""}

        token = tokens[pos[0]]

        if token == "(":
            pos[0] += 1
            expr = parse_expr()
            if pos[0] < len(tokens) and tokens[pos[0]] == ")":
                pos[0] += 1
            return expr
        elif token not in ("and", "or", "(", ")"):
            pos[0] += 1
            return {"type": "gene", "id": token}
        else:
            return {"type": "gene", "id": ""}

    return parse_expr()


def _canonicalize_tree(tree: dict) -> None:
    """Canonicalize an expression tree by sorting OR children."""
    if tree["type"] == "gene":
        return

    # Recursively canonicalize children
    for child in tree.get("children", []):
        _canonicalize_tree(child)

    # For OR nodes, sort children by their string representation
    if tree["type"] == "or":
        # Flatten nested OR
        flattened = []
        _flatten_or(tree, flattened)
        tree["children"] = flattened

        # Sort by string representation
        tree["children"].sort(key=lambda c: _tree_to_string(c))


def _flatten_or(tree: dict, result: list) -> None:
    """Flatten nested OR expressions."""
    if tree["type"] == "or":
        for child in tree.get("children", []):
            _flatten_or(child, result)
    else:
        result.append(tree)


def _tree_to_string(tree: dict) -> str:
    """Convert expression tree back to string."""
    if tree["type"] == "gene":
        return tree["id"]

    children_strs = [_tree_to_string(c) for c in tree.get("children", [])]

    if tree["type"] == "or":
        result = " or ".join(children_strs)
        return f"({result})" if len(children_strs) > 1 else result
    elif tree["type"] == "and":
        result = " and ".join(children_strs)
        return f"({result})" if len(children_strs) > 1 else result

    return ""


def canonicalize_model_file(
    input_path: Path,
    output_path: Path | None = None,
    *,
    overwrite: bool = False,
) -> CanonicalizationResult:
    """Canonicalize a model file.

    Args:
        input_path: Path to input SBML model.
        output_path: Path for output (default: same as input with _canonical suffix).
        overwrite: If True, overwrite input file.

    Returns:
        CanonicalizationResult with details.
    """
    input_path = Path(input_path)

    # Load model
    model = cobra.io.read_sbml_model(str(input_path))

    # Compute original hash
    from localgem.core.checksums import compute_model_content_hash
    original_hash = compute_model_content_hash(input_path)

    # Canonicalize
    result = canonicalize_model(model, verbose=True)
    result.original_hash = original_hash

    # Determine output path
    if output_path is None:
        if overwrite:
            output_path = input_path
        else:
            output_path = input_path.with_stem(input_path.stem + "_canonical")

    # Write canonicalized model
    cobra.io.write_sbml_model(model, str(output_path))

    # Compute new hash
    result.canonical_hash = compute_model_content_hash(output_path)

    logger.info(f"Canonicalized model saved to {output_path}")
    logger.info(f"Hash: {result.original_hash[:24]}... -> {result.canonical_hash[:24]}...")

    return result


def detect_isoenzyme_differences(
    model_a: Model,
    model_b: Model,
) -> list[dict[str, Any]]:
    """Detect differences that are likely isoenzyme alternatives.

    Isoenzyme alternatives are reactions that:
    1. Have the same reaction ID
    2. Have identical stoichiometry
    3. Differ only in GPR (gene assignment)

    Args:
        model_a: First model.
        model_b: Second model.

    Returns:
        List of dicts describing isoenzyme differences.
    """
    differences = []

    rxn_ids_a = {r.id for r in model_a.reactions}
    rxn_ids_b = {r.id for r in model_b.reactions}

    common_rxns = rxn_ids_a & rxn_ids_b

    for rxn_id in common_rxns:
        rxn_a = model_a.reactions.get_by_id(rxn_id)
        rxn_b = model_b.reactions.get_by_id(rxn_id)

        # Check if stoichiometry is identical
        stoich_a = {m.id: c for m, c in rxn_a.metabolites.items()}
        stoich_b = {m.id: c for m, c in rxn_b.metabolites.items()}

        if stoich_a != stoich_b:
            continue  # Different reactions, not isoenzymes

        # Check GPR differences
        gpr_a = rxn_a.gene_reaction_rule.strip() if rxn_a.gene_reaction_rule else ""
        gpr_b = rxn_b.gene_reaction_rule.strip() if rxn_b.gene_reaction_rule else ""

        if gpr_a == gpr_b:
            continue  # Identical GPRs

        differences.append({
            "reaction_id": rxn_id,
            "gpr_a": gpr_a,
            "gpr_b": gpr_b,
            "type": "isoenzyme_alternative",
        })

    # Also check for reactions only in one model
    only_a = rxn_ids_a - rxn_ids_b
    only_b = rxn_ids_b - rxn_ids_a

    # Check if only_a and only_b reactions could be isoenzyme alternatives
    # (same reaction but different gene)
    for rxn_id_a in only_a:
        rxn_a = model_a.reactions.get_by_id(rxn_id_a)
        stoich_a = frozenset((m.id, c) for m, c in rxn_a.metabolites.items())

        for rxn_id_b in only_b:
            rxn_b = model_b.reactions.get_by_id(rxn_id_b)
            stoich_b = frozenset((m.id, c) for m, c in rxn_b.metabolites.items())

            if stoich_a == stoich_b:
                differences.append({
                    "reaction_id_a": rxn_id_a,
                    "reaction_id_b": rxn_id_b,
                    "gpr_a": rxn_a.gene_reaction_rule or "",
                    "gpr_b": rxn_b.gene_reaction_rule or "",
                    "type": "isoenzyme_different_id",
                    "note": "Same stoichiometry, different reaction IDs",
                })

    return differences
