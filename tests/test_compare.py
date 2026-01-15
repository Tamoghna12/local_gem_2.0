"""Tests for model comparison logic."""

import pytest
from cobra import Model, Reaction, Metabolite
from localgem.compare.diff import compare_models, ModelDiff

@pytest.fixture
def model_a():
    model = Model("model_a")
    
    # Common metabolite
    m1 = Metabolite("m1", formula="H2O", charge=0)
    model.add_metabolites([m1])
    
    # Shared reaction
    r1 = Reaction("R1")
    r1.add_metabolites({m1: -1})
    
    # Unique reaction to A
    r2 = Reaction("R2")
    r2.add_metabolites({m1: 1})
    
    model.add_reactions([r1, r2])
    return model

@pytest.fixture
def model_b():
    model = Model("model_b")
    
    # Common metabolite
    m1 = Metabolite("m1", formula="H2O", charge=0)
    model.add_metabolites([m1])
    
    # Shared reaction
    r1 = Reaction("R1")
    r1.add_metabolites({m1: -1})
    
    # Unique reaction to B
    r3 = Reaction("R3")
    r3.add_metabolites({m1: 1})
    
    model.add_reactions([r1, r3])
    return model

def test_compare_models_structure(model_a, model_b):
    """Test basic structural comparison."""
    diff = compare_models(model_a, model_b)
    
    assert diff.reactions_a == 2
    assert diff.reactions_b == 2
    
    assert "R1" in diff.shared_reactions
    assert "R2" in diff.unique_reactions_a
    assert "R3" in diff.unique_reactions_b
    
    # Jaccard: Shared (1) / Union (3) = 0.333...
    assert abs(diff.jaccard_reactions - (1/3)) < 1e-6

def test_compare_models_detailed(model_a, model_b):
    """Test detailed comparison (bounds, etc)."""
    # Modify R1 in model B to differ
    model_b.reactions.get_by_id("R1").lower_bound = -50
    
    diff = compare_models(model_a, model_b, detailed=True)
    
    assert len(diff.reaction_diffs) == 1
    assert diff.reaction_diffs[0]["reaction_id"] == "R1"
    
    differences = diff.reaction_diffs[0]["differences"]
    assert any(d["property"] == "lower_bound" for d in differences)
