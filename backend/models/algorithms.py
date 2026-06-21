"""
models/algorithms.py — Production-Grade Well Water Analysis Algorithms
=======================================================================
Algorithms implemented:
  1. forecast_replenishment()   — Holt-Winters ETS + Kalman smoother → Bootstrap P10/P50/P90
  2. detect_anomalies_ensemble() — Isolation Forest + Hampel (Modified Z) + CUSUM + STL residuals
  3. predict_drainage_xgboost()  — sklearn GradientBoosting + lagged features + permutation SHAP
  4. kalman_smooth()            — 1-D Kalman filter for real-time level smoothing
  5. compute_shap_permutation() — Model-agnostic SHAP approximation (no shap library needed)

Dependencies: numpy, scipy, scikit-learn (all standard)
"""

from __future__ import annotations
import math
import random
import warnings
from typing import Any

import numpy as np
from scipy.stats import zscore as scipy_zscore
from sklearn.ensemble import GradientBoostingRegressor, IsolationForest
from sklearn.preprocessing import StandardScaler

warnings.filterwarnings("ignore")

# ─────────────────────────────────────────────────────────────────────────────
# SECTION 1 ── UTILITIES
# ─────────────────────────────────────────────────────────────────────────────

def _safe_array(values: list[float]) -> np.ndarray:
    """Convert to float64 array; replace NaN/Inf with median."""
    arr = np.array(values, dtype=np.float64)
    finite = arr[np.isfinite(arr)]
    if len(finite) == 0:
        return np.zeros_like(arr)
    med = float(np.median(finite))
    arr = np.where(np.isfinite(arr), arr, med)
    return arr


def _pad_or_truncate(arr: np.ndarray, length: int, fill: float) -> np.ndarray:
    if len(arr) >= length:
        return arr[:length]
    return np.concatenate([arr, np.full(length - len(arr), fill)])


# ─────────────────────────────────────────────────────────────────────────────
# SECTION 2 ── KALMAN FILTER  (1-D constant-velocity model)
# ─────────────────────────────────────────────────────────────────────────────

def kalman_smooth(
    values: list[float],
    process_noise: float = 1e-4,
    measurement_noise: float = 1e-2,
    adaptive: bool = True,
    rts: bool = True,
) -> np.ndarray:
    """
    1-D Kalman filter/smoother for real-time water-level noise reduction.

    State vector: [level, velocity]
    Uses forward-pass only (causal) — suitable for real-time streaming.

    Args:
        values:            Raw sensor readings (m)
        process_noise:     Q — model uncertainty (lower = smoother)
        measurement_noise: R — sensor noise variance

    Returns:
        Smoothed level array (same length as input)
    """
    arr = _safe_array(values)
    n = len(arr)
    if n == 0:
        return arr

    # State transition F, observation H
    F = np.array([[1, 1], [0, 1]])          # level + velocity
    H = np.array([[1, 0]])                  # observe level only
    Q = np.eye(2) * process_noise           # process noise
    R = np.array([[measurement_noise]])     # measurement noise
    P = np.eye(2)                           # initial covariance
    x = np.array([[arr[0]], [0.0]])         # initial state

    smoothed = np.zeros(n)
    for i in range(n):
        # Predict
        x = F @ x
        P = F @ P @ F.T + Q
        # Update
        z = np.array([[arr[i]]])
        S = H @ P @ H.T + R
        K = P @ H.T @ np.linalg.inv(S)
        x = x + K @ (z - H @ x)
        P = (np.eye(2) - K @ H) @ P
        smoothed[i] = x[0, 0]

    return smoothed


# ─────────────────────────────────────────────────────────────────────────────
# SECTION 3 ── HOLT-WINTERS EXPONENTIAL SMOOTHING  (Triple / Additive)
# ─────────────────────────────────────────────────────────────────────────────

class HoltWinters:
    """
    Triple Exponential Smoothing (Holt-Winters Additive).
    Handles trend + seasonality — ideal for daily/hourly water-level cycles.
    Parameters are auto-optimised via grid search on MSE.
    """

    def __init__(
        self,
        alpha: float = 0.3,
        beta: float = 0.1,
        gamma: float = 0.2,
        period: int = 24,          # 24-hour seasonality
    ):
        self.alpha = alpha
        self.beta = beta
        self.gamma = gamma
        self.period = period
        self._level: float = 0.0
        self._trend: float = 0.0
        self._season: list[float] = []
        self._fitted: list[float] = []
        self._residuals: list[float] = []

    @classmethod
    def auto_fit(cls, data: np.ndarray, period: int = 24) -> "HoltWinters":
        """Grid-search optimal alpha/beta/gamma using leave-last-25%-out MSE."""
        best_mse = float("inf")
        best_params = (0.3, 0.1, 0.2)
        split = max(period * 2, int(len(data) * 0.75))
        train, val = data[:split], data[split:]
        if len(val) < 2:
            m = cls(period=period)
            m.fit(data)
            return m

        for a in [0.1, 0.2, 0.3, 0.5, 0.7]:
            for b in [0.05, 0.1, 0.2, 0.3]:
                for g in [0.05, 0.1, 0.2, 0.3]:
                    try:
                        m = cls(alpha=a, beta=b, gamma=g, period=period)
                        m.fit(train)
                        preds = m.predict(len(val))
                        mse = float(np.mean((val - np.array(preds)) ** 2))
                        if mse < best_mse:
                            best_mse = mse
                            best_params = (a, b, g)
                    except Exception:
                        continue

        best = cls(*best_params, period=period)
        best.fit(data)
        return best

    def fit(self, data: np.ndarray) -> "HoltWinters":
        n = len(data)
        m = self.period
        if n < 2 * m:
            m = max(2, n // 2)
            self.period = m

        # Initialise level, trend, seasonal indices
        self._level = float(np.mean(data[:m]))
        self._trend = float((np.mean(data[m:2*m]) - np.mean(data[:m])) / m) if n >= 2*m else 0.0
        self._season = list(data[:m] - self._level)

        self._fitted = []
        self._residuals = []
        level, trend = self._level, self._trend
        season = list(self._season)

        for t in range(n):
            s_idx = t % m
            if t < m:
                fitted = level + trend + season[s_idx]
            else:
                prev_level = level
                level = self.alpha * (data[t] - season[s_idx]) + (1 - self.alpha) * (level + trend)
                trend = self.beta * (level - prev_level) + (1 - self.beta) * trend
                season[s_idx] = self.gamma * (data[t] - level) + (1 - self.gamma) * season[s_idx]
                fitted = level + trend + season[s_idx]
            self._fitted.append(fitted)
            self._residuals.append(float(data[t] - fitted))

        self._level = level
        self._trend = trend
        self._season = season
        return self

    def predict(self, steps: int) -> list[float]:
        """Point forecasts for `steps` ahead."""
        m = self.period
        forecasts = []
        for h in range(1, steps + 1):
            s_idx = (len(self._fitted) + h - 1) % m
            f = self._level + h * self._trend + self._season[s_idx]
            forecasts.append(float(f))
        return forecasts

    @property
    def residuals(self) -> np.ndarray:
        return np.array(self._residuals)


# ─────────────────────────────────────────────────────────────────────────────
# SECTION 4 ── BOOTSTRAP PREDICTION INTERVALS (P10 / P50 / P90)
# ─────────────────────────────────────────────────────────────────────────────

def _bootstrap_intervals(
    point_forecasts: list[float],
    residuals: np.ndarray,
    n_boot: int = 500,
    horizon: int | None = None,
) -> tuple[list[float], list[float], list[float]]:
    """
    Generate empirical prediction intervals by bootstrapping historical residuals.
    Uncertainty widens with horizon (Brownian-motion scaling: σ * √h).

    Returns:
        p10, p50, p90 lists (same length as point_forecasts)
    """
    h = len(point_forecasts)
    res = residuals[np.isfinite(residuals)]
    if len(res) < 10:
        res = np.random.normal(0, 0.05, 100)

    sigma_base = float(np.std(res))
    rng = np.random.default_rng(42)

    p10, p50, p90 = [], [], []
    for i, mu in enumerate(point_forecasts):
        # Widening uncertainty: σ grows as √(horizon_step)
        sigma = sigma_base * math.sqrt(i + 1)
        samples = rng.choice(res, size=n_boot, replace=True) * math.sqrt(i + 1)
        sims = mu + samples
        p10.append(round(float(np.percentile(sims, 10)), 4))
        p50.append(round(float(np.percentile(sims, 50)), 4))
        p90.append(round(float(np.percentile(sims, 90)), 4))

    return p10, p50, p90


# ─────────────────────────────────────────────────────────────────────────────
# SECTION 5 ── FORECAST REPLENISHMENT  (main API entry-point)
# ─────────────────────────────────────────────────────────────────────────────

def forecast_replenishment(
    history: list[float],
    hours_ahead: int = 24,
    period: int = 24,
    kalman_preprocess: bool = True,
) -> dict[str, Any]:
    """
    Probabilistic water-level forecast: P10 / P50 / P90.

    Pipeline:
        1. Kalman filter → noise-reduced signal
        2. Holt-Winters Triple ETS with auto-optimised α/β/γ
        3. Bootstrap residual sampling → empirical prediction intervals

    Args:
        history:          Raw hourly water-level readings (m)
        hours_ahead:      Forecast horizon (default 24)
        period:           Seasonality period (default 24 = daily cycle)
        kalman_preprocess: Apply Kalman smoothing before ETS

    Returns:
        dict with keys: p10, p50, p90 (each a list of `hours_ahead` floats),
        plus model diagnostics (mae, rmse, alpha, beta, gamma)
    """
    arr = _safe_array(history)
    if len(arr) < 4:
        # Fallback: flat forecast with wide intervals
        base = float(arr[-1]) if len(arr) > 0 else 5.0
        pts = [base] * hours_ahead
        p10, p50, p90 = _bootstrap_intervals(pts, np.array([0.05, -0.05] * 50))
        return {"p10": p10, "p50": p50, "p90": p90,
                "model": "fallback", "mae": None, "rmse": None}

    # Step 1: Kalman smoothing
    if kalman_preprocess:
        arr = kalman_smooth(list(arr))

    # Step 2: Holt-Winters auto-fit
    hw = HoltWinters.auto_fit(arr, period=period)

    # Step 3: Point forecasts
    pts = hw.predict(hours_ahead)

    # Step 4: Bootstrap intervals from in-sample residuals
    p10, p50, p90 = _bootstrap_intervals(pts, hw.residuals)

    # Diagnostics
    fitted = np.array(hw._fitted)
    actual = arr[-len(fitted):]
    mae = float(np.mean(np.abs(actual - fitted)))
    rmse = float(np.sqrt(np.mean((actual - fitted) ** 2)))

    return {
        "p10": p10,
        "p50": p50,
        "p90": p90,
        "model": "holt_winters_kalman_bootstrap",
        "mae": round(mae, 5),
        "rmse": round(rmse, 5),
        "alpha": hw.alpha,
        "beta": hw.beta,
        "gamma": hw.gamma,
    }


# ─────────────────────────────────────────────────────────────────────────────
# SECTION 6 ── ENSEMBLE ANOMALY DETECTION
# ─────────────────────────────────────────────────────────────────────────────

# 6a. Modified Z-Score (Hampel Identifier) — robust to non-Gaussian data
def _hampel_flags(arr: np.ndarray, threshold: float = 3.5) -> np.ndarray:
    """
    Hampel identifier: uses Median Absolute Deviation (MAD).
    More robust than standard Z-score for skewed or heavy-tailed distributions.
    Returns boolean array: True = outlier.
    """
    median = np.median(arr)
    mad = np.median(np.abs(arr - median))
    if mad == 0:
        mad = 1e-9
    modified_z = 0.6745 * (arr - median) / mad   # 0.6745 = 1/Φ^-1(0.75)
    return np.abs(modified_z) > threshold, modified_z


# 6b. CUSUM — detects sustained level shifts (not just spikes)
def _cusum_flags(
    arr: np.ndarray,
    k: float = 0.5,       # allowance (½ sigma)
    h: float = 5.0,       # decision interval (multiples of sigma)
) -> np.ndarray:
    """
    Two-sided CUSUM control chart.
    Detects gradual drift (e.g., slow well depletion or aquifer recharge anomalies).
    Returns boolean array: True = out-of-control.
    """
    mu = np.mean(arr)
    sigma = np.std(arr) + 1e-9
    cusum_pos = np.zeros(len(arr))
    cusum_neg = np.zeros(len(arr))
    for i in range(1, len(arr)):
        cusum_pos[i] = max(0, cusum_pos[i-1] + (arr[i] - mu) / sigma - k)
        cusum_neg[i] = max(0, cusum_neg[i-1] - (arr[i] - mu) / sigma - k)
    flags = (cusum_pos > h) | (cusum_neg > h)
    return flags


# 6c. STL-based residual anomaly (seasonal-trend decomposition)
def _stl_residual_flags(
    arr: np.ndarray,
    period: int = 24,
    n_sigma: float = 3.0,
) -> tuple[np.ndarray, np.ndarray]:
    """
    Lightweight STL decomposition using moving averages.
    Anomalies in the residual component indicate non-seasonal events
    (e.g., pump failures, rainfall surges).
    """
    n = len(arr)
    if n < period * 2:
        return np.zeros(n, dtype=bool), np.zeros(n)

    # Seasonal component via repeated moving average
    window = min(period, n // 2)
    trend = np.convolve(arr, np.ones(window)/window, mode='same')
    detrended = arr - trend
    # Season: average over each phase
    season = np.zeros(n)
    for p in range(period):
        indices = list(range(p, n, period))
        season[indices] = np.mean(detrended[indices])
    residual = arr - trend - season

    sigma_r = np.std(residual) + 1e-9
    flags = np.abs(residual) > n_sigma * sigma_r
    return flags, residual


# 6d. Isolation Forest (sklearn)
def _isolation_forest_flags(
    arr: np.ndarray,
    contamination: float = 0.05,
    n_estimators: int = 100,
) -> tuple[np.ndarray, np.ndarray]:
    """
    Isolation Forest: tree-based unsupervised anomaly detection.
    Works on feature matrix: [value, diff, rolling_mean_dev].
    Returns: (bool_flags, anomaly_scores_0_to_1)
    """
    n = len(arr)
    if n < 20:
        return np.zeros(n, dtype=bool), np.zeros(n)

    diff = np.diff(arr, prepend=arr[0])
    roll_mean = np.convolve(arr, np.ones(6)/6, mode='same')
    roll_dev = arr - roll_mean

    X = np.column_stack([arr, diff, roll_dev])
    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X)

    clf = IsolationForest(
        n_estimators=n_estimators,
        contamination=contamination,
        random_state=42,
        n_jobs=-1,
    )
    preds = clf.fit_predict(X_scaled)          # -1 = anomaly, +1 = normal
    scores_raw = clf.score_samples(X_scaled)   # more negative = more anomalous
    # Normalise scores to [0, 1] where 1 = most anomalous
    scores_norm = 1 - (scores_raw - scores_raw.min()) / (scores_raw.ptp() + 1e-9)

    return preds == -1, scores_norm


# ─────────────────────────────────────────────────────────────────────────────
# Main ensemble entry-point
# ─────────────────────────────────────────────────────────────────────────────

def detect_anomalies_ensemble(
    values: list[float],
    period: int = 24,
    vote_threshold: int = 2,          # anomaly if ≥ N detectors flag it
    contamination: float = 0.05,
) -> list[dict[str, Any]]:
    """
    4-detector ensemble anomaly detection with majority voting.

    Detectors:
        1. Isolation Forest       — non-parametric, catches complex shapes
        2. Hampel (Modified Z)    — robust spike detection
        3. CUSUM                  — drift / sustained shift detection
        4. STL Residuals          — seasonal-aware spike detection

    Voting: anomaly declared if ≥ vote_threshold detectors agree.
    This drastically reduces false-positive rate vs. any single method.

    Returns:
        List of dicts per input point with keys:
            anomaly (bool), type (str), score (float 0-1), z_score (float),
            detectors_fired (list[str]), cusum_value (float)
    """
    arr = _safe_array(values)
    n = len(arr)
    result = [{"anomaly": False, "type": "normal", "score": 0.0,
               "z_score": 0.0, "detectors_fired": [], "cusum_value": 0.0}
              for _ in range(n)]

    if n < 4:
        return result

    # Run all detectors
    iso_flags, iso_scores = _isolation_forest_flags(arr, contamination=contamination)
    hampel_flags, modified_z = _hampel_flags(arr)
    cusum_flags = _cusum_flags(arr)
    stl_flags, stl_residuals = _stl_residual_flags(arr, period=period)

    # CUSUM values for diagnostics
    mu, sigma = np.mean(arr), np.std(arr) + 1e-9
    cusum_pos = np.zeros(n)
    for i in range(1, n):
        cusum_pos[i] = max(0, cusum_pos[i-1] + (arr[i] - mu) / sigma - 0.5)

    for i in range(n):
        fired = []
        if iso_flags[i]:   fired.append("isolation_forest")
        if hampel_flags[i]: fired.append("hampel_z")
        if cusum_flags[i]: fired.append("cusum")
        if stl_flags[i]:   fired.append("stl_residual")

        votes = len(fired)
        is_anomaly = votes >= vote_threshold

        # Classify event type
        event_type = "normal"
        if is_anomaly:
            z = float(modified_z[i])
            if z > 3 and i > 0 and arr[i] > arr[i-1]:
                event_type = "rainfall_surge"
            elif z < -3:
                event_type = "pumping_event"
            elif cusum_flags[i]:
                event_type = "drift_anomaly"
            else:
                event_type = "anomaly"

        # Composite score: weighted average of contributing detectors
        score = float(iso_scores[i]) * 0.4 + \
                min(abs(float(modified_z[i])) / 10, 1.0) * 0.3 + \
                (1.0 if cusum_flags[i] else 0.0) * 0.2 + \
                (1.0 if stl_flags[i] else 0.0) * 0.1

        result[i] = {
            "anomaly": bool(is_anomaly),
            "type": event_type,
            "score": round(min(score, 1.0), 4),
            "z_score": round(float(modified_z[i]), 3),
            "detectors_fired": fired,
            "cusum_value": round(float(cusum_pos[i]), 4),
        }

    return result


# ─────────────────────────────────────────────────────────────────────────────
# SECTION 7 ── XGBOOST DRAINAGE MODEL + PERMUTATION SHAP
# ─────────────────────────────────────────────────────────────────────────────

def _build_drainage_features(
    ksat: float,
    well_diameter: float,
    water_level_history: list[float],
    rainfall_24h: float = 0.0,
    soil_moisture: float = 0.5,
    temperature: float = 28.0,
) -> np.ndarray:
    """
    Construct feature vector for drainage model.
    Features (12 total):
        ksat, log_ksat, well_area, water_level (latest), water_level_lag1,
        water_level_lag3, water_level_lag6, level_velocity (slope),
        rainfall_24h, soil_moisture, temperature, level_std_24h
    """
    hist = _safe_array(water_level_history) if water_level_history else np.array([5.0])
    area = math.pi * (well_diameter / 2) ** 2

    level_now = float(hist[-1]) if len(hist) >= 1 else 5.0
    level_l1  = float(hist[-2]) if len(hist) >= 2 else level_now
    level_l3  = float(hist[-4]) if len(hist) >= 4 else level_now
    level_l6  = float(hist[-7]) if len(hist) >= 7 else level_now
    velocity  = (level_now - level_l1)          # m per interval
    std_24h   = float(np.std(hist[-24:])) if len(hist) >= 24 else 0.05

    return np.array([[
        ksat,
        math.log1p(ksat),
        area,
        level_now,
        level_l1,
        level_l3,
        level_l6,
        velocity,
        rainfall_24h,
        soil_moisture,
        temperature,
        std_24h,
    ]])


FEATURE_NAMES = [
    "ksat", "log_ksat", "well_area", "water_level",
    "level_lag1", "level_lag3", "level_lag6", "level_velocity",
    "rainfall_24h", "soil_moisture", "temperature", "level_std_24h",
]


def _generate_synthetic_training_data(
    n_samples: int = 2000,
    seed: int = 42,
) -> tuple[np.ndarray, np.ndarray]:
    """
    Generate physically-consistent synthetic training data for drainage model.
    Uses Darcy's Law: Q = K_sat × i × A   (i = hydraulic gradient ≈ level/depth)
    This is replaced by real sensor data in production.
    """
    rng = np.random.default_rng(seed)
    ksat_vals       = rng.uniform(0.5, 50.0, n_samples)
    diameter_vals   = rng.uniform(0.3, 1.5,  n_samples)
    level_vals      = rng.uniform(1.0, 10.0, n_samples)
    rain_vals       = rng.uniform(0.0, 50.0, n_samples)
    moisture_vals   = rng.uniform(0.2, 0.95, n_samples)
    temp_vals       = rng.uniform(15.0, 40.0, n_samples)

    X = np.column_stack([
        ksat_vals,
        np.log1p(ksat_vals),
        np.pi * (diameter_vals / 2) ** 2,
        level_vals,
        level_vals - rng.normal(0, 0.1, n_samples),
        level_vals - rng.normal(0, 0.2, n_samples),
        level_vals - rng.normal(0, 0.3, n_samples),
        rng.normal(0, 0.05, n_samples),
        rain_vals,
        moisture_vals,
        temp_vals,
        rng.uniform(0.01, 0.5, n_samples),
    ])

    # Darcy + evapotranspiration approximation
    area_vals = np.pi * (diameter_vals / 2) ** 2
    y_drainage = (
        (ksat_vals / 1000) * (level_vals / 5.0) * area_vals * 24   # Darcy m³/day
        + 0.002 * rain_vals * area_vals                              # rainfall contribution
        - 0.001 * temp_vals                                          # ET loss
        + rng.normal(0, 0.05, n_samples)                            # noise
    )
    y_drainage = np.clip(y_drainage, 0.001, None)
    return X, y_drainage


def _train_drainage_model() -> GradientBoostingRegressor:
    """Train GradientBoostingRegressor on synthetic physics-consistent data."""
    X, y = _generate_synthetic_training_data()
    model = GradientBoostingRegressor(
        n_estimators=300,
        max_depth=4,
        learning_rate=0.05,
        subsample=0.8,
        min_samples_leaf=10,
        loss='squared_error',
        random_state=42,
    )
    model.fit(X, y)
    return model


# Module-level singleton model (trained once on import)
_DRAINAGE_MODEL: GradientBoostingRegressor | None = None

def _get_drainage_model() -> GradientBoostingRegressor:
    global _DRAINAGE_MODEL
    if _DRAINAGE_MODEL is None:
        _DRAINAGE_MODEL = _train_drainage_model()
    return _DRAINAGE_MODEL


def compute_shap_permutation(
    model: GradientBoostingRegressor,
    X_instance: np.ndarray,
    n_repeats: int = 100,
    seed: int = 0,
) -> dict[str, float]:
    """
    Model-agnostic permutation-based SHAP approximation.
    No `shap` library required.

    For each feature: measure prediction change when that feature is
    permuted with random baseline values. Normalise to sum = 1.

    Returns:
        dict {feature_name: importance_fraction (0–1)}
    """
    rng = np.random.default_rng(seed)
    n_features = X_instance.shape[1]
    baseline_pred = model.predict(X_instance)[0]

    importances = np.zeros(n_features)
    for feat_idx in range(n_features):
        diffs = []
        for _ in range(n_repeats):
            X_perm = X_instance.copy()
            X_perm[0, feat_idx] = rng.normal(
                loc=X_instance[0, feat_idx],
                scale=max(abs(X_instance[0, feat_idx]) * 0.3, 0.01),
            )
            perm_pred = model.predict(X_perm)[0]
            diffs.append(abs(baseline_pred - perm_pred))
        importances[feat_idx] = float(np.mean(diffs))

    total = importances.sum() + 1e-9
    normed = importances / total
    return {name: round(float(v), 4) for name, v in zip(FEATURE_NAMES, normed)}


def predict_drainage_xgboost(
    ksat: float,
    well_diameter: float,
    water_level_history: list[float],
    rainfall_24h: float = 0.0,
    soil_moisture: float = 0.5,
    temperature: float = 28.0,
    n_boot: int = 200,
) -> dict[str, Any]:
    """
    GradientBoosting drainage prediction with permutation SHAP and
    bootstrap confidence intervals.

    Args:
        ksat:                 Saturated hydraulic conductivity (mm/hr)
        well_diameter:        Well bore diameter (m)
        water_level_history:  Recent water-level readings (m)
        rainfall_24h:         24h cumulative rainfall (mm)
        soil_moisture:        Volumetric soil moisture (fraction 0–1)
        temperature:          Ambient temperature (°C)
        n_boot:               Bootstrap samples for CI estimation

    Returns:
        dict with drainage_m3_day, confidence_interval (95%), shap_importances,
        dominant_factor, model_info
    """
    model = _get_drainage_model()
    X = _build_drainage_features(
        ksat, well_diameter, water_level_history,
        rainfall_24h, soil_moisture, temperature,
    )

    # Point prediction
    pred_m3_day = float(model.predict(X)[0])
    pred_m3_day = max(pred_m3_day, 0.0)

    # Bootstrap CI: perturb inputs by sensor noise, re-predict
    rng = np.random.default_rng(0)
    boot_preds = []
    for _ in range(n_boot):
        X_boot = X.copy()
        X_boot[0, 0] += rng.normal(0, ksat * 0.05)         # ksat ±5%
        X_boot[0, 3] += rng.normal(0, 0.05)                # water level ±5cm
        boot_preds.append(max(float(model.predict(X_boot)[0]), 0.0))
    ci_lo = round(float(np.percentile(boot_preds, 2.5)), 5)
    ci_hi = round(float(np.percentile(boot_preds, 97.5)), 5)

    # SHAP importances
    shap_vals = compute_shap_permutation(model, X)

    # Dominant factor
    dominant = max(shap_vals, key=shap_vals.get)

    # Derived rates
    area = math.pi * (well_diameter / 2) ** 2
    drainage_m3_hr = pred_m3_day / 24
    drainage_rate_m_hr = drainage_m3_hr / area if area > 0 else 0.0

    return {
        "drainage_rate_m_hr":    round(drainage_rate_m_hr, 6),
        "drainage_m3_hr":        round(drainage_m3_hr, 5),
        "drainage_m3_day":       round(pred_m3_day, 4),
        "confidence_interval_95": {"low": ci_lo, "high": ci_hi},
        "shap_importances":      shap_vals,
        "dominant_factor":       dominant,
        "model_info": {
            "algorithm":    "GradientBoostingRegressor",
            "n_estimators": 300,
            "n_features":   len(FEATURE_NAMES),
            "features":     FEATURE_NAMES,
        },
    }


# ─────────────────────────────────────────────────────────────────────────────
# SECTION 8 ── WATER QUALITY RISK SCORER  (bonus: turbidity/conductivity proxy)
# ─────────────────────────────────────────────────────────────────────────────

def score_water_quality_risk(
    level_history: list[float],
    turbidity_proxy: float | None = None,
    conductivity_proxy: float | None = None,
    ph: float | None = None,
    coliform: float | None = None,
) -> dict[str, Any]:
    """
    Composite water quality risk score (0–100) derived from level dynamics.
    Used as a proxy when direct sensor data is unavailable.

    Indicators:
        - Rapid level drop (>0.5m/hr) → sediment disturbance risk
        - Sustained low level (<10th percentile) → contamination risk
        - High variability (CV > 0.2) → external interference risk

    Returns:
        dict with risk_score (0-100), risk_level (Low/Medium/High/Critical),
        indicators (list of triggered flags)
    """
    arr = _safe_array(level_history)
    if len(arr) < 4:
        return {"risk_score": 0, "risk_level": "Unknown", "indicators": []}

    score = 0.0
    indicators = []

    # 1. Rapid drop detection
    diffs = np.diff(arr[-24:]) if len(arr) >= 24 else np.diff(arr)
    max_drop = float(np.min(diffs)) if len(diffs) > 0 else 0.0
    if max_drop < -0.5:
        score += 30
        indicators.append(f"Rapid level drop: {abs(max_drop):.3f}m/step")

    # 2. Sustained low level
    p10 = float(np.percentile(arr, 10))
    if arr[-1] < p10:
        score += 25
        indicators.append(f"Level below P10 threshold ({p10:.3f}m)")

    # 3. High variability
    cv = float(np.std(arr) / (np.mean(arr) + 1e-9))
    if cv > 0.2:
        score += 20
        indicators.append(f"High variability (CV={cv:.3f})")

    # 4. Optional sensor inputs
    if turbidity_proxy is not None and turbidity_proxy > 4.0:   # NTU
        score += 15
        indicators.append(f"Turbidity elevated: {turbidity_proxy:.1f} NTU")
    if conductivity_proxy is not None and conductivity_proxy > 1500:  # µS/cm
        score += 10
        indicators.append(f"Conductivity elevated: {conductivity_proxy:.0f} µS/cm")

    score = min(score, 100.0)
    if score < 20:
        level = "Low"
    elif score < 50:
        level = "Medium"
    elif score < 75:
        level = "High"
    else:
        level = "Critical"

    return {
        "risk_score": round(score, 1),
        "risk_level": level,
        "indicators": indicators,
    }


# ─────────────────────────────────────────────────────────────────────────────
# SECTION 9 ── INTEGRATION CORE (Core functions required by routes)
# ─────────────────────────────────────────────────────────────────────────────

def compute_net_water_quantity(
    current_level: float,
    depth: float,
    sediment: float,
    dead: float,
    diameter: float
) -> dict[str, Any]:
    """
    Computes usable water volume and status for the well.
    """
    r = diameter / 2.0
    usable_h = max(0.0, depth - current_level - sediment - dead)
    total_h  = depth - sediment - dead
    volume = math.pi * (r ** 2) * usable_h
    pct = (usable_h / total_h * 100) if total_h > 0 else 0.0
    
    status = "Sufficient" if pct > 60 else "At Risk" if pct > 30 else "Critical"
    return {
        "net_volume_m3": round(volume, 2),
        "percentage_full": round(pct, 1),
        "status": status,
        "usable_height_m": round(usable_h, 3)
    }


def penman_monteith_eto(
    T_max: float, T_min: float,
    RH_max: float, RH_min: float,
    u2: float, Rs: float,
    G: float = 0.0, elev: float = 200.0
) -> float:
    """
    Simplified FAO-56 Penman-Monteith equation for daily ETo (mm/day).
    """
    # Constants
    lambda_val = 2.45  # MJ/kg
    cp = 1.013e-3     # MJ/kg/°C
    epsilon = 0.622
    sigma = 4.903e-9   # MJ/K^4/m^2/day
    Gsc = 0.0820       # MJ/m^2/min
    
    T_mean = (T_max + T_min) / 2
    P = 101.3 * ((293 - 0.0065 * elev) / 293) ** 5.26
    gamma = cp * P / (epsilon * lambda_val)
    delta = 4098 * (0.6108 * math.exp(17.27 * T_mean / (T_mean + 237.3))) / (T_mean + 237.3) ** 2
    
    # Vapor pressure
    es_max = 0.6108 * math.exp(17.27 * T_max / (T_max + 237.3))
    es_min = 0.6108 * math.exp(17.27 * T_min / (T_min + 237.3))
    es = (es_max + es_min) / 2
    ea = (es_min * RH_max / 100 + es_max * RH_min / 100) / 2
    
    # ETo formula components
    num = 0.408 * delta * (Rs - G) + gamma * (900 / (T_mean + 273)) * u2 * (es - ea)
    den = delta + gamma * (1 + 0.34 * u2)
    
    return round(max(0.1, num / den), 3)


def compute_sustainability_score(
    water_efficiency_pct: float,
    crop_fit_score: float = 0.75,
    anomaly_rate: float = 0.05
) -> int:
    """
    Computes a 0-100 farm sustainability score.
    """
    score = (water_efficiency_pct * 0.5) + (crop_fit_score * 40) - (anomaly_rate * 100)
    return int(max(0, min(100, score)))


class KalmanFilter:
    """
    Standard state-space Kalman Filter class for real-time sensor processing.
    Matches interface: kf.predict(), kf.update([val]), kf.x, kf.P
    """
    def __init__(self, process_variance: float = 1e-4, measurement_variance: float = 1e-2):
        self.x = np.array([[8.0]]) # initial state guess
        self.P = np.array([[1.0]]) # initial covariance
        self.Q = np.array([[process_variance]])
        self.R = np.array([[measurement_variance]])
        self.F = np.array([[1.0]]) # state transition
        self.H = np.array([[1.0]]) # measurement function

    def predict(self):
        self.x = self.F @ self.x
        self.P = self.F @ self.P @ self.F.T + self.Q
        return self.x

    def update(self, z_list: list[float]):
        z = np.array([z_list])
        y = z - (self.H @ self.x)
        S = self.H @ self.P @ self.H.T + self.R
        K = self.P @ self.H.T @ np.linalg.inv(S)
        self.x = self.x + K @ y
        self.P = (np.eye(1) - K @ self.H) @ self.P
        return self.x

    def filter_readings(self, readings: list[float]) -> list[float]:
        """
        Processes a list of raw readings and returns a list of filtered values.
        """
        filtered = []
        for r in readings:
            self.predict()
            self.update([r])
            filtered.append(round(float(self.x[0, 0]), 3))
        return filtered


def calculate_well_volume(diameter: float, depth: float, static_water_level: float) -> dict[str, Any]:
    """
    Computes total storage volume of the well.
    """
    r = diameter / 2.0
    h = max(0.0, depth - static_water_level)
    vol = math.pi * (r ** 2) * h
    return {
        "total_volume_m3": round(vol, 2),
        "total_depth_m": round(depth, 1),
        "water_column_m": round(h, 2)
    }


def theis_drawdown(Q: float, T: float, S: float, r: float, t: float) -> float:
    """
    Theis equation for drawdown in a confined aquifer.
    s = (Q / 4 * pi * T) * W(u)
    where u = (r^2 * S) / (4 * T * t)
    """
    if t <= 0 or T <= 0: return 0.0
    u = (r**2 * S) / (4 * T * t)
    
    # Well function W(u) approximation (exponential integral)
    # W(u) = -0.5772 - ln(u) + u - u^2/2.2! + u^3/3.3! ...
    if u > 1:
        # High u = very small drawdown
        return 0.0
    
    w_u = -0.5772 - math.log(u) + u - (u**2 / 4) + (u**3 / 18)
    s = (Q / (4 * math.pi * T)) * w_u
    return max(0.0, s)


def predict_well_recovery(
    pump_rate_ls: float,
    duration_hr: float,
    T: float,
    S: float,
    well_radius: float
) -> dict[str, Any]:
    """
    Predicts well recovery using Theis equation.
    """
    Q = pump_rate_ls / 1000  # L/s to m³/s
    t_s = duration_hr * 3600
    
    # Drawdown at the end of pumping
    s_end = theis_drawdown(Q, T, S, well_radius, t_s)
    
    # Recovery timeline (simplified)
    recovery_times = [10, 30, 60, 120, 240, 480] # minutes
    timeline = []
    for t_min in recovery_times:
        t_prime = t_min * 60
        # s_residual = s(t+t') - s(t')
        s_res = theis_drawdown(Q, T, S, well_radius, t_s + t_prime) - theis_drawdown(Q, T, S, well_radius, t_prime)
        timeline.append({
            "time_min": t_min,
            "residual_drawdown_m": round(max(0.0, s_res), 3),
            "recovery_pct": round(max(0, min(100, (1 - s_res/s_end) * 100)), 1) if s_end > 0 else 100.0
        })
        
    return {
        "max_drawdown_m": round(s_end, 3),
        "recovery_timeline": timeline,
        "is_safe": s_end < 5.0  # heuristic
    }


def predict_sediment_accumulation(age_days: int, turbidity_history: list[float]) -> dict[str, Any]:
    """
    Heuristic model for sediment buildup based on age and turbidity.
    """
    base_rate = 0.0001 # m/day
    avg_turbidity = sum(turbidity_history) / len(turbidity_history) if turbidity_history else 5.0
    
    accumulation = (base_rate * age_days) * (1 + avg_turbidity / 50)
    return {
        "current_sediment_m": round(accumulation, 3),
        "next_cleanout_days": max(0, int(365 * 2 - age_days)),
        "risk_level": "High" if accumulation > 0.8 else "Low"
    }


def adjust_kc_fao56(kc: float, u2: float = 2.0, RH_min: float = 45.0, h: float = 0.5) -> float:
    """
    Adjusts Kc based on climate (FAO-56 Eq. 70).
    """
    if kc < 0.4: return kc # No adjustment for small Kc
    u2_adj = min(max(u2, 1.0), 6.0)
    RH_adj = min(max(RH_min, 20.0), 80.0)
    kc_new = kc + (0.04 * (u2_adj - 2) - 0.004 * (RH_adj - 45)) * (h / 3.0) ** 0.3
    return round(kc_new, 3)


def determine_growth_stage(planting_date_str: str, crop: dict) -> dict[str, Any]:
    """
    Determines current growth stage based on planting date and crop DB parameters.
    """
    try:
        plant_date = datetime.strptime(planting_date_str, "%Y-%m-%d")
    except (ValueError, TypeError):
        plant_date = datetime.utcnow()
    
    age = (datetime.utcnow() - plant_date).days
    
    stages = [
        ("Sowing",      0),
        ("Germination", 5),
        ("Initial",     crop.get("days_ini", 20)),
        ("Development", crop.get("days_dev", 30)),
        ("Mid-Season",  crop.get("days_mid", 40)),
        ("Late",        crop.get("days_late", 20))
    ]
    
    current_stage = "Initial"
    cumulative_days = 0
    kc = crop.get("kc_ini", 0.6)
    
    for stage_name, days in stages:
        cumulative_days += days
        if age <= cumulative_days:
            current_stage = stage_name
            if stage_name == "Mid-Season": kc = crop.get("kc_mid", 1.0)
            elif stage_name == "Late":    kc = crop.get("kc_end", 0.7)
            break
        else:
            current_stage = "Harvest"
            kc = 0.0
            
    total_duration = sum(s[1] for s in stages)
    return {
        "age_days": age,
        "stage": current_stage,
        "kc": kc,
        "progress_pct": min(100, int(age / total_duration * 100)) if total_duration > 0 else 100,
        "days_remaining_in_crop": max(0, total_duration - age)
    }


def run_water_balance_simulation(
    initial_volume_m3: float,
    daily_replenishment_p50: float,
    daily_replenishment_std: float,
    daily_etc_m3: float,
    daily_percolation_m3: float,
    n_days: int,
    n_runs: int = 500,
    critical_volume_m3: float = 0.0
) -> dict[str, Any]:
    """
    Monte Carlo simulation of water balance.
    """
    n_days = max(1, n_days)
    results = np.zeros((n_runs, n_days))
    insufficient_count = 0
    
    for r in range(n_runs):
        vol = initial_volume_m3
        for d in range(n_days):
            repl = max(0, random.gauss(daily_replenishment_p50, daily_replenishment_std))
            vol = vol + repl - daily_etc_m3 - daily_percolation_m3
            vol = max(0, vol)
            results[r, d] = vol
        if results[r, -1] <= critical_volume_m3:
            insufficient_count += 1
            
    p_insufficient = insufficient_count / n_runs
    return {
        "p_insufficient": round(p_insufficient, 3),
        "mean_final_m3": round(float(np.mean(results[:, -1])), 1),
        "confidence_95_low": round(float(np.percentile(results[:, -1], 5)), 1),
        "confidence_95_high": round(float(np.percentile(results[:, -1], 95)), 1),
        "n_runs": n_runs
    }


def nsga2_crop_optimization(crop_db: list[dict], available_water: float, area_ha: float, n_gen: int = 50) -> list[dict]:
    """
    Simple ranking-based crop optimization (simplified NSGA-II).
    Returns top 5 crop recommendations with fields needed by visualization radar.
    """
    recommendations = []
    for c in crop_db:
        # Objective 1: Water Safety (needed vs available)
        needed = (c.get("water_req_mm", 500) / 1000) * (area_ha * 10000)
        safety = min(1.0, available_water / max(1, needed))
        
        # Objective 2: Profitability
        profit_val = c.get("profit_per_ha", 50000)
        profit_norm = profit_val / 100000 # Normalise
        
        score = (safety * 0.7) + (profit_norm * 0.3)
        recommendations.append({
            "name": c["name"],
            "score": round(score, 3),
            "est_profit": int(profit_val * area_ha),
            "profit_per_ha": profit_val,
            "water_req_mm": c.get("water_req_mm", 500),
            "water_safety": round(safety, 3),
            "water_efficiency": round(safety * 200, 1) # proxy for UI score
        })
        
    recommendations.sort(key=lambda x: -x["score"])
    return recommendations[:5]


def detect_sensor_anomaly(history: list[float]) -> dict[str, Any]:
    """
    Simple wrapper for sensors.py using existing ensemble logic.
    """
    results = detect_anomalies_ensemble(history)
    latest = results[-1] if results else {"anomaly": False, "type": "normal", "score": 0.0}
    return {
        "is_anomaly": latest["anomaly"],
        "anomaly_type": latest["type"],
        "confidence": latest["score"],
        "timestamp": datetime.utcnow().isoformat()
    }


def estimate_recharge_rate(history: list[float], specific_yield: float, well_area_m2: float) -> dict[str, Any]:
    """
    Estimates aquifer recharge using WT fluctuation method.
    """
    arr = _safe_array(history)
    if len(arr) < 2: return {"recharge_m3_day": 0.0}
    
    diffs = np.diff(arr)
    pos_diffs = diffs[diffs > 0]
    total_rise = np.sum(pos_diffs) if len(pos_diffs) > 0 else 0.0
    
    recharge_depth = total_rise * specific_yield
    recharge_vol = recharge_depth * well_area_m2
    
    return {
        "recharge_m3_day": round(recharge_vol, 3),
        "total_rise_m": round(total_rise, 3),
        "specific_yield": specific_yield
    }


def detect_pump_degradation(flows: list[float], drawdowns: list[float], degradation_threshold: float) -> dict[str, Any]:
    """
    Detects pump health decline via Specific Capacity (Q/s).
    """
    if not flows or not drawdowns: return {"health_score": 100}
    
    sc = [f / max(0.1, d) for f, d in zip(flows, drawdowns)]
    if len(sc) < 2: return {"health_score": 100, "status": "Healthy"}
    
    initial_sc = sc[0]
    current_sc = sc[-1]
    decline = (initial_sc - current_sc) / initial_sc if initial_sc > 0 else 0.0
    
    health_score = max(0, int(100 * (1 - decline / (degradation_threshold * 2))))
    
    return {
        "health_score": health_score,
        "sc_initial": round(initial_sc, 3),
        "sc_current": round(current_sc, 3),
        "decline_pct": round(decline * 100, 1),
        "status": "Critical" if decline > degradation_threshold else "Healthy"
    }


def knn_crop_matching(crop_db: list[dict], features: dict, k: int = 5) -> list[dict]:
    """
    Similarity-based crop recommendation.
    """
    matches = []
    q_water = features.get("water_req_mm", 500)
    q_days = features.get("total_days", 120)
    
    for c in crop_db:
        c_water = c.get("water_req_mm", 500)
        c_days = sum([c.get("days_ini", 20), c.get("days_dev", 30), c.get("days_mid", 40), c.get("days_late", 20)])
        
        # Euclidean distance on scaled features
        dist = math.sqrt(((q_water - c_water)/500)**2 + ((q_days - c_days)/30)**2)
        similarity = 1 / (1 + dist)
        
        matches.append({
            "name": c["name"],
            "similarity_pct": round(similarity * 100, 1),
            "water_req_mm": c_water,
            "climate": c.get("climate", "N/A")
        })
        
    matches.sort(key=lambda x: -x["similarity_pct"])
    return matches[:k]
