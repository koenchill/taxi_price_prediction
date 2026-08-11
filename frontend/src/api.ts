export type PlaceSuggestion = {
  description: string;
  place_id: string;
};

export type Place = {
  place_id: string;
  name?: string | null;
  address?: string | null;
  lat: number;
  lng: number;
  city?: string | null;
};

export type RouteInfo = {
  distance_km: number;
  duration_minutes: number;
  duration_in_traffic_minutes: number;
  summary?: string;
  polyline?: string;
  start_address?: string;
  end_address?: string;
};

export type PredictResponse = {
  prediction: number;
  route: RouteInfo;
  features: Record<string, unknown>;
  model_input: Record<string, unknown>;
  origin: Place;
  destination: Place;
};

async function parseJson<T>(res: Response): Promise<T> {
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = (data as { detail?: string }).detail;
    throw new Error(detail || "Request failed");
  }
  return data as T;
}

export async function fetchConfig() {
  const res = await fetch("/api/config");
  return parseJson<{ googleMapsApiKey: string }>(res);
}

export async function autocomplete(q: string, sessionToken?: string) {
  const params = new URLSearchParams({ q });
  if (sessionToken) params.set("session_token", sessionToken);
  const res = await fetch(`/api/places/autocomplete?${params}`);
  return parseJson<{ suggestions: PlaceSuggestion[] }>(res);
}

export async function details(placeId: string) {
  const params = new URLSearchParams({ place_id: placeId });
  const res = await fetch(`/api/places/details?${params}`);
  return parseJson<Place>(res);
}

export async function fetchRoute(origin: Place, destination: Place) {
  const res = await fetch("/api/route", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ origin, destination, passenger_count: 1 }),
  });
  return parseJson<RouteInfo>(res);
}

export async function predictFare(origin: Place, destination: Place) {
  const res = await fetch("/api/predict", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ origin, destination, passenger_count: 1 }),
  });
  return parseJson<PredictResponse>(res);
}
