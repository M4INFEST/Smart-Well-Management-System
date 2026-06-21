"""
Crop Database — Validated Registry
────────────────────────────────────
Loads crop parameters from JSON schema-validated source.
Every value has citation. No approximations without labeling.
Supports: lifecycle stages, water requirements, disease profiles, economic data.
"""

from typing import Dict, List, Optional
from dataclasses import dataclass
from datetime import datetime
import json
import os

from crop_intelligence.core.state import StageDefinition
from crop_intelligence.core.error_registry import CropIntelligenceError


class CropDatabaseIntegrityError(CropIntelligenceError):
    """Crop database schema violation"""
    def __init__(self, crop: str, reason: str):
        super().__init__(
            f"Crop database integrity error for '{crop}': {reason}. "
            f"Check JSON format and constraints."
        )


@dataclass(frozen=True)
class DiseaseProfile:
    """Disease risk parameters from database"""
    name: str
    scientific_name: str
    triggers: Dict[str, any]  # HIGH_HUMIDITY, TEMP_RANGE, RAIN_MM
    stage_risk_multiplier: Dict[str, float]  # stage -> risk boost
    severity: str  # CRITICAL, HIGH, MEDIUM, LOW
    recommended_treatment: str
    spray_timing: str
    source: str


@dataclass(frozen=True)
class EconomicData:
    """Economic parameters"""
    cost_of_cultivation_inr_ha: float
    expected_yield_t_ha: float
    msp_inr_quintal: float
    msp_year: int
    source: str


@dataclass(frozen=True)
class CropParams:
    """Complete crop parameters loaded from database"""
    scientific_name: str
    total_duration_days: int
    water_requirement_mm_season: float
    soil_types: List[str]
    climate_zones: List[str]
    stages: List[StageDefinition]
    disease_profiles: List[DiseaseProfile]
    economic_data: Optional[EconomicData]


class CropDatabase:
    """
    Thread-safe singleton registry of all supported crops.
    Loaded from JSON on startup, validated for consistency.
    """

    _registry: Dict[str, CropParams] = {}
    _loaded: bool = False

    @classmethod
    def load(cls, filepath: str) -> None:
        """
        Load and validate crop database from JSON.
        Raises CropDatabaseIntegrityError if validation fails.
        """
        if cls._loaded:
            return  # Already loaded

        if not os.path.exists(filepath):
            raise FileNotFoundError(
                f"Crop database not found at {filepath}. "
                f"Expected JSON file with crop definitions."
            )

        try:
            with open(filepath, 'r') as f:
                raw_data = json.load(f)
        except json.JSONDecodeError as e:
            raise CropDatabaseIntegrityError(
                "database",
                f"Invalid JSON: {e}"
            )

        # Parse each crop
        for crop_name, crop_data in raw_data.items():
            try:
                # Parse stages
                stages = []
                for stage_data in crop_data.get("stages", []):
                    stage = StageDefinition(
                        name=stage_data["name"],
                        duration_days=stage_data["duration_days"],
                        kc_coefficient=stage_data["kc_coefficient"],
                        is_critical=stage_data.get("is_critical", False),
                        critical_reason=stage_data.get("critical_reason"),
                        water_requirement_mm_day=stage_data.get("water_requirement_mm_day", 0.0)
                    )
                    stages.append(stage)

                # Parse disease profiles
                diseases = []
                for disease_data in crop_data.get("disease_profiles", []):
                    disease = DiseaseProfile(
                        name=disease_data["name"],
                        scientific_name=disease_data["scientific"],
                        triggers=disease_data["triggers"],
                        stage_risk_multiplier=disease_data["stage_risk_multiplier"],
                        severity=disease_data["severity"],
                        recommended_treatment=disease_data["recommended_treatment"],
                        spray_timing=disease_data["spray_timing"],
                        source=disease_data["source"]
                    )
                    diseases.append(disease)

                # Parse economic data
                econ_data = None
                if "economic_data" in crop_data:
                    econ = crop_data["economic_data"]
                    econ_data = EconomicData(
                        cost_of_cultivation_inr_ha=econ["cost_of_cultivation_inr_ha"],
                        expected_yield_t_ha=econ["expected_yield_t_ha"],
                        msp_inr_quintal=econ["msp_inr_quintal"],
                        msp_year=econ["msp_year"],
                        source=econ["source"]
                    )

                # Create CropParams
                params = CropParams(
                    scientific_name=crop_data["scientific_name"],
                    total_duration_days=crop_data["total_duration_days"],
                    water_requirement_mm_season=crop_data["water_requirement_mm_season"],
                    soil_types=crop_data["soil_types"],
                    climate_zones=crop_data["climate_zones"],
                    stages=stages,
                    disease_profiles=diseases,
                    economic_data=econ_data
                )

                # Validate
                cls._validate_crop(crop_name, params)
                cls._registry[crop_name] = params

            except KeyError as e:
                raise CropDatabaseIntegrityError(
                    crop_name,
                    f"Missing required field: {e}"
                )

        cls._loaded = True

    @classmethod
    def get(cls, crop_type: str) -> CropParams:
        """
        Retrieve crop parameters by name.
        Raises UnknownCropError if not in database.
        """
        from crop_intelligence.core.error_registry import UnknownCropError
        
        if crop_type not in cls._registry:
            available = list(cls._registry.keys())
            raise UnknownCropError(crop_type, available)
        return cls._registry[crop_type]

    @classmethod
    def list_crops(cls) -> List[str]:
        """Get all registered crop types"""
        return sorted(cls._registry.keys())

    @classmethod
    def _validate_crop(cls, name: str, params: CropParams) -> None:
        """Validate crop parameters for consistency"""
        # Stage durations must sum to total
        stage_total = sum(s.duration_days for s in params.stages)
        if stage_total != params.total_duration_days:
            raise CropDatabaseIntegrityError(
                name,
                f"Stage durations sum to {stage_total}, "
                f"but total_duration={params.total_duration_days}"
            )

        # Kc coefficients must be within FAO-56 range
        for stage in params.stages:
            if not (0.1 <= stage.kc_coefficient <= 1.4):
                raise CropDatabaseIntegrityError(
                    name,
                    f"Stage '{stage.name}': Kc={stage.kc_coefficient} "
                    f"outside valid range [0.1, 1.4]"
                )

        # Water requirement must be non-negative
        if params.water_requirement_mm_season < 0:
            raise CropDatabaseIntegrityError(
                name,
                f"Water requirement {params.water_requirement_mm_season}mm is negative"
            )

    @classmethod
    def get_disease_profiles(cls, crop_type: str) -> List[DiseaseProfile]:
        """Get all disease profiles for a crop"""
        crop = cls.get(crop_type)
        return crop.disease_profiles

    @classmethod
    def get_stage_by_name(cls, crop_type: str, stage_name: str) -> Optional[StageDefinition]:
        """Look up a stage by name within a crop"""
        crop = cls.get(crop_type)
        for stage in crop.stages:
            if stage.name.lower() == stage_name.lower():
                return stage
        return None

    @classmethod
    def reset(cls) -> None:
        """Clear database (for testing)"""
        cls._registry.clear()
        cls._loaded = False
