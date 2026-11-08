/** Display a rounded average or a selectable whole-star rating. */

interface StarRatingProps {
  // The value to show filled -- an average (possibly fractional, rounded
  // for display) or the signed-in user's own rating.
  value: number | null;
  // When provided, the stars become clickable and this fires with 1-5.
  onRate?: (stars: number) => void;
}

/**
 * Show five stars, rounding fractional values and leaving null unfilled.
 * Supplying onRate makes the stars buttons that report a whole-star choice (NFR-14).
 *
 * @param props.value Average or personal rating to display; null leaves every star empty.
 * @param props.onRate Optional parent callback receiving the clicked star's value, 1 through 5.
 * @returns Display-only stars, or buttons when onRate is supplied.
 */
export function StarRating({ value, onRate }: StarRatingProps) {
  const filledCount = value !== null ? Math.round(value) : 0;
  const stars = [1, 2, 3, 4, 5];

  if (!onRate) {
    return (
      <span className="star-rating">
        {stars.map((starNumber) => (
          <span key={starNumber} className={starNumber <= filledCount ? "star star--filled" : "star"}>
            ★
          </span>
        ))}
      </span>
    );
  }

  // Each button reports its number to the parent, which owns the request and state update.
  return (
    <span className="star-rating star-rating--interactive">
      {stars.map((starNumber) => (
        <button
          key={starNumber}
          type="button"
          className={starNumber <= filledCount ? "star star--filled" : "star"}
          onClick={() => onRate(starNumber)}
          aria-label={`Rate ${starNumber} star${starNumber === 1 ? "" : "s"}`}
        >
          ★
        </button>
      ))}
    </span>
  );
}
