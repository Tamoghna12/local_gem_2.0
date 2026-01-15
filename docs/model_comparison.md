# Model Comparison Guide

LocalGEM provides sophisticated tools for comparing metabolic models from different pipelines or reconstruction runs, translating cryptic reaction differences into biologically meaningful statements.

## Why Model Comparison Matters

When comparing two metabolic models, cryptic differences like:
- Different reaction IDs (e.g., `ANSN` vs `ANS2`)
- Alternative transport systems
- Pathway variants

are difficult to interpret without context. LocalGEM's comparison tools:
- Quantify structural similarity (Jaccard)
- Identify core vs. differing reactions
- **Translate reaction differences into phenotype impacts** (growth, carbon utilization)
- Classify impact severity (critical, moderate, minimal)

## Quick Start

### Basic Model Comparison

```bash
localgem compare \
    --model-a carveme_model.xml \
    --model-b gapseq_model.xml \
    --output comparison_report/
```

This generates:
- `comparison_report.json`: Structured difference data
- `summary.txt`: Human-readable summary

### Biological Impact Analysis

Understand how specific reactions affect the model:

```bash
localgem compare-impact \
    --model model.xml \
    --reactions ANSN,ANS2,EX_glc__D_e \
    --output impact_report/
```

Output includes:
- **Critical**: Reactions essential for growth on minimal medium
- **Moderate**: Reactions affecting specific carbon source utilization
- **Minimal**: Reactions with redundant pathways (no phenotype impact)

## Comparison Metrics

### 1. Structural Similarity

#### Jaccard Similarity

Measures reaction set overlap: `|A ∩ B| / |A ∪ B|`

| Score | Interpretation |
|--------|----------------|
| 1.000 | Identical reaction sets |
| ≥ 0.999 | Near-identical (1-2 differences) |
| ≥ 0.990 | Highly similar (minor differences) |
| ≥ 0.950 | Moderately similar |
| < 0.950 | Significantly different |

#### Core vs. Differing Reactions

- **Core reactions**: Present in both models (shared metabolic network)
- **Differing reactions**: Present in only one model

### 2. Functional Impact

LocalGEM translates reaction differences into biological consequences:

#### Impact Severity Classification

| Severity | Description | Example |
|----------|-------------|----------|
| **Critical** | Reaction essential for growth on minimal medium | Biomass precursor synthesis |
| **Moderate** | Affects specific carbon source utilization | Alternative transporters |
| **Minimal** | No observable phenotype impact | Isoenzyme alternatives |

#### Phenotype Testing

For each differing reaction, LocalGEM:
1. Knocks out the reaction in a copy of the model
2. Tests growth on minimal medium (glucose)
3. Tests 24 carbon sources for utilization changes
4. Classifies impact based on growth differences

## Worked Examples

### Example 1: Isoenzyme Alternatives

**Scenario**: CarveMe produces model with `ANSN`, gapseq produces model with `ANS2`

**Analysis**:
```python
Impact Analysis:
  Reaction: ANSN (Anthranilate synthase, NH3-utilizing)
  Severity: MINIMAL
  Impact: Redundant pathway exists

  Reaction: ANS2 (Anthranilate synthase 2)
  Severity: MINIMAL
  Impact: Redundant pathway exists

Interpretation:
  Both reactions catalyze the same step in tryptophan biosynthesis.
  The choice between ANSN and ANS2 is inconsequential for phenotype predictions.
  All growth predictions will be identical.
```

**Action**: Accept either model. Variance is biologically inconsequential.

### Example 2: Different Transporters

**Scenario**: Model A includes `EX_glc__D_e`, Model B includes `EX_glc__D_e_reverse`

**Analysis**:
```python
Impact Analysis:
  Reaction: EX_glc__D_e (Glucose exchange)
  Severity: MODERATE
  Impact: Affects utilization of glucose

  Reaction: EX_glc__D_e_reverse (Glucose exchange, reversible)
  Severity: MODERATE
  Impact: Affects utilization of glucose

Phenotype Testing:
  Original model: Can grow on glucose (objective = 0.876)
  After EX_glc__D_e knockout: Cannot grow on glucose (objective = 0.0)
  After EX_glc__D_e_reverse knockout: Can grow on glucose (objective = 0.876)

Interpretation:
  Both reactions enable glucose utilization, but directionality differs.
  Model B allows glucose export, which may affect predictions under
  certain conditions.
```

**Action**: Choose model based on experimental evidence. If glucose export is not observed, prefer Model A.

### Example 3: Missing Essential Reaction

**Scenario**: Model A includes `GLNS` (Glutamine synthetase), Model B lacks it

**Analysis**:
```python
Impact Analysis:
  Reaction: GLNS (Glutamine synthetase)
  Severity: CRITICAL
  Impact: ESSENTIAL: Knockout eliminates growth

  Original model: Can grow on minimal glucose (objective = 0.876)
  After GLNS knockout: Cannot grow (objective = 0.0)

Interpretation:
  Model B is incomplete. Without GLNS, the organism cannot synthesize
  glutamine, an essential amino acid. This is likely a reconstruction error,
  not biological difference.
```

**Action**: Model B needs patching. Add GLNS or verify input proteome annotation.

## Advanced Usage

### Programmatic Comparison

```python
from pathlib import Path
from cobra import Model
from localgem.compare import compare_models
from localgem.compare.biological_impact import analyze_biological_impact

# Load models
model_a = Model.read_sbml_model("carveme_model.xml")
model_b = Model.read_sbml_model("gapseq_model.xml")

# Basic comparison
diff = compare_models(model_a, model_b)
print(f"Jaccard similarity: {diff.jaccard_similarity:.4f}")
print(f"Core reactions: {len(diff.core_reactions)}")
print(f"Differing reactions: {len(diff.differing_reactions)}")

# Biological impact analysis
if diff.differing_reactions:
    impact_report = analyze_biological_impact(
        model_a,
        diff.differing_reactions,
        test_carbon_sources=True
    )

    print(f"\nCritical impacts: {len(impact_report.critical_impacts)}")
    print(f"Moderate impacts: {len(impact_report.moderate_impacts)}")
    print(f"Minimal impacts: {len(impact_report.minimal_impacts)}")

    for impact in impact_report.critical_impacts:
        print(f"\n  CRITICAL: {impact.reaction_id}")
        print(f"  Summary: {impact.impact_summary}")
```

### Custom Carbon Source Panel

```python
from localgem.audit.runner import AuditRunner

# Define custom carbon sources to test
custom_carbon_sources = [
    ("glc__D_e", "glucose"),
    ("fru_e", "fructose"),
    ("xyl__D_e", "xylose"),
    ("ara__L_e", "arabinose"),
    ("gal_e", "galactose"),
]

runner = AuditRunner(
    pipeline="carveme",
    num_runs=10,
    media_panel={name: {f"EX_{met}": -10.0} for met, name in custom_carbon_sources}
)
```

### Batch Comparison

Compare multiple models at once:

```bash
# Compare model_a to models_b, c, d
for model_b in model_b.xml model_c.xml model_d.xml; do
    localgem compare \
        --model-a model_a.xml \
        --model-b "$model_b" \
        --output "comparisons/$(basename $model_b .xml)/"
done
```

## Interpreting Comparison Results

### High Similarity (Jaccard ≥ 0.999)

```markdown
**Models are highly similar**

Jaccard similarity: 0.9992
Core reactions: 3240 out of 3243 (99.96%)
Differing reactions: 3 (0.04%)

### Biological Impact

All 3 differing reactions have **MINIMAL** impact.
All are isoenzyme alternatives or redundant pathway variants.

**Conclusion**: Both models are biologically equivalent. Choose based on
computational considerations (size, runtime).
```

### Moderate Similarity (Jaccard 0.950-0.990)

```markdown
**Models show moderate differences**

Jaccard similarity: 0.9750
Core reactions: 3100 out of 3243 (95.6%)
Differing reactions: 143 (4.4%)

### Biological Impact

Critical impacts: 0
Moderate impacts: 12
Minimal impacts: 131

**Critical findings**:
  - None

**Moderate impacts (affect carbon utilization)**:
  - EX_fru_e (Fructose): Only in Model A
  - EX_xyl__D_e (Xylose): Only in Model B

**Conclusion**: Models are functionally similar on tested conditions.
Choose Model A if fructose utilization is important, Model B for xylose.
```

### Low Similarity (Jaccard < 0.950)

```markdown
**Models are significantly different**

Jaccard similarity: 0.9200
Core reactions: 2980 out of 3243 (91.9%)
Differing reactions: 263 (8.1%)

### Biological Impact

Critical impacts: 5
Moderate impacts: 45
Minimal impacts: 213

**Critical findings**:
  - GLNS (Glutamine synthetase): Only in Model A
  - HIS (Histidine biosynthesis): Only in Model A
  - LEU (Leucine biosynthesis): Only in Model B
  - LYS (Lysine biosynthesis): Only in Model B
  - ARG (Arginine biosynthesis): Only in Model B

**Conclusion**: Models are not biologically equivalent.
Both may be incomplete. Investigate missing reactions in each model.
Consider manual curation or combined approach.
```

## Best Practices

1. **Always test biological impact**
   - Structural differences may be inconsequential
   - Phenotype testing reveals biological significance

2. **Use Jaccard + Impact Classification**
   - High Jaccard + Minimal impact = Equivalent models
   - High Jaccard + Moderate impact = Use case matters
   - Low Jaccard + Critical impact = Incomplete models

3. **Document comparison results**
   - Jaccard similarity score
   - List of differing reactions
   - Impact classification summary
   - Recommendation (A/B/neither)

4. **Validate with experimental data** (if available)
   - Compare predicted vs. observed growth phenotypes
   - Choose model matching experimental observations

5. **Consider pipeline strengths**
   - CarveMe: Faster, lower MEMOTE scores (~67%)
   - gapseq: Slower, higher MEMOTE scores (~84%)

## Publication Example

```markdown
**Model Comparison**

We compared metabolic models generated by CarveMe and gapseq from the same
*E. coli K-12* proteome (UniProt UP000000625). The models showed
high structural similarity (Jaccard = 0.975, 95.6% core reactions shared).

Biological impact analysis revealed that 91% of differing reactions (130/143) had
minimal impact (isoezyme alternatives or redundant pathways). The remaining
13 reactions with moderate impact affected carbon source utilization on
specific sugars (fructose, xylose, arabinose).

No critical impacts were found, indicating both models contain essential metabolic
capabilities. The CarveMe model was selected for downstream analysis due to
faster reconstruction time (14s vs. 6380s) despite a lower MEMOTE score
(67.4% vs. 84.3%).
```

## References

- Lieven C, et al. (2020). MEMOTE for standardized genome-scale metabolic model testing. *Nat Biotechnol.*
- Machado D, et al. (2018). Fast automated reconstruction of genome-scale metabolic models. *Nucleic Acids Res.*
- Zimmermann J, et al. (2021). gapseq: informed prediction of bacterial metabolic pathways. *Genome Biol.*
