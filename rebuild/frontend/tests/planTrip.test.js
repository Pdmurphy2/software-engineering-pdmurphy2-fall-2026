// Check request handling and combined trips without contacting live services
import assert from "node:assert/strict";
import test from "node:test";
import { combineTripPlans, planTrip } from "../src/planTrip.js";

const inputs = {
    origin: { lat: "38.48", lon: "-107.88" },
    trailhead: { lat: "38.03", lon: "-107.81" },
    destination: { lat: "38.00", lon: "-107.82" },
    mode: "drive-hike",
    departureLocal: "2026-11-16T08:00",
};

// Build an example section with timed checkpoints; tests can use fractional seconds to catch rounding
function legPlan(mode, departure, distance_m, duration_s, ratings = [0, null, 2]) {
    const start = new Date(departure).getTime();
    return {
        route: { coordinates: [[-107.88, 38.48], [-107.81, 38.03]], distance_m, duration_s },
        checkpoints: [0, duration_s / 2, duration_s].map(function (offset_s, seq) {
            const eta = new Date(start + offset_s * 1000).toISOString();
            return { seq, lat: 38.48, lon: -107.88, eta, offset_s,
                cumulative_distance_m: distance_m * seq / 2,
                weather: { severity: ratings[seq], severity_label: ratings[seq] === null ? "Unknown" : "Rating " + ratings[seq],
                    partial_data: seq === 0 && ratings[seq] !== null, status: seq === 0 ? "partial" : "available",
                    worst_slot: ratings[seq] === null ? null : { time: eta } } };
        }),
        weather_summary: { severity: 2, severity_label: "Moderate", unknown_checkpoints: 1, partial_checkpoints: 1 },
    };
}

// Create a fake JSON response for the request helper to read
function jsonResponse(data, status = 200) {
    return new Response(JSON.stringify(data), { status, headers: { "Content-Type": "application/json" } });
}

test("a standalone trip keeps the existing numeric-coordinate request and result", async function (t) {
    const result = legPlan("hiking", "2026-11-16T16:00:00Z", 3000, 3600);
    const fetchMock = t.mock.method(globalThis, "fetch", async function (url, options) {
        assert.equal(url, "/api/trips/plan");
        const request = JSON.parse(options.body);
        assert.deepEqual(request.origin, { lat: 38.48, lon: -107.88 });
        assert.deepEqual(request.destination, { lat: 38, lon: -107.82 });
        assert.equal(request.mode, "hiking");
        assert.equal(request.departure_at, new Date(inputs.departureLocal).toISOString());
        assert.equal("trailhead" in request, false);
        return jsonResponse(result);
    });
    assert.deepEqual(await planTrip({ ...inputs, mode: "hiking" }), result);
    assert.equal(fetchMock.mock.callCount(), 1);
});

test("the hike waits for driving and uses its exact arrival and shared trailhead", async function (t) {
    const drive = legPlan("driving", "2026-11-16T16:00:00Z", 30000, 1800.5);
    const arrival = drive.checkpoints.at(-1).eta;
    const hike = legPlan("hiking", arrival, 5000, 3600);
    let releaseDrive;
    const requests = [];
    t.mock.method(globalThis, "fetch", async function (url, options) {
        requests.push(JSON.parse(options.body));
        if (requests.length === 1) return await new Promise(resolve => { releaseDrive = () => resolve(jsonResponse(drive)); });
        return jsonResponse(hike);
    });
    const resultPromise = planTrip(inputs);
    assert.equal(requests.length, 1, "A hike cannot start planning before drive arrival is known");
    releaseDrive();
    const result = await resultPromise;
    assert.equal(requests.length, 2);
    assert.equal(requests[0].mode, "driving");
    assert.deepEqual(requests[0].destination, { lat: 38.03, lon: -107.81 });
    assert.deepEqual(requests[1].origin, requests[0].destination);
    assert.deepEqual(requests[1].destination, { lat: 38, lon: -107.82 });
    assert.equal(requests[1].mode, "hiking");
    assert.equal(requests[1].departure_at, arrival);
    assert.equal(result.route.duration_s, 5400.5);
});

test("combined totals, global numbering, elapsed time and distance preserve both legs", function () {
    const drive = legPlan("driving", "2026-11-16T23:50:00Z", 30000, 1800.5);
    const hike = legPlan("hiking", drive.checkpoints.at(-1).eta, 5000, 3600);
    const original = structuredClone({ drive, hike });
    const result = combineTripPlans(drive, hike);
    assert.equal(result.route.distance_m, 35000);
    assert.equal(result.route.duration_s, 5400.5);
    assert.deepEqual(result.route.legs.map(leg => leg.mode), ["driving", "hiking"]);
    assert.equal(result.checkpoints.length, 6, "Keep drive arrival and hike departure for their different weather rules");
    assert.deepEqual(result.checkpoints.map(point => point.seq), [0, 1, 2, 3, 4, 5]);
    assert.equal(result.checkpoints[3].offset_s, 1800.5);
    assert.equal(result.checkpoints[5].offset_s, 5400.5);
    assert.equal(result.checkpoints[3].cumulative_distance_m, 30000);
    assert.equal(result.checkpoints[5].cumulative_distance_m, 35000);
    assert.equal(result.checkpoints[2].eta, result.checkpoints[3].eta);
    assert.equal(result.checkpoints[3].mode, "hiking");
    assert.deepEqual(result.checkpoints[3].weather, hike.checkpoints[0].weather);
    assert.deepEqual({ drive, hike }, original, "Combining should not alter either original response");
});

test("overall weather links to the globally numbered worst and counts missing data across legs", function () {
    const drive = legPlan("driving", "2026-11-16T16:00:00Z", 30000, 1800, [0, null, 1]);
    const hike = legPlan("hiking", drive.checkpoints.at(-1).eta, 5000, 3600, [2, null, 4]);
    const summary = combineTripPlans(drive, hike).weather_summary;
    assert.equal(summary.severity, 4);
    assert.equal(summary.worst_checkpoint_seq, 5);
    assert.equal(summary.worst_slot_at, hike.checkpoints[2].weather.worst_slot.time);
    assert.equal(summary.unknown_checkpoints, 2);
    assert.equal(summary.partial_checkpoints, 2);
});

test("weather ties keep the first checkpoint and zero is a known rating", function () {
    const drive = legPlan("driving", "2026-11-16T16:00:00Z", 0, 0, [0, 0, 0]);
    const hike = legPlan("hiking", drive.checkpoints.at(-1).eta, 1, 1, [0, 0, 0]);
    const result = combineTripPlans(drive, hike);
    assert.equal(result.weather_summary.severity, 0);
    assert.equal(result.weather_summary.worst_checkpoint_seq, 0);
    assert.equal(result.weather_summary.unknown_checkpoints, 0);
    assert.equal(result.checkpoints[3].offset_s, 0);
});

test("fully unknown weather never becomes Clear", function () {
    const drive = legPlan("driving", "2026-11-16T16:00:00Z", 10, 1, [null, null, null]);
    const hike = legPlan("hiking", drive.checkpoints.at(-1).eta, 10, 1, [null, null, null]);
    const summary = combineTripPlans(drive, hike).weather_summary;
    assert.equal(summary.severity, null);
    assert.equal(summary.severity_label, "Unknown");
    assert.equal(summary.worst_checkpoint_seq, null);
    assert.equal(summary.unknown_checkpoints, 6);
});

test("driving errors prevent the hiking request", async function (t) {
    const fetchMock = t.mock.method(globalThis, "fetch", async () => jsonResponse({ detail: "No driving route" }, 400));
    await assert.rejects(planTrip(inputs), /Drive: No driving route/);
    assert.equal(fetchMock.mock.callCount(), 1);
});

test("hiking errors identify the failed leg instead of returning a partial combined trip", async function (t) {
    const drive = legPlan("driving", "2026-11-16T16:00:00Z", 30000, 1800);
    let callCount = 0;
    t.mock.method(globalThis, "fetch", async () => ++callCount === 1 ? jsonResponse(drive) : jsonResponse({ detail: "No hiking route" }, 400));
    await assert.rejects(planTrip(inputs), /Hike: No hiking route/);
});

test("an invalid driving arrival stops chaining", async function (t) {
    const drive = legPlan("driving", "2026-11-16T16:00:00Z", 30000, 1800);
    drive.checkpoints.at(-1).eta = "not a timestamp";
    const fetchMock = t.mock.method(globalThis, "fetch", async () => jsonResponse(drive));
    await assert.rejects(planTrip(inputs), /arrival time/);
    assert.equal(fetchMock.mock.callCount(), 1);
});

test("a successful HTML response is rejected before JSON parsing", async function (t) {
    t.mock.method(globalThis, "fetch", async () => new Response("<html></html>", {headers:{"Content-Type":"text/html"}}));
    await assert.rejects(planTrip({...inputs, mode:"driving"}), /Expected JSON/);
});

test("validation errors name the trailhead for the hiking origin", async function (t) {
    const drive = legPlan("driving", "2026-11-16T16:00:00Z", 30000, 1800);
    let callCount = 0;
    t.mock.method(globalThis, "fetch", async () => ++callCount === 1 ? jsonResponse(drive) : jsonResponse({ detail: [{loc:["body","origin","lat"],msg:"Invalid coordinate"}] }, 422));
    await assert.rejects(planTrip(inputs), /Hike: body → Trailhead → lat: Invalid coordinate/);
});
