"""
Phase 1 Unit Tests — Foundation Layer
──────────────────────────────────────
Tests for immutable state, provenance, errors, validation, and cache.
All tests must pass before moving to Phase 2 (engine implementation).
"""

import pytest
from datetime import date, datetime, timedelta
from marshmallow import ValidationError

# Import all Phase 1 modules
from crop_intelligence.core import (
    CropState,
    CropLifecycle,
    ProvenanceChain,
    ProvenanceStep,
    ProvenancePatterns,
    ComputationCache,
    InputValidator,
    CropInputSchema,
    UnknownCropError,
    ErrorCode,
    ErrorEvent,
    GrowthStage,
)
from crop_intelligence.models import CropDatabase
from crop_intelligence.core.state import StageDefinition


# ═══════════════════════════════════════════════════════════════════════════
# PROVENANCE TESTS
# ═══════════════════════════════════════════════════════════════════════════

class TestProvenanceChain:
    """Test provenance tracing system"""

    def test_single_step_chain(self):
        """Can create single-step provenance"""
        chain = ProvenanceChain(steps=[
            ProvenanceStep("input", "ET0=4.2mm")
        ])
        assert len(chain.steps) == 1
        assert chain.steps[0].label == "input"
        assert "4.2" in chain.render_human()

    def test_multi_step_chain(self):
        """Multi-step provenance renders correctly"""
        chain = ProvenanceChain(steps=[
            ProvenanceStep("input", "Kc=0.8"),
            ProvenanceStep("formula", "ETc = ET0 × Kc"),
            ProvenanceStep("result", "ETc=3.36mm")
        ])
        assert len(chain.steps) == 3
        rendered = chain.render_human()
        assert "[INPUT]" in rendered
        assert "[FORMULA]" in rendered
        assert "[RESULT]" in rendered
        assert " → " in rendered

    def test_provenance_add_step(self):
        """Can add steps to existing chain"""
        chain = ProvenanceChain(steps=[
            ProvenanceStep("input", "value=100")
        ])
        new_chain = chain.add_step("transform", "×2")
        assert len(chain.steps) == 1  # Original unchanged
        assert len(new_chain.steps) == 2  # New has extra step

    def test_provenance_json_serialization(self):
        """Provenance can be serialized to JSON"""
        chain = ProvenanceChain(steps=[
            ProvenanceStep("input", "test"),
            ProvenanceStep("result", "output")
        ])
        json_data = chain.render_json()
        assert "steps" in json_data
        assert len(json_data["steps"]) == 2
        assert json_data["steps"][0]["label"] == "input"

    def test_provenance_patterns_simple(self):
        """Simple pattern creates single-step chain"""
        chain = ProvenancePatterns.simple(42)
        assert len(chain.steps) == 1
        assert "42" in chain.render_human()

    def test_provenance_patterns_formula(self):
        """Formula pattern tracks inputs and formula"""
        chain = ProvenancePatterns.formula(
            label="ET0 Penman-Monteith",
            formula="ET0 = (0.408*Δ*Rn + γ*Cn/(T+273)*u2*(es-ea)) / (Δ + γ*(1+Cd*u2))",
            input_vals={"Rn": 15, "T": 25, "u2": 2.5},
            result=4.2
        )
        assert len(chain.steps) == 3
        rendered = chain.render_human()
        assert "input" in rendered.lower()
        assert "formula" in rendered.lower()

    def test_provenance_summary(self):
        """Summary shows first and last steps"""
        chain = ProvenanceChain(steps=[
            ProvenanceStep("step1", "a"),
            ProvenanceStep("step2", "b"),
            ProvenanceStep("step3", "c"),
            ProvenanceStep("step4", "d"),
        ])
        summary = chain.summary()
        assert "[STEP1]" in summary
        assert "[STEP4]" in summary
        assert "2 steps" in summary  # Middle steps collapsed


# ═══════════════════════════════════════════════════════════════════════════
# CROP STATE IMMUTABILITY TESTS
# ═══════════════════════════════════════════════════════════════════════════

class TestCropStateImmutability:
    """Verify that CropState is truly immutable"""

    def test_state_is_frozen(self):
        """Cannot modify fields after creation"""
        state = CropState(crop_type="Rice")
        with pytest.raises(AttributeError):
            state.crop_type = "Wheat"

    def test_state_transition_creates_new_instance(self):
        """Transition creates new state, doesn't modify original"""
        state1 = CropState(crop_type="Rice", planting_date=date(2024, 1, 1))
        state2 = state1.transition(crop_type="Wheat")

        assert state1.crop_type == "Rice"
        assert state2.crop_type == "Wheat"
        assert state1.version != state2.version
        assert state1.timestamp <= state2.timestamp

    def test_state_version_changes_on_transition(self):
        """Each transition gets unique version UUID"""
        state = CropState()
        v1 = state.version

        state = state.transition(crop_type="Rice")
        v2 = state.version
        assert v1 != v2

        state = state.transition(planting_date=date(2024, 1, 1))
        v3 = state.version
        assert v2 != v3

    def test_state_error_log_immutable(self):
        """Error log cannot be modified, only extended"""
        from crop_intelligence.core.error_registry import ErrorEvent, ErrorCode
        
        state = CropState()
        error = ErrorEvent(
            code=ErrorCode.VALIDATION_ERROR,
            message="Test error",
            source="test"
        )
        state_with_error = state.with_error(error)

        assert len(state.error_log) == 0
        assert len(state_with_error.error_log) == 1
        assert state_with_error.error_log[0].message == "Test error"

    def test_state_serialization(self):
        """State can be serialized to dict"""
        state = CropState(
            crop_type="Rice",
            planting_date=date(2024, 1, 15),
            farm_area_ha=2.5
        )
        data = state.to_dict()
        assert data["inputs"]["crop_type"] == "Rice"
        assert data["inputs"]["planting_date"] == "2024-01-15"
        assert data["inputs"]["farm_area_ha"] == 2.5


# ═══════════════════════════════════════════════════════════════════════════
# COMPUTATION CACHE TESTS
# ═══════════════════════════════════════════════════════════════════════════

class TestComputationCache:
    """Test LRU cache with TTL"""

    def test_cache_set_get(self):
        """Can store and retrieve values"""
        cache = ComputationCache()
        cache.set("key1", 42)
        assert cache.get("key1") == 42

    def test_cache_miss(self):
        """Returns None for missing keys"""
        cache = ComputationCache()
        assert cache.get("nonexistent") is None

    def test_cache_expiration(self):
        """Values expire after TTL"""
        cache = ComputationCache(ttl_seconds=1)
        cache.set("key1", 42)
        assert cache.get("key1") == 42

        # Manually set old timestamp to simulate expiration
        entry = cache._cache["key1"]
        cache._cache["key1"] = entry.__class__(
            value=42,
            created_at=datetime.utcnow() - timedelta(seconds=2)
        )
        assert cache.get("key1") is None

    def test_cache_lru_eviction(self):
        """Least recently used item evicted when full"""
        cache = ComputationCache(max_size=3)
        cache.set("a", 1)
        cache.set("b", 2)
        cache.set("c", 3)
        assert len(cache._cache) == 3

        # Access 'a' to make it most recent
        cache.get("a")

        # Add new item - 'b' should be evicted (least recent)
        cache.set("d", 4)
        assert len(cache._cache) == 3
        assert cache.get("a") == 1
        assert cache.get("b") is None  # Evicted
        assert cache.get("c") == 3
        assert cache.get("d") == 4

    def test_cache_deterministic_key(self):
        """Same inputs produce same cache key"""
        key1 = ComputationCache.make_key(25, 80, 5)
        key2 = ComputationCache.make_key(25, 80, 5)
        assert key1 == key2

    def test_cache_different_inputs_different_keys(self):
        """Different inputs produce different keys"""
        key1 = ComputationCache.make_key(25, 80, 5)
        key2 = ComputationCache.make_key(26, 80, 5)
        assert key1 != key2

    def test_cache_stats(self):
        """Can retrieve cache statistics"""
        cache = ComputationCache()
        cache.set("key1", 1)
        cache.get("key1")  # Hit
        cache.get("key2")  # Miss

        stats = cache.stats()
        assert stats["hits"] == 1
        assert stats["misses"] == 1
        assert stats["size"] == 1


# ═══════════════════════════════════════════════════════════════════════════
# INPUT VALIDATION TESTS
# ═══════════════════════════════════════════════════════════════════════════

class TestInputValidation:
    """Test input schema and validation"""

    @pytest.fixture(autouse=True)
    def setup_database(self):
        """Load crop database before each test"""
        import os
        # Path relative to test file
        test_dir = os.path.dirname(os.path.abspath(__file__))
        db_path = os.path.join(test_dir, "data", "crop_database.json")
        if not CropDatabase._loaded:
            CropDatabase.load(db_path)

    def test_valid_input(self):
        """Accepts valid input data"""
        data = {
            "crop_type": "Rice",
            "planting_date": "2024-01-15",
            "farm_area_ha": 2.5,
            "soil_type": "Clay Loam",
            "well_capacity_m3": 100,
            "farm_lat": 25.5,
            "farm_lon": 80.5
        }
        state = InputValidator.validate(data)
        assert state.crop_type == "Rice"
        assert state.farm_area_ha == 2.5
        assert state.is_computable is True

    def test_missing_required_field(self):
        """Rejects missing required fields"""
        data = {
            "crop_type": "Rice",
            # Missing other required fields
        }
        with pytest.raises(ValidationError) as exc_info:
            InputValidator.validate(data)
        assert "planting_date" in str(exc_info.value)

    def test_invalid_crop_type(self):
        """Rejects unknown crop"""
        data = {
            "crop_type": "UnknownCrop",
            "planting_date": "2024-01-15",
            "farm_area_ha": 2.5,
            "soil_type": "Clay Loam",
            "well_capacity_m3": 100,
            "farm_lat": 25.5,
            "farm_lon": 80.5
        }
        with pytest.raises(ValidationError):
            InputValidator.validate(data)

    def test_invalid_soil_type(self):
        """Rejects invalid soil type"""
        data = {
            "crop_type": "Rice",
            "planting_date": "2024-01-15",
            "farm_area_ha": 2.5,
            "soil_type": "InvalidSoil",
            "well_capacity_m3": 100,
            "farm_lat": 25.5,
            "farm_lon": 80.5
        }
        with pytest.raises(ValidationError):
            InputValidator.validate(data)

    def test_area_out_of_range(self):
        """Rejects area outside valid range"""
        data = {
            "crop_type": "Rice",
            "planting_date": "2024-01-15",
            "farm_area_ha": -1,  # Invalid
            "soil_type": "Clay Loam",
            "well_capacity_m3": 100,
            "farm_lat": 25.5,
            "farm_lon": 80.5
        }
        with pytest.raises(ValidationError):
            InputValidator.validate(data)

    def test_future_planting_date(self):
        """Rejects planting date too far in future"""
        future = date.today() + timedelta(days=400)
        data = {
            "crop_type": "Rice",
            "planting_date": future.isoformat(),
            "farm_area_ha": 2.5,
            "soil_type": "Clay Loam",
            "well_capacity_m3": 100,
            "farm_lat": 25.5,
            "farm_lon": 80.5
        }
        with pytest.raises(ValidationError):
            InputValidator.validate(data)

    def test_lat_lon_bounds(self):
        """Validates latitude and longitude bounds"""
        data = {
            "crop_type": "Rice",
            "planting_date": "2024-01-15",
            "farm_area_ha": 2.5,
            "soil_type": "Clay Loam",
            "well_capacity_m3": 100,
            "farm_lat": 95,  # > 90
            "farm_lon": 80.5
        }
        with pytest.raises(ValidationError):
            InputValidator.validate(data)

        data["farm_lat"] = 25.5
        data["farm_lon"] = 200  # > 180
        with pytest.raises(ValidationError):
            InputValidator.validate(data)


# ═══════════════════════════════════════════════════════════════════════════
# ERROR REGISTRY TESTS
# ═══════════════════════════════════════════════════════════════════════════

class TestErrorRegistry:
    """Test error types and error events"""

    def test_error_event_creation(self):
        """Can create error events"""
        error = ErrorEvent(
            code=ErrorCode.VALIDATION_ERROR,
            message="Invalid crop type",
            source="InputValidator",
            severity="ERROR"
        )
        assert error.code == ErrorCode.VALIDATION_ERROR
        assert "Invalid crop type" in str(error)

    def test_error_to_dict(self):
        """Error events serialize to dict"""
        error = ErrorEvent(
            code=ErrorCode.UNKNOWN_CROP,
            message="Crop not found",
            source="CropDatabase"
        )
        data = error.to_dict()
        assert data["code"] == "E004"
        assert data["message"] == "Crop not found"
        assert data["source"] == "CropDatabase"

    def test_error_timestamp(self):
        """Error events have timestamps"""
        error = ErrorEvent(
            code=ErrorCode.VALIDATION_ERROR,
            message="Test",
            source="test"
        )
        assert error.timestamp is not None
        assert isinstance(error.timestamp, datetime)


# ═══════════════════════════════════════════════════════════════════════════
# CROP DATABASE TESTS
# ═══════════════════════════════════════════════════════════════════════════

class TestCropDatabase:
    """Test crop database loading and validation"""

    @pytest.fixture(autouse=True)
    def setup_database(self):
        """Load database before each test"""
        import os
        test_dir = os.path.dirname(os.path.abspath(__file__))
        db_path = os.path.join(test_dir, "data", "crop_database.json")
        CropDatabase.reset()
        CropDatabase.load(db_path)
        yield
        CropDatabase.reset()

    def test_database_loaded(self):
        """Database loads successfully"""
        crops = CropDatabase.list_crops()
        assert len(crops) > 0
        assert "Rice" in crops

    def test_get_crop_params(self):
        """Can retrieve crop parameters"""
        rice = CropDatabase.get("Rice")
        assert rice.scientific_name == "Oryza sativa"
        assert rice.total_duration_days == 120

    def test_get_unknown_crop_raises_error(self):
        """Raises error for unknown crop"""
        with pytest.raises(UnknownCropError):
            CropDatabase.get("UnknownCrop")

    def test_crop_stages_validated(self):
        """Crop stages sum to total duration"""
        rice = CropDatabase.get("Rice")
        stage_total = sum(s.duration_days for s in rice.stages)
        assert stage_total == rice.total_duration_days

    def test_kc_coefficients_valid(self):
        """Kc coefficients within FAO-56 range"""
        for crop_name in CropDatabase.list_crops():
            crop = CropDatabase.get(crop_name)
            for stage in crop.stages:
                assert 0.1 <= stage.kc_coefficient <= 1.4, \
                    f"{crop_name} stage {stage.name}: Kc={stage.kc_coefficient}"


# ═══════════════════════════════════════════════════════════════════════════
# RUN TESTS
# ═══════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
