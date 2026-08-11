"""Train the taxi price model and save the full sklearn pipeline as a pickle file."""

from __future__ import annotations

import pickle
import re
from pathlib import Path

import kagglehub
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import KFold, RandomizedSearchCV, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, RobustScaler
from xgboost import XGBRegressor

RANDOM_STATE = 42
ROOT = Path(__file__).resolve().parents[1]
MODEL_PATH = ROOT / "backend" / "artifacts" / "taxi_price_model.pkl"


def snake(name: str) -> str:
    name = str(name).strip()
    name = re.sub(r"[^0-9a-zA-Z]+", "_", name)
    name = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", name)
    return name.strip("_").lower()


def load_and_prepare() -> pd.DataFrame:
    path = Path(kagglehub.dataset_download("denkuznetz/taxi-price-prediction"))
    csv_files = sorted(path.rglob("*.csv"))
    df_raw = pd.read_csv(csv_files[0])

    canonical = {
        "trip_distance_km": "Trip_Distance_km",
        "time_of_day": "Time_of_Day",
        "day_of_week": "Day_of_Week",
        "passenger_count": "Passenger_Count",
        "traffic_conditions": "Traffic_Conditions",
        "weather": "Weather",
        "base_fare": "Base_Fare",
        "per_km_rate": "Per_Km_Rate",
        "per_minute_rate": "Per_Minute_Rate",
        "trip_duration_minutes": "Trip_Duration_Minutes",
        "trip_price": "Trip_Price",
        "fare_amount": "Trip_Price",
    }

    df = df_raw.rename(
        columns={c: canonical.get(snake(c), c.strip()) for c in df_raw.columns}
    ).copy()

    for col in df.select_dtypes(include=["object", "category"]).columns:
        df[col] = df[col].astype("string").str.strip().replace({"": pd.NA, "nan": pd.NA})

    numeric_expected = [
        "Trip_Distance_km",
        "Passenger_Count",
        "Base_Fare",
        "Per_Km_Rate",
        "Per_Minute_Rate",
        "Trip_Duration_Minutes",
        "Trip_Price",
    ]
    for col in numeric_expected:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    df_clean = df.drop_duplicates().dropna(subset=["Trip_Price"]).copy()
    for col in ["Trip_Distance_km", "Trip_Duration_Minutes", "Trip_Price"]:
        if col in df_clean.columns:
            df_clean = df_clean[df_clean[col] > 0]

    df_model = df_clean.copy()
    df_model["Average_Speed_kmh"] = df_model["Trip_Distance_km"] / (
        df_model["Trip_Duration_Minutes"] / 60
    ).replace(0, np.nan)
    df_model["Distance_Band"] = pd.cut(
        df_model["Trip_Distance_km"],
        [-np.inf, 3, 8, 15, np.inf],
        labels=["Short", "Medium", "Long", "Very_Long"],
    )
    df_model["Duration_Band"] = pd.cut(
        df_model["Trip_Duration_Minutes"],
        [-np.inf, 10, 25, 45, np.inf],
        labels=["Quick", "Standard", "Long", "Very_Long"],
    )
    return df_model


def build_features(df_model: pd.DataFrame):
    target = "Trip_Price"
    X = df_model.drop(columns=[target]).copy()
    y = pd.to_numeric(df_model[target], errors="coerce")

    X = X.replace({pd.NA: np.nan})
    valid = y.notna()
    X = X.loc[valid].copy()
    y = y.loc[valid].copy()

    nums = X.select_dtypes(include=np.number).columns.tolist()
    cats = [col for col in X.columns if col not in nums]

    for col in nums:
        X[col] = pd.to_numeric(X[col], errors="coerce")
    for col in cats:
        X[col] = X[col].astype("object").replace({pd.NA: np.nan})

    return X, y, nums, cats


def train(X, y, nums, cats):
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.20, random_state=RANDOM_STATE
    )

    numeric_pipeline = Pipeline(
        [
            ("imputer", SimpleImputer(strategy="median", missing_values=np.nan)),
            ("scaler", RobustScaler()),
        ]
    )
    categorical_pipeline = Pipeline(
        [
            ("imputer", SimpleImputer(strategy="most_frequent", missing_values=np.nan)),
            ("onehot", OneHotEncoder(handle_unknown="ignore", sparse_output=False)),
        ]
    )
    preprocessor = ColumnTransformer(
        [
            ("numeric", numeric_pipeline, nums),
            ("categorical", categorical_pipeline, cats),
        ]
    )

    pipeline = Pipeline(
        [
            ("preprocessor", preprocessor),
            (
                "model",
                XGBRegressor(
                    objective="reg:squarederror",
                    random_state=RANDOM_STATE,
                    n_jobs=-1,
                ),
            ),
        ]
    )

    param_grid = {
        "model__n_estimators": [250, 400, 600],
        "model__learning_rate": [0.04, 0.06, 0.10],
        "model__max_depth": [4, 5, 6],
        "model__subsample": [0.85, 1.0],
        "model__colsample_bytree": [0.85, 1.0],
    }

    search = RandomizedSearchCV(
        estimator=pipeline,
        param_distributions=param_grid,
        n_iter=10,
        scoring="neg_root_mean_squared_error",
        cv=KFold(n_splits=5, shuffle=True, random_state=RANDOM_STATE),
        random_state=RANDOM_STATE,
        n_jobs=-1,
        error_score="raise",
    )
    search.fit(X_train, y_train)
    best_pipeline = search.best_estimator_

    y_pred = best_pipeline.predict(X_test)
    metrics = {
        "mae": float(mean_absolute_error(y_test, y_pred)),
        "rmse": float(np.sqrt(mean_squared_error(y_test, y_pred))),
        "r2": float(r2_score(y_test, y_pred)),
        "best_params": search.best_params_,
    }
    return best_pipeline, metrics


def main():
    print("Loading and preparing data...")
    df_model = load_and_prepare()
    X, y, nums, cats = build_features(df_model)
    print(f"Training on {len(X):,} rows | numeric={nums} | categorical={cats}")

    print("Tuning and fitting XGBoost pipeline...")
    pipeline, metrics = train(X, y, nums, cats)
    print(f"Best params: {metrics['best_params']}")
    print(
        f"Test MAE=${metrics['mae']:.2f} | RMSE=${metrics['rmse']:.2f} | R2={metrics['r2']:.4f}"
    )

    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    # Full preprocessing + model pipeline so Streamlit/API can pass raw feature inputs.
    with open(MODEL_PATH, "wb") as f:
        pickle.dump(pipeline, f)
    print(f"Saved pickle model to {MODEL_PATH}")


if __name__ == "__main__":
    main()
