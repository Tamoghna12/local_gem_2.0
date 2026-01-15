"""Tests for biological impact analysis."""

import pytest
from cobra import Model, Reaction, Metabolite
from localgem.compare.biological_impact import (
    analyze_reaction_impact,
    ImpactSeverity,
    find_exchange_for_metabolite,
    _test_carbon_source_utilization
)

@pytest.fixture
def simple_growth_model():
    """Create a simple model that grows on glucose."""
    model = Model("test_growth")
    
    # Metabolites
    glc_e = Metabolite("glc__D_e", compartment="e")
    glc_c = Metabolite("glc__D_c", compartment="c")
    atp_c = Metabolite("atp_c", compartment="c")
    
    model.add_metabolites([glc_e, glc_c, atp_c])
    
    # Exchange glucose (boundary)
    ex_glc = Reaction("EX_glc__D_e")
    ex_glc.lower_bound = -10
    ex_glc.add_metabolites({glc_e: -1})
    
    # Transport
    trans = Reaction("GLC_TRANS")
    trans.add_metabolites({glc_e: -1, glc_c: 1})
    
    # Metabolism (Essential for growth)
    metab = Reaction("METAB")
    metab.add_metabolites({glc_c: -1, atp_c: 1})
    
    # Biomass (Objective)
    biomass = Reaction("BIOMASS")
    biomass.add_metabolites({atp_c: -1})
    
    # Add all reactions first
    model.add_reactions([ex_glc, trans, metab, biomass])
    
    # Set objective after adding to model
    model.objective = "BIOMASS"
    
    return model

def test_namespace_finder(simple_growth_model):
    """Test that we can find exchange reactions by name/ID."""
    # By ID pattern
    assert find_exchange_for_metabolite(simple_growth_model, "glc__D_e", "glucose") == "EX_glc__D_e"
    
    # By common name (assuming metabolite name was set, but here we test the fallback or empty)
    # The fixture didn't set .name on metabolites, let's set it
    simple_growth_model.metabolites.get_by_id("glc__D_e").name = "D-Glucose"
    
    assert find_exchange_for_metabolite(simple_growth_model, "unknown_id", "Glucose") == "EX_glc__D_e"

def test_critical_impact(simple_growth_model):
    """Test detection of critical impact (essential reaction)."""
    # METAB is essential
    impact = analyze_reaction_impact(simple_growth_model, "METAB", test_carbon_sources=False)
    
    assert impact.affects_growth is True
    assert impact.severity == ImpactSeverity.CRITICAL
    assert "ESSENTIAL" in impact.impact_summary

def test_quantitative_impact(simple_growth_model):
    """Test detection of significant quantitative impact (reduced growth)."""
    # Duplicate the METAB reaction but make it slower
    r_slow = Reaction("METAB_SLOW")
    # Needs 2 glucose to make 1 ATP (inefficient)
    glc_c = simple_growth_model.metabolites.get_by_id("glc__D_c")
    atp_c = simple_growth_model.metabolites.get_by_id("atp_c")
    r_slow.add_metabolites({glc_c: -2, atp_c: 1}) 
    simple_growth_model.add_reactions([r_slow])
    
    # Verify both pathways work
    # Optimize with original (efficient)
    sol_fast = simple_growth_model.optimize()
    val_fast = sol_fast.objective_value
    
    # Knockout efficient, force slow
    with simple_growth_model:
        simple_growth_model.reactions.get_by_id("METAB").knock_out()
        sol_slow = simple_growth_model.optimize()
        val_slow = sol_slow.objective_value
        
        assert val_slow < val_fast # confirm it is actually slower
        assert val_slow > 0.1 # but still grows
    
    # Analyze impact of removing "METAB" (forcing usage of METAB_SLOW)
    impact = analyze_reaction_impact(simple_growth_model, "METAB", test_carbon_sources=False)
    
    assert impact.affects_growth is True
    # Should be SIGNIFICANT because growth drops by 50%
    assert impact.severity == ImpactSeverity.SIGNIFICANT
    assert impact.growth_change_pct < -40.0

def test_redundant_no_impact(simple_growth_model):
    """Test detection of minimal impact (redundant reaction)."""
    # Add identical reaction
    r_copy = Reaction("METAB_COPY")
    glc_c = simple_growth_model.metabolites.get_by_id("glc__D_c")
    atp_c = simple_growth_model.metabolites.get_by_id("atp_c")
    r_copy.add_metabolites({glc_c: -1, atp_c: 1})
    simple_growth_model.add_reactions([r_copy])
    
    # Analyze removing original
    impact = analyze_reaction_impact(simple_growth_model, "METAB", test_carbon_sources=False)
    
    assert impact.affects_growth is False
    assert impact.severity == ImpactSeverity.MINIMAL
    assert "Redundant" in impact.impact_summary
