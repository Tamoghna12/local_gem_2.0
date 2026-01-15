"""Additional model validation checks beyond MEMOTE."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import cobra
from cobra import Model

from localgem.core.logging import get_logger

logger = get_logger(__name__)


@dataclass
class CheckResult:
    """Result of a single check."""

    name: str
    passed: bool
    message: str
    severity: Literal["error", "warning", "info"] = "error"
    data: dict[str, Any] | None = None


def run_checks(
    model: Model | Path,
    checks: list[str] | None = None,
) -> list[CheckResult]:
    """Run validation checks on a model.

    Args:
        model: COBRApy model or path to model file.
        checks: List of check names to run. If None, runs all checks.

    Returns:
        List of CheckResult objects.
    """
    if isinstance(model, Path):
        model = cobra.io.read_sbml_model(str(model))

    available_checks = {
        "model_loads": check_model_loads,
        "fba_feasible": check_fba_feasible,
        "objective_nonzero": check_objective_nonzero,
        "no_energy_generating_cycles": check_no_egc,
        "no_dead_end_metabolites": check_no_dead_ends,
        "has_exchange_reactions": check_has_exchanges,
        "has_biomass": check_has_biomass,
        "mass_balance": check_mass_balance,
        "charge_balance": check_charge_balance,
    }

    checks_to_run = checks or list(available_checks.keys())
    results = []

    for check_name in checks_to_run:
        if check_name in available_checks:
            try:
                result = available_checks[check_name](model)
                results.append(result)
            except Exception as e:
                results.append(CheckResult(
                    name=check_name,
                    passed=False,
                    message=f"Check failed with error: {e}",
                    severity="error",
                ))
        else:
            logger.warning(f"Unknown check: {check_name}")

    return results


def check_model_loads(model: Model) -> CheckResult:
    """Check that the model loads successfully.

    This is a basic sanity check that the model object is valid.
    """
    try:
        # Model already loaded, just verify basic properties
        n_rxn = len(model.reactions)
        n_met = len(model.metabolites)
        n_gene = len(model.genes)

        return CheckResult(
            name="model_loads",
            passed=True,
            message=f"Model loaded: {n_rxn} reactions, {n_met} metabolites, {n_gene} genes",
            severity="info",
            data={"reactions": n_rxn, "metabolites": n_met, "genes": n_gene},
        )
    except Exception as e:
        return CheckResult(
            name="model_loads",
            passed=False,
            message=f"Model failed to load: {e}",
        )


def check_fba_feasible(model: Model) -> CheckResult:
    """Check that FBA produces a feasible solution."""
    try:
        solution = model.optimize()

        if solution.status == "optimal":
            return CheckResult(
                name="fba_feasible",
                passed=True,
                message=f"FBA feasible with objective value: {solution.objective_value:.4f}",
                severity="info",
                data={"objective_value": solution.objective_value},
            )
        else:
            return CheckResult(
                name="fba_feasible",
                passed=False,
                message=f"FBA status: {solution.status}",
                severity="error",
            )
    except Exception as e:
        return CheckResult(
            name="fba_feasible",
            passed=False,
            message=f"FBA failed: {e}",
        )


def check_objective_nonzero(model: Model) -> CheckResult:
    """Check that the objective function produces a nonzero value."""
    try:
        solution = model.optimize()

        if solution.status != "optimal":
            return CheckResult(
                name="objective_nonzero",
                passed=False,
                message=f"Cannot check objective: FBA status is {solution.status}",
            )

        if abs(solution.objective_value) > 1e-6:
            return CheckResult(
                name="objective_nonzero",
                passed=True,
                message=f"Objective value: {solution.objective_value:.6f}",
                severity="info",
            )
        else:
            return CheckResult(
                name="objective_nonzero",
                passed=False,
                message="Objective value is zero or near-zero (blocked)",
                severity="error",
            )
    except Exception as e:
        return CheckResult(
            name="objective_nonzero",
            passed=False,
            message=f"Check failed: {e}",
        )


def check_no_egc(model: Model) -> CheckResult:
    """Check for energy-generating cycles (EGC).

    These are thermodynamically infeasible reaction cycles that
    produce ATP or other energy metabolites without input.
    """
    try:
        # Close all exchanges
        with model:
            for reaction in model.exchanges:
                reaction.bounds = (0, 0)

            # Try to produce ATP
            atp_ids = ["atp_c", "ATP_c", "atp[c]"]
            atp_met = None
            for atp_id in atp_ids:
                if atp_id in model.metabolites:
                    atp_met = model.metabolites.get_by_id(atp_id)
                    break

            if atp_met is None:
                return CheckResult(
                    name="no_energy_generating_cycles",
                    passed=True,
                    message="ATP metabolite not found; cannot check for EGC",
                    severity="info",
                )

            # Create demand reaction for ATP
            demand_rxn = cobra.Reaction("DM_atp_check")
            demand_rxn.add_metabolites({atp_met: -1})
            demand_rxn.bounds = (0, 1000)
            model.add_reactions([demand_rxn])
            model.objective = demand_rxn

            solution = model.optimize()

            if solution.status == "optimal" and solution.objective_value > 1e-6:
                return CheckResult(
                    name="no_energy_generating_cycles",
                    passed=False,
                    message=f"Energy-generating cycle detected: {solution.objective_value:.4f} ATP/flux",
                    severity="warning",
                )
            else:
                return CheckResult(
                    name="no_energy_generating_cycles",
                    passed=True,
                    message="No energy-generating cycles detected",
                    severity="info",
                )

    except Exception as e:
        return CheckResult(
            name="no_energy_generating_cycles",
            passed=False,
            message=f"Check failed: {e}",
            severity="warning",
        )


def check_no_dead_ends(model: Model) -> CheckResult:
    """Check for dead-end metabolites."""
    dead_ends = []

    for metabolite in model.metabolites:
        producing = [r for r in metabolite.reactions if metabolite in r.products]
        consuming = [r for r in metabolite.reactions if metabolite in r.reactants]

        # A dead-end has no production or no consumption
        if len(producing) == 0 or len(consuming) == 0:
            dead_ends.append(metabolite.id)

    if dead_ends:
        return CheckResult(
            name="no_dead_end_metabolites",
            passed=False,
            message=f"{len(dead_ends)} dead-end metabolites found",
            severity="warning",
            data={"dead_ends": dead_ends[:20]},  # Limit to first 20
        )
    else:
        return CheckResult(
            name="no_dead_end_metabolites",
            passed=True,
            message="No dead-end metabolites",
            severity="info",
        )


def check_has_exchanges(model: Model) -> CheckResult:
    """Check that model has exchange reactions."""
    exchanges = [r for r in model.reactions if r.id.startswith("EX_")]

    if len(exchanges) >= 10:
        return CheckResult(
            name="has_exchange_reactions",
            passed=True,
            message=f"{len(exchanges)} exchange reactions found",
            severity="info",
        )
    elif len(exchanges) > 0:
        return CheckResult(
            name="has_exchange_reactions",
            passed=True,
            message=f"Only {len(exchanges)} exchange reactions (may be insufficient)",
            severity="warning",
        )
    else:
        return CheckResult(
            name="has_exchange_reactions",
            passed=False,
            message="No exchange reactions found",
            severity="error",
        )


def check_has_biomass(model: Model) -> CheckResult:
    """Check that model has a biomass reaction."""
    biomass_patterns = ["biomass", "growth", "bio1"]

    for reaction in model.reactions:
        rxn_lower = reaction.id.lower()
        for pattern in biomass_patterns:
            if pattern in rxn_lower:
                return CheckResult(
                    name="has_biomass",
                    passed=True,
                    message=f"Biomass reaction found: {reaction.id}",
                    severity="info",
                )

    return CheckResult(
        name="has_biomass",
        passed=False,
        message="No biomass reaction found",
        severity="error",
    )


def check_mass_balance(model: Model) -> CheckResult:
    """Check for mass-unbalanced reactions."""
    unbalanced = []

    for reaction in model.reactions:
        # Skip exchange and demand reactions
        if len(reaction.metabolites) <= 1:
            continue

        balance = reaction.check_mass_balance()
        if balance:
            unbalanced.append((reaction.id, balance))

    if unbalanced:
        return CheckResult(
            name="mass_balance",
            passed=False,
            message=f"{len(unbalanced)} reactions with mass imbalance",
            severity="warning",
            data={"unbalanced": unbalanced[:10]},
        )
    else:
        return CheckResult(
            name="mass_balance",
            passed=True,
            message="All reactions are mass balanced",
            severity="info",
        )


def check_gpr_coverage(model: Model) -> CheckResult:
    """Check the coverage of Gene-Protein-Reaction (GPR) rules."""
    rxns_with_gpr = [r for r in model.reactions if r.gene_reaction_rule and r.gene_reaction_rule.strip()]
    total_rxns = len(model.reactions)
    
    coverage = (len(rxns_with_gpr) / total_rxns) * 100.0 if total_rxns > 0 else 0.0
    
    return CheckResult(
        name="gpr_coverage",
        passed=coverage > 70.0,
        message=f"GPR coverage: {coverage:.1f}% ({len(rxns_with_gpr)}/{total_rxns} reactions)",
        severity="info" if coverage > 70.0 else "warning",
        data={"coverage_pct": coverage, "with_gpr": len(rxns_with_gpr), "total": total_rxns}
    )


def generate_quality_score(
    model: Model | Path,
    memote_score: float | None = None,
) -> dict[str, Any]:
    """Generate a composite quality score (0-100) for the model.

    Aggregates results from basic checks and optional MEMOTE scoring.

    Scoring Weights:
    - FBA Feasibility: 20 pts (Critical)
    - Biomass Presence: 20 pts (Critical)
    - GPR Coverage: 10 pts
    - Mass/Charge Balance: 20 pts
    - Dead-end Metabolites: 10 pts
    - MEMOTE Score: 20 pts (if available)
    """
    if isinstance(model, Path):
        model = cobra.io.read_sbml_model(str(model))

    scores = {}
    max_scores = {}

    # 1. Critical Checks (FBA & Biomass)
    fba_check = check_fba_feasible(model)
    scores["fba"] = 20.0 if fba_check.passed else 0.0
    max_scores["fba"] = 20.0

    bio_check = check_has_biomass(model)
    scores["biomass"] = 20.0 if bio_check.passed else 0.0
    max_scores["biomass"] = 20.0

    # 2. Annotation (GPR)
    gpr_check = check_gpr_coverage(model)
    scores["gpr_coverage"] = (gpr_check.data["coverage_pct"] / 100.0) * 10.0
    max_scores["gpr_coverage"] = 10.0

    # 3. Consistency Checks (Balance)
    mass_check = check_mass_balance(model)
    charge_check = check_charge_balance(model)
    
    if mass_check.passed:
        scores["mass_balance"] = 10.0
    else:
        scores["mass_balance"] = 0.0
    max_scores["mass_balance"] = 10.0

    if charge_check.passed:
        scores["charge_balance"] = 10.0
    else:
        scores["charge_balance"] = 0.0
    max_scores["charge_balance"] = 10.0

    # 4. Connectivity (Dead ends)
    dead_end_check = check_no_dead_ends(model)
    if dead_end_check.passed:
        scores["connectivity"] = 10.0
    else:
        scores["connectivity"] = 5.0
    max_scores["connectivity"] = 10.0

    # 5. MEMOTE
    if memote_score is not None:
        scores["memote"] = (memote_score / 100.0) * 20.0
        max_scores["memote"] = 20.0
    
    # Calculate Total
    total_raw = sum(scores.values())
    total_max = sum(max_scores.values())
    
    # Normalize to 100
    final_score = (total_raw / total_max) * 100.0 if total_max > 0 else 0.0

    return {
        "total_score": round(final_score, 1),
        "components": scores,
        "max_scores": max_scores,
        "details": {
            "fba_feasible": fba_check.passed,
            "biomass_found": bio_check.passed,
            "gpr_coverage_pct": gpr_check.data["coverage_pct"],
            "mass_balance_passed": mass_check.passed,
            "charge_balance_passed": charge_check.passed,
            "dead_ends_passed": dead_end_check.passed,
            "memote_raw": memote_score,
        }
    }
