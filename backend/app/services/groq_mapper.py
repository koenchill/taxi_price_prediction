"""Groq agent that uses Serper web_search to build model features."""

from __future__ import annotations

import json
import re
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from groq import Groq

from backend.app.core.config import (
    ALLOWED_DAY_OF_WEEK,
    ALLOWED_TIME_OF_DAY,
    ALLOWED_TRAFFIC,
    ALLOWED_WEATHER,
    require_env,
)
from backend.app.services.serper_client import web_search

GROQ_MODEL = "openai/gpt-oss-120b"

SYSTEM_PROMPT = """
You are a taxi-trip feature engineer. You MUST use the web_search tool (Serper)
to gather live facts before answering.

Goal: produce a STRICT JSON object for an ML fare model.

Allowed categorical values (exact spelling only):
- Time_of_Day: Morning | Afternoon | Evening | Night
- Day_of_Week: Weekday | Weekend
- Traffic_Conditions: Low | Medium | High
- Weather: Clear | Rain | Snow

Numeric fields:
- Base_Fare (USD)
- Per_Km_Rate (USD)
- Per_Minute_Rate (USD)

Required workflow:
1. Call web_search for current weather near the destination/city.
2. Call web_search for current traffic between pickup and dropoff.
3. Call web_search for typical taxi fare rates (base / per km / per minute) in that city.
4. After you have search evidence, return ONLY the final JSON object.
   No markdown. No commentary. No tool calls in the final step.

Use Google route metrics for distance/duration context when provided.
If search evidence is weak for rates, use Base_Fare=2.5, Per_Km_Rate=1.5, Per_Minute_Rate=0.25.
""".strip()

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": (
                "Search the live web with Serper/Google for weather, traffic, "
                "or local taxi fare rates."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Search query to run on the web",
                    }
                },
                "required": ["query"],
            },
        },
    }
]


def _extract_json(text: str) -> dict[str, Any]:
    text = (text or "").strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, flags=re.DOTALL)
        if not match:
            raise
        return json.loads(match.group(0))


def _clamp_rate(value: Any, default: float, low: float, high: float) -> float:
    try:
        num = float(value)
    except (TypeError, ValueError):
        return default
    return max(low, min(high, num))


def _fallback_features(
    route: dict[str, Any],
    passenger_count: int,
    local_now: datetime,
) -> dict[str, Any]:
    hour = local_now.hour
    if 5 <= hour < 12:
        tod = "Morning"
    elif 12 <= hour < 17:
        tod = "Afternoon"
    elif 17 <= hour < 21:
        tod = "Evening"
    else:
        tod = "Night"

    day = "Weekend" if local_now.weekday() >= 5 else "Weekday"
    free = float(route["duration_minutes"])
    traffic = float(route["duration_in_traffic_minutes"])
    if free <= 0:
        traffic_cond = "Medium"
    else:
        ratio = traffic / free
        if ratio < 1.15:
            traffic_cond = "Low"
        elif ratio < 1.45:
            traffic_cond = "Medium"
        else:
            traffic_cond = "High"

    return {
        "Time_of_Day": tod,
        "Day_of_Week": day,
        "Traffic_Conditions": traffic_cond,
        "Weather": "Clear",
        "Base_Fare": 2.5,
        "Per_Km_Rate": 1.5,
        "Per_Minute_Rate": 0.25,
        "Passenger_Count": passenger_count,
        "Trip_Distance_km": float(route["distance_km"]),
        "Trip_Duration_Minutes": float(route["duration_in_traffic_minutes"]),
        "mapping_source": "fallback_rules",
        "tool_trace": [],
    }


def _run_tool(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    if name == "web_search":
        return web_search(arguments.get("query", ""))
    return {"error": f"Unknown tool: {name}"}


def map_trip_to_model_features(
    *,
    origin: dict[str, Any],
    destination: dict[str, Any],
    route: dict[str, Any],
    passenger_count: int = 1,
    local_timezone: str = "America/New_York",
    max_tool_rounds: int = 6,
) -> dict[str, Any]:
    require_env("GROQ_API_KEY", "SERPER_API_KEY")
    try:
        local_now = datetime.now(ZoneInfo(local_timezone))
    except Exception:
        local_now = datetime.now().astimezone()

    trip_payload = {
        "local_now": local_now.isoformat(),
        "weekday_name": local_now.strftime("%A"),
        "origin": {
            "name": origin.get("name"),
            "address": origin.get("address"),
            "city": origin.get("city"),
            "lat": origin.get("lat"),
            "lng": origin.get("lng"),
        },
        "destination": {
            "name": destination.get("name"),
            "address": destination.get("address"),
            "city": destination.get("city"),
            "lat": destination.get("lat"),
            "lng": destination.get("lng"),
        },
        "route": {
            "distance_km": route.get("distance_km"),
            "duration_minutes": route.get("duration_minutes"),
            "duration_in_traffic_minutes": route.get("duration_in_traffic_minutes"),
            "summary": route.get("summary"),
        },
        "passenger_count": passenger_count,
    }

    messages: list[dict[str, Any]] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {
            "role": "user",
            "content": (
                "Use web_search as needed, then return the final model feature JSON for this trip:\n"
                + json.dumps(trip_payload, indent=2)
            ),
        },
    ]

    client = Groq()
    tool_trace: list[dict[str, Any]] = []

    try:
        for _ in range(max_tool_rounds):
            completion = client.chat.completions.create(
                model=GROQ_MODEL,
                temperature=0.1,
                messages=messages,
                tools=TOOLS,
                tool_choice="auto",
            )
            message = completion.choices[0].message
            tool_calls = message.tool_calls or []

            if not tool_calls:
                raw = message.content or "{}"
                parsed = _extract_json(raw)
                break

            messages.append(
                {
                    "role": "assistant",
                    "content": message.content or "",
                    "tool_calls": [
                        {
                            "id": tc.id,
                            "type": "function",
                            "function": {
                                "name": tc.function.name,
                                "arguments": tc.function.arguments,
                            },
                        }
                        for tc in tool_calls
                    ],
                }
            )

            for tc in tool_calls:
                try:
                    args = json.loads(tc.function.arguments or "{}")
                except json.JSONDecodeError:
                    args = {"query": tc.function.arguments}
                result = _run_tool(tc.function.name, args)
                tool_trace.append(
                    {
                        "tool": tc.function.name,
                        "arguments": args,
                        "result_preview": (result.get("results") or [])[:3],
                    }
                )
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": json.dumps(result),
                    }
                )
        else:
            return _fallback_features(route, passenger_count, local_now)
    except Exception:
        return _fallback_features(route, passenger_count, local_now)

    features = {
        "Time_of_Day": parsed.get("Time_of_Day", "Afternoon"),
        "Day_of_Week": parsed.get("Day_of_Week", "Weekday"),
        "Traffic_Conditions": parsed.get("Traffic_Conditions", "Medium"),
        "Weather": parsed.get("Weather", "Clear"),
        "Base_Fare": _clamp_rate(parsed.get("Base_Fare"), 2.5, 1.0, 10.0),
        "Per_Km_Rate": _clamp_rate(parsed.get("Per_Km_Rate"), 1.5, 0.3, 5.0),
        "Per_Minute_Rate": _clamp_rate(parsed.get("Per_Minute_Rate"), 0.25, 0.05, 2.0),
        "Passenger_Count": int(passenger_count),
        "Trip_Distance_km": float(route["distance_km"]),
        "Trip_Duration_Minutes": float(route["duration_in_traffic_minutes"]),
        "mapping_source": "groq_serper_tools",
        "tool_trace": tool_trace,
        "groq_raw": parsed,
    }

    if features["Time_of_Day"] not in ALLOWED_TIME_OF_DAY:
        features["Time_of_Day"] = "Afternoon"
    if features["Day_of_Week"] not in ALLOWED_DAY_OF_WEEK:
        features["Day_of_Week"] = "Weekday"
    if features["Traffic_Conditions"] not in ALLOWED_TRAFFIC:
        features["Traffic_Conditions"] = "Medium"
    if features["Weather"] not in ALLOWED_WEATHER:
        features["Weather"] = "Clear"

    return features
