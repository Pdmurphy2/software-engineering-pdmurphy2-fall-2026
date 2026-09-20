import { useEffect, useRef } from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import type { Checkpoint, Route } from "../api/types";
import { severityColor, severityLabel } from "../lib/severity";

// Plain Leaflet, not react-leaflet: one map, imperatively managed in a
// ref, is simpler than a wrapper library here and avoids that library's
// own React-version compatibility lag.

interface LatLon {
  lat: number;
  lon: number;
}

interface MapViewProps {
  // present once a trip has been planned -- shows the real route line and
  // severity-colored checkpoints, same as before this chunk
  route?: Route;
  checkpoints?: Checkpoint[];
  // present as soon as the form has valid coordinates, planned or not --
  // lets the map double as a location picker before there's a route yet
  origin?: LatLon | null;
  destination?: LatLon | null;
  // only relevant for a chained drive+hike trip (ADR-015) -- the trail
  // destination, distinct from the drive's own destination (the trailhead)
  hikeDestination?: LatLon | null;
  // when set, a map click calls onPick(lat, lon) for that field (FR-2);
  // when null, clicking the map does nothing. MapView itself doesn't care
  // which value this is -- it's opaque here, just "armed or not" (styling,
  // whether to attach the click listener); the caller decides what a pick
  // means, which is why adding hikeDestination didn't need any new
  // branching in this component beyond one more marker to draw
  pickMode?: "origin" | "destination" | "hikeDestination" | null;
  onPick?: (lat: number, lon: number) => void;
}

// centers the empty map somewhere reasonable if neither point is set yet,
// rather than Leaflet's default mid-Atlantic (0,0) -- this project's demos
// are all Colorado, so that's the sensible fallback, not a global center
const COLORADO_CENTER: L.LatLngTuple = [39.0, -105.5];
const COLORADO_DEFAULT_ZOOM = 7;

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

  // Creates the map exactly once, for this component's whole lifetime --
  // never torn down and rebuilt on a prop change. This used to be one big
  // effect that recreated the map on every dependency change, including
  // ones that don't touch what's drawn (arming "pick on map" changes
  // `pickMode`, which was in that effect's deps) -- caught live: zooming
  // in, then clicking "Pick on map", snapped the view back out before the
  // user even got to click a point. Splitting map creation from drawing
  // from click-handling fixes that at the root instead of patching around it.
  useEffect(() => {
    if (!containerRef.current) return;

    const map = L.map(containerRef.current).setView(COLORADO_CENTER, COLORADO_DEFAULT_ZOOM);
    mapRef.current = map;
    layersRef.current = L.layerGroup().addTo(map);

    // OpenStreetMap's own tiles: free, no signup, fine at this traffic
    // level per their usage policy -- see docs/decisions.md
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
      maxZoom: 19,
    }).addTo(map);

    return () => {
      map.remove();
      mapRef.current = null;
      layersRef.current = null;
      // reset with the map instance, not just on component unmount --
      // React StrictMode (frontend/src/main.tsx) deliberately
      // mounts/cleans-up/remounts once in dev, and a ref survives that
      // unlike state; without this, the *second* (kept) map would think
      // its initial fit already happened and skip it, defaulting to the
      // Colorado-wide view in dev even though prod would be correct --
      // caught by checking main.tsx for StrictMode before assuming either way
      didInitialFitRef.current = false;
    };
  }, []);

  // Draws whatever should be shown -- the route once a plan exists, or
  // origin/destination markers before one does -- without ever recreating
  // the map itself.
  useEffect(() => {
    const map = mapRef.current;
    const layers = layersRef.current;
    if (!map || !layers) return;

    layers.clearLayers();

    if (route?.coordinates?.length) {
      // a route is always new information (a fresh plan) -- always worth
      // refitting to, unlike a pin just being moved
      const latLngs: L.LatLngTuple[] = route.coordinates.map(([lon, lat]) => [lat, lon]);
      map.fitBounds(latLngs, { padding: [20, 20] });

      L.polyline(latLngs, { color: "#2563eb", weight: 4, opacity: 0.6 }).addTo(layers);

      // one colored circle per checkpoint -- color is the only thing that
      // changes per checkpoint, so a plain circleMarker avoids the classic
      // "default marker icon path breaks under a bundler" Leaflet+React
      // gotcha entirely (no custom icon assets involved)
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

      // only fit the view here once, for the initial default points (or
      // the Colorado fallback) -- after that, the user owns the camera.
      // Refitting on every later origin/destination change is exactly
      // what threw away a just-set zoom the moment a pin moved.
      if (!didInitialFitRef.current) {
        if (points.length > 0) {
          // maxZoom keeps a single point from zooming to house-level --
          // fitBounds on one point otherwise goes to the tightest zoom
          map.fitBounds(L.latLngBounds(points), { padding: [40, 40], maxZoom: 13 });
        }
        didInitialFitRef.current = true;
      }

      if (origin) L.marker([origin.lat, origin.lon]).addTo(layers).bindPopup("Origin");
      if (destination) L.marker([destination.lat, destination.lon]).addTo(layers).bindPopup("Destination");
    }

    // drawn outside the route/picker branch above, on purpose: the hike
    // destination is independent of the drive leg (App.tsx no longer
    // clears the drive plan when it changes), so it needs to stay visible
    // -- and pickable -- whether or not a drive route currently occupies
    // this map. Without this, setting a hike destination after already
    // planning the drive would leave the pin invisible with no way to
    // confirm the pick actually landed anywhere.
    if (hikeDestination) {
      L.marker([hikeDestination.lat, hikeDestination.lon]).addTo(layers).bindPopup("Hike Destination");
    }
  }, [route, checkpoints, origin, destination, hikeDestination]);

  // Attaches/detaches the click listener on its own -- arming or
  // disarming "pick on map" never touches the view or the drawn layers.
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
