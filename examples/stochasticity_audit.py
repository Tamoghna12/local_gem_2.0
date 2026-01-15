"""
LocalGEM Example: Stochasticity Audit

This example demonstrates how to run a stochasticity audit to detect
non-determinism in model reconstruction pipelines.
"""

from pathlib import Path
from localgem.audit import AuditRunner

# Initialize audit runner
runner = AuditRunner(
    pipeline="carveme",
    num_runs=10,
    threads=4,
    media="M9",
)

# Run audit
input_file = Path("proteome.faa")
output_dir = Path("audit_results")

print(f"Running stochasticity audit...")
print(f"  Input: {input_file}")
print(f"  Pipeline: carveme")
print(f"  Runs: 10")
print(f"  Output: {output_dir}")

result = runner.run(
    input_file=input_file,
    output_dir=output_dir,
    skip_phenotypes=False,  # Test growth predictions
)

# Print summary
print("\n" + "=" * 50)
print("AUDIT RESULTS")
print("=" * 50)

if result.is_deterministic:
    print("\n✓ DETERMINISTIC: All runs produced identical models")
    print(f"  Unique hashes: {result.unique_hashes}")
else:
    print(f"\n✗ NON-DETERMINISTIC: {result.unique_hashes} unique models")
    print(f"  Jaccard mean: {result.jaccard_mean:.4f}")
    print(f"  Flickering reactions: {len(result.flickering_reactions)}")
    print(f"  Flickering percentage: {result.flickering_percentage:.2f}%")

if result.phenotype_impact:
    print("\n⚠ PHENOTYPE IMPACT DETECTED")
    print("  Growth predictions vary across runs for:")
    for media in sorted(result.flickering_phenotypes):
        print(f"    - {media}")
else:
    print("\n✓ NO PHENOTYPE IMPACT")
    print("  All models predict identical growth phenotypes")

# Save reports
from localgem.audit.reporters import (
    MarkdownReporter,
    JSONReporter,
    CSVReporter,
)

MarkdownReporter.save(result, output_dir / "audit_report.md")
JSONReporter.save(result, output_dir / "audit_results.json")
CSVReporter.save(result, output_dir / "audit_summary.csv")

print(f"\nReports saved to {output_dir}")
