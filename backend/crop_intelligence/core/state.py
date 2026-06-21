"""
Crop State — Immutable Versioned Store
────────────────────────────────────────
Single source of truth for Crop Intelligence module.
FROZEN: no field mutation. Every state change → NEW instance.
Full audit trail via immutable history stack.
"""

from dataclasses import dataclass, field, replace
from typing import List, Optional, Dict, Any
from datetime import datetime, date
from enum import Enum
import uuid
import json

from .provenance import ProvenanceChain, ProvenanceStep
from .error_registry import ErrorEvent


class GrowthStage(Enum):
    """Standard crop lifecycle stages"""
    SOWING = "Sowing"
    TRANSPLANTING = "Transplanting"
    VEGETATIVE = "Vegetative"
    PANICLE_INITIATION = "Panicle Initiation"
    FLOWERING = "Flowering"
    GRAIN_FILLING = "Grain Filling"
    MATURITY = "Maturity"


class AnomalyType(Enum):
    """Types of detected anomalies"""
    OVER_IRRIGATION_RISK = "over_irrigation_risk"
    UNDER_IRRIGATION_RISK = "under_irrigation_risk"
    NEGATIVE_REQUIREMENT_CORRECTED = "negative_corrected"
    CAPACITY_EXCEEDED = "capacity_exceeded"
    THERMAL_STRESS = "thermal_stress"
    WATERLOGGING_RISK = "waterlogging_risk"


# ═══════════════════════════════════════════════════════════════════════════
# CROP LIFECYCLE
# ═══════════════════════════════════════════════════════════════════════════

@dataclass(frozen=True)
class StageDefinition:
    """Template for a growth stage from CropDatabase"""
    name: str
    duration_days: int
    kc_coefficient: float  # FAO-56 crop coefficient
    is_critical: bool
    critical_reason: Optional[str] = None
    water_requirement_mm_day: float = 0.0


@dataclass(frozen=True)
class CropLifecycle:
    """Computed lifecycle state for a specific planting"""
    crop_type: str
    planting_date: date
    current_date: date
    days_since_planting: int
    current_stage: StageDefinition
    stage_progress_pct: float  # 0-100 within current stage
    days_to_next_stage: int
    days_to_harvest: int
    is_critical_period: bool
    critical_reason: Optional[str] = None
    provenance: Optional[ProvenanceChain] = None

    def to_dict(self) -> dict:
        return {
            "crop_type": self.crop_type,
            "planting_date": self.planting_date.isoformat(),
            "current_date": self.current_date.isoformat(),
            "days_since_planting": self.days_since_planting,
            "current_stage": self.current_stage.name,
            "stage_progress_pct": self.stage_progress_pct,
            "days_to_next_stage": self.days_to_next_stage,
            "days_to_harvest": self.days_to_harvest,
            "is_critical_period": self.is_critical_period,
            "critical_reason": self.critical_reason,
            "provenance": self.provenance.render_json() if self.provenance else None
        }


# ═══════════════════════════════════════════════════════════════════════════
# WATER PLANNING
# ═══════════════════════════════════════════════════════════════════════════

@dataclass(frozen=True)
class WaterAnomaly:
    """Detected water-related anomaly"""
    type: AnomalyType
    severity: str  # 'WARNING', 'CRITICAL', 'INFO'
    message: str
    recommendation: str


@dataclass(frozen=True)
class IrrigationCycle:
    """Single irrigation event within a plan"""
    cycle_number: int
    date: date
    requirement_mm: float
    volume_m3: float
    duration_hours: Optional[float] = None


@dataclass(frozen=True)
class DailyWaterSchedule:
    """Per-day water schedule entry"""
    date: date
    label: str  # 'Day 1', 'Day 2', etc.
    net_mm: float
    requirement_pct: float  # 0-100 for visualization
    requires_irrigation: bool


@dataclass(frozen=True)
class WaterPlan:
    """Complete water requirement plan"""
    et0_mm_day: float  # Reference ET
    kc: float  # Crop coefficient
    etc_mm_day: float  # Crop ET
    rainfall_mm_day: float
    net_irrigation_mm_day: float
    total_demand_m3: float
    irrigation_cycles: List[IrrigationCycle] = field(default_factory=list)
    anomaly_flags: List[WaterAnomaly] = field(default_factory=list)
    schedule_7day: List[DailyWaterSchedule] = field(default_factory=list)
    provenance: Optional[ProvenanceChain] = None

    def to_dict(self) -> dict:
        return {
            "et0_mm_day": self.et0_mm_day,
            "kc": self.kc,
            "etc_mm_day": self.etc_mm_day,
            "rainfall_mm_day": self.rainfall_mm_day,
            "net_irrigation_mm_day": self.net_irrigation_mm_day,
            "total_demand_m3": self.total_demand_m3,
            "anomaly_count": len(self.anomaly_flags),
            "provenance": self.provenance.render_json() if self.provenance else None
        }


# ═══════════════════════════════════════════════════════════════════════════
# WEATHER
# ═══════════════════════════════════════════════════════════════════════════

@dataclass(frozen=True)
class DailyForecast:
    """Single day forecast"""
    date: date
    temp_c: float
    temp_min_c: float
    temp_max_c: float
    humidity_pct: float
    rainfall_mm: float


@dataclass(frozen=True)
class WeatherSnapshot:
    """Real-time weather data snapshot"""
    available: bool
    temperature_c: Optional[float] = None
    temp_max_c: Optional[float] = None
    temp_min_c: Optional[float] = None
    humidity_pct: Optional[float] = None
    wind_speed_ms: Optional[float] = None
    rainfall_mm_day: Optional[float] = None
    cloud_cover_pct: Optional[float] = None
    solar_radiation_mj: Optional[float] = None
    forecast_7day: List[DailyForecast] = field(default_factory=list)
    fetch_timestamp: Optional[datetime] = None
    source: str = "openweathermap"
    failure_reason: Optional[str] = None
    failure_timestamp: Optional[datetime] = None

    def to_dict(self) -> dict:
        return {
            "available": self.available,
            "temperature_c": self.temperature_c,
            "humidity_pct": self.humidity_pct,
            "rainfall_mm_day": self.rainfall_mm_day,
            "source": self.source,
            "fetch_timestamp": self.fetch_timestamp.isoformat() if self.fetch_timestamp else None,
            "failure_reason": self.failure_reason
        }


# ═══════════════════════════════════════════════════════════════════════════
# RISK ANALYSIS
# ═══════════════════════════════════════════════════════════════════════════

class RiskType(Enum):
    """Categories of agricultural risk"""
    DISEASE = "disease"
    DROUGHT = "drought"
    WATERLOGGING = "waterlogging"
    THERMAL_STRESS = "thermal_stress"
    IRRIGATION_FAILURE = "irrigation_failure"


@dataclass(frozen=True)
class RiskFactor:
    """Single risk dimension"""
    type: RiskType
    severity_score: Optional[float]  # 0-1, None if unavailable
    label: str = "UNKNOWN"  # LOW, MEDIUM, HIGH, CRITICAL
    drivers: List[str] = field(default_factory=list)
    mitigation: str = ""
    data_available: bool = True
    reason: str = ""
    all_active_risks: List[Dict[str, Any]] = field(default_factory=list)
    provenance: Optional[ProvenanceChain] = None

    def to_dict(self) -> dict:
        return {
            "type": self.type.value,
            "severity_score": self.severity_score,
            "label": self.label,
            "drivers": self.drivers,
            "mitigation": self.mitigation
        }


@dataclass(frozen=True)
class RiskReport:
    """Complete risk assessment"""
    risks: List[RiskFactor] = field(default_factory=list)
    overall_risk_level: str = "UNKNOWN"
    highest_priority: Optional[RiskFactor] = None
    generated_at: datetime = field(default_factory=datetime.utcnow)

    def to_dict(self) -> dict:
        return {
            "overall_risk_level": self.overall_risk_level,
            "risk_count": len(self.risks),
            "highest_priority": self.highest_priority.type.value if self.highest_priority else None,
            "generated_at": self.generated_at.isoformat()
        }


# ═══════════════════════════════════════════════════════════════════════════
# ENSEMBLE + RECOMMENDATIONS
# ═══════════════════════════════════════════════════════════════════════════

@dataclass(frozen=True)
class ModelOutput:
    """Single model's inference result"""
    model: str
    output: Optional[Dict[str, Any]]
    weight: float
    normalized_weight: float = 0.0
    failed: bool = False
    failure_reason: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "model": self.model,
            "weight": self.weight,
            "failed": self.failed,
            "failure_reason": self.failure_reason
        }


@dataclass(frozen=True)
class ConflictResolution:
    """How conflicting model outputs were resolved"""
    conflict_type: str
    disagreeing_models: List[str]
    variance: float
    strategy: str
    explanation: str


@dataclass(frozen=True)
class EnsembleRecommendation:
    """Output of multi-model ensemble"""
    final_recommendation: str
    confidence_score: float  # 0-1
    model_outputs: List[ModelOutput] = field(default_factory=list)
    conflict_resolution: Optional[ConflictResolution] = None
    reasoning_chain: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "final_recommendation": self.final_recommendation,
            "confidence_score": self.confidence_score,
            "model_count": len([m for m in self.model_outputs if not m.failed]),
            "had_conflict": self.conflict_resolution is not None
        }


@dataclass(frozen=True)
class FertilizerPlan:
    """Complete fertilizer recommendation"""
    recommendation: str
    ensemble: EnsembleRecommendation
    application_date: Optional[date] = None
    provenance: Optional[ProvenanceChain] = None

    def to_dict(self) -> dict:
        return {
            "recommendation": self.recommendation,
            "confidence": self.ensemble.confidence_score,
            "application_date": self.application_date.isoformat() if self.application_date else None
        }


@dataclass(frozen=True)
class PesticidePlan:
    """Complete pesticide recommendation"""
    recommendation: str
    ensemble: EnsembleRecommendation
    target_pest: Optional[str] = None
    application_date: Optional[date] = None
    provenance: Optional[ProvenanceChain] = None

    def to_dict(self) -> dict:
        return {
            "recommendation": self.recommendation,
            "target_pest": self.target_pest,
            "confidence": self.ensemble.confidence_score
        }


# ═══════════════════════════════════════════════════════════════════════════
# FUTURE PLANNING
# ═══════════════════════════════════════════════════════════════════════════

@dataclass(frozen=True)
class DailyPlan:
    """Single day in 7-day forward plan"""
    date: date
    day_number: int
    lifecycle: CropLifecycle
    water_requirement_mm: float
    water_demand_m3: float
    fertilizer_action: Optional[str] = None
    risk_alerts: List[str] = field(default_factory=list)
    skip_impact_pct: float = 0.0
    weather_forecast: Optional[DailyForecast] = None
    recommended_actions: List[str] = field(default_factory=list)


@dataclass(frozen=True)
class FuturePlan:
    """7-day forward agricultural plan"""
    days: List[DailyPlan] = field(default_factory=list)
    yield_estimate: Optional[float] = None
    critical_dates: List[DailyPlan] = field(default_factory=list)
    generated_at: datetime = field(default_factory=datetime.utcnow)

    def to_dict(self) -> dict:
        return {
            "day_count": len(self.days),
            "critical_dates": len(self.critical_dates),
            "yield_estimate": self.yield_estimate
        }


# ═══════════════════════════════════════════════════════════════════════════
# AUDIT TRAIL
# ═══════════════════════════════════════════════════════════════════════════

@dataclass(frozen=True)
class ComputationEvent:
    """Record of a computation step"""
    step: str
    timestamp: datetime = field(default_factory=datetime.utcnow)
    result: Optional[str] = None
    changes: List[str] = field(default_factory=list)
    corrections: List[Dict[str, Any]] = field(default_factory=list)
    from_version: Optional[str] = None


# ═══════════════════════════════════════════════════════════════════════════
# MAIN CROP STATE
# ═══════════════════════════════════════════════════════════════════════════

@dataclass(frozen=True)
class CropState:
    """
    Single immutable source of truth.
    Every state change → NEW instance via transition().
    Previous states preserved in history stack.
    """
    # Versioning
    version: str = field(default_factory=lambda: str(uuid.uuid4()))
    timestamp: datetime = field(default_factory=datetime.utcnow)

    # ─── INPUT LAYER (validated) ───
    crop_type: Optional[str] = None
    planting_date: Optional[date] = None
    farm_area_ha: Optional[float] = None
    soil_type: Optional[str] = None
    well_capacity_m3: Optional[float] = None
    farm_lat: Optional[float] = None
    farm_lon: Optional[float] = None

    # ─── COMPUTED OUTPUTS ───
    lifecycle: Optional[CropLifecycle] = None
    weather: Optional[WeatherSnapshot] = None
    water_plan: Optional[WaterPlan] = None
    fertilizer_plan: Optional[FertilizerPlan] = None
    pesticide_plan: Optional[PesticidePlan] = None
    risk_report: Optional[RiskReport] = None
    future_plan: Optional[FuturePlan] = None

    # ─── VALIDATION STATE ───
    validation_errors: List[ErrorEvent] = field(default_factory=list)
    is_computable: bool = False

    # ─── AUDIT TRAIL ───
    computation_log: List[ComputationEvent] = field(default_factory=list)
    error_log: List[ErrorEvent] = field(default_factory=list)

    def transition(self, **changes) -> "CropState":
        """
        Create new state version with applied changes.
        NEVER modifies self. Logs transition for full audit.
        """
        new_log = [
            *self.computation_log,
            ComputationEvent(
                step="STATE_TRANSITION",
                from_version=self.version,
                changes=list(changes.keys()),
                timestamp=datetime.utcnow()
            )
        ]
        return replace(
            self,
            version=str(uuid.uuid4()),
            timestamp=datetime.utcnow(),
            computation_log=new_log,
            **changes
        )

    def with_error(self, error: ErrorEvent) -> "CropState":
        """Append error to log, return new state"""
        return replace(
            self,
            error_log=[*self.error_log, error],
            version=str(uuid.uuid4()),
            timestamp=datetime.utcnow()
        )

    def to_dict(self) -> dict:
        """Full state serialization for API responses"""
        return {
            "version": self.version,
            "timestamp": self.timestamp.isoformat(),
            "inputs": {
                "crop_type": self.crop_type,
                "planting_date": self.planting_date.isoformat() if self.planting_date else None,
                "farm_area_ha": self.farm_area_ha,
                "soil_type": self.soil_type
            },
            "lifecycle": self.lifecycle.to_dict() if self.lifecycle else None,
            "weather": self.weather.to_dict() if self.weather else None,
            "water_plan": self.water_plan.to_dict() if self.water_plan else None,
            "fertilizer_plan": self.fertilizer_plan.to_dict() if self.fertilizer_plan else None,
            "pesticide_plan": self.pesticide_plan.to_dict() if self.pesticide_plan else None,
            "risk_report": self.risk_report.to_dict() if self.risk_report else None,
            "future_plan": self.future_plan.to_dict() if self.future_plan else None,
            "is_computable": self.is_computable,
            "error_count": len(self.error_log),
            "computation_steps": len(self.computation_log)
        }
