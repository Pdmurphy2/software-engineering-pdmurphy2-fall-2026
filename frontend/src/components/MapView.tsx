/** Manage a Leaflet map, route layers, and coordinate picking. */
import { useEffect, useRef } from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import type { Checkpoint, Route } from "../api/types";
import { severityColor, severityLabel } from "../lib/severity";

interface LatLon {
  lat: number;
  lon: number;
}

interface MapViewProps {
  // Present once a trip has been planned -- shows the real route line and
  // severity-colored checkpoints.
  route?: Route;
  checkpoints?: Checkpoint[];
  // Present as soon as the form has valid coordinates, planned or not --
  // lets the map double as a location picker before there's a route yet.
  origin?: LatLon | null;
  destination?: LatLon | null;
  // Only relevant for a chained drive+hike trip (ADR-015) -- the trail
  // destination, distinct from the drive's own destination (the trailhead).
  hikeDestination?: LatLon | null;
  // Enables coordinate picking; the parent decides which field receives the click.
  pickMode?: "origin" | "destination" | "hikeDestination" | null;
  onPick?: (lat: number, lon: number) => void;
}

// Initial view when there are no route points to fit.
const COLORADO_CENTER: L.LatLngTuple = [39.0, -105.5];
const COLORADO_DEFAULT_ZOOM = 7;

/** Show route weather or endpoint markers, and report map picks to the parent. */
export function MapView({
  route,
  checkpoints,
  origin,
  destination,
  hikeDestination,
  pickMode,
  onPick,
}: MapViewProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<L.Map | null>(null);
  const layersRef = useRef<L.LayerGroup | null>(null);
  // tracks whether the one-time initial view fit has happened yet (see
  // the drawing effect below)
  const didInitialFitRef = useRef(false);

  // Create and clean up the map independently of drawing and click-listener updates.
  // Lifecycle history: CODE_NOTES.md#map-props-and-camera-state.
  useEffect(() => {
    if (!containerRef.current) return;

    const map = L.map(containerRef.current).setView(COLORADO_CENTER, COLORADO_DEFAULT_ZOOM);
    mapRef.current = map;
    layersRef.current = L.layerGroup().addTo(map);

    // Add the base map and its OpenStreetMap attribution.
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
      maxZoom: 19,
    }).addTo(map);

    return () => {
      map.remove();
      mapRef.current = null;
      layersRef.current = null;
      // Reset camera initialization when the map is recreated, including StrictMode setup/cleanup.
      didInitialFitRef.current = false;
    };
  }, []);

  // Replace the displayed layers while keeping the same map instance.
  useEffect(() => {
    const map = mapRef.current;
    const layers = layersRef.current;
    if (!map || !layers) return;

    layers.clearLayers();

    if (route?.coordinates?.length) {
      // Convert GeoJSON longitude/latitude into Leaflet latitude/longitude and fit the route.
      const latLngs: L.LatLngTuple[] = route.coordinates.map(([lon, lat]) => [lat, lon]);
      map.fitBounds(latLngs, { padding: [20, 20] });

      L.polyline(latLngs, { color: "#2563eb", weight: 4, opacity: 0.6 }).addTo(layers);

      // Draw severity-colored checkpoint circles with time and severity in their popups.
      for (const checkpoint of checkpoints ?? []) {
        L.circleMarker([checkpoint.lat, checkpoint.lon], {
          radius: 8,
          color: "#111",
          weight: 1,
          fillColor: severityColor(checkpoint.weather.severity),
          fillOpacity: 0.9,
        })
          .addTo(layers)
          .bindPopup(
            `Checkpoint ${checkpoint.seq}<br>` +
              `${new Date(checkpoint.eta).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}<br>` +
              severityLabel(checkpoint.weather.severity),
          );
      }
    } else {
      const points: L.LatLngTuple[] = [];
      if (origin) points.push([origin.lat, origin.lon]);
      if (destination) points.push([destination.lat, destination.lon]);
      if (hikeDestination) points.push([hikeDestination.lat, hikeDestination.lon]);

      // Fit unplanned endpoints once; later pin edits preserve the user's zoom and position.
      if (!didInitialFitRef.current) {
        if (points.length > 0) {
          // Cap the zoom when fitting a single point.
          map.fitBounds(L.latLngBounds(points), { padding: [40, 40], maxZoom: 13 });
        }
        didInitialFitRef.current = true;
      }

      if (origin) L.marker([origin.lat, origin.lon]).addTo(layers).bindPopup("Origin");
      if (destination) L.marker([destination.lat, destination.lon]).addTo(layers).bindPopup("Destination");
    }

    // Keep the additional hike destination visible even while the drive route is displayed.
    if (hikeDestination) {
      L.marker([hikeDestination.lat, hikeDestination.lon]).addTo(layers).bindPopup("Hike Destination");
    }
  }, [route, checkpoints, origin, destination, hikeDestination]);

  // Update the click listener separately so arming a pick does not move the camera.
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !pickMode || !onPick) return;

    const handleClick = (event: L.LeafletMouseEvent) => onPick(event.latlng.lat, event.latlng.lng);
    map.on("click", handleClick);
    return () => {
      map.off("click", handleClick);
    };
  }, [pickMode, onPick]);

  return <div ref={containerRef} className={pickMode ? "map map--picking" : "map"} />;
}
