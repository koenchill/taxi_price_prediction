import { useEffect, useMemo } from "react";
import {
  MapContainer,
  Marker,
  Polyline,
  TileLayer,
  useMap,
  CircleMarker,
} from "react-leaflet";
import L from "leaflet";
import type { Place, RouteInfo } from "./api";
import { decodePolyline } from "./polyline";
import "leaflet/dist/leaflet.css";

type Props = {
  origin: Place | null;
  destination: Place | null;
  route: RouteInfo | null;
  onStatus?: (ok: boolean) => void;
};

type LatLng = { lat: number; lng: number };

function FitBounds({ points }: { points: LatLng[] }) {
  const map = useMap();
  useEffect(() => {
    map.invalidateSize();
  }, [map]);

  useEffect(() => {
    const onResize = () => map.invalidateSize();
    window.addEventListener("resize", onResize);
    const timer = window.setTimeout(() => map.invalidateSize(), 80);
    return () => {
      window.removeEventListener("resize", onResize);
      window.clearTimeout(timer);
    };
  }, [map]);

  useEffect(() => {
    if (!points.length) return;
    if (points.length === 1) {
      map.setView([points[0].lat, points[0].lng], 13, { animate: true });
      return;
    }
    const bounds = L.latLngBounds(points.map((p) => [p.lat, p.lng] as [number, number]));
    map.fitBounds(bounds, { padding: [64, 64], animate: true });
  }, [map, points]);
  return null;
}

function markerIcon(label: string) {
  const extra = label === "B" ? " b" : "";
  return L.divIcon({
    className: "nf-marker",
    html: `<div class="nf-pin${extra}">${label}</div>`,
    iconSize: [36, 36],
    iconAnchor: [18, 18],
  });
}

export default function MapStage({
  origin,
  destination,
  route,
  onStatus,
}: Props) {
  useEffect(() => {
    onStatus?.(true);
  }, [onStatus]);

  const path = useMemo(() => {
    if (route?.polyline) {
      try {
        return decodePolyline(route.polyline);
      } catch {
        return [] as LatLng[];
      }
    }
    if (origin && destination) {
      return [
        { lat: origin.lat, lng: origin.lng },
        { lat: destination.lat, lng: destination.lng },
      ];
    }
    return [] as LatLng[];
  }, [route, origin, destination]);

  const fitPoints = useMemo(() => {
    if (path.length) return path;
    const pts: LatLng[] = [];
    if (origin) pts.push({ lat: origin.lat, lng: origin.lng });
    if (destination) pts.push({ lat: destination.lat, lng: destination.lng });
    return pts;
  }, [path, origin, destination]);

  const center: [number, number] = origin
    ? [origin.lat, origin.lng]
    : destination
      ? [destination.lat, destination.lng]
      : [40.7128, -74.006];

  return (
    <MapContainer
      center={center}
      zoom={12}
      zoomControl={false}
      attributionControl={false}
      className="leaflet-map"
      style={{ width: "100%", height: "100%", background: "#e8f4ff" }}
    >
      <TileLayer
        url="https://{s}.basemaps.cartocdn.com/rastertiles/voyager/{z}/{x}/{y}{r}.png"
        subdomains="abcd"
      />
      <FitBounds points={fitPoints} />

      {path.length > 1 && (
        <Polyline
          positions={path.map((p) => [p.lat, p.lng] as [number, number])}
          pathOptions={{
            color: "#ff6b81",
            weight: 6,
            opacity: 0.9,
            lineCap: "round",
            lineJoin: "round",
          }}
        />
      )}

      {origin && (
        <>
          <CircleMarker
            center={[origin.lat, origin.lng]}
            radius={20}
            pathOptions={{
              color: "#ffd60a",
              fillColor: "#ff6b81",
              fillOpacity: 0.22,
              weight: 2,
            }}
          />
          <Marker
            position={[origin.lat, origin.lng]}
            icon={markerIcon("A")}
          />
        </>
      )}

      {destination && (
        <>
          <CircleMarker
            center={[destination.lat, destination.lng]}
            radius={20}
            pathOptions={{
              color: "#06d6a0",
              fillColor: "#7bdff2",
              fillOpacity: 0.22,
              weight: 2,
            }}
          />
          <Marker
            position={[destination.lat, destination.lng]}
            icon={markerIcon("B")}
          />
        </>
      )}
    </MapContainer>
  );
}
