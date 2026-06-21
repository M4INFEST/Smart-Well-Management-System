"""
Crop Intelligence Module
─────────────────────────
Autonomous Precision Agricultural Intelligence Platform

Core Components:
- Immutable state management
- Multi-engine computation pipeline
- Provenance tracing for all outputs
- Real-time weather integration
- Multi-model ensemble recommendations
- Self-correction and anomaly detection

For detailed specification, see: MASTER_ENGINEERING_PROMPT.md
"""

from crop_intelligence.core import (
    CropState,
    CropLifecycle,
    WaterPlan,
    WeatherSnapshot,
    RiskReport,
    FertilizerPlan,
    PesticidePlan,
    FuturePlan,
    ProvenanceChain,
    ProvenanceStep,
    CropIntelligenceError,
    ErrorCode,
    ComputationCache,
)

from crop_intelligence.models import CropDatabase, CropParams

__version__ = "2.0.0"
__all__ = [
    "CropState",
    "CropLifecycle",
    "WaterPlan",
    "WeatherSnapshot",
    "RiskReport",
    "FertilizerPlan",
    "PesticidePlan",
    "FuturePlan",
    "ProvenanceChain",
    "ProvenanceStep",
    "CropIntelligenceError",
    "ErrorCode",
    "ComputationCache",
    "CropDatabase",
    "CropParams",
]
