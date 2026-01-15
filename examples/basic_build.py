"""
LocalGEM Example: Basic Model Building

This example demonstrates basic usage of LocalGEM for building metabolic models
from protein FASTA inputs.
"""

from pathlib import Path
from localgem.pipelines import CarveMe

# Initialize pipeline
pipeline = CarveMe()

# Check if pipeline is available
if not pipeline.is_available():
    print("ERROR: CarveMe is not installed")
    print("Install with: pip install carveme")
    exit(1)

# Build model
fasta_file = Path("proteome.faa")
output_dir = Path("output/model")

print(f"Building model from {fasta_file}...")
result = pipeline.run(
    fasta=fasta_file,
    output_dir=output_dir,
    media="M9",
    threads=4,
)

if result.success:
    print(f"Model built successfully!")
    print(f"  Model path: {result.model_path}")
    print(f"  Runtime: {result.runtime_seconds:.1f}s")
    print(f"  Reactions: {result.model_stats['reactions']}")
    print(f"  Metabolites: {result.model_stats['metabolites']}")
    print(f"  Genes: {result.model_stats['genes']}")
else:
    print(f"ERROR: Model building failed: {result.error}")
