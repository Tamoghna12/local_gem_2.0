"""Biological impact analysis for reaction differences.

This module translates reaction-level differences between models into
biologically meaningful phenotype impacts, such as:
- Growth feasibility on minimal medium
- Carbon source utilization
- Amino acid auxotrophy

The goal is to convert cryptic reaction IDs into statements like:
"Model A can grow on glucose, Model B cannot."
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from cobra import Model, Reaction


class ImpactSeverity(Enum):
    """Severity level of a reaction's phenotype impact."""

    CRITICAL = "critical"  # Affects growth on minimal medium (essential)
    SIGNIFICANT = "significant"  # Growth possible but rate reduced > 1%
    MODERATE = "moderate"  # Affects specific carbon source utilization
    MINIMAL = "minimal"  # Minor or redundant impact (< 1% change)
    UNKNOWN = "unknown"  # Could not determine impact


@dataclass
class ReactionImpact:
    """Impact assessment for a single reaction."""

    reaction_id: str
    reaction_name: str
    subsystem: str | None
    equation: str

    # Phenotype impact
    severity: ImpactSeverity
    affects_growth: bool
    growth_with: float | None  # Objective value with reaction
    growth_without: float | None  # Objective value without reaction
    growth_change_pct: float | None  # Percentage change in growth

    # Carbon source impact
    affected_carbon_sources: list[str] = field(default_factory=list)

    # Human-readable summary
    impact_summary: str = ""

    def to_dict(self) -> dict:
        """Convert to dictionary for serialization."""
        return {
            "reaction_id": self.reaction_id,
            "reaction_name": self.reaction_name,
            "subsystem": self.subsystem,
            "equation": self.equation,
            "severity": self.severity.value,
            "affects_growth": self.affects_growth,
            "growth_with": self.growth_with,
            "growth_without": self.growth_without,
            "growth_change_pct": self.growth_change_pct,
            "affected_carbon_sources": self.affected_carbon_sources,
            "impact_summary": self.impact_summary,
        }


@dataclass
class BiologicalImpactReport:
    """Complete biological impact analysis report."""

    model_name: str
    n_reactions_analyzed: int
    impacts: list[ReactionImpact] = field(default_factory=list)

    @property
    def critical_impacts(self) -> list[ReactionImpact]:
        """Get reactions with critical impact."""
        return [i for i in self.impacts if i.severity == ImpactSeverity.CRITICAL]

    @property
    def significant_impacts(self) -> list[ReactionImpact]:
        """Get reactions with significant quantitative impact."""
        return [i for i in self.impacts if i.severity == ImpactSeverity.SIGNIFICANT]

    @property
    def moderate_impacts(self) -> list[ReactionImpact]:
        """Get reactions with moderate impact."""
        return [i for i in self.impacts if i.severity == ImpactSeverity.MODERATE]

    @property
    def minimal_impacts(self) -> list[ReactionImpact]:
        """Get reactions with minimal impact."""
        return [i for i in self.impacts if i.severity == ImpactSeverity.MINIMAL]

    def to_text(self) -> str:
        """Generate human-readable text report."""
        lines = [
            "BIOLOGICAL IMPACT ANALYSIS",
            "=" * 50,
            f"Model: {self.model_name}",
            f"Reactions analyzed: {self.n_reactions_analyzed}",
            "",
        ]

        # Critical impacts
        if self.critical_impacts:
            lines.extend([
                "CRITICAL IMPACT (Essential for growth):",
                "-" * 40,
            ])
            for impact in self.critical_impacts:
                lines.extend([
                    f"{impact.reaction_id} ({impact.reaction_name})",
                    f"  Subsystem: {impact.subsystem or 'Unknown'}",
                    f"  Equation: {impact.equation[:60]}{'...' if len(impact.equation) > 60 else ''}",
                    f"  Impact: {impact.impact_summary}",
                ])
                if impact.growth_with is not None and impact.growth_without is not None:
                    lines.append(
                        f"  Growth: {impact.growth_with:.4f} -> {impact.growth_without:.4f} "
                        f"({impact.growth_change_pct:+.1f}%)" if impact.growth_change_pct else ""
                    )
                lines.append("")
            lines.append("")

        # Significant impacts (Quantitative)
        if self.significant_impacts:
            lines.extend([
                "SIGNIFICANT IMPACT (Growth rate reduced > 1%):",
                "-" * 40,
            ])
            for impact in self.significant_impacts:
                lines.extend([
                    f"{impact.reaction_id} ({impact.reaction_name})",
                    f"  Subsystem: {impact.subsystem or 'Unknown'}",
                    f"  Impact: {impact.impact_summary}",
                ])
                if impact.growth_with is not None and impact.growth_without is not None:
                    lines.append(
                        f"  Growth: {impact.growth_with:.4f} -> {impact.growth_without:.4f} "
                        f"({impact.growth_change_pct:+.1f}%)"
                    )
                lines.append("")
            lines.append("")

        # Moderate impacts
        if self.moderate_impacts:
            lines.extend([
                "MODERATE IMPACT (affects carbon utilization):",
                "-" * 40,
            ])
            for impact in self.moderate_impacts:
                lines.extend([
                    f"{impact.reaction_id} ({impact.reaction_name})",
                    f"  Subsystem: {impact.subsystem or 'Unknown'}",
                    f"  Impact: {impact.impact_summary}",
                ])
                if impact.affected_carbon_sources:
                    lines.append(f"  Affected sources: {', '.join(impact.affected_carbon_sources)}")
                lines.append("")
            lines.append("")

        # Minimal impacts
        if self.minimal_impacts:
            lines.extend([
                "MINIMAL IMPACT (redundant pathways exist):",
                "-" * 40,
            ])
            for impact in self.minimal_impacts:
                lines.append(f"{impact.reaction_id}: {impact.impact_summary}")
            lines.append("")

        # Summary
        lines.extend([
            "SUMMARY",
            "-" * 40,
            f"Critical:    {len(self.critical_impacts)}",
            f"Significant: {len(self.significant_impacts)}",
            f"Moderate:    {len(self.moderate_impacts)}",
            f"Minimal:     {len(self.minimal_impacts)}",
        ])

        return "\n".join(lines)


# Common carbon sources to test (BiGG IDs)
COMMON_CARBON_SOURCES = [
    ("glc__D_e", "glucose"),
    ("fru_e", "fructose"),
    ("sucr_e", "sucrose"),
    ("lac__D_e", "lactate"),
    ("ac_e", "acetate"),
    ("pyr_e", "pyruvate"),
    ("glyc_e", "glycerol"),
    ("xyl__D_e", "xylose"),
    ("arab__L_e", "arabinose"),
    ("man_e", "mannose"),
    ("gal_e", "galactose"),
    ("malt_e", "maltose"),
    ("tre_e", "trehalose"),
    ("rib__D_e", "ribose"),
    ("cellb_e", "cellobiose"),
    ("succ_e", "succinate"),
    ("fum_e", "fumarate"),
    ("mal__L_e", "malate"),
    ("cit_e", "citrate"),
    ("etoh_e", "ethanol"),
    ("for_e", "formate"),
    ("gly_e", "glycine"),
    ("ala__L_e", "alanine"),
    ("ser__L_e", "serine"),
]


def _get_reaction_equation(rxn: Reaction) -> str:
    """Get human-readable reaction equation."""
    try:
        return rxn.reaction
    except Exception:
        return "Unable to generate equation"


def _knockout_and_test_growth(model: Model, reaction_id: str) -> tuple[float | None, str]:
    """Knock out a reaction and test growth.

    Returns:
        Tuple of (objective_value or None if infeasible, status string)
    """

    # Create a copy to avoid modifying original
    test_model = model.copy()

    try:
        rxn = test_model.reactions.get_by_id(reaction_id)
        rxn.knock_out()
    except KeyError:
        return None, "reaction_not_found"

    try:
        solution = test_model.optimize()
        if solution.status == "optimal":
            return solution.objective_value, "optimal"
        else:
            return None, solution.status
    except Exception as e:
        return None, f"error: {str(e)}"


def find_exchange_for_metabolite(model: Model, met_id_pattern: str, common_name: str) -> str | None:
    """Find an exchange reaction for a metabolite across namespaces.
    
    Args:
        model: COBRApy model
        met_id_pattern: BiGG ID (e.g. 'glc__D_e')
        common_name: Common name to search for (e.g. 'glucose')
        
    Returns:
        The ID of the exchange reaction, or None if not found.
    """
    # 1. Try direct BiGG-style ID match
    for ex_id in [f"EX_{met_id_pattern}", f"EX_{met_id_pattern.replace('_e', '(e)')}"]:
        if ex_id in model.reactions:
            return ex_id

    # 2. Try searching by metabolite name (Case-insensitive)
    for met in model.metabolites:
        name = (met.name or "").lower()
        if common_name.lower() in name or name == common_name.lower():
            # Find an exchange reaction for this metabolite
            for rxn in met.reactions:
                if len(rxn.metabolites) == 1 and rxn.boundary:
                    return rxn.id

    # 3. Try common namespace patterns (ModelSEED cpdXXXXX, MetaNetX MNXMXXX)
    # This is a fallback for common metabolites if names aren't set
    namespace_fallbacks = {
        # Essentials
        "o2_e": ["cpd00007", "MNXM4"],
        "h2o_e": ["cpd00001", "MNXM2"],
        "nh4_e": ["cpd00013", "MNXM15"],
        "pi_e": ["cpd00009", "MNXM9"],
        "so4_e": ["cpd00048", "MNXM44"],
        "h_e": ["cpd00067", "MNXM1"],
        
        # Carbon Sources
        "glc__D_e": ["cpd00027", "MNXM41"],
        "fru_e": ["cpd00082", "MNXM84"],
        "sucr_e": ["cpd00076", "MNXM106"],
        "ac_e": ["cpd00029", "MNXM1"],
        "lac__D_e": ["cpd00226", "MNXM225"],
        "lac__L_e": ["cpd00159", "MNXM1108"],
        "pyr_e": ["cpd00020", "MNXM23"],
        "glyc_e": ["cpd00100", "MNXM108"],
        "xyl__D_e": ["cpd00154", "MNXM165"],
        "arab__L_e": ["cpd00224", "MNXM732"],
        "man_e": ["cpd00087", "MNXM115"],
        "gal_e": ["cpd00108", "MNXM109"],
        "malt_e": ["cpd00179", "MNXM199"],
        "tre_e": ["cpd00258", "MNXM349"],
        "rib__D_e": ["cpd00105", "MNXM105"],
        "succ_e": ["cpd00036", "MNXM36"],
        "fum_e": ["cpd00106", "MNXM106"],
        "mal__L_e": ["cpd00130", "MNXM130"],
        "cit_e": ["cpd00137", "MNXM137"],
        "etoh_e": ["cpd00314", "MNXM380"],
        "for_e": ["cpd00011", "MNXM11"],
    }
    
    if met_id_pattern in namespace_fallbacks:
        for alt_id in namespace_fallbacks[met_id_pattern]:
            for met in model.metabolites:
                if alt_id in met.id:
                    for rxn in met.reactions:
                        if len(rxn.metabolites) == 1 and rxn.boundary:
                            return rxn.id
                            
    return None


def _test_carbon_source_utilization(
    model: Model,
    reaction_id: str,
    carbon_sources: list[tuple[str, str]] | None = None,
) -> list[str]:
    """Test which carbon sources are affected by a reaction knockout."""
    if carbon_sources is None:
        carbon_sources = COMMON_CARBON_SOURCES

    affected = []
    
    # Pre-find essentials to ensure base growth
    essentials = [
        ("o2_e", "oxygen"),
        ("h2o_e", "water"),
        ("nh4_e", "ammonium"),
        ("pi_e", "phosphate"),
        ("so4_e", "sulfate")
    ]
    essential_exchanges = []
    for eid, ename in essentials:
        found = find_exchange_for_metabolite(model, eid, ename)
        if found:
            essential_exchanges.append(found)

    for met_id, name in carbon_sources:
        # Find the exchange for this carbon source
        ex_id = find_exchange_for_metabolite(model, met_id, name)
        if not ex_id:
            continue

        test_model = model.copy()

        # Close all exchange reactions
        for rxn in test_model.exchanges:
            rxn.lower_bound = 0

        # Open the specific carbon source and found essentials
        try:
            test_model.reactions.get_by_id(ex_id).lower_bound = -10
            for ess_ex in essential_exchanges:
                test_model.reactions.get_by_id(ess_ex).lower_bound = -1000
        except Exception:
            continue

        # Test growth
        try:
            sol_orig = test_model.optimize()
            if sol_orig.status != "optimal" or sol_orig.objective_value < 0.01:
                continue
                
            # Knock out and re-test
            test_model.reactions.get_by_id(reaction_id).knock_out()
            sol_ko = test_model.optimize()
            if sol_ko.status != "optimal" or sol_ko.objective_value < 0.01:
                affected.append(name)
        except Exception:
            continue

    return affected


def analyze_reaction_impact(
    model: Model,
    reaction_id: str,
    test_carbon_sources: bool = True,
) -> ReactionImpact:
    """Analyze the biological impact of a single reaction.

    Args:
        model: COBRApy model containing the reaction
        reaction_id: ID of the reaction to analyze
        test_carbon_sources: Whether to test carbon source utilization

    Returns:
        ReactionImpact with detailed analysis
    """
    try:
        rxn = model.reactions.get_by_id(reaction_id)
    except KeyError:
        return ReactionImpact(
            reaction_id=reaction_id,
            reaction_name="Unknown",
            subsystem=None,
            equation="",
            severity=ImpactSeverity.UNKNOWN,
            affects_growth=False,
            growth_with=None,
            growth_without=None,
            growth_change_pct=None,
            impact_summary=f"Reaction {reaction_id} not found in model",
        )

    # Get reaction metadata
    rxn_name = rxn.name or reaction_id
    subsystem = getattr(rxn, "subsystem", None)
    equation = _get_reaction_equation(rxn)

    # Test growth on minimal medium
    try:
        sol_orig = model.optimize()
        growth_with = sol_orig.objective_value if sol_orig.status == "optimal" else None
    except Exception:
        growth_with = None

    growth_without, ko_status = _knockout_and_test_growth(model, reaction_id)

    # Calculate growth change
    growth_change_pct = None
    if growth_with is not None and growth_without is not None and growth_with > 0:
        growth_change_pct = ((growth_without - growth_with) / growth_with) * 100

    # Determine severity
    affects_growth = False
    if growth_with is not None and growth_with > 0.01:
        if growth_without is None or growth_without < 0.01:
            affects_growth = True
            severity = ImpactSeverity.CRITICAL
            impact_summary = "ESSENTIAL: Knockout eliminates growth"
        elif growth_change_pct is not None and growth_change_pct < -99.0:
            affects_growth = True
            severity = ImpactSeverity.CRITICAL
            impact_summary = "ESSENTIAL: Growth reduced by >99%"
        elif growth_change_pct is not None and growth_change_pct < -1.0:
            # Detect quantitative difference (e.g. 0.85 -> 0.42)
            affects_growth = True
            severity = ImpactSeverity.SIGNIFICANT
            impact_summary = f"SIGNIFICANT: Growth rate reduced by {abs(growth_change_pct):.1f}%"
        elif growth_change_pct is not None and growth_change_pct < -10:
            # Fallback for old logic, though covered above
            severity = ImpactSeverity.MODERATE
            impact_summary = f"MODERATE: Growth reduced by {abs(growth_change_pct):.1f}%"
        else:
            severity = ImpactSeverity.MINIMAL
            impact_summary = "MINIMAL: Redundant pathway or negligible impact (<1%)"
    else:
        severity = ImpactSeverity.UNKNOWN
        impact_summary = "Model does not grow on default medium"

    # Test carbon source utilization
    affected_carbon_sources = []
    if test_carbon_sources and severity != ImpactSeverity.CRITICAL:
        affected_carbon_sources = _test_carbon_source_utilization(model, reaction_id)
        if affected_carbon_sources:
            if severity == ImpactSeverity.MINIMAL:
                severity = ImpactSeverity.MODERATE
            impact_summary = f"Affects utilization of: {', '.join(affected_carbon_sources)}"

    return ReactionImpact(
        reaction_id=reaction_id,
        reaction_name=rxn_name,
        subsystem=subsystem,
        equation=equation,
        severity=severity,
        affects_growth=affects_growth,
        growth_with=growth_with,
        growth_without=growth_without,
        growth_change_pct=growth_change_pct,
        affected_carbon_sources=affected_carbon_sources,
        impact_summary=impact_summary,
    )


def analyze_biological_impact(
    model: Model,
    reaction_ids: set[str] | list[str],
    test_carbon_sources: bool = True,
    progress_callback: callable = None,
) -> BiologicalImpactReport:
    """Analyze biological impact of multiple reactions.

    Args:
        model: COBRApy model to analyze
        reaction_ids: Set of reaction IDs to analyze (e.g., flickering reactions)
        test_carbon_sources: Whether to test carbon source utilization
        progress_callback: Optional callback(current, total) for progress

    Returns:
        BiologicalImpactReport with all analyses
    """
    reaction_ids = list(reaction_ids)
    impacts = []

    for i, rxn_id in enumerate(reaction_ids):
        if progress_callback:
            progress_callback(i + 1, len(reaction_ids))

        impact = analyze_reaction_impact(
            model,
            rxn_id,
            test_carbon_sources=test_carbon_sources,
        )
        impacts.append(impact)

    # Sort by severity
    severity_order = {
        ImpactSeverity.CRITICAL: 0,
        ImpactSeverity.MODERATE: 1,
        ImpactSeverity.MINIMAL: 2,
        ImpactSeverity.UNKNOWN: 3,
    }
    impacts.sort(key=lambda x: severity_order.get(x.severity, 99))

    return BiologicalImpactReport(
        model_name=model.id or "Unknown",
        n_reactions_analyzed=len(reaction_ids),
        impacts=impacts,
    )


def save_impact_report(report: BiologicalImpactReport, output_path: Path) -> None:
    """Save impact report to file.

    Args:
        report: The report to save
        output_path: Path to save (extension determines format)
    """
    import json

    if output_path.suffix == ".json":
        data = {
            "model_name": report.model_name,
            "n_reactions_analyzed": report.n_reactions_analyzed,
            "impacts": [i.to_dict() for i in report.impacts],
            "summary": {
                "critical": len(report.critical_impacts),
                "significant": len(report.significant_impacts),
                "moderate": len(report.moderate_impacts),
                "minimal": len(report.minimal_impacts),
            },
        }
        output_path.write_text(json.dumps(data, indent=2))
    else:
        output_path.write_text(report.to_text())
