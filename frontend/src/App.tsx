import { useCallback, useEffect, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import {
  fetchRoute,
  predictFare,
  type Place,
  type PredictResponse,
  type RouteInfo,
} from "./api";
import MapStage from "./MapStage";
import PlaceSearch from "./PlaceSearch";

export default function App() {
  const [origin, setOrigin] = useState<Place | null>(null);
  const [destination, setDestination] = useState<Place | null>(null);
  const [route, setRoute] = useState<RouteInfo | null>(null);
  const [result, setResult] = useState<PredictResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [mapOk, setMapOk] = useState(false);

  useEffect(() => {
    let cancelled = false;
    async function loadRoute() {
      if (!origin || !destination) {
        setRoute(null);
        return;
      }
      try {
        const r = await fetchRoute(origin, destination);
        if (!cancelled) {
          setRoute(r);
          setError(null);
        }
      } catch (err) {
        if (!cancelled) {
          setRoute(null);
          setError(err instanceof Error ? err.message : "Route failed");
        }
      }
    }
    loadRoute();
    return () => {
      cancelled = true;
    };
  }, [origin, destination]);

  const onMapStatus = useCallback((ok: boolean) => setMapOk(ok), []);

  async function onEstimate() {
    if (!origin || !destination) return;
    setLoading(true);
    setError(null);
    try {
      const data = await predictFare(origin, destination);
      setResult(data);
      setRoute(data.route);
    } catch (err) {
      setResult(null);
      setError(err instanceof Error ? err.message : "Prediction failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="app-shell">
      <section className="map-pane">
        <MapStage
          origin={origin}
          destination={destination}
          route={route}
          onStatus={onMapStatus}
        />
        <div className={`status-pill ${mapOk ? "on" : ""}`}>
          {mapOk ? "Live route map" : "Map canvas"}
        </div>
      </section>

      <aside className="side-pane">
        <motion.div
          className="brand-card"
          initial={{ opacity: 0, y: 12 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.45 }}
        >
          <div className="eyebrow">NightFare</div>
          <h1>Taxi Price Intelligence</h1>
          <p>
            Type a pickup and dropoff. Suggestions appear as you type, and the
            path updates on the map.
          </p>
        </motion.div>

        <motion.div
          className="panel"
          initial={{ opacity: 0, y: 18 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.5, delay: 0.05 }}
        >
          <PlaceSearch
            label="Point A · pickup"
            tag="A"
            placeholder="Start typing pickup (3+ letters)"
            place={origin}
            onSelect={(p) => {
              setOrigin(p);
              setResult(null);
            }}
          />
          <PlaceSearch
            label="Point B · dropoff"
            tag="B"
            placeholder="Start typing dropoff (3+ letters)"
            place={destination}
            onSelect={(p) => {
              setDestination(p);
              setResult(null);
            }}
          />

          <button
            className="primary-btn"
            disabled={!origin || !destination || loading}
            onClick={onEstimate}
          >
            {loading ? "Groq + Serper estimating…" : "Estimate fare"}
          </button>

          {error && <div className="error">{error}</div>}
        </motion.div>

        <AnimatePresence>
          {result && (
            <motion.div
              className="result-card"
              initial={{ opacity: 0, y: 20, scale: 0.98 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={{ opacity: 0, y: 10 }}
              transition={{ duration: 0.35 }}
            >
              <div className="label">Estimated fare</div>
              <div className="price">${result.prediction.toFixed(2)}</div>
              <div className="stats">
                <div className="stat">
                  <span>Distance</span>
                  <strong>{result.route.distance_km.toFixed(2)} km</strong>
                </div>
                <div className="stat">
                  <span>ETA</span>
                  <strong>
                    {Math.round(result.route.duration_in_traffic_minutes)} min
                  </strong>
                </div>
              </div>
              <details className="features">
                <summary>Model features from Groq</summary>
                <pre>{JSON.stringify(result.model_input, null, 2)}</pre>
              </details>
            </motion.div>
          )}
        </AnimatePresence>
      </aside>
    </div>
  );
}
