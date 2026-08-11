"""Dark-themed Streamlit taxi fare app with live Google Maps."""

from __future__ import annotations

import pickle
import uuid
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

# Always load .env before service imports / API calls.
load_dotenv(dotenv_path=Path(__file__).resolve().parent / ".env", override=True)

import streamlit as st

from backend.app.core.config import MODEL_PATH, build_model_frame, load_env, require_env
from backend.app.services.google_maps import (
    autocomplete_places,
    diagnose_google_apis,
    get_driving_route,
    place_details,
)
from backend.app.services.groq_mapper import map_trip_to_model_features
from backend.app.services.map_view import render_map

st.set_page_config(
    page_title="Taxi Fare",
    page_icon="🚕",
    layout="wide",
    initial_sidebar_state="collapsed",
)

DARK_CSS = """
<style>
  .stApp {
    background: #000000;
    color: #f2f2f2;
  }
  .block-container {
    padding-top: 1.2rem;
    padding-bottom: 2rem;
    max-width: 1400px;
  }
  h1, h2, h3, h4, p, label, span, div {
    color: #f2f2f2 !important;
  }
  [data-testid="stSidebar"] {
    background: #0a0a0a;
  }
  div[data-baseweb="input"] > div,
  div[data-baseweb="base-input"] {
    background-color: #121212 !important;
    border-color: #2a2a2a !important;
  }
  .stTextInput input {
    background: #121212 !important;
    color: #ffffff !important;
  }
  .stButton > button {
    background: #181818 !important;
    color: #ffffff !important;
    border: 1px solid #333 !important;
    border-radius: 10px !important;
  }
  .stButton > button[kind="primary"],
  .stButton > button[data-testid="baseButton-primary"] {
    background: #f5c542 !important;
    color: #111111 !important;
    border: none !important;
    font-weight: 700 !important;
  }
  [data-testid="stMetricValue"] {
    color: #f5c542 !important;
  }
  [data-testid="stExpander"] {
    background: #0d0d0d;
    border: 1px solid #222;
    border-radius: 12px;
  }
  .place-chip {
    background: #121212;
    border: 1px solid #2a2a2a;
    border-radius: 12px;
    padding: 0.85rem 1rem;
    margin-top: 0.4rem;
  }
  .place-chip strong {
    color: #f5c542 !important;
  }
  .hero-sub {
    color: #9a9a9a !important;
    margin-top: -0.4rem;
    margin-bottom: 1.2rem;
  }
  .price-box {
    background: linear-gradient(180deg, #141414 0%, #0a0a0a 100%);
    border: 1px solid #2a2a2a;
    border-radius: 16px;
    padding: 1.2rem 1.3rem;
  }
</style>
"""


@st.cache_resource
def load_model():
    if not MODEL_PATH.exists():
        return None
    with open(MODEL_PATH, "rb") as f:
        return pickle.load(f)


def _ensure_state() -> None:
    defaults = {
        "origin_query": "",
        "dest_query": "",
        "origin_suggestions": [],
        "dest_suggestions": [],
        "origin_place": None,
        "dest_place": None,
        "session_token": str(uuid.uuid4()),
        "last_result": None,
        "route_cache": None,
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def _search_place(side: str) -> None:
    query = st.session_state.get(f"{side}_query", "")
    try:
        suggestions = autocomplete_places(query, st.session_state.session_token)
        st.session_state[f"{side}_suggestions"] = suggestions
        if not suggestions:
            st.warning("No matching places found.")
    except Exception as exc:
        st.error(f"Place search failed: {exc}")


def _select_place(side: str, suggestion: dict[str, str]) -> None:
    try:
        details = place_details(suggestion["place_id"])
        st.session_state[f"{side}_place"] = details
        st.session_state[f"{side}_query"] = suggestion["description"]
        st.session_state[f"{side}_suggestions"] = []
        st.session_state.session_token = str(uuid.uuid4())
        st.session_state.last_result = None
        st.session_state.route_cache = None
    except Exception as exc:
        st.error(f"Could not load place details: {exc}")


def _sync_route() -> dict[str, Any] | None:
    origin = st.session_state.origin_place
    destination = st.session_state.dest_place
    if not origin or not destination:
        st.session_state.route_cache = None
        return None
    cached = st.session_state.route_cache
    if (
        cached
        and cached.get("origin_id") == origin.get("place_id")
        and cached.get("dest_id") == destination.get("place_id")
    ):
        return cached["route"]
    route = get_driving_route(origin, destination)
    st.session_state.route_cache = {
        "origin_id": origin.get("place_id"),
        "dest_id": destination.get("place_id"),
        "route": route,
    }
    return route


def estimate_fare() -> dict[str, Any]:
    load_env(override=True)
    require_env("GOOGLE_MAPS_API_KEY", "SERPER_API_KEY", "GROQ_API_KEY")
    origin = st.session_state.origin_place
    destination = st.session_state.dest_place
    if not origin or not destination:
        raise RuntimeError("Select Point A and Point B first.")

    route = _sync_route()
    if route is None:
        route = get_driving_route(origin, destination)

    features = map_trip_to_model_features(
        origin=origin,
        destination=destination,
        route=route,
        passenger_count=1,
    )
    model_frame = build_model_frame(features)
    model = load_model()
    if model is None:
        raise RuntimeError(
            f"Model file missing at {MODEL_PATH.name}. Run scripts/train_model.py first."
        )
    prediction = float(model.predict(model_frame)[0])
    return {
        "prediction": prediction,
        "route": route,
        "features": features,
        "model_frame": model_frame,
        "origin": origin,
        "destination": destination,
    }


_ensure_state()
load_env(override=True)
st.markdown(DARK_CSS, unsafe_allow_html=True)

model = load_model()
st.markdown("# Taxi Fare")
st.markdown(
    '<p class="hero-sub">Pick Point A and Point B. The live map draws the path. '
    "Groq + Serper resolve weather, traffic, and rates into model features.</p>",
    unsafe_allow_html=True,
)

if model is None:
    st.error(
        f"Model file not found at `{MODEL_PATH.name}`. "
        "Run `python train_and_save_model.py` first."
    )
    st.stop()

map_col, panel_col = st.columns([1.55, 1.0], gap="large")

with panel_col:
    st.markdown("### Point A · pickup")
    st.text_input(
        "Search pickup",
        key="origin_query",
        placeholder="Search address or place",
        label_visibility="collapsed",
    )
    if st.button("Search Point A", use_container_width=True):
        _search_place("origin")
    for idx, suggestion in enumerate(st.session_state.origin_suggestions[:5]):
        if st.button(
            suggestion["description"],
            key=f"origin_pick_{idx}",
            use_container_width=True,
        ):
            _select_place("origin", suggestion)
            st.rerun()

    origin = st.session_state.origin_place
    if origin:
        st.markdown(
            f'<div class="place-chip"><strong>A</strong><br/>'
            f'{origin.get("name")}<br/><span style="color:#888">{origin.get("address")}</span></div>',
            unsafe_allow_html=True,
        )

    st.markdown("### Point B · dropoff")
    st.text_input(
        "Search dropoff",
        key="dest_query",
        placeholder="Search address or place",
        label_visibility="collapsed",
    )
    if st.button("Search Point B", use_container_width=True):
        _search_place("dest")
    for idx, suggestion in enumerate(st.session_state.dest_suggestions[:5]):
        if st.button(
            suggestion["description"],
            key=f"dest_pick_{idx}",
            use_container_width=True,
        ):
            _select_place("dest", suggestion)
            st.rerun()

    destination = st.session_state.dest_place
    if destination:
        st.markdown(
            f'<div class="place-chip"><strong>B</strong><br/>'
            f'{destination.get("name")}<br/><span style="color:#888">{destination.get("address")}</span></div>',
            unsafe_allow_html=True,
        )

    st.write("")
    estimate = st.button("Estimate fare", type="primary", use_container_width=True)
    if estimate:
        with st.spinner("Drawing route · Groq searching with Serper · predicting..."):
            try:
                st.session_state.last_result = estimate_fare()
            except Exception as exc:
                st.session_state.last_result = None
                st.error(str(exc))

    result = st.session_state.last_result
    if result:
        st.markdown('<div class="price-box">', unsafe_allow_html=True)
        st.metric("Estimated fare", f"${result['prediction']:,.2f}")
        r = result["route"]
        c1, c2 = st.columns(2)
        c1.metric("Distance", f"{r['distance_km']:.2f} km")
        c2.metric("ETA", f"{r['duration_in_traffic_minutes']:.0f} min")
        st.markdown("</div>", unsafe_allow_html=True)

        with st.expander("Model features from Groq", expanded=False):
            st.dataframe(
                result["model_frame"].T.rename(columns={0: "value"}),
                use_container_width=True,
            )

        with st.expander("Serper tool calls used by Groq", expanded=False):
            trace = result["features"].get("tool_trace") or []
            if not trace:
                st.caption("No tool calls recorded (fallback mapping).")
            for i, step in enumerate(trace, start=1):
                st.markdown(f"**{i}. {step.get('tool')}**")
                st.code(step.get("arguments", {}).get("query", ""), language=None)
                for preview in step.get("result_preview") or []:
                    st.caption(preview)

with map_col:
    polyline = None
    if st.session_state.origin_place and st.session_state.dest_place:
        try:
            route = _sync_route()
            if route:
                polyline = route.get("polyline")
        except Exception as exc:
            st.warning(f"Route preview unavailable: {exc}")

    try:
        used = render_map(
            origin=st.session_state.origin_place,
            destination=st.session_state.dest_place,
            polyline=polyline,
            height=680,
            prefer_google=True,
        )
        if used == "folium":
            st.caption(
                "Dark fallback map active. Google Embed/JS APIs are not enabled on this key yet."
            )
        else:
            st.caption("Live Google Map (Embed API).")
    except Exception as exc:
        st.error(f"Map failed to load: {exc}")

    with st.expander("Google API status (debug)", expanded=False):
        try:
            status = diagnose_google_apis()
            for name, info in status.items():
                mark = "OK" if info.get("ok") else "BLOCKED"
                st.markdown(f"**{name}** — `{mark}`")
                st.caption(str(info.get("detail") or "")[:300])
                if info.get("enable_url"):
                    st.markdown(f"[Enable / open]({info['enable_url']})")
        except Exception as exc:
            st.error(str(exc))
