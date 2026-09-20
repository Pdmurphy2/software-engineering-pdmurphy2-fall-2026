interface StarRatingProps {
  // the value to show filled -- an average (possibly fractional, rounded
  // for display) or the signed-in user's own rating
  value: number | null;
  // when provided, the stars become clickable and this fires with 1-5
  onRate?: (stars: number) => void;
}

// One widget, two uses: read-only (no onRate -- shows a trail's average,
// not interactive, not focusable) and interactive (onRate -- lets the
// signed-in user set their own rating, using real <button>s so they're
// keyboard-focusable and Enter/Space-activatable for free -- NFR-14,
// found via external audit; the old <span onClick> version was mouse-only).
export function StarRating({ value, onRate }: StarRatingProps) {
  const filledCount = value !== null ? Math.round(value) : 0;
  const stars = [1, 2, 3, 4, 5];

  if (!onRate) {
    return (
      <span className="star-rating">
        {stars.map((n) => (
          <span key={n} className={n <= filledCount ? "star star--filled" : "star"}>
            ★
          </span>
        ))}
      </span>
    );
  }

  return (
    <span className="star-rating star-rating--interactive">
      {stars.map((n) => (
        <button
          key={n}
          type="button"
          className={n <= filledCount ? "star star--filled" : "star"}
          onClick={() => onRate(n)}
          aria-label={`Rate ${n} star${n === 1 ? "" : "s"}`}
        >
          ★
        </button>
      ))}
    </span>
  );
}
