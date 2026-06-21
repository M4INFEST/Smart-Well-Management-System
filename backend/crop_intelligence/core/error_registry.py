"""
Crop Intelligence Error Registry
──────────────────────────────────
All error types with codes, messages, and recovery strategies.
No swallowed exceptions. Every error surfaces with full context.
"""

from dataclasses import dataclass
from typing import Optional, List
from datetime import datetime
from enum import Enum


class ErrorCode(Enum):
    """Unique error identifiers for programmatic handling"""
    # Validation
    VALIDATION_ERROR = "E001"
    SCHEMA_ERROR = "E002"
    VALUE_OUT_OF_RANGE = "E003"
    UNKNOWN_CROP = "E004"

    # Physics
    NEGATIVE_WATER = "E005"
    PHYSICS_VIOLATION = "E006"
    HARVEST_VIOLATION = "E007"
    NEGATIVE_REQUIREMENT = "E008"

    # Data
    MISSING_DATA = "E009"
    INSUFFICIENT_DATA = "E010"
    DATA_UNAVAILABLE = "E011"

    # Weather
    WEATHER_API_ERROR = "E012"
    WEATHER_UNAVAILABLE = "E013"

    # Model
    MODEL_INFERENCE_ERROR = "E014"
    ALL_MODELS_FAILED = "E015"

    # State
    STATE_VERSION_NOT_FOUND = "E016"

    # System
    DATABASE_INTEGRITY_ERROR = "E017"
    CONFIGURATION_ERROR = "E018"


@dataclass(frozen=True)
class ErrorEvent:
    """Structured error event for logging and recovery"""
    code: ErrorCode
    message: str
    source: str  # Which engine/component raised this
    severity: str = "ERROR"  # ERROR, WARNING, INFO, CRITICAL
    recovery_strategy: str = "Check logs and input data"
    timestamp: datetime = None
    context: dict = None  # Additional context

    def __post_init__(self):
        if self.timestamp is None:
            object.__setattr__(self, 'timestamp', datetime.utcnow())
        if self.context is None:
            object.__setattr__(self, 'context', {})

    def __str__(self) -> str:
        return f"[{self.code.value}] {self.message} (source: {self.source})"

    def to_dict(self) -> dict:
        return {
            "code": self.code.value,
            "message": self.message,
            "source": self.source,
            "severity": self.severity,
            "recovery": self.recovery_strategy,
            "timestamp": self.timestamp.isoformat(),
            "context": self.context
        }


# ═══════════════════════════════════════════════════════════════════════════
# CUSTOM EXCEPTIONS — All inherit from CropIntelligenceError
# ═══════════════════════════════════════════════════════════════════════════

class CropIntelligenceError(Exception):
    """Base exception for all Crop Intelligence system errors"""
    code = ErrorCode.VALIDATION_ERROR
    recovery = "Check system logs"

    def to_event(self, source: str, severity: str = "ERROR") -> ErrorEvent:
        """Convert exception to ErrorEvent for logging"""
        return ErrorEvent(
            code=self.code,
            message=str(self),
            source=source,
            severity=severity,
            recovery_strategy=self.recovery
        )


# ───────────────────────────────────────────────────────────────────────────
# VALIDATION ERRORS
# ───────────────────────────────────────────────────────────────────────────

class ValidationError(CropIntelligenceError):
    code = ErrorCode.VALIDATION_ERROR
    recovery = "Verify input values match schema constraints"


class SchemaValidationError(CropIntelligenceError):
    code = ErrorCode.SCHEMA_ERROR
    recovery = "Check input matches required schema"


class SensorValueOutOfRangeError(CropIntelligenceError):
    code = ErrorCode.VALUE_OUT_OF_RANGE
    recovery = "Verify sensor readings; check for calibration drift"

    def __init__(self, sensor: str, value: float, valid_range: tuple):
        self.sensor = sensor
        self.value = value
        self.valid_range = valid_range
        msg = (
            f"Sensor {sensor} value {value} outside valid range "
            f"{valid_range[0]}-{valid_range[1]}"
        )
        super().__init__(msg)


class UnknownCropError(CropIntelligenceError):
    code = ErrorCode.UNKNOWN_CROP
    recovery = "Check CropDatabase for supported crop types"

    def __init__(self, crop_type: str, available: List[str] = None):
        msg = f"Crop type '{crop_type}' not found in database"
        if available:
            msg += f". Available: {', '.join(available[:5])}"
        super().__init__(msg)


# ───────────────────────────────────────────────────────────────────────────
# PHYSICS VIOLATIONS
# ───────────────────────────────────────────────────────────────────────────

class PhysicsViolationError(CropIntelligenceError):
    code = ErrorCode.PHYSICS_VIOLATION
    recovery = "Check input parameters for physical impossibility"


class NegativeWaterError(CropIntelligenceError):
    code = ErrorCode.NEGATIVE_WATER
    recovery = "Water requirement corrected to 0mm; rainfall exceeds crop ET"


class FuturePlantingDateError(CropIntelligenceError):
    code = ErrorCode.HARVEST_VIOLATION
    recovery = "Cannot compute lifecycle for future planting date"


class PostHarvestError(CropIntelligenceError):
    code = ErrorCode.HARVEST_VIOLATION
    recovery = "Crop has already been harvested"


class CropDatabaseIntegrityError(CropIntelligenceError):
    code = ErrorCode.DATABASE_INTEGRITY_ERROR
    recovery = "Crop database schema violation; check JSON format"


# ───────────────────────────────────────────────────────────────────────────
# DATA AVAILABILITY ERRORS
# ───────────────────────────────────────────────────────────────────────────

class MissingDataError(CropIntelligenceError):
    code = ErrorCode.MISSING_DATA
    recovery = "Provide required input or wait for data to become available"


class InsufficientDataError(CropIntelligenceError):
    code = ErrorCode.INSUFFICIENT_DATA
    recovery = "Accumulate more historical data; minimum threshold not met"

    def __init__(self, required: int, provided: int):
        msg = f"Need {required} data points, got {provided}"
        super().__init__(msg)


class WeatherUnavailableError(CropIntelligenceError):
    code = ErrorCode.WEATHER_UNAVAILABLE
    recovery = "Weather data unavailable; calculations paused"


# ───────────────────────────────────────────────────────────────────────────
# WEATHER API ERRORS
# ───────────────────────────────────────────────────────────────────────────

class WeatherAPIError(CropIntelligenceError):
    code = ErrorCode.WEATHER_API_ERROR
    recovery = "Check API credentials; retry in 1 minute"


class WeatherAPITimeoutError(WeatherAPIError):
    def __init__(self):
        super().__init__("Weather API request timed out")


# ───────────────────────────────────────────────────────────────────────────
# MODEL INFERENCE ERRORS
# ───────────────────────────────────────────────────────────────────────────

class ModelInferenceError(CropIntelligenceError):
    code = ErrorCode.MODEL_INFERENCE_ERROR
    recovery = "Model failed; ensemble will use remaining models"

    def __init__(self, model_name: str, reason: str):
        super().__init__(f"Model '{model_name}' inference failed: {reason}")


class AllModelsFailedError(CropIntelligenceError):
    code = ErrorCode.ALL_MODELS_FAILED
    recovery = "All ensemble models failed; system unavailable"


# ───────────────────────────────────────────────────────────────────────────
# STATE MANAGEMENT ERRORS
# ───────────────────────────────────────────────────────────────────────────

class StateVersionNotFoundError(CropIntelligenceError):
    code = ErrorCode.STATE_VERSION_NOT_FOUND
    recovery = "Requested state version not in history"


# ───────────────────────────────────────────────────────────────────────────
# CONFIGURATION ERRORS
# ───────────────────────────────────────────────────────────────────────────

class EnsembleConfigError(CropIntelligenceError):
    code = ErrorCode.CONFIGURATION_ERROR
    recovery = "Check ensemble model weights and configuration"


class UnknownSensorTypeError(CropIntelligenceError):
    code = ErrorCode.CONFIGURATION_ERROR
    recovery = "Sensor type not registered in pipeline"


# ═══════════════════════════════════════════════════════════════════════════
# ERROR FACTORY — Convert exceptions to events
# ═══════════════════════════════════════════════════════════════════════════

class ErrorFactory:
    """Helper to create error events from exceptions"""

    @staticmethod
    def from_exception(exc: Exception, source: str) -> ErrorEvent:
        if isinstance(exc, CropIntelligenceError):
            return exc.to_event(source)
        else:
            return ErrorEvent(
                code=ErrorCode.VALIDATION_ERROR,
                message=str(exc),
                source=source,
                severity="ERROR",
                recovery_strategy="See logs for details"
            )
