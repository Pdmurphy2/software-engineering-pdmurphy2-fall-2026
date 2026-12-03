import { useEffect, useRef, useState } from "react";
import Leaflet from "leaflet";
import "leaflet/dist/leaflet.css";
import "./LocationMap.css";

// Show the form's locations as pins the user can place, move, select, or delete
export default function LocationMap(props) {
    // Keep the actual map container, Leaflet map, and live marker objects between renders
    const containerRef = useRef(null);
    const mapRef = useRef(null);
    const markersRef = useRef({});
    // Remember which pin Delete removes, separately from which location the next click fills
    const [selectedPin, setSelectedPin] = useState(null);

    // Create the map when its container appears and keep it while the form stays mounted
    useEffect(function () {
        // Let our size observer handle resizing, including when the hidden planner becomes visible
        const map = Leaflet.map(containerRef.current, { scrollWheelZoom: true, trackResize: false }).setView([39.5, -98.35], 4);
        Leaflet.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
            attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
            maxZoom: 19,
        }).addTo(map);
        mapRef.current = map;

        // Tell Leaflet when its visible container changes size so tiles fill the map correctly
        const sizeObserver = new ResizeObserver(function () {
            if (!containerRef.current.clientWidth || !containerRef.current.clientHeight) return;
            map.invalidateSize({ animate: false });
        });
        sizeObserver.observe(containerRef.current);

        return function () {
            // Stop watching sizes and remove the map when this setup is removed
            sizeObserver.disconnect();
            map.remove();
            mapRef.current = null;
            markersRef.current = {};
        };
    }, []);

    // Send map clicks to the current form callback and remember the pin just placed
    useEffect(function () {
        const map = mapRef.current;
        // Send the clicked coordinates to TripForm for the current Start, Trailhead, or Destination choice
        function handleClick(event) {
            const point = selectedCoordinates(event.latlng);
            if (point !== null) {
                // Select this pin before the form advances its placement choice
                setSelectedPin(props.clickTarget);
                props.setLocationFromMapClick(point);
            }
        }
        map.on("click", handleClick);
        return function () {
            // Remove the old click handler before replacing it or removing the map
            map.off("click", handleClick);
        };
    }, [props.setLocationFromMapClick, props.clickTarget]);

    // Delete the selected pin only when the keyboard event comes from inside the map
    useEffect(function () {
        const container = containerRef.current;
        // Ask TripForm to remove the selected endpoint when Delete or Backspace is pressed
        function handleDelete(event) {
            // Leave typing, modified shortcuts, repeated keys, and missing selections alone
            if (event.key !== "Delete" && event.key !== "Backspace") return;
            if (event.ctrlKey || event.altKey || event.metaKey || event.isComposing || event.repeat) return;
            if (!selectedPin || !markersRef.current[selectedPin]) return;

            // Let the form clear this point, then keep keyboard focus on the map
            event.preventDefault();
            event.stopPropagation();
            props.clearLocationForPin(selectedPin);
            setSelectedPin(null);
            container.focus({ preventScroll: true });
        }
        container.addEventListener("keydown", handleDelete);
        return function () {
            container.removeEventListener("keydown", handleDelete);
        };
    }, [selectedPin, props.clearLocationForPin]);

    // Add, move, or remove pins to match the coordinates currently stored by TripForm
    useEffect(function () {
        const map = mapRef.current;
        // TripForm stores coordinates as text in degrees and calls Start "origin" in code
        const endpoints = [
            { key: "origin", label: "Start", style: "start", letter: "S", lat: props.originLatitude, lon: props.originLongitude, updateCoordinates: props.updateStartCoordinates },
            { key: "trailhead", label: "Trailhead", style: "trailhead", letter: "T", lat: props.isCombined ? props.trailheadLatitude : "", lon: props.isCombined ? props.trailheadLongitude : "", updateCoordinates: props.updateTrailheadCoordinates },
            { key: "destination", label: props.isCombined ? "Hike destination" : "Destination", style: "destination", letter: props.isCombined ? "H" : "D", lat: props.destinationLatitude, lon: props.destinationLongitude, updateCoordinates: props.updateDestinationCoordinates },
        ];

        // Check each possible pin against the coordinates in the form
        for (const endpoint of endpoints) {
            // Convert the coordinate text to numbers and look up the existing pin, if any
            const lat = Number(endpoint.lat);
            const lon = Number(endpoint.lon);
            let marker = markersRef.current[endpoint.key];

            // Reject blank, invalid, or out-of-range coordinates. Check the original text for blanks because Number("") gives zero, a valid coordinate
            if (endpoint.lat === "" || endpoint.lon === "" || !Number.isFinite(lat) || !Number.isFinite(lon) || Math.abs(lat) > 90 || Math.abs(lon) > 180) {
                // Remove the pin if it exists, clear its stored entry, and move on to the next location
                marker?.remove();
                delete markersRef.current[endpoint.key];
                continue;
            }

            // Create a marker only if it does not already exist, keeping existing drags and focus intact
            if (!marker) {
                const markerText = document.createElement("span");
                markerText.textContent = endpoint.letter;
                markerText.className = "location-map-point " + endpoint.style;
                const icon = Leaflet.divIcon({html: markerText, className: "location-map-marker", iconSize: [30, 30], iconAnchor: [15, 15]});
                marker = Leaflet.marker([lat, lon], {
                    icon: icon,
                    title: endpoint.label + " — drag to move; Delete or Backspace to remove",
                    draggable: true,
                    autoPan: true,
                }).addTo(map);
                markersRef.current[endpoint.key] = marker;
                marker.getElement().setAttribute("aria-label", endpoint.label + " location");
                marker.getElement().addEventListener("focus", function () {
                    setSelectedPin(endpoint.key);
                });
                marker.on("click", function () {
                    setSelectedPin(endpoint.key);
                    marker.getElement().focus({ preventScroll: true });
                });
            }

            if (!marker.getLatLng().equals([lat, lon])) marker.setLatLng([lat, lon]);
            // Update the existing pin's letter and label when its role changes with the travel mode
            marker.getElement().querySelector("span").textContent = endpoint.letter;
            marker.getElement().setAttribute("aria-label", endpoint.label + " location");
            marker.getElement().title = endpoint.label + " — drag to move; Delete or Backspace to remove";

            // A dragged pin changes its own location even if another map button is selected
            marker.off("dragend");
            marker.on("dragend", function () {
                const point = selectedCoordinates(marker.getLatLng());
                if (point === null) {
                    // Put the pin back if its dropped coordinates cannot be used
                    marker.setLatLng([lat, lon]);
                    return;
                }
                setSelectedPin(endpoint.key);
                // Ask TripForm to save the coordinates for the pin that moved
                endpoint.updateCoordinates(point);
            });
        }
        // Leave the map's center and zoom alone when pins are updated
    }, [props.originLatitude, props.originLongitude, props.destinationLatitude, props.destinationLongitude,
        props.trailheadLatitude, props.trailheadLongitude, props.isCombined,
        props.updateStartCoordinates, props.updateDestinationCoordinates, props.updateTrailheadCoordinates]);

    // Give the selected pin a visible ring and tell assistive tools that it is selected
    useEffect(function () {
        for (const [key, marker] of Object.entries(markersRef.current)) {
            const element = marker.getElement();
            const isSelected = key === selectedPin;
            element.classList.toggle("is-selected", isSelected);
            element.setAttribute("aria-pressed", String(isSelected));
        }
    }, [selectedPin, props.originLatitude, props.originLongitude, props.destinationLatitude, props.destinationLongitude,
        props.trailheadLatitude, props.trailheadLongitude, props.isCombined]);

    // Move the camera only for a deliberate search result or catalog choice
    useEffect(function () {
        // A search supplies one lat/lon point and a catalog choice supplies a list under bounds
        if (props.searchPoint === null || props.searchPoint === undefined) return;
        const map = mapRef.current;
        if (props.searchPoint.bounds) {
            // Fit all supplied catalog points, including a valid driving start when present
            const points = props.searchPoint.bounds.map(function (point) { return [point.lat, point.lon]; });
            map.fitBounds(points, { padding: [40, 40], maxZoom: 15, animate: false });
            return;
        }
        const searchZoom = Math.max(map.getZoom(), 14); // Zoom in for a place search, keeping any closer zoom
        map.setView([props.searchPoint.lat, props.searchPoint.lon], searchZoom, { animate: false });
    }, [props.searchPoint]);

    return <div ref={containerRef} className="location-map" role="region" aria-label="Choose trip locations on the map" />;
}

// Return a clicked or dropped position as lat/lon in degrees, or null if invalid
function selectedCoordinates(latlng) {
    // Bring longitude back into -180 through 180 when panning across repeated copies of the world
    const point = latlng.wrap();
    if (!Number.isFinite(point.lat) || !Number.isFinite(point.lng) || Math.abs(point.lat) > 90) return null;
    // Round each coordinate to six decimal places before passing it back to the form
    return { lat: Number(point.lat.toFixed(6)), lon: Number(point.lng.toFixed(6)) };
}
