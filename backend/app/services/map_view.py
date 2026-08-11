"""Map rendering: Google Embed/JS when enabled, dark Folium fallback otherwise."""

from __future__ import annotations

import json
from typing import Any

import folium
import streamlit.components.v1 as components
from streamlit.components.v1 import html as st_html

from backend.app.core.config import require_env


def _decode_polyline(polyline: str) -> list[tuple[float, float]]:
    """Decode Google encoded polyline into lat/lng pairs."""
    coordinates: list[tuple[float, float]] = []
    index = 0
    lat = 0
    lng = 0
    length = len(polyline)

    while index < length:
        result = 0
        shift = 0
        while True:
            b = ord(polyline[index]) - 63
            index += 1
            result |= (b & 0x1F) << shift
            shift += 5
            if b < 0x20:
                break
        delta_lat = ~(result >> 1) if result & 1 else (result >> 1)
        lat += delta_lat

        result = 0
        shift = 0
        while True:
            b = ord(polyline[index]) - 63
            index += 1
            result |= (b & 0x1F) << shift
            shift += 5
            if b < 0x20:
                break
        delta_lng = ~(result >> 1) if result & 1 else (result >> 1)
        lng += delta_lng
        coordinates.append((lat / 1e5, lng / 1e5))
    return coordinates


def render_folium_fallback(
    origin: dict[str, Any] | None = None,
    destination: dict[str, Any] | None = None,
    polyline: str | None = None,
    height: int = 620,
) -> None:
    center = [40.7128, -74.0060]
    zoom = 12
    if origin and destination:
        center = [
            (float(origin["lat"]) + float(destination["lat"])) / 2,
            (float(origin["lng"]) + float(destination["lng"])) / 2,
        ]
        zoom = 12
    elif origin:
        center = [float(origin["lat"]), float(origin["lng"])]
        zoom = 13
    elif destination:
        center = [float(destination["lat"]), float(destination["lng"])]
        zoom = 13

    fmap = folium.Map(
        location=center,
        zoom_start=zoom,
        tiles="CartoDB dark_matter",
        control_scale=True,
    )

    if origin:
        folium.Marker(
            [origin["lat"], origin["lng"]],
            tooltip="Point A",
            popup=origin.get("name") or "Pickup",
            icon=folium.Icon(color="beige", icon="play", prefix="fa"),
        ).add_to(fmap)
    if destination:
        folium.Marker(
            [destination["lat"], destination["lng"]],
            tooltip="Point B",
            popup=destination.get("name") or "Dropoff",
            icon=folium.Icon(color="beige", icon="stop", prefix="fa"),
        ).add_to(fmap)

    if polyline:
        try:
            points = _decode_polyline(polyline)
            if points:
                folium.PolyLine(points, color="#f5c542", weight=5, opacity=0.95).add_to(
                    fmap
                )
                fmap.fit_bounds(points)
        except Exception:
            pass
    elif origin and destination:
        folium.PolyLine(
            [
                [origin["lat"], origin["lng"]],
                [destination["lat"], destination["lng"]],
            ],
            color="#f5c542",
            weight=3,
            opacity=0.7,
            dash_array="8",
        ).add_to(fmap)

    st_html(fmap._repr_html_(), height=height, scrolling=False)


def render_google_embed(
    origin: dict[str, Any] | None = None,
    destination: dict[str, Any] | None = None,
    height: int = 620,
) -> bool:
    """Try Google Maps Embed API. Returns False if unavailable."""
    api_key = require_env("GOOGLE_MAPS_API_KEY")["GOOGLE_MAPS_API_KEY"]

    if origin and destination:
        url = (
            "https://www.google.com/maps/embed/v1/directions"
            f"?key={api_key}"
            f"&origin={origin['lat']},{origin['lng']}"
            f"&destination={destination['lat']},{destination['lng']}"
            "&mode=driving"
            "&maptype=roadmap"
        )
    elif origin:
        url = (
            "https://www.google.com/maps/embed/v1/place"
            f"?key={api_key}"
            f"&q={origin['lat']},{origin['lng']}"
            "&zoom=14"
        )
    elif destination:
        url = (
            "https://www.google.com/maps/embed/v1/place"
            f"?key={api_key}"
            f"&q={destination['lat']},{destination['lng']}"
            "&zoom=14"
        )
    else:
        url = (
            "https://www.google.com/maps/embed/v1/view"
            f"?key={api_key}&center=40.7128,-74.0060&zoom=12"
        )

    # Probe quickly; Embed returns 403 HTML when disabled.
    import requests

    probe = requests.get(url, timeout=15)
    if probe.status_code >= 400 or "rejected your request" in probe.text.lower():
        return False

    components.iframe(url, height=height, scrolling=False)
    return True


def render_google_js_map(
    origin: dict[str, Any] | None = None,
    destination: dict[str, Any] | None = None,
    height: int = 620,
) -> None:
    api_key = require_env("GOOGLE_MAPS_API_KEY")["GOOGLE_MAPS_API_KEY"]
    origin_json = json.dumps(origin) if origin else "null"
    dest_json = json.dumps(destination) if destination else "null"

    html = f"""
<!DOCTYPE html>
<html>
<head>
  <meta charset="utf-8" />
  <style>
    html, body, #map {{
      margin: 0; padding: 0; width: 100%; height: 100%;
      background: #000; overflow: hidden;
      font-family: Segoe UI, sans-serif;
    }}
    #map {{ border-radius: 16px; }}
    #error {{
      display: none; color: #f2f2f2; background: #111;
      border: 1px solid #333; border-radius: 12px;
      padding: 16px; margin: 12px; line-height: 1.45;
    }}
    #error a {{ color: #f5c542; }}
  </style>
</head>
<body>
  <div id="error"></div>
  <div id="map"></div>
  <script>
    const origin = {origin_json};
    const destination = {dest_json};

    function showAuthError() {{
      const el = document.getElementById('error');
      const map = document.getElementById('map');
      map.style.display = 'none';
      el.style.display = 'block';
      el.innerHTML = `
        <strong>Google Maps JavaScript API is not usable with this key.</strong><br/>
        Enable <em>Maps JavaScript API</em> in Google Cloud, turn on billing,
        and if the key has HTTP referrer restrictions, allow:
        <code>http://localhost:8502/*</code> and <code>http://127.0.0.1:8502/*</code>.
        <br/><br/>
        <a target="_blank" href="https://console.cloud.google.com/apis/library/maps-backend.googleapis.com">
          Enable Maps JavaScript API
        </a>`;
    }}

    // Called by Google Maps when the key/API auth fails.
    window.gm_authFailure = showAuthError;

    const darkStyles = [
      {{ elementType: "geometry", stylers: [{{ color: "#0b0b0b" }}] }},
      {{ elementType: "labels.text.stroke", stylers: [{{ color: "#0b0b0b" }}] }},
      {{ elementType: "labels.text.fill", stylers: [{{ color: "#8a8a8a" }}] }},
      {{ featureType: "road", elementType: "geometry", stylers: [{{ color: "#1c1c1c" }}] }},
      {{ featureType: "water", elementType: "geometry", stylers: [{{ color: "#000000" }}] }}
    ];

    function initMap() {{
      try {{
        const map = new google.maps.Map(document.getElementById("map"), {{
          center: {{ lat: 40.7128, lng: -74.0060 }},
          zoom: 12,
          disableDefaultUI: true,
          zoomControl: true,
          styles: darkStyles,
          backgroundColor: "#000000"
        }});

        const bounds = new google.maps.LatLngBounds();
        let hasPoint = false;

        if (origin && origin.lat && origin.lng) {{
          const o = new google.maps.LatLng(origin.lat, origin.lng);
          new google.maps.Marker({{ map, position: o, label: "A", title: origin.name || "Pickup" }});
          bounds.extend(o); hasPoint = true;
        }}
        if (destination && destination.lat && destination.lng) {{
          const d = new google.maps.LatLng(destination.lat, destination.lng);
          new google.maps.Marker({{ map, position: d, label: "B", title: destination.name || "Dropoff" }});
          bounds.extend(d); hasPoint = true;
        }}

        if (origin && destination && origin.lat && destination.lat) {{
          const directionsService = new google.maps.DirectionsService();
          const directionsRenderer = new google.maps.DirectionsRenderer({{
            map,
            suppressMarkers: true,
            polylineOptions: {{ strokeColor: "#f5c542", strokeOpacity: 0.95, strokeWeight: 5 }}
          }});
          directionsService.route({{
            origin: {{ lat: origin.lat, lng: origin.lng }},
            destination: {{ lat: destination.lat, lng: destination.lng }},
            travelMode: google.maps.TravelMode.DRIVING
          }}, (result, status) => {{
            if (status === "OK") directionsRenderer.setDirections(result);
          }});
        }} else if (hasPoint) {{
          map.fitBounds(bounds);
          if (map.getZoom() > 14) map.setZoom(14);
        }}
      }} catch (err) {{
        showAuthError();
      }}
    }}
  </script>
  <script async defer
    src="https://maps.googleapis.com/maps/api/js?key={api_key}&callback=initMap"
    onerror="window.gm_authFailure && window.gm_authFailure()">
  </script>
</body>
</html>
"""
    components.html(html, height=height, scrolling=False)


def render_map(
    origin: dict[str, Any] | None = None,
    destination: dict[str, Any] | None = None,
    polyline: str | None = None,
    height: int = 620,
    prefer_google: bool = True,
) -> str:
    """
    Render the best available map.
    Returns which renderer was used: 'embed' | 'folium'.
    """
    if prefer_google:
        try:
            if render_google_embed(origin, destination, height=height):
                return "embed"
        except Exception:
            pass

    # Streamlit iframes often break Maps JS with referrer/auth errors.
    # Use a dark Folium map with Google route geometry when Embed is unavailable.
    render_folium_fallback(origin, destination, polyline=polyline, height=height)
    return "folium"
