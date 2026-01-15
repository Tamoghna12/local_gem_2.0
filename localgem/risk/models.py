"""Data models for risk assessment and confidence scoring."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class ConfidenceLevel(Enum):
    """Confidence level classification."""
    HIGH = "High"
    MEDIUM = "Medium"
    LOW = "Low"


@dataclass
class RiskFactor:
    """A specific risk identified during assessment."""
    name: str
    description: str
    severity: str  # "Low", "Medium", "High"
    impact_score: float  # Points deducted from confidence


@dataclass
class RiskReport:
    """Complete risk assessment report."""
    input_file: str
    input_type: str  # "protein" or "genome"
    
    # Metrics
    sequence_count: int
    avg_length: float
    min_length: int
    max_length: int
    
    # Assessment
    confidence_score: float  # 0-100
    confidence_level: ConfidenceLevel
    risk_factors: list[RiskFactor] = field(default_factory=list)
    recommendations: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "input_file": self.input_file,
            "input_type": self.input_type,
            "metrics": {
                "sequence_count": self.sequence_count,
                "avg_length": self.avg_length,
                "min_length": self.min_length,
                "max_length": self.max_length,
            },
            "assessment": {
                "confidence_score": self.confidence_score,
                "confidence_level": self.confidence_level.value,
                "risk_factors": [
                    {
                        "name": r.name,
                        "description": r.description,
                        "severity": r.severity
                    } for r in self.risk_factors
                ],
                "recommendations": self.recommendations
            }
        }
