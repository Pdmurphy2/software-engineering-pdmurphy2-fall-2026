import { useState } from "react";
import "./DepartureFields.css";

// Build hour and minute choices, allowing every minute even though checkpoints are fifteen minutes apart
const HOURS = Array.from({ length: 12 }, function (_, index) { return String(index + 1); });
const MINUTES = Array.from({ length: 60 }, function (_, index) { return String(index).padStart(2, "0"); });

// Collect the local departure date and time and pass them to TripForm
export default function DepartureFields(props) {
    // Start with AM selected and leave the date, hour, and minute blank
    const [fields, setFields] = useState({ date: "", hour: "", minute: "", period: "AM" });

    // Save the changed choices and tell TripForm the new departure
    function updateFields(changes) {
        const nextFields = { ...fields, ...changes };
        setFields(nextFields);
        props.setDepartureLocal(departureFromFields(nextFields));
    }

    // Fill the departure fields with the local time fifteen minutes from now
    function handleIn15Minutes() {
        // Find fifteen minutes from now and read its date and time in the browser's local timezone
        const departure = new Date(Date.now() + 15 * 60 * 1000);
        const month = String(departure.getMonth() + 1).padStart(2, "0");
        const day = String(departure.getDate()).padStart(2, "0");
        const hour24 = departure.getHours();
        let hour12 = hour24 % 12;
        if (hour12 === 0) hour12 = 12; // Both midnight and noon display as twelve

        // Fill all the departure choices without submitting the trip
        updateFields({
            date: departure.getFullYear() + "-" + month + "-" + day,
            hour: String(hour12),
            minute: String(departure.getMinutes()).padStart(2, "0"),
            period: hour24 >= 12 ? "PM" : "AM",
        });
    }

    return (
        <div className="departure-fields">
            <div className="departure-date-row">
                {/* Keep the calendar connected to the remembered date choice */}
                <label>
                    Departure date
                    <input type="date" required value={fields.date}
                        onChange={function (event) { updateFields({ date: event.target.value }); }} />
                </label>
                {/* Fill the departure choices when the shortcut is clicked */}
                <button type="button" onClick={handleIn15Minutes}>In 15 minutes</button>
            </div>

            <fieldset className="departure-time">
                <legend>Departure time <span className="departure-timezone">Browser local time</span></legend>
                <div className="departure-time-controls">
                    {/* Show hour, minute, and AM/PM choices and remember each change */}
                    <label>
                        <span className="visually-hidden">Departure hour</span>
                        <select required value={fields.hour}
                            onChange={function (event) { updateFields({ hour: event.target.value }); }}>
                            <option value="">Hour</option>
                            {HOURS.map(function (hour) {
                                return <option key={hour} value={hour}>{hour.padStart(2, "0")}</option>;
                            })}
                        </select>
                    </label>
                    <span aria-hidden="true">:</span>
                    <label>
                        <span className="visually-hidden">Departure minute</span>
                        <select required value={fields.minute}
                            onChange={function (event) { updateFields({ minute: event.target.value }); }}>
                            <option value="">Min</option>
                            {MINUTES.map(function (minute) {
                                return <option key={minute} value={minute}>{minute}</option>;
                            })}
                        </select>
                    </label>
                    <label>
                        <span className="visually-hidden">AM or PM</span>
                        <select value={fields.period}
                            onChange={function (event) { updateFields({ period: event.target.value }); }}>
                            <option value="AM">AM</option>
                            <option value="PM">PM</option>
                        </select>
                    </label>
                </div>
            </fieldset>
        </div>
    );
}

// Join the departure choices into local date and time text for TripForm
function departureFromFields(fields) {
    // Leave the combined departure empty until every required choice is filled
    if (!fields.date || !fields.hour || !fields.minute || !fields.period) return "";

    // Convert the selected hour to 24-hour time, keeping midnight as 00 and noon as 12
    let hour24 = Number(fields.hour) % 12;
    if (fields.period === "PM") hour24 += 12;
    // Build local date/time text such as 2026-11-17T09:05, without a timezone suffix
    return fields.date + "T" + String(hour24).padStart(2, "0") + ":" + fields.minute;
}
