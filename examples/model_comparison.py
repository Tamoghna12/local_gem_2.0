"""
LocalGEM Example: Model Comparison

This example demonstrates how to compare two metabolic models and analyze
biological impact of differences.
"""

from pathlib import Path
from cobra.io import read_sbml_model
from localgem.compare import compare_models
from localgem.compare.biological_impact import analyze_biological_impact

# Load models
model_a = read_sbml_model("carveme_model.xml")
model_b = read_sbml_model("gapseq_model.xml")

print("Comparing models...")
print(f"  Model A: {len(model_a.reactions)} reactions")
print(f"  Model B: {len(model_b.reactions)} reactions")

# Basic comparison
diff = compare_models(model_a, model_b)

differing_reactions = diff.unique_reactions_a | diff.unique_reactions_b

print(f"\nStructural Similarity:")
print(f"  Jaccard: {diff.jaccard_reactions:.4f}")
print(f"  Core reactions: {len(diff.shared_reactions)}")
print(f"  Differing reactions: {len(differing_reactions)}")

# Biological impact analysis
if differing_reactions:
    print(f"\nAnalyzing biological impact of {len(differing_reactions)} reactions...")
    impact_report = analyze_biological_impact(
        model_a,
        differing_reactions,
        test_carbon_sources=True,
    )

    print(f"\nImpact Summary:")
    print(f"  Critical:    {len(impact_report.critical_impacts)}")
    print(f"  Significant: {len(impact_report.significant_impacts)}")
    print(f"  Moderate:    {len(impact_report.moderate_impacts)}")
    print(f"  Minimal:     {len(impact_report.minimal_impacts)}")

    if impact_report.critical_impacts:
        print(f"\nCRITICAL IMPACTS:")
        for impact in impact_report.critical_impacts:
            print(f"  {impact.reaction_id}: {impact.impact_summary}")

    if impact_report.significant_impacts:
        print(f"\nSIGNIFICANT IMPACTS:")
        for impact in impact_report.significant_impacts:
            print(f"  {impact.reaction_id}: {impact.impact_summary}")

    if impact_report.moderate_impacts:
        print(f"\nMODERATE IMPACTS:")
        for impact in impact_report.moderate_impacts:
            print(f"  {impact.reaction_id}: {impact.impact_summary}")

    # Save report
    from localgem.compare.biological_impact import save_impact_report

    save_impact_report(impact_report, Path("impact_report.txt"))
    print(f"\nReport saved to impact_report.txt")

else:
    print("\nModels are identical (Jaccard = 1.000)")
