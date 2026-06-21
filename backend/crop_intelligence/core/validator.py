"""
Input Validation — Schema + Runtime Guards
────────────────────────────────────────────
All user inputs validated before entering computation engines.
No ghost values pass validation. Every error is explicit.
"""

from marshmallow import Schema, fields, validates, ValidationError, validate, post_load
from datetime import date
import math

from crop_intelligence.core.state import CropState
from crop_intelligence.models import CropDatabase


class CropInputSchema(Schema):
    """Validates all required crop setup inputs"""

    crop_type = fields.Str(
        required=True,
        error_messages={"required": "crop_type is required"}
    )
    planting_date = fields.Date(
        required=True,
        error_messages={"required": "planting_date is required (YYYY-MM-DD)"}
    )
    farm_area_ha = fields.Float(
        required=True,
        validate=validate.Range(min=0.01, max=10000),
        error_messages={
            "required": "farm_area_ha is required",
            "validator_failed": "farm_area_ha must be between 0.01 and 10000"
        }
    )
    soil_type = fields.Str(
        required=True,
        validate=validate.OneOf(
            ["Clay", "Clay Loam", "Loam", "Sandy Loam", "Sand", "Silt", "Silt Loam"],
            error="soil_type must be one of: Clay, Clay Loam, Loam, Sandy Loam, Sand, Silt, Silt Loam"
        ),
        error_messages={"required": "soil_type is required"}
    )
    well_capacity_m3 = fields.Float(
        required=True,
        validate=validate.Range(min=0.01, max=10000),
        error_messages={
            "required": "well_capacity_m3 is required",
            "validator_failed": "well_capacity_m3 must be between 0.01 and 10000"
        }
    )
    farm_lat = fields.Float(
        required=True,
        validate=validate.Range(min=-90, max=90),
        error_messages={
            "required": "farm_lat is required",
            "validator_failed": "farm_lat must be between -90 and 90"
        }
    )
    farm_lon = fields.Float(
        required=True,
        validate=validate.Range(min=-180, max=180),
        error_messages={
            "required": "farm_lon is required",
            "validator_failed": "farm_lon must be between -180 and 180"
        }
    )

    @validates("crop_type")
    def validate_crop_type(self, value):
        """Check if crop exists in database"""
        try:
            if value not in CropDatabase.list_crops():
                available = ", ".join(CropDatabase.list_crops()[:5])
                raise ValidationError(
                    f"Unknown crop type '{value}'. "
                    f"Supported crops: {available}"
                )
        except Exception as e:
            raise ValidationError(f"Crop validation failed: {str(e)}")

    @validates("planting_date")
    def validate_planting_date(self, value, **kwargs):
        """Ensure planting date is reasonable (not too far future/past)"""
        today = date.today()
        days_from_today = (value - today).days

        if days_from_today > 365:
            raise ValidationError(
                f"Planting date {value} is more than 1 year in the future. "
                f"Cannot compute lifecycle for future planting."
            )

        if days_from_today < -730:
            raise ValidationError(
                f"Planting date {value} is more than 2 years in the past. "
                f"Crop would have long since harvested."
            )

    @post_load
    def create_state(self, data, **kwargs):
        """Convert validated data to CropState"""
        return CropState(
            crop_type=data["crop_type"],
            planting_date=data["planting_date"],
            farm_area_ha=data["farm_area_ha"],
            soil_type=data["soil_type"],
            well_capacity_m3=data["well_capacity_m3"],
            farm_lat=data["farm_lat"],
            farm_lon=data["farm_lon"],
            is_computable=True
        )


class InputValidator:
    """
    High-level validation orchestrator.
    Coordinates schema validation with runtime guards.
    """

    schema = CropInputSchema()

    @staticmethod
    def validate(data: dict) -> CropState:
        """
        Validate input data dictionary.
        Returns CropState if valid.
        Raises ValidationError if invalid.
        """
        try:
            state = InputValidator.schema.load(data)
            return state
        except ValidationError as e:
            # Re-raise with full error details
            raise ValidationError(
                f"Input validation failed: {e.messages}"
            )

    @staticmethod
    def validate_numeric_range(
        value: float,
        name: str,
        min_val: float = None,
        max_val: float = None
    ) -> None:
        """Runtime check for numeric bounds"""
        if min_val is not None and value < min_val:
            raise ValidationError(
                f"{name} = {value} is below minimum {min_val}"
            )
        if max_val is not None and value > max_val:
            raise ValidationError(
                f"{name} = {value} exceeds maximum {max_val}"
            )

    @staticmethod
    def validate_water_requirement(
        net_irrigation_mm: float,
        stage_name: str
    ) -> None:
        """Special validation for water requirements"""
        if net_irrigation_mm < 0 and not math.isclose(net_irrigation_mm, 0, abs_tol=1e-6):
            raise ValidationError(
                f"Water requirement {net_irrigation_mm}mm is negative "
                f"for stage {stage_name}. This violates physical laws."
            )

    @staticmethod
    def validate_state_for_computation(state: CropState) -> None:
        """
        Runtime check: ensure state has all required inputs
        before attempting computation pipeline.
        """
        required_fields = [
            ("crop_type", state.crop_type),
            ("planting_date", state.planting_date),
            ("farm_area_ha", state.farm_area_ha),
            ("soil_type", state.soil_type),
            ("well_capacity_m3", state.well_capacity_m3),
            ("farm_lat", state.farm_lat),
            ("farm_lon", state.farm_lon),
        ]

        missing = [name for name, value in required_fields if value is None]
        if missing:
            raise ValidationError(
                f"Cannot compute: missing required fields: {', '.join(missing)}"
            )
