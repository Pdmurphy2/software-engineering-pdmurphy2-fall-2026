import { useEffect, useRef } from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import "./RouteMap.css";

/**
 * Draw the completed route and let its numbered markers select matching checkpoint cards
 * @param props Longitude-first route coordinates and optional driving/hiking legs, checkpoints with zero-based seq,
 * selectedCheckpointSeq (null for no selection), and onSelectCheckpoint(seq) callback
 * @returns A map and selection hint; weather details are displayed in the adjacent list
 */
export default function RouteMap(props) {
    const route = props.route;
    const checkpoints = props.checkpoints;
    // Keep the page element, live markers, and current selection callback between renders
    const containerRef = useRef(null);
    const markersRef = useRef(new Map());
    const onSelectRef = useRef(props.onSelectCheckpoint);

    // Let existing marker listeners call the latest selection function supplied by TripResults
    useEffect(function () {
        onSelectRef.current = props.onSelectCheckpoint;
    }, [props.onSelectCheckpoint]);

    // Build the map for the supplied trip without rebuilding it when checkpoint selection changes
    useEffect(function () {
        const map = L.map(containerRef.current, { scrollWheelZoom: true, trackResize: false });
        L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
            attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
            maxZoom: 19,
        }).addTo(map);

        // Swap longitude and latitude because Leaflet expects latitude first
        const mapCoordinates = route.coordinates.map(function (point) { return [point[1], point[0]]; });
        // Draw Drive and Hike separately so nearby snapped endpoints do not create an invented connector
        const legs = route.legs ?? [route];
        for (const leg of legs) {
            const points = leg.coordinates.map(function (point) { return [point[1], point[0]]; });
            const color = route.legs ? (leg.mode === "driving" ? "#1d4ed8" : "#a21caf") : "#334155";
            L.polyline(points, { color, weight: 4 }).addTo(map);
        }
        // Find an area containing the whole trip so every section fits in the map
        const routeBounds = L.latLngBounds(mapCoordinates);
        function fitRoute() {
            map.fitBounds(routeBounds, { padding: [28, 28], maxZoom: 15, animate: false });
        }
        fitRoute();
        map.on("resize", fitRoute);

        const markers = new Map();
        for (const checkpoint of checkpoints) {
            // Create a numbered blue pin to match this checkpoint's card
            const numberElement = document.createElement("span");
            numberElement.className = "route-map-checkpoint";
            numberElement.textContent = String(checkpoint.seq + 1);
            const icon = L.divIcon({
                html: numberElement,
                className: "route-map-marker",
                iconSize: [32, 32],
                iconAnchor: [16, 16],
            });
            const label = "Checkpoint " + (checkpoint.seq + 1)
                + (checkpoint.leg_label ? " (" + checkpoint.leg_label + ")" : "")
                + ": " + checkpoint.weather.severity_label;
            const marker = L.marker([checkpoint.lat, checkpoint.lon], {
                icon,
                title: label,
                autoPanOnFocus: false,
            }).addTo(map);
            marker.on("click", function () {
                // Ask TripResults to select this checkpoint and scroll to its card
                onSelectRef.current?.(checkpoint.seq);
            });
            const element = marker.getElement();
            element.setAttribute("aria-label", label);
            element.setAttribute("aria-pressed", "false");
            element.setAttribute("aria-controls", "checkpoint-" + checkpoint.seq);

            // Let Space select a marker too; Leaflet already supports Enter
            L.DomEvent.on(element, "keydown", function (event) {
                if (event.key === " ") {
                    L.DomEvent.stop(event);
                    marker.fire("click");
                }
            });
            markers.set(checkpoint.seq, marker);
        }
        markersRef.current = markers;

        // Update map dimensions when its panel changes size, including when footer details expand
        const observer = new ResizeObserver(function () {
            if (containerRef.current.clientWidth > 0 && containerRef.current.clientHeight > 0) {
                map.invalidateSize({ pan: false, animate: false });
            }
        });
        observer.observe(containerRef.current);

        return function () {
            // Disconnect the size observer and remove the old map before replacing or leaving it
            observer.disconnect();
            markersRef.current = new Map();
            map.remove();
        };
    }, [route, checkpoints]);

    // Highlight the chosen marker and draw it above nearby pins without moving the camera
    useEffect(function () {
        for (const [seq, marker] of markersRef.current) {
            const isSelected = seq === props.selectedCheckpointSeq;
            marker.getElement().setAttribute("aria-pressed", String(isSelected));
            marker.setZIndexOffset(isSelected ? 1000 : 0);
        }
    }, [props.selectedCheckpointSeq, route, checkpoints]);

    return (
        <div className="route-map-frame">
            <div ref={containerRef} className="route-map" role="region" aria-label="Route map with numbered checkpoints" />
            <p className="route-map-hint">Select a numbered marker to view its checkpoint · orange marks your selection</p>
        </div>
    );
}
