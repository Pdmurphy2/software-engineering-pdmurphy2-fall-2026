import { useEffect, useRef } from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import type { Checkpoint, Route } from "../api/types";
import { severityColor, severityLabel } from "../lib/severity";

// Plain Leaflet, not react-leaflet: one map, imperatively managed in a
// ref, is simpler than a wrapper library here and avoids that library's
// own React-version compatibility lag.

interface MapViewProps {
  route: Route;
  checkpoints: Checkpoint[];
}

export function MapView({ route, checkpoints }: MapViewProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<L.Map | null>(null);

  useEffect(() => {
    // the type says route.coordinates is always present, and a fresh
    // response always has it (backend/tests/test_trips_api.py checks
    // this) -- but this guard is cheap, and it's what stopped a real
    // crash during dev (stale HMR state briefly had no route at all)
    if (!containerRef.current || !route?.coordinates?.length) return;

    // route.coordinates are [lon, lat] (GeoJSON); Leaflet wants [lat, lon]
    const latLngs: L.LatLngTuple[] = route.coordinates.map(([lon, lat]) => [lat, lon]);

    const map = L.map(containerRef.current);
    mapRef.current = map;
    map.fitBounds(latLngs, { padding: [20, 20] });

    // OpenStreetMap's own tiles: free, no signup, fine at this traffic
    // level per their usage policy -- see docs/decisions.md
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
      maxZoom: 19,
    }).addTo(map);

    L.polyline(latLngs, { color: "#2563eb", weight: 4, opacity: 0.6 }).addTo(map);

    // one colored circle per checkpoint -- color is the only thing that
    // changes per checkpoint, so a plain circleMarker avoids the classic
    // "default marker icon path breaks under a bundler" Leaflet+React
    // gotcha entirely (no custom icon assets involved)
    for (const checkpoint of checkpoints) {
      L.circleMarker([checkpoint.lat, checkpoint.lon], {
        radius: 8,
        color: "#111",
        weight: 1,
        fillColor: severityColor(checkpoint.weather.severity),
        fillOpacity: 0.9,
      })
        .addTo(map)
        .bindPopup(
          `Checkpoint ${checkpoint.seq}<br>` +
            `${new Date(checkpoint.eta).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}<br>` +
            severityLabel(checkpoint.weather.severity),
        );
    }

    // re-run this effect on every new plan (route/checkpoints change) --
    // remove the old map first so Leaflet doesn't error on being
    // re-initialized over a container it already attached to
    return () => {
      map.remove();
      mapRef.current = null;
    };
  }, [route, checkpoints]);

  return <div ref={containerRef} className="map" />;
}
