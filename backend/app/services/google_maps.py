"""Google Places + Directions helpers (legacy APIs currently enabled on the project)."""

from __future__ import annotations

from typing import Any

import requests

from backend.app.core.config import require_env

AUTOCOMPLETE_URL = "https://maps.googleapis.com/maps/api/place/autocomplete/json"
DETAILS_URL = "https://maps.googleapis.com/maps/api/place/details/json"
DIRECTIONS_URL = "https://maps.googleapis.com/maps/api/directions/json"
EMBED_VIEW_URL = "https://www.google.com/maps/embed/v1/view"


def _api_key() -> str:
    return require_env("GOOGLE_MAPS_API_KEY")["GOOGLE_MAPS_API_KEY"]


def autocomplete_places(query: str, session_token: str | None = None) -> list[dict[str, str]]:
    query = (query or "").strip()
    if len(query) < 2:
        return []

    params: dict[str, Any] = {
        "input": query,
        "key": _api_key(),
    }
    if session_token:
        params["sessiontoken"] = session_token

    resp = requests.get(AUTOCOMPLETE_URL, params=params, timeout=20)
    resp.raise_for_status()
    data = resp.json()
    status = data.get("status")
    if status not in {"OK", "ZERO_RESULTS"}:
        raise RuntimeError(
            f"Places Autocomplete failed: {status} — {data.get('error_message', '')}"
        )

    return [
        {
            "description": item.get("description", ""),
            "place_id": item.get("place_id", ""),
        }
        for item in data.get("predictions", [])
        if item.get("place_id")
    ]


def place_details(place_id: str) -> dict[str, Any]:
    params = {
        "place_id": place_id,
        "fields": "place_id,name,formatted_address,geometry,address_component",
        "key": _api_key(),
    }
    resp = requests.get(DETAILS_URL, params=params, timeout=20)
    resp.raise_for_status()
    data = resp.json()
    if data.get("status") != "OK":
        raise RuntimeError(
            f"Place Details failed: {data.get('status')} — {data.get('error_message', '')}"
        )

    result = data["result"]
    location = result["geometry"]["location"]
    city = None
    for component in result.get("address_components", []):
        types = component.get("types", [])
        if "locality" in types or "administrative_area_level_2" in types:
            city = component.get("long_name")
            break
    if not city:
        for component in result.get("address_components", []):
            if "administrative_area_level_1" in component.get("types", []):
                city = component.get("long_name")
                break

    return {
        "place_id": result.get("place_id", place_id),
        "name": result.get("name") or result.get("formatted_address"),
        "address": result.get("formatted_address"),
        "lat": float(location["lat"]),
        "lng": float(location["lng"]),
        "city": city or result.get("formatted_address", "Unknown"),
    }


def get_driving_route(origin: dict[str, Any], destination: dict[str, Any]) -> dict[str, Any]:
    params = {
        "origin": f"{origin['lat']},{origin['lng']}",
        "destination": f"{destination['lat']},{destination['lng']}",
        "mode": "driving",
        "departure_time": "now",
        "traffic_model": "best_guess",
        "key": _api_key(),
    }
    resp = requests.get(DIRECTIONS_URL, params=params, timeout=30)
    resp.raise_for_status()
    data = resp.json()
    if data.get("status") != "OK":
        raise RuntimeError(
            f"Directions failed: {data.get('status')} — {data.get('error_message', '')}"
        )

    route = data["routes"][0]
    leg = route["legs"][0]
    distance_m = float(leg["distance"]["value"])
    duration_s = float(leg["duration"]["value"])
    duration_traffic_s = float(leg.get("duration_in_traffic", leg["duration"])["value"])

    return {
        "distance_km": round(distance_m / 1000.0, 3),
        "duration_minutes": round(duration_s / 60.0, 2),
        "duration_in_traffic_minutes": round(duration_traffic_s / 60.0, 2),
        "summary": route.get("summary", ""),
        "start_address": leg.get("start_address"),
        "end_address": leg.get("end_address"),
        "polyline": route.get("overview_polyline", {}).get("points", ""),
    }


def diagnose_google_apis() -> dict[str, Any]:
    key = _api_key()
    checks: dict[str, Any] = {}

    places = requests.get(
        AUTOCOMPLETE_URL,
        params={"input": "New York", "key": key},
        timeout=15,
    ).json()
    checks["places_api"] = {
        "ok": places.get("status") in {"OK", "ZERO_RESULTS"},
        "status": places.get("status"),
        "detail": places.get("error_message") or places.get("status"),
        "enable_url": "https://console.cloud.google.com/apis/library/places-backend.googleapis.com",
    }

    directions = requests.get(
        DIRECTIONS_URL,
        params={
            "origin": "40.71,-74.00",
            "destination": "40.72,-73.99",
            "key": key,
        },
        timeout=15,
    ).json()
    checks["directions_api"] = {
        "ok": directions.get("status") == "OK",
        "status": directions.get("status"),
        "detail": directions.get("error_message") or directions.get("status"),
        "enable_url": "https://console.cloud.google.com/apis/library/directions-backend.googleapis.com",
    }

    embed = requests.get(
        EMBED_VIEW_URL,
        params={"key": key, "center": "40.7128,-74.0060", "zoom": 12},
        timeout=15,
    )
    checks["maps_embed_api"] = {
        "ok": embed.status_code < 400 and "rejected your request" not in embed.text.lower(),
        "status": embed.status_code,
        "detail": embed.text[:180],
        "enable_url": "https://console.cloud.google.com/apis/library/maps-embed-backend.googleapis.com",
    }

    checks["maps_javascript_api"] = {
        "ok": False,
        "status": "optional",
        "detail": (
            "Optional for this app. Dark fallback map is used when Embed/JS are unavailable."
        ),
        "enable_url": "https://console.cloud.google.com/apis/library/maps-backend.googleapis.com",
    }
    return checks
