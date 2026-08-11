"""FastAPI backend for the taxi fare React frontend."""

from __future__ import annotations

import pickle
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from backend.app.core.config import MODEL_PATH, build_model_frame, load_env, require_env
from backend.app.services.google_maps import autocomplete_places, get_driving_route, place_details
from backend.app.services.groq_mapper import map_trip_to_model_features

load_env(override=True)

app = FastAPI(title="Taxi Fare API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

_model = None


def get_model():
    global _model
    if _model is None:
        if not MODEL_PATH.exists():
            raise HTTPException(
                status_code=500,
                detail=f"Model missing at {MODEL_PATH.name}. Run scripts/train_model.py first.",
            )
        with open(MODEL_PATH, "rb") as f:
            _model = pickle.load(f)
    return _model


class PlaceOut(BaseModel):
    place_id: str
    name: str | None = None
    address: str | None = None
    lat: float
    lng: float
    city: str | None = None


class PredictRequest(BaseModel):
    origin: PlaceOut
    destination: PlaceOut
    passenger_count: int = Field(default=1, ge=1, le=6)


@app.get("/api/health")
def health():
    load_env(override=True)
    return {"ok": True}


@app.get("/api/config")
def public_config():
    """Expose only the Maps browser key for the frontend map."""
    load_env(override=True)
    keys = require_env("GOOGLE_MAPS_API_KEY")
    return {
        "googleMapsApiKey": keys["GOOGLE_MAPS_API_KEY"],
        "mapId": None,
    }


@app.get("/api/places/autocomplete")
def places_autocomplete(q: str, session_token: str | None = None):
    load_env(override=True)
    try:
        require_env("GOOGLE_MAPS_API_KEY")
        suggestions = autocomplete_places(q, session_token)
        return {"suggestions": suggestions}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/places/details")
def places_details(place_id: str):
    load_env(override=True)
    try:
        require_env("GOOGLE_MAPS_API_KEY")
        return place_details(place_id)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/route")
def route(payload: PredictRequest):
    load_env(override=True)
    try:
        require_env("GOOGLE_MAPS_API_KEY")
        return get_driving_route(payload.origin.model_dump(), payload.destination.model_dump())
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/predict")
def predict(payload: PredictRequest):
    load_env(override=True)
    try:
        require_env("GOOGLE_MAPS_API_KEY", "SERPER_API_KEY", "GROQ_API_KEY")
        origin = payload.origin.model_dump()
        destination = payload.destination.model_dump()
        route_data = get_driving_route(origin, destination)
        features = map_trip_to_model_features(
            origin=origin,
            destination=destination,
            route=route_data,
            passenger_count=payload.passenger_count,
        )
        frame = build_model_frame(features)
        prediction = float(get_model().predict(frame)[0])
        return {
            "prediction": prediction,
            "route": route_data,
            "features": {
                k: v
                for k, v in features.items()
                if k not in {"groq_raw"}
            },
            "model_input": frame.to_dict(orient="records")[0],
            "origin": origin,
            "destination": destination,
        }
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
