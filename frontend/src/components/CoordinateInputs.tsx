/** Render the latitude/longitude text fields shared by the three trip locations. */
import type { FocusEvent } from "react";

interface CoordinateInputsProps {
  latitudeText: string;
  longitudeText: string;
  onLatitudeChange: (latitudeText: string) => void;
  onLongitudeChange: (longitudeText: string) => void;
  onFocus: (event: FocusEvent<HTMLInputElement>) => void;
  onBlur: (event: FocusEvent<HTMLInputElement>) => void;
}

/**
 * Display coordinates supplied by the parent and report edits without parsing them.
 *
 * @param props.latitudeText Latitude in degrees as entered, including blank or unfinished text.
 * @param props.longitudeText Longitude in degrees as entered, including blank or unfinished text.
 * @param props.onLatitudeChange Receive the latitude text after each edit.
 * @param props.onLongitudeChange Receive the longitude text after each edit.
 * @param props.onFocus Remember either input's value when editing starts.
 * @param props.onBlur Finish editing either input; the parent decides which results to clear.
 * @returns The labeled Lat and Lon inputs, with no additional layout wrapper.
 */
export function CoordinateInputs({
  latitudeText,
  longitudeText,
  onLatitudeChange,
  onLongitudeChange,
  onFocus,
  onBlur,
}: CoordinateInputsProps) {
  // Keep text inputs so clearing a field or typing a partial coordinate remains possible.
  // App owns the values, coordinate parsing, and focus/blur behavior.
  return (
    <>
      <label>
        Lat
        <input
          value={latitudeText}
          onChange={(event) => onLatitudeChange(event.target.value)}
          onFocus={onFocus}
          onBlur={onBlur}
          inputMode="decimal"
        />
      </label>
      <label>
        Lon
        <input
          value={longitudeText}
          onChange={(event) => onLongitudeChange(event.target.value)}
          onFocus={onFocus}
          onBlur={onBlur}
          inputMode="decimal"
        />
      </label>
    </>
  );
}
