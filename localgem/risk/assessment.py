"""Logic for assessing input quality and organism-specific risks."""

from __future__ import annotations

from pathlib import Path
from localgem.risk.models import RiskReport, RiskFactor, ConfidenceLevel


def assess_input_quality(fasta_path: Path) -> RiskReport:
    """Assess the quality of the input FASTA file.

    Analyzes sequence statistics to determine if the input represents
    a complete, high-quality proteome suitable for reconstruction.

    Args:
        fasta_path: Path to the input FASTA file.

    Returns:
        RiskReport containing metrics, risks, and confidence score.
    """
    # 1. Analyze File Content
    is_protein = _is_protein_fasta(fasta_path)
    stats = _compute_fasta_stats(fasta_path)
    
    input_type = "protein" if is_protein else "genome"
    
    # 2. Initialize Assessment
    confidence = 100.0
    risks = []
    recommendations = []
    
    # 3. Apply Heuristics
    
    # Check 1: Sequence Count (Genome Size)
    # Bacteria typically have 500-10000 genes.
    if stats["count"] < 400:
        penalty = 40.0
        confidence -= penalty
        risks.append(RiskFactor(
            name="Low Gene Count",
            description=f"Only {stats['count']} sequences found. Typical free-living bacteria have >500.",
            severity="High",
            impact_score=penalty
        ))
        recommendations.append("Check if genome is complete or from a reduced symbiont.")
    elif stats["count"] < 1000:
        penalty = 10.0
        confidence -= penalty
        risks.append(RiskFactor(
            name="Moderate Gene Count",
            description=f"Count ({stats['count']}) suggests small genome or incomplete assembly.",
            severity="Medium",
            impact_score=penalty
        ))
    elif stats["count"] > 15000:
        penalty = 10.0
        confidence -= penalty
        risks.append(RiskFactor(
            name="High Gene Count",
            description=f"Count ({stats['count']}) is unusually high for a single bacterium. Possible contamination?",
            severity="Medium",
            impact_score=penalty
        ))
        recommendations.append("Check for contamination or eukaryotic sequences.")

    # Check 2: Protein Length (Fragmentation)
    # Average bacterial protein is ~300-400 AA.
    if is_protein:
        if stats["avg_len"] < 150:
            penalty = 30.0
            confidence -= penalty
            risks.append(RiskFactor(
                name="Short Average Length",
                description=f"Average length {stats['avg_len']:.1f} AA is very short. Likely fragmented assembly.",
                severity="High",
                impact_score=penalty
            ))
            recommendations.append("Use a gene caller (e.g. prodigal) to re-predict genes if this is raw output.")
        elif stats["avg_len"] < 250:
            penalty = 10.0
            confidence -= penalty
            risks.append(RiskFactor(
                name="Below Average Length",
                description=f"Average length {stats['avg_len']:.1f} AA suggests some fragmentation.",
                severity="Low",
                impact_score=penalty
            ))

    # Check 3: Empty or Malformed
    if stats["count"] == 0:
        confidence = 0.0
        risks.append(RiskFactor(
            name="Empty Input",
            description="File contains no sequences.",
            severity="Critical",
            impact_score=100.0
        ))

    # 4. Finalize
    confidence = max(0.0, confidence)
    
    if confidence >= 80:
        level = ConfidenceLevel.HIGH
    elif confidence >= 50:
        level = ConfidenceLevel.MEDIUM
    else:
        level = ConfidenceLevel.LOW
        
    return RiskReport(
        input_file=fasta_path.name,
        input_type=input_type,
        sequence_count=stats["count"],
        avg_length=stats["avg_len"],
        min_length=stats["min_len"],
        max_length=stats["max_len"],
        confidence_score=confidence,
        confidence_level=level,
        risk_factors=risks,
        recommendations=recommendations
    )


def _compute_fasta_stats(path: Path) -> dict:
    """Compute basic stats for a FASTA file."""
    count = 0
    total_len = 0
    min_len = float('inf')
    max_len = 0
    
    current_len = 0
    in_seq = False
    
    with open(path, 'r') as f:
        for line in f:
            line = line.strip()
            if line.startswith(">"):
                if in_seq:
                    count += 1
                    total_len += current_len
                    if current_len < min_len: min_len = current_len
                    if current_len > max_len: max_len = current_len
                
                current_len = 0
                in_seq = True
            else:
                current_len += len(line)
        
        # Last sequence
        if in_seq:
            count += 1
            total_len += current_len
            if current_len < min_len: min_len = current_len
            if current_len > max_len: max_len = current_len
            
    if count == 0:
        return {"count": 0, "avg_len": 0, "min_len": 0, "max_len": 0}
        
    return {
        "count": count,
        "avg_len": total_len / count,
        "min_len": min_len,
        "max_len": max_len
    }


def _is_protein_fasta(path: Path) -> bool:
    """Guess if FASTA is protein based on content.
    
    Returns True if content looks like protein (contains chars other than ATCGN).
    """
    try:
        with open(path) as f:
            sample_seq = ""
            for line in f:
                if line.startswith(">"):
                    continue
                sample_seq += line.strip()
                if len(sample_seq) >= 500:
                    break
        
        if not sample_seq:
            return True # Default assumption
            
        # Count non-DNA characters
        non_dna = sum(1 for c in sample_seq if c.upper() not in "ATCGN")
        ratio = non_dna / len(sample_seq)
        
        # If more than 5% non-DNA characters, it's likely protein
        return ratio > 0.05
        
    except Exception:
        # Fallback to extension
        return path.suffix.lower() in ['.faa']
