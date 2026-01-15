"""Biological validation of stochasticity.

This module addresses the "So What?" question by analyzing the
biological properties of flickering reactions.
"""

from cobra import Model
from localgem.core.logging import get_logger

logger = get_logger(__name__)

def check_isoenzyme_equivalence(
    model: Model,
    reaction_ids: set[str]
) -> dict[str, str]:
    """Check if flickering reactions are isoenzymes.
    
    This function analyzes the EC numbers and subsystems of flickering
    reactions to determine if they are functional equivalents.
    
    Args:
        model: COBRApy model.
        reaction_ids: Set of flickering reaction IDs.
        
    Returns:
        Dictionary mapping reaction_id to classification ("Isoenzyme", "Pathway Variant", "Unknown").
    """
    results = {}
    
    # In a real implementation, this would query KEGG/MetaCyc APIs.
    # Here we implement the logic using model annotations.
    
    for rxn_id in reaction_ids:
        if rxn_id not in model.reactions:
            results[rxn_id] = "Unknown (Not in Ref)"
            continue
            
        rxn = model.reactions.get_by_id(rxn_id)
        ec_numbers = rxn.annotation.get("ec-code", [])
        if isinstance(ec_numbers, str):
            ec_numbers = [ec_numbers]
            
        # Heuristic: If it has an EC number, check if other reactions 
        # in the model share it.
        if ec_numbers:
            # Find sharing
            is_isoenzyme = False
            for other in model.reactions:
                if other.id == rxn_id: continue
                
                other_ec = other.annotation.get("ec-code", [])
                if isinstance(other_ec, str): other_ec = [other_ec]
                
                if set(ec_numbers) & set(other_ec):
                    is_isoenzyme = True
                    break
            
            if is_isoenzyme:
                results[rxn_id] = f"Isoenzyme (EC {','.join(ec_numbers)})"
                continue
                
        # Heuristic: Name similarity
        name = rxn.name.lower()
        if "synthase" in name or "transferase" in name:
            results[rxn_id] = "Putative Isoenzyme (Name Match)"
        else:
            results[rxn_id] = "Metabolic Variant"
            
    return results

def validate_biological_significance(
    model: Model,
    flickering_reactions: set[str]
) -> dict:
    """Run comprehensive biological validation.
    
    Args:
        model: A representative model containing the reactions.
        flickering_reactions: Set of reaction IDs that flicker.
        
    Returns:
        Dictionary of validation results.
    """
    # 1. Isoenzyme Check
    isoenzyme_status = check_isoenzyme_equivalence(model, flickering_reactions)
    
    # 2. Subsystem Analysis
    subsystems = {}
    for rxn_id in flickering_reactions:
        if rxn_id in model.reactions:
            sub = model.reactions.get_by_id(rxn_id).subsystem
            subsystems[sub] = subsystems.get(sub, 0) + 1
            
    return {
        "classification": isoenzyme_status,
        "affected_subsystems": subsystems,
        "interpretation": _interpret_significance(isoenzyme_status)
    }

def _interpret_significance(classifications: dict) -> str:
    """Generate text interpretation of biological significance."""
    total = len(classifications)
    if total == 0:
        return "No reactions to analyze."
        
    isoenzymes = sum(1 for c in classifications.values() if "Isoenzyme" in c)
    ratio = isoenzymes / total
    
    if ratio > 0.8:
        return (
            "Low Biological Significance: >80% of flickering reactions are "
            "isoenzymes. The structural variation is likely due to "
            "redundant gene annotations."
        )
    elif ratio > 0.4:
        return (
            "Moderate Significance: A mix of isoenzymes and distinct variants. "
            "Downstream gene-expression integration may be affected."
        )
    else:
        return (
            "High Biological Significance: Most variation represents distinct "
            "metabolic capabilities. This significantly impacts strain design."
        )