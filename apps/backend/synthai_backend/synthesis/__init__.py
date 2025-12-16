"""
Synthetic Data Generation modules.

This package contains modules for generating realistic synthetic health data
by combining literature-derived constraints with real NHANES data distributions.
"""

from .variable_mapper import VariableMapper
from .distribution_learner import DistributionLearner
from .causal_model import CausalDAG, CausalStructureBuilder
from .data_generator import SyntheticDataGenerator
from .plausibility_validator import PlausibilityValidator
from .power_analysis import PowerAnalyzer

__all__ = [
    "VariableMapper",
    "DistributionLearner",
    "CausalDAG",
    "CausalStructureBuilder",
    "SyntheticDataGenerator",
    "PlausibilityValidator",
    "PowerAnalyzer",
]
