"""Tests for SHA256 checksums and semantic hashing."""

import pytest
from pathlib import Path
import tempfile
from cobra import Model, Reaction, Metabolite
from localgem.core.checksums import compute_sha256, compute_model_content_hash

def test_file_checksum():
    """Test standard file SHA256."""
    with tempfile.NamedTemporaryFile(mode="w", delete=False) as f:
        f.write("test content")
        path = Path(f.name)
    
    try:
        # echo -n "test content" | sha256sum
        # 6ae8a75555209fd6c44157c0aed8016e763ff435a19cf186f76863140143ff72
        expected = "sha256:6ae8a75555209fd6c44157c0aed8016e763ff435a19cf186f76863140143ff72"
        assert compute_sha256(path) == expected
    finally:
        path.unlink()

def test_semantic_hashing_determinism():
    """Test that model content hash is deterministic regardless of creation order."""
    
    # Model 1: Add R1 then R2
    m1 = Model("test")
    r1 = Reaction("R1")
    r2 = Reaction("R2")
    m1.add_reactions([r1, r2])
    
    # Model 2: Add R2 then R1 (same content, different order)
    m2 = Model("test")
    r2_b = Reaction("R2")
    r1_b = Reaction("R1")
    m2.add_reactions([r2_b, r1_b])
    
    with tempfile.TemporaryDirectory() as tmp:
        p1 = Path(tmp) / "m1.xml"
        p2 = Path(tmp) / "m2.xml"
        
        # Save models
        # COBRApy might save them in different orders, but semantic hash should sort them
        from cobra.io import write_sbml_model
        write_sbml_model(m1, str(p1))
        write_sbml_model(m2, str(p2))
        
        h1 = compute_model_content_hash(p1)
        h2 = compute_model_content_hash(p2)
        
        assert h1 == h2

def test_semantic_hashing_sensitivity():
    """Test that model content hash changes with small biological differences."""
    m1 = Model("test")
    r1 = Reaction("R1")
    r1.lower_bound = 0
    m1.add_reactions([r1])
    
    m2 = Model("test")
    r1_b = Reaction("R1")
    r1_b.lower_bound = -10 # Different bound
    m2.add_reactions([r1_b])
    
    with tempfile.TemporaryDirectory() as tmp:
        p1 = Path(tmp) / "m1.xml"
        p2 = Path(tmp) / "m2.xml"
        
        from cobra.io import write_sbml_model
        write_sbml_model(m1, str(p1))
        write_sbml_model(m2, str(p2))
        
        h1 = compute_model_content_hash(p1)
        h2 = compute_model_content_hash(p2)
        
        assert h1 != h2
