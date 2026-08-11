"""Shared config and model feature helpers."""

from __future__ import annotations

import os
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv

# backend/app/core/config.py -> repo root is parents[3]
ROOT = Path(__file__).resolve().parents[3]
ENV_PATH = ROOT / ".env"
ARTIFACTS_DIR = ROOT / "backend" / "artifacts"
MODEL_PATH = ARTIFACTS_DIR / "taxi_price_model.pkl"


def load_env(override: bool = True) -> None:
    """Load variables from the project .env into process environment."""
    load_dotenv(dotenv_path=ENV_PATH, override=override)


load_env(override=True)

FEATURE_ORDER = [
    "Trip_Distance_km",
    "Time_of_Day",
    "Day_of_Week",
    "Passenger_Count",
    "Traffic_Conditions",
    "Weather",
    "Base_Fare",
    "Per_Km_Rate",
    "Per_Minute_Rate",
    "Trip_Duration_Minutes",
    "Average_Speed_kmh",
    "Distance_Band",
    "Duration_Band",
]

ALLOWED_TIME_OF_DAY = {"Morning", "Afternoon", "Evening", "Night"}
ALLOWED_DAY_OF_WEEK = {"Weekday", "Weekend"}
ALLOWED_TRAFFIC = {"Low", "Medium", "High"}
ALLOWED_WEATHER = {"Clear", "Rain", "Snow"}


def require_env(*names: str) -> dict[str, str]:
    load_env(override=True)
    values = {}
    missing = []
    for name in names:
        value = (os.getenv(name) or "").strip()
        if not value:
            missing.append(name)
        values[name] = value
    if missing:
        raise RuntimeError(
            "Missing API key(s) in .env: "
            + ", ".join(missing)
            + f". Add them to {ENV_PATH} and save the file."
        )
    return values


def distance_band(distance_km: float) -> str:
    if distance_km <= 3:
        return "Short"
    if distance_km <= 8:
        return "Medium"
    if distance_km <= 15:
        return "Long"
    return "Very_Long"


def duration_band(duration_min: float) -> str:
    if duration_min <= 10:
        return "Quick"
    if duration_min <= 25:
        return "Standard"
    if duration_min <= 45:
        return "Long"
    return "Very_Long"


def build_model_frame(features: dict) -> pd.DataFrame:
    distance = float(features["Trip_Distance_km"])
    duration = float(features["Trip_Duration_Minutes"])
    avg_speed = distance / (duration / 60) if duration > 0 else 0.0

    row = {
        "Trip_Distance_km": distance,
        "Time_of_Day": features["Time_of_Day"],
        "Day_of_Week": features["Day_of_Week"],
        "Passenger_Count": int(features["Passenger_Count"]),
        "Traffic_Conditions": features["Traffic_Conditions"],
        "Weather": features["Weather"],
        "Base_Fare": float(features["Base_Fare"]),
        "Per_Km_Rate": float(features["Per_Km_Rate"]),
        "Per_Minute_Rate": float(features["Per_Minute_Rate"]),
        "Trip_Duration_Minutes": duration,
        "Average_Speed_kmh": avg_speed,
        "Distance_Band": distance_band(distance),
        "Duration_Band": duration_band(duration),
    }
    return pd.DataFrame([row], columns=FEATURE_ORDER)
